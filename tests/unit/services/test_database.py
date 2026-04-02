# tests/unit/services/test_database.py
import pytest
from aaos.services.database import Database


@pytest.fixture
async def db():
    database = Database(":memory:")
    await database.connect()
    yield database
    await database.disconnect()


@pytest.mark.asyncio
async def test_database_connect(db):
    assert db.is_connected


@pytest.mark.asyncio
async def test_create_table(db):
    await db.execute("""
        CREATE TABLE test (
            id TEXT PRIMARY KEY,
            name TEXT
        )
    """)
    result = await db.fetch_one(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='test'"
    )
    assert result is not None


@pytest.mark.asyncio
async def test_insert_and_query(db):
    await db.execute("CREATE TABLE test (id TEXT, name TEXT)")
    await db.execute("INSERT INTO test VALUES (?, ?)", ["1", "hello"])
    result = await db.fetch_one("SELECT name FROM test WHERE id = ?", ["1"])
    assert result["name"] == "hello"


@pytest.mark.asyncio
async def test_create_tables(db):
    await db.create_tables()

    # 验证所有表已创建
    tables = await db.fetch_all(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )
    table_names = [t["name"] for t in tables]

    assert "suggestions" in table_names
    assert "tasks" in table_names
    assert "cases" in table_names
    assert "rules" in table_names
    assert "verification_records" in table_names