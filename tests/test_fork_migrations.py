"""Fork: creating the database must survive many callers at once."""

import asyncio
import sqlite3

import pytest

from sellbird.state import MIGRATIONS, StateManager


def _version(path):
    with sqlite3.connect(path) as db:
        return db.execute("PRAGMA user_version").fetchone()[0]


@pytest.mark.asyncio
async def test_many_first_calls_at_once_create_one_whole_database(tmp_path):
    for i in range(5):
        path = str(tmp_path / f"{i}.db")
        await asyncio.gather(*(StateManager(path).init_db() for _ in range(8)))
        assert _version(path) == len(MIGRATIONS)


@pytest.mark.asyncio
async def test_a_database_stuck_behind_its_own_columns_recovers(tmp_path):
    path = str(tmp_path / "stuck.db")
    await StateManager(path).init_db()
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA user_version = 3")
    await StateManager(path).init_db()
    assert _version(path) == len(MIGRATIONS)
