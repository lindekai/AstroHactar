from astrohactar.store.db import MIGRATIONS, connect, schema_version


def tables(conn):
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_connect_creates_schema(tmp_path):
    conn = connect(tmp_path / "sub" / "a.sqlite")
    assert {"schema_meta", "sources", "scans", "files", "raw_metadata", "scan_errors"} <= tables(conn)
    assert schema_version(conn) == len(MIGRATIONS)
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_connect_twice_keeps_data(tmp_path):
    path = tmp_path / "a.sqlite"
    conn = connect(path)
    conn.execute("INSERT INTO sources(name, kind) VALUES('A', 'nas')")
    conn.commit()
    conn.close()
    conn = connect(path)
    assert conn.execute("SELECT name FROM sources").fetchone()["name"] == "A"
    assert schema_version(conn) == len(MIGRATIONS)
