"""Durable intake and retry state for a single Telegram bot process."""

from dataclasses import dataclass
import json
import math
import sqlite3
import time


@dataclass(frozen=True)
class Job:
    update_id: int
    update: dict
    attempts: int


class InboxQueue:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS cursor (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                next_offset INTEGER NOT NULL
            );
            INSERT OR IGNORE INTO cursor VALUES (1, 0);
            CREATE TABLE IF NOT EXISTS edit_prompts (
                owner INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                page_id TEXT NOT NULL,
                created REAL NOT NULL,
                PRIMARY KEY(owner, message_id)
            );
            CREATE TABLE IF NOT EXISTS jobs (
                update_id INTEGER PRIMARY KEY,
                payload TEXT,
                priority INTEGER NOT NULL,
                due_at REAL NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                failed_at REAL
            );
            CREATE INDEX IF NOT EXISTS jobs_pending ON jobs (due_at, priority)
                WHERE failed_at IS NULL;
        """)

    def close(self):
        self.db.close()

    def offset(self):
        return self.db.execute("SELECT next_offset FROM cursor WHERE singleton = 1").fetchone()[0]

    def record_poll(self, updates, accepts, priority):
        now = time.time()
        rows = []
        last_id = None
        for update in updates:
            update_id = update["update_id"]
            last_id = update_id if last_id is None else max(last_id, update_id)
            if accepts(update):
                rows.append((update_id, json.dumps(update, ensure_ascii=False), int(priority(update)), now + (4 if self.album_id(update) else 0)))
        # Commit new jobs and the Telegram acknowledgment cursor together.
        # An empty poll confirms the old cursor, so clear it for a long idle period.
        next_offset = last_id + 1 if last_id is not None else 0
        with self.db:
            if rows:
                self.db.executemany(
                    "INSERT OR IGNORE INTO jobs (update_id, payload, priority, due_at) VALUES (?, ?, ?, ?)",
                    rows,
                )
            groups = {self.album_id(update) for update in updates if accepts(update)}
            for group in groups - {None}:
                self.db.execute(
                    "UPDATE jobs SET due_at = ? WHERE failed_at IS NULL "
                    "AND json_extract(payload, '$.message.media_group_id') = ? "
                    "AND json_extract(payload, '$.album_ready') IS NULL",
                    (now + 4, group),
                )
            if next_offset != self.offset():
                self.db.execute("UPDATE cursor SET next_offset = ? WHERE singleton = 1", (next_offset,))
            if updates:
                self.db.execute("DELETE FROM jobs WHERE failed_at < ?", (now - 86400,))

    def poll_timeout(self):
        due_at = self.db.execute("SELECT MIN(due_at) FROM jobs WHERE failed_at IS NULL").fetchone()[0]
        if due_at is None:
            return 25
        return min(25, max(0, math.ceil(due_at - time.time())))

    @staticmethod
    def album_id(update):
        return update.get("message", {}).get("media_group_id")

    def settle_album(self, group):
        rows = self.db.execute(
            "SELECT update_id, payload FROM jobs WHERE failed_at IS NULL "
            "AND json_extract(payload, '$.message.media_group_id') = ? "
            "AND json_extract(payload, '$.album_ready') IS NULL "
            "ORDER BY CAST(json_extract(payload, '$.message.message_id') AS INTEGER)",
            (group,),
        ).fetchall()
        items = [json.loads(row["payload"]) for row in rows]
        captions = [item["message"].get("caption", "").strip().casefold().splitlines() for item in items]
        merge = any(lines and lines[0].rstrip(":").strip() == "в одну карточку" for lines in captions)
        with self.db:
            for index, (row, item) in enumerate(zip(rows, items)):
                if merge and index:
                    self.db.execute("DELETE FROM jobs WHERE update_id = ?", (row["update_id"],))
                    continue
                item["album_ready"] = True
                if merge:
                    item["album"] = [part["message"] for part in items]
                self.db.execute(
                    "UPDATE jobs SET payload = ? WHERE update_id = ?",
                    (json.dumps(item, ensure_ascii=False), row["update_id"]),
                )

    def ready(self):
        row = self.db.execute("""
            SELECT update_id, payload, attempts FROM jobs
            WHERE failed_at IS NULL AND due_at <= ?
            ORDER BY priority DESC, due_at, update_id LIMIT 1
        """, (time.time(),)).fetchone()
        if row:
            update = json.loads(row["payload"])
            group = self.album_id(update)
            if group and not update.get("album_ready"):
                self.settle_album(group)
                return self.ready()
            return Job(row["update_id"], update, row["attempts"])
        return None

    def retry(self, job, seconds):
        with self.db:
            self.db.execute(
                "UPDATE jobs SET attempts = attempts + 1, due_at = ? WHERE update_id = ?",
                (time.time() + seconds, job.update_id),
            )

    def complete(self, job):
        with self.db:
            self.db.execute("DELETE FROM jobs WHERE update_id = ?", (job.update_id,))

    def fail(self, job):
        with self.db:
            self.db.execute(
                "UPDATE jobs SET payload = NULL, failed_at = ? WHERE update_id = ?",
                (time.time(), job.update_id),
            )

    def remember_prompt(self, owner, message_id, action, page_id):
        with self.db:
            self.db.execute("DELETE FROM edit_prompts WHERE created < ?", (time.time() - 7 * 86400,))
            self.db.execute("INSERT OR REPLACE INTO edit_prompts VALUES (?, ?, ?, ?, ?)",
                            (owner, message_id, action, page_id, time.time()))

    def prompt(self, owner, message_id):
        return self.db.execute(
            "SELECT action, page_id FROM edit_prompts WHERE owner=? AND message_id=? AND created >= ?",
            (owner, message_id, time.time() - 7 * 86400),
        ).fetchone()

    def finish_prompt(self, owner, message_id):
        with self.db:
            self.db.execute("DELETE FROM edit_prompts WHERE owner=? AND message_id=?", (owner, message_id))

    def counts(self):
        row = self.db.execute("""
            SELECT
                COUNT(*) FILTER (WHERE failed_at IS NULL AND attempts = 0 AND priority = 0),
                COUNT(*) FILTER (WHERE failed_at IS NULL AND attempts > 0),
                COUNT(*) FILTER (WHERE failed_at >= ?)
            FROM jobs
        """, (time.time() - 86400,)).fetchone()
        return tuple(row)
