import json
import aiosqlite
import asyncio
from pathlib import Path
from typing import Dict

class DataStorage:
    def __init__(self, db_path: Path, jsonl_path: Path):
        self.db_path = db_path
        self.jsonl_path = jsonl_path
        self.db_lock = asyncio.Lock()

    async def init_db(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS checkpoints (
                    project TEXT PRIMARY KEY,
                    start_at INTEGER NOT NULL,
                    last_updated TEXT
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS issues (
                    key TEXT PRIMARY KEY,
                    content_hash TEXT,
                    scraped_at TEXT,
                    json TEXT
                )
            """)
            await db.commit()

    async def get_last_updated(self, project: str) -> str:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT last_updated FROM checkpoints WHERE project=?", (project,)) as cur:
                row = await cur.fetchone()
                return row[0] if row and row[0] else "2000-01-01T00:00:00.000Z"

    async def set_last_updated(self, project: str, last_updated: str):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO checkpoints(project, start_at, last_updated)
                VALUES(?, 0, ?)
                ON CONFLICT(project) DO UPDATE SET last_updated=excluded.last_updated
            """, (project, last_updated))
            await db.commit()

    async def get_checkpoint(self, project: str) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT start_at FROM checkpoints WHERE project=?", (project,)) as cur:
                row = await cur.fetchone()
                return row[0] if row else 0

    async def set_checkpoint(self, project: str, start_at: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO checkpoints(project, start_at)
                VALUES(?, ?)
                ON CONFLICT(project) DO UPDATE SET start_at=excluded.start_at
            """, (project, start_at))
            await db.commit()

    async def issue_exists(self, key: str, content_hash_val: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT 1 FROM issues WHERE key=?", (key,)) as cur:
                if await cur.fetchone():
                    return True
            async with db.execute("SELECT 1 FROM issues WHERE content_hash=?", (content_hash_val,)) as cur:
                if await cur.fetchone():
                    return True
        return False

    async def save_issue(self, key: str, content_hash_val: str, obj: Dict):
        async with self.db_lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    "INSERT OR REPLACE INTO issues(key, content_hash, scraped_at, json) VALUES(?,?,?,?)",
                    (key, content_hash_val, obj.get("scraped_at"), json.dumps(obj, ensure_ascii=False))
                )
                await db.commit()
            # Append JSONL
            await asyncio.to_thread(self._append_jsonl, obj)

    def _append_jsonl(self, obj: Dict):
        with open(self.jsonl_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")
