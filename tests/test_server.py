"""Tests for the SQLite MCP server tools."""
from __future__ import annotations

import sqlite3

import pytest


@pytest.fixture()
def demo_db(tmp_path, monkeypatch):
    """Build a tiny throwaway database and point the server at it."""
    path = tmp_path / "test.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE logs (id INTEGER PRIMARY KEY, user_id INTEGER, action TEXT);
        INSERT INTO users (name) VALUES ('alice'), ('bob'), ('carol');
        INSERT INTO logs (user_id, action) VALUES (1, 'login'), (1, 'logout'), (2, 'login');
        """
    )
    conn.commit()
    conn.close()
    monkeypatch.setenv("SQLITE_DB_PATH", str(path))
    return path


def test_list_tables(demo_db):
    from sqlite_mcp_server import server

    assert server.list_tables() == ["logs", "users"]


def test_describe_table(demo_db):
    from sqlite_mcp_server import server

    out = server.describe_table("users")
    assert "Table: users" in out
    assert "id: INTEGER  [PRIMARY KEY]" in out
    assert "name: TEXT  [NOT NULL]" in out


def test_describe_unknown_table_raises(demo_db):
    from sqlite_mcp_server import server

    with pytest.raises(ValueError):
        server.describe_table("does_not_exist")


def test_read_query_returns_rows(demo_db):
    from sqlite_mcp_server import server

    out = server.read_query("SELECT name FROM users ORDER BY name")
    assert "alice" in out and "bob" in out and "carol" in out
    assert out.splitlines()[0].startswith("| name |")


def test_read_query_respects_limit(demo_db):
    from sqlite_mcp_server import server

    out = server.read_query("SELECT name FROM users ORDER BY name", limit=1)
    assert "truncated to 1 rows" in out


def test_read_query_with_cte(demo_db):
    from sqlite_mcp_server import server

    out = server.read_query(
        "WITH c AS (SELECT COUNT(*) AS n FROM users) SELECT n FROM c"
    )
    assert "| n |" in out and "3" in out


@pytest.mark.parametrize(
    "bad_sql",
    [
        "DELETE FROM users",
        "DROP TABLE users",
        "UPDATE users SET name='x'",
        "INSERT INTO users (name) VALUES ('x')",
        "SELECT 1; DROP TABLE users",
        "",
    ],
)
def test_write_and_multistatement_rejected(demo_db, bad_sql):
    from sqlite_mcp_server import server

    with pytest.raises(ValueError):
        server.read_query(bad_sql)


def test_connection_is_read_only(demo_db):
    """Even bypassing the SQL guard, the connection itself blocks writes."""
    from sqlite_mcp_server import server

    conn = server._connect()
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("INSERT INTO users (name) VALUES ('mallory')")
    finally:
        conn.close()
