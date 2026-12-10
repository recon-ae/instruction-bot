import os
import aiosqlite

DB_PATH = os.getenv("DB_PATH", "pos_bot.db")


class LockedError(Exception):
    """Bot muhrlangan — o'zgartirish mumkin emas."""


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS terminals (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                kind TEXT NOT NULL DEFAULT 'generic'
            );
            CREATE TABLE IF NOT EXISTS media (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                terminal_id INTEGER NOT NULL,
                file_type   TEXT NOT NULL,
                file_id     TEXT NOT NULL,
                file_name   TEXT
            );
            """
        )
        await db.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('is_locked', '0')"
        )
        cur = await db.execute("SELECT COUNT(*) FROM terminals")
        (count,) = await cur.fetchone()
        if count == 0:
            await db.executemany(
                "INSERT INTO terminals (name, kind) VALUES (?, ?)",
                [("Uzcard", "uzcard"), ("Humo", "generic"), ("Lane 3000", "generic")],
            )
        await db.commit()


async def _locked(db: aiosqlite.Connection) -> bool:
    cur = await db.execute("SELECT value FROM settings WHERE key = 'is_locked'")
    row = await cur.fetchone()
    return bool(row and row[0] == "1")


async def is_locked() -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        return await _locked(db)


async def lock() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE settings SET value = '1' WHERE key = 'is_locked'")
        await db.commit()


async def get_terminals() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT t.id, t.name, t.kind, COUNT(m.id) AS cnt
            FROM terminals t LEFT JOIN media m ON m.terminal_id = t.id
            GROUP BY t.id ORDER BY t.id
            """
        )
        return [dict(r) for r in await cur.fetchall()]


async def get_terminal(terminal_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT id, name, kind FROM terminals WHERE id = ?", (terminal_id,)
        )
        row = await cur.fetchone()
        return dict(row) if row else None


async def add_terminal(name: str) -> bool:
    """True — qo'shildi, False — bunday nom bor. Muhrlangan bo'lsa LockedError."""
    async with aiosqlite.connect(DB_PATH) as db:
        if await _locked(db):
            raise LockedError
        try:
            await db.execute(
                "INSERT INTO terminals (name, kind) VALUES (?, 'generic')", (name,)
            )
            await db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False


async def add_media(terminal_id: int, file_type: str, file_id: str, file_name: str) -> int:
    """Qo'shilgan fayllar sonini qaytaradi (shu terminal uchun)."""
    async with aiosqlite.connect(DB_PATH) as db:
        if await _locked(db):
            raise LockedError
        await db.execute(
            "INSERT INTO media (terminal_id, file_type, file_id, file_name) VALUES (?, ?, ?, ?)",
            (terminal_id, file_type, file_id, file_name),
        )
        await db.commit()
        cur = await db.execute(
            "SELECT COUNT(*) FROM media WHERE terminal_id = ?", (terminal_id,)
        )
        (cnt,) = await cur.fetchone()
        return cnt


async def get_media(terminal_id: int) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT file_type, file_id, file_name FROM media "
            "WHERE terminal_id = ? ORDER BY id",
            (terminal_id,),
        )
        return [dict(r) for r in await cur.fetchall()]
