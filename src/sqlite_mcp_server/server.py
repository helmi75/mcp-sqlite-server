"""
SQLite MCP Server
=================

A Model Context Protocol (MCP) server that exposes a SQLite database to an LLM
(such as Claude) through a small set of **safe, read-only** tools.

Design goals
------------
- **Read-only by construction**: the database is opened with SQLite's ``mode=ro``
  URI, so no tool can ever mutate data — even if a query tried to.
- **Defense in depth**: queries are validated to be a *single* SELECT/WITH
  statement before they reach the database. The model gets a clear error
  instead of a cryptic SQLite one, and multi-statement tricks are blocked.
- **Discoverable**: schema-introspection tools let the model explore the
  database on its own before querying it.
"""
from __future__ import annotations

import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from mcp.server.fastmcp import FastMCP

DEFAULT_DB = Path(__file__).resolve().parents[2] / "demo.db"
MAX_ROWS = int(os.environ.get("SQLITE_MAX_ROWS", "100"))

mcp = FastMCP("sqlite-explorer")


def _db_path() -> Path:
    """Resolve the database path (env var wins, demo.db otherwise).

    Read at call time so tests and configs can override it freely.
    """
    return Path(os.environ.get("SQLITE_DB_PATH", str(DEFAULT_DB)))


def _connect() -> sqlite3.Connection:
    """Open the database in read-only mode. Raise a helpful error if missing."""
    path = _db_path()
    if not path.exists():
        raise FileNotFoundError(
            f"Database not found at {str(path)!r}. "
            "Set SQLITE_DB_PATH, or run `python scripts/seed_db.py` to create the demo DB."
        )
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


_READ_ONLY_RE = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)


def _ensure_read_only(sql: str) -> str:
    """Validate that ``sql`` is exactly one read-only statement.

    Belt-and-suspenders on top of the read-only connection.
    """
    stripped = sql.strip().rstrip(";").strip()
    if not stripped:
        raise ValueError("Empty query.")
    if ";" in stripped:
        raise ValueError("Only a single statement is allowed (no ';').")
    if not _READ_ONLY_RE.match(stripped):
        raise ValueError("Only read-only SELECT/WITH queries are allowed.")
    return stripped


def _existing_tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    return {r["name"] for r in rows}


@mcp.tool()
def list_tables() -> list[str]:
    """List the names of all user tables in the database."""
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name"
        ).fetchall()
    return [r["name"] for r in rows]


@mcp.tool()
def describe_table(table: str) -> str:
    """Return the schema (columns, types, keys) of a given table.

    Args:
        table: Name of the table. Use ``list_tables()`` first to discover it.
    """
    with closing(_connect()) as conn:
        # Validate against the real table list before interpolating into PRAGMA.
        if table not in _existing_tables(conn):
            raise ValueError(f"Unknown table {table!r}. Use list_tables() first.")
        cols = conn.execute(f"PRAGMA table_info('{table}')").fetchall()

    lines = [f"Table: {table}", "Columns:"]
    for c in cols:
        flags = []
        if c["pk"]:
            flags.append("PRIMARY KEY")
        if c["notnull"]:
            flags.append("NOT NULL")
        suffix = f"  [{', '.join(flags)}]" if flags else ""
        lines.append(f"  - {c['name']}: {c['type'] or 'ANY'}{suffix}")
    return "\n".join(lines)


@mcp.tool()
def read_query(sql: str, limit: int = MAX_ROWS) -> str:
    """Run a read-only SELECT query and return the rows as a Markdown table.

    Args:
        sql: A single SELECT (or ``WITH ... SELECT``) statement.
        limit: Max rows to return (capped at the server's MAX_ROWS).
    """
    query = _ensure_read_only(sql)
    limit = max(1, min(int(limit), MAX_ROWS))

    with closing(_connect()) as conn:
        rows = conn.execute(query).fetchmany(limit + 1)

    truncated = len(rows) > limit
    rows = rows[:limit]
    if not rows:
        return "(no rows)"

    headers = list(rows[0].keys())
    out = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for r in rows:
        out.append(
            "| " + " | ".join("" if r[h] is None else str(r[h]) for h in headers) + " |"
        )
    if truncated:
        out.append(f"\n_(truncated to {limit} rows)_")
    return "\n".join(out)


@mcp.resource("schema://database")
def database_schema() -> str:
    """Expose the full database schema as an MCP resource."""
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT sql FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name"
        ).fetchall()
    return "\n\n".join(r["sql"] for r in rows if r["sql"])


def main() -> None:
    """Entry point: run the MCP server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
