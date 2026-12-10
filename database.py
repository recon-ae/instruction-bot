import os

import asyncpg

DATABASE_URL = os.getenv("DATABASE_URL")
_pool: asyncpg.Pool | None = None


class LockedError(Exception):
    """Bot muhrlangan — o'zgartirish mumkin emas."""


async def init_db() -> None:
    global _pool
    _pool = await asyncpg.create_pool(
        DATABASE_URL, min_size=1, max_size=3, ssl="require", statement_cache_size=0
    )
    async with _pool.acquire() as c:
        await c.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS terminals (
                id   SERIAL PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                kind TEXT NOT NULL DEFAULT 'generic'
            );
            CREATE TABLE IF NOT EXISTS media (
                id          SERIAL PRIMARY KEY,
                terminal_id INTEGER NOT NULL,
                file_type   TEXT NOT NULL,
                file_id     TEXT NOT NULL,
                file_name   TEXT
            );
            """
        )
        await c.execute(
            "INSERT INTO settings (key, value) VALUES ('is_locked', '0') "
            "ON CONFLICT (key) DO NOTHING"
        )
        count = await c.fetchval("SELECT COUNT(*) FROM terminals")
        if count == 0:
            await c.executemany(
                "INSERT INTO terminals (name, kind) VALUES ($1, $2)",
                [("Uzcard", "uzcard"), ("Humo", "generic"), ("Lane 3000", "generic")],
            )


async def _locked(c) -> bool:
    return (await c.fetchval("SELECT value FROM settings WHERE key = 'is_locked'")) == "1"


async def is_locked() -> bool:
    async with _pool.acquire() as c:
        return await _locked(c)


async def lock() -> None:
    async with _pool.acquire() as c:
        await c.execute("UPDATE settings SET value = '1' WHERE key = 'is_locked'")


async def get_terminals() -> list[dict]:
    async with _pool.acquire() as c:
        rows = await c.fetch(
            """
            SELECT t.id, t.name, t.kind, COUNT(m.id)::int AS cnt
            FROM terminals t LEFT JOIN media m ON m.terminal_id = t.id
            GROUP BY t.id ORDER BY t.id
            """
        )
        return [dict(r) for r in rows]


async def get_terminal(terminal_id: int) -> dict | None:
    async with _pool.acquire() as c:
        row = await c.fetchrow(
            "SELECT id, name, kind FROM terminals WHERE id = $1", terminal_id
        )
        return dict(row) if row else None


async def add_terminal(name: str) -> bool:
    async with _pool.acquire() as c:
        if await _locked(c):
            raise LockedError
        try:
            await c.execute(
                "INSERT INTO terminals (name, kind) VALUES ($1, 'generic')", name
            )
            return True
        except asyncpg.UniqueViolationError:
            return False


async def add_media(terminal_id: int, file_type: str, file_id: str, file_name: str) -> int:
    async with _pool.acquire() as c:
        if await _locked(c):
            raise LockedError
        await c.execute(
            "INSERT INTO media (terminal_id, file_type, file_id, file_name) "
            "VALUES ($1, $2, $3, $4)",
            terminal_id, file_type, file_id, file_name,
        )
        return await c.fetchval(
            "SELECT COUNT(*)::int FROM media WHERE terminal_id = $1", terminal_id
        )


async def get_media(terminal_id: int) -> list[dict]:
    async with _pool.acquire() as c:
        rows = await c.fetch(
            "SELECT id, file_type, file_id, file_name FROM media "
            "WHERE terminal_id = $1 ORDER BY id",
            terminal_id,
        )
        return [dict(r) for r in rows]


async def get_media_item(media_id: int) -> dict | None:
    async with _pool.acquire() as c:
        row = await c.fetchrow(
            "SELECT id, file_type, file_id, file_name FROM media WHERE id = $1",
            media_id,
        )
        return dict(row) if row else None
