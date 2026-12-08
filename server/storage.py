"""Async-friendly SQLite persistence layer for CyberPond."""

from __future__ import annotations

import asyncio
import json
import os
import random
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

from server.models import (
    VALID_ACCESS_MODES,
    VALID_FEEDBACK_CATEGORIES,
    VALID_FEEDBACK_STATUSES,
    ChatMessage,
    DirectMessage,
    FriendRequestInfo,
    ReportRequest,
    RoomInfo,
    SteamUser,
)

DEFAULT_DB_PATH = "./data/cyberpond.db"
RESERVED_NPC_FRIEND_CODE = "100001"

_FEEDBACK_CTRL_LINE_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]+")
_FEEDBACK_CTRL_MULTILINE_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]+")
_MULTI_SPACE_RE = re.compile(r"\s+")


def _sanitize_feedback_line(raw: str | None, max_len: int) -> str:
    text = "" if raw is None else str(raw)
    cleaned = _MULTI_SPACE_RE.sub(" ", _FEEDBACK_CTRL_LINE_RE.sub(" ", text)).strip()
    return cleaned[:max_len]


def _sanitize_feedback_multiline(raw: str | None, max_len: int) -> str:
    text = "" if raw is None else str(raw)
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _FEEDBACK_CTRL_MULTILINE_RE.sub("", normalized).strip()
    return cleaned[:max_len]


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _parse_invited_json(raw: Any) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(str(raw))
    except Exception:
        return []
    if not isinstance(parsed, list):
        return []
    return list(dict.fromkeys(str(item).strip() for item in parsed if str(item).strip()))


def _parse_invite_payload(raw: Any) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(str(raw))
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _user_from_row(row: sqlite3.Row) -> SteamUser:
    return SteamUser(
        steam_id=row["steam_id"],
        friend_code=row["friend_code"],
        persona_name=row["persona_name"],
        avatar_char_id=row["avatar_char_id"],
        avatar_url=row["avatar_url"] or "",
        session_token=row["session_token"] or "",
        personal_room_id=row["personal_room_id"],
        created_at=float(row["created_at"]),
        last_seen_at=float(row["last_seen_at"]),
    )


def _friend_request_from_row(row: sqlite3.Row) -> FriendRequestInfo:
    return FriendRequestInfo(
        request_id=row["request_id"],
        from_steam_id=row["from_steam_id"],
        to_steam_id=row["to_steam_id"],
        from_name=row["from_name"] or "",
        from_friend_code=row["from_friend_code"] or "",
        from_avatar_char_id=row["from_avatar_char_id"] or "gemini",
        from_avatar_url=row["from_avatar_url"] or "",
        to_name=row["to_name"] or "",
        to_friend_code=row["to_friend_code"] or "",
        message=row["message"] or "",
        status=row["status"],
        created_at=float(row["created_at"]),
        updated_at=float(row["updated_at"]),
    )


def _dm_from_row(row: sqlite3.Row) -> DirectMessage:
    msg_type = row["msg_type"] if row["msg_type"] in {"text", "tank_invite"} else "text"
    return DirectMessage(
        id=row["id"],
        from_steam_id=row["from_steam_id"],
        to_steam_id=row["to_steam_id"],
        from_name=row["from_name"] or "",
        from_avatar_char_id=row["from_avatar_char_id"] or "",
        msg_type=msg_type,
        text=row["text"] or "",
        invite_payload=_parse_invite_payload(row["invite_json"]),
        read_at=float(row["read_at"]) if row["read_at"] is not None else None,
        ts=float(row["ts"]),
    )


class PondStorage:
    """Thread-safe, asyncio-friendly SQLite storage backed by WAL mode."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        raw_path = str(db_path) if db_path is not None else os.getenv("CYBERPOND_DB_PATH", DEFAULT_DB_PATH)
        self.db_path = raw_path or DEFAULT_DB_PATH
        self._conn: sqlite3.Connection | None = None
        self._thread_lock = threading.RLock()
        self._async_lock = asyncio.Lock()
        self._initialized = False

    def _get_conn_sync(self) -> sqlite3.Connection:
        if self._conn is None:
            if self.db_path != ":memory:" and not self.db_path.startswith("file::memory:"):
                Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=15.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            self._conn = conn
        return self._conn

    def _init_db_sync(self) -> None:
        with self._thread_lock:
            conn = self._get_conn_sync()
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS rooms (
                    room_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    cooldown_sec REAL NOT NULL,
                    max_pets INTEGER NOT NULL,
                    is_private INTEGER NOT NULL DEFAULT 0,
                    owner_steam_id TEXT,
                    owner_name TEXT NOT NULL DEFAULT '',
                    access_mode TEXT NOT NULL DEFAULT 'public',
                    invited_json TEXT NOT NULL DEFAULT '[]',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    room_id TEXT NOT NULL,
                    sender_type TEXT NOT NULL,
                    pet_id TEXT,
                    name TEXT NOT NULL,
                    species TEXT,
                    color TEXT,
                    text TEXT NOT NULL,
                    emote TEXT,
                    sender_steam_id TEXT NOT NULL DEFAULT '',
                    ts REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_room_ts
                    ON messages (room_id, ts);

                CREATE TABLE IF NOT EXISTS reports (
                    report_id TEXT PRIMARY KEY,
                    room_id TEXT NOT NULL,
                    message_id TEXT NOT NULL,
                    pet_id TEXT,
                    reason TEXT NOT NULL,
                    reporter TEXT NOT NULL,
                    reporter_steam_id TEXT NOT NULL DEFAULT '',
                    target_steam_id TEXT NOT NULL DEFAULT '',
                    target_name TEXT NOT NULL DEFAULT '',
                    message_text TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    resolution_note TEXT NOT NULL DEFAULT '',
                    resolved_at REAL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS moderation_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    room_id TEXT NOT NULL DEFAULT '',
                    steam_id TEXT NOT NULL DEFAULT '',
                    pet_id TEXT NOT NULL DEFAULT '',
                    actor_name TEXT NOT NULL DEFAULT '',
                    raw_text TEXT NOT NULL DEFAULT '',
                    reason TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_mod_events_ts
                    ON moderation_events (created_at);
                CREATE INDEX IF NOT EXISTS idx_mod_events_type_ts
                    ON moderation_events (event_type, created_at);

                CREATE TABLE IF NOT EXISTS moderation_bans (
                    target_key TEXT PRIMARY KEY,
                    target_type TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    target_name TEXT NOT NULL DEFAULT '',
                    reason TEXT NOT NULL DEFAULT '',
                    expires_at REAL,
                    created_by TEXT NOT NULL DEFAULT 'admin',
                    created_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_mod_bans_expires
                    ON moderation_bans (expires_at);

                CREATE TABLE IF NOT EXISTS blocked_keywords (
                    keyword TEXT PRIMARY KEY,
                    category TEXT NOT NULL DEFAULT 'ad',
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS online_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    online_clients INTEGER NOT NULL,
                    online_steam_users INTEGER NOT NULL,
                    online_pets INTEGER NOT NULL,
                    active_rooms INTEGER NOT NULL,
                    total_users INTEGER NOT NULL,
                    total_messages INTEGER NOT NULL,
                    total_reports_pending INTEGER NOT NULL,
                    total_blocks INTEGER NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_online_metrics_ts
                    ON online_metrics (ts);

                CREATE TABLE IF NOT EXISTS users (
                    steam_id TEXT PRIMARY KEY,
                    friend_code TEXT NOT NULL UNIQUE,
                    persona_name TEXT NOT NULL,
                    avatar_char_id TEXT NOT NULL DEFAULT 'gemini',
                    avatar_url TEXT NOT NULL DEFAULT '',
                    session_token TEXT NOT NULL UNIQUE,
                    personal_room_id TEXT,
                    created_at REAL NOT NULL,
                    last_seen_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_users_friend_code ON users (friend_code);
                CREATE INDEX IF NOT EXISTS idx_users_token ON users (session_token);

                CREATE TABLE IF NOT EXISTS friend_requests (
                    request_id TEXT PRIMARY KEY,
                    from_steam_id TEXT NOT NULL,
                    to_steam_id TEXT NOT NULL,
                    message TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_friend_requests_to
                    ON friend_requests (to_steam_id, status, created_at);
                CREATE INDEX IF NOT EXISTS idx_friend_requests_from
                    ON friend_requests (from_steam_id, status, created_at);

                CREATE TABLE IF NOT EXISTS friendships (
                    user_a TEXT NOT NULL,
                    user_b TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    PRIMARY KEY (user_a, user_b)
                );

                CREATE INDEX IF NOT EXISTS idx_friendships_a ON friendships (user_a);
                CREATE INDEX IF NOT EXISTS idx_friendships_b ON friendships (user_b);

                CREATE TABLE IF NOT EXISTS direct_messages (
                    id TEXT PRIMARY KEY,
                    from_steam_id TEXT NOT NULL,
                    to_steam_id TEXT NOT NULL,
                    msg_type TEXT NOT NULL DEFAULT 'text',
                    text TEXT NOT NULL DEFAULT '',
                    invite_json TEXT NOT NULL DEFAULT '{}',
                    read_at REAL,
                    ts REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_dm_pair_ts
                    ON direct_messages (from_steam_id, to_steam_id, ts);
                CREATE INDEX IF NOT EXISTS idx_dm_to_unread
                    ON direct_messages (to_steam_id, read_at, from_steam_id);

                CREATE TABLE IF NOT EXISTS user_feedback (
                    feedback_id TEXT PRIMARY KEY,
                    category TEXT NOT NULL DEFAULT 'feature',
                    nickname TEXT NOT NULL DEFAULT '匿名玩家',
                    contact TEXT NOT NULL DEFAULT '',
                    steam_id TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'web',
                    status TEXT NOT NULL DEFAULT 'unread',
                    admin_note TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_user_feedback_status_created
                    ON user_feedback(status, created_at DESC);
                """
            )

            # Migrate existing rooms table columns if upgraded from older DB
            existing_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(rooms)").fetchall()
            }
            migrations = (
                ("owner_steam_id", "ALTER TABLE rooms ADD COLUMN owner_steam_id TEXT"),
                ("owner_name", "ALTER TABLE rooms ADD COLUMN owner_name TEXT NOT NULL DEFAULT ''"),
                ("access_mode", "ALTER TABLE rooms ADD COLUMN access_mode TEXT NOT NULL DEFAULT 'public'"),
                ("invited_json", "ALTER TABLE rooms ADD COLUMN invited_json TEXT NOT NULL DEFAULT '[]'"),
            )
            for col_name, ddl in migrations:
                if col_name not in existing_cols:
                    conn.execute(ddl)

            report_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(reports)").fetchall()
            }
            report_migrations = (
                ("reporter_steam_id", "ALTER TABLE reports ADD COLUMN reporter_steam_id TEXT NOT NULL DEFAULT ''"),
                ("target_steam_id", "ALTER TABLE reports ADD COLUMN target_steam_id TEXT NOT NULL DEFAULT ''"),
                ("target_name", "ALTER TABLE reports ADD COLUMN target_name TEXT NOT NULL DEFAULT ''"),
                ("message_text", "ALTER TABLE reports ADD COLUMN message_text TEXT NOT NULL DEFAULT ''"),
                ("status", "ALTER TABLE reports ADD COLUMN status TEXT NOT NULL DEFAULT 'pending'"),
                ("resolution_note", "ALTER TABLE reports ADD COLUMN resolution_note TEXT NOT NULL DEFAULT ''"),
                ("resolved_at", "ALTER TABLE reports ADD COLUMN resolved_at REAL"),
            )
            for col_name, ddl in report_migrations:
                if col_name not in report_cols:
                    conn.execute(ddl)

            msg_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(messages)").fetchall()
            }
            if "sender_steam_id" not in msg_cols:
                conn.execute("ALTER TABLE messages ADD COLUMN sender_steam_id TEXT NOT NULL DEFAULT ''")

            conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_status_ts ON reports (status, created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_rooms_owner ON rooms (owner_steam_id)")
            conn.commit()
            self._initialized = True

    def _ensure_ready_sync(self) -> sqlite3.Connection:
        if not self._initialized:
            self._init_db_sync()
        return self._get_conn_sync()

    async def init_db(self) -> None:
        """Initialize SQLite tables, migrations, and indexes."""
        async with self._async_lock:
            await asyncio.to_thread(self._init_db_sync)

    def _close_sync(self) -> None:
        with self._thread_lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
                self._initialized = False

    async def close(self) -> None:
        """Close the underlying SQLite connection cleanly."""
        async with self._async_lock:
            await asyncio.to_thread(self._close_sync)

    def _upsert_room_sync(self, room: RoomInfo) -> None:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            now = time.time()
            invited_json = json.dumps(
                list(dict.fromkeys(str(sid).strip() for sid in room.invited_steam_ids if str(sid).strip())),
                ensure_ascii=False,
            )
            access_mode = room.access_mode if room.access_mode in VALID_ACCESS_MODES else "public"
            conn.execute(
                """
                INSERT INTO rooms (
                    room_id, name, mode, topic, cooldown_sec, max_pets,
                    is_private, owner_steam_id, owner_name, access_mode, invited_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(room_id) DO UPDATE SET
                    name = excluded.name,
                    mode = excluded.mode,
                    topic = excluded.topic,
                    cooldown_sec = excluded.cooldown_sec,
                    max_pets = excluded.max_pets,
                    is_private = excluded.is_private,
                    owner_steam_id = excluded.owner_steam_id,
                    owner_name = excluded.owner_name,
                    access_mode = excluded.access_mode,
                    invited_json = excluded.invited_json,
                    updated_at = excluded.updated_at
                """,
                (
                    room.room_id,
                    room.name,
                    room.mode,
                    room.topic,
                    float(room.cooldown_sec),
                    int(room.max_pets),
                    1 if room.is_private else 0,
                    room.owner_steam_id,
                    room.owner_name,
                    access_mode,
                    invited_json,
                    now,
                    now,
                ),
            )
            conn.commit()

    async def upsert_room(self, room: RoomInfo) -> None:
        """Insert or update a pond room record."""
        async with self._async_lock:
            await asyncio.to_thread(self._upsert_room_sync, room)

    def _list_rooms_sync(self) -> list[RoomInfo]:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            rows = conn.execute(
                """
                SELECT room_id, name, mode, topic, cooldown_sec, max_pets, is_private,
                       owner_steam_id, owner_name, access_mode, invited_json
                FROM rooms
                ORDER BY created_at ASC, rowid ASC
                """
            ).fetchall()
            rooms: list[RoomInfo] = []
            for row in rows:
                access_mode = row["access_mode"] if row["access_mode"] in VALID_ACCESS_MODES else "public"
                rooms.append(
                    RoomInfo(
                        room_id=row["room_id"],
                        name=row["name"],
                        mode=row["mode"],
                        topic=row["topic"],
                        cooldown_sec=float(row["cooldown_sec"]),
                        max_pets=int(row["max_pets"]),
                        online_pets=0,
                        online_spectators=0,
                        is_private=bool(row["is_private"]),
                        owner_steam_id=row["owner_steam_id"],
                        owner_name=row["owner_name"] or "",
                        access_mode=access_mode,
                        invited_steam_ids=_parse_invited_json(row["invited_json"]),
                    )
                )
            return rooms

    async def list_rooms(self) -> list[RoomInfo]:
        """Return all persisted pond rooms in creation order."""
        async with self._async_lock:
            return await asyncio.to_thread(self._list_rooms_sync)

    def _save_message_sync(self, msg: ChatMessage, sender_steam_id: str = "") -> None:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            conn.execute(
                """
                INSERT OR REPLACE INTO messages (
                    id, room_id, sender_type, pet_id, name, species, color, text, emote, sender_steam_id, ts
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    msg.id,
                    msg.room_id,
                    msg.sender_type,
                    msg.pet_id,
                    msg.name,
                    msg.species,
                    msg.color,
                    msg.text,
                    msg.emote,
                    sender_steam_id or "",
                    float(msg.ts),
                ),
            )
            conn.commit()

    async def save_message(self, msg: ChatMessage, sender_steam_id: str = "") -> None:
        """Persist a chat message (with server-side author SteamID) to SQLite."""
        async with self._async_lock:
            await asyncio.to_thread(self._save_message_sync, msg, sender_steam_id)

    def _get_recent_messages_sync(self, room_id: str, limit: int) -> list[ChatMessage]:
        if limit <= 0:
            return []
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            rows = conn.execute(
                """
                SELECT id, room_id, sender_type, pet_id, name, species, color, text, emote, ts
                FROM messages
                WHERE room_id = ?
                ORDER BY ts DESC, rowid DESC
                LIMIT ?
                """,
                (room_id, int(limit)),
            ).fetchall()
            rows.reverse()
            return [
                ChatMessage(
                    id=row["id"],
                    room_id=row["room_id"],
                    sender_type=row["sender_type"],
                    pet_id=row["pet_id"],
                    name=row["name"],
                    species=row["species"],
                    color=row["color"],
                    text=row["text"],
                    emote=row["emote"],
                    ts=float(row["ts"]),
                )
                for row in rows
            ]

    async def get_recent_messages(self, room_id: str, limit: int = 40) -> list[ChatMessage]:
        """Return up to `limit` most recent messages in chronological order."""
        async with self._async_lock:
            return await asyncio.to_thread(self._get_recent_messages_sync, room_id, limit)

    def _save_report_sync(
        self,
        room_id: str,
        message_id: str,
        pet_id: str | None,
        reason: str,
        reporter: str,
        reporter_steam_id: str = "",
        target_steam_id: str = "",
        target_name: str = "",
        message_text: str = "",
    ) -> str:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            report_id = f"rep_{uuid4().hex[:12]}"
            conn.execute(
                """
                INSERT INTO reports (
                    report_id, room_id, message_id, pet_id, reason, reporter,
                    reporter_steam_id, target_steam_id, target_name, message_text,
                    status, resolution_note, resolved_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', '', NULL, ?)
                """,
                (
                    report_id,
                    room_id,
                    message_id,
                    pet_id,
                    reason,
                    reporter,
                    reporter_steam_id,
                    target_steam_id,
                    target_name,
                    message_text,
                    time.time(),
                ),
            )
            conn.commit()
            return report_id

    async def save_report(
        self,
        report: ReportRequest | str | None = None,
        room_id: str | None = None,
        message_id: str | None = None,
        pet_id: str | None = None,
        reason: str | None = None,
        reporter: str = "anonymous",
        *,
        reporter_steam_id: str = "",
        target_steam_id: str = "",
        target_name: str = "",
        message_text: str = "",
    ) -> str:
        """Persist a user report (accepts a ReportRequest or explicit fields) and return report_id."""
        resolved_reporter_sid = reporter_steam_id
        if isinstance(report, ReportRequest):
            actual_room_id = report.room_id
            actual_message_id = report.message_id
            actual_pet_id = report.pet_id
            actual_reason = report.reason
            actual_reporter = report.reporter or "anonymous"
            resolved_reporter_sid = resolved_reporter_sid or report.reporter_steam_id or ""
        elif isinstance(report, str):
            actual_room_id = report
            actual_message_id = room_id or ""
            actual_pet_id = message_id
            actual_reason = pet_id or reason or ""
            actual_reporter = (reason if pet_id is not None and reason else reporter) or "anonymous"
        else:
            actual_room_id = room_id or ""
            actual_message_id = message_id or ""
            actual_pet_id = pet_id
            actual_reason = reason or ""
            actual_reporter = reporter or "anonymous"

        if not actual_room_id or not actual_message_id or not actual_reason:
            raise ValueError("room_id, message_id, and reason are required to save a report")

        async with self._async_lock:
            return await asyncio.to_thread(
                self._save_report_sync,
                actual_room_id,
                actual_message_id,
                actual_pet_id,
                actual_reason,
                actual_reporter,
                resolved_reporter_sid,
                target_steam_id,
                target_name,
                message_text,
            )

    def _get_message_by_id_sync(self, message_id: str) -> tuple[ChatMessage, str] | None:
        cleaned = (message_id or "").strip()
        if not cleaned:
            return None
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            row = conn.execute(
                """
                SELECT id, room_id, sender_type, pet_id, name, species, color, text, emote, sender_steam_id, ts
                FROM messages
                WHERE id = ?
                LIMIT 1
                """,
                (cleaned,),
            ).fetchone()
            if row is None:
                return None
            msg = ChatMessage(
                id=row["id"],
                room_id=row["room_id"],
                sender_type=row["sender_type"],
                pet_id=row["pet_id"],
                name=row["name"],
                species=row["species"],
                color=row["color"],
                text=row["text"],
                emote=row["emote"],
                ts=float(row["ts"]),
            )
            return msg, (row["sender_steam_id"] or "")

    async def get_message_by_id(self, message_id: str) -> ChatMessage | None:
        """Fetch a persisted room chat message by id."""
        async with self._async_lock:
            res = await asyncio.to_thread(self._get_message_by_id_sync, message_id)
            return res[0] if res is not None else None

    async def get_message_with_steam_id(self, message_id: str) -> tuple[ChatMessage, str] | None:
        """Fetch a persisted room chat message along with server-side author SteamID."""
        async with self._async_lock:
            return await asyncio.to_thread(self._get_message_by_id_sync, message_id)

    def _delete_message_sync(self, message_id: str) -> bool:
        cleaned = (message_id or "").strip()
        if not cleaned:
            return False
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            cur = conn.execute("DELETE FROM messages WHERE id = ?", (cleaned,))
            conn.commit()
            return int(cur.rowcount or 0) > 0

    async def delete_message(self, message_id: str) -> bool:
        """Delete a room chat message from SQLite."""
        async with self._async_lock:
            return await asyncio.to_thread(self._delete_message_sync, message_id)

    @staticmethod
    def _report_dict_from_row(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "report_id": row["report_id"],
            "room_id": row["room_id"],
            "message_id": row["message_id"],
            "pet_id": row["pet_id"],
            "reason": row["reason"],
            "reporter": row["reporter"],
            "reporter_steam_id": row["reporter_steam_id"] or "",
            "target_steam_id": row["target_steam_id"] or "",
            "target_name": row["target_name"] or row["msg_author_name"] or "",
            "message_text": row["message_text"] or row["msg_live_text"] or "",
            "message_still_exists": row["msg_live_id"] is not None,
            "room_name": row["room_name"] or row["room_id"],
            "status": row["status"] or "pending",
            "resolution_note": row["resolution_note"] or "",
            "resolved_at": float(row["resolved_at"]) if row["resolved_at"] is not None else None,
            "created_at": float(row["created_at"]),
        }

    def _list_reports_sync(self, status: str = "all", limit: int = 100) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            where_clause = ""
            params: list[Any] = []
            if status in {"pending", "resolved", "dismissed"}:
                where_clause = "WHERE r.status = ?"
                params.append(status)
            params.append(int(limit))
            rows = conn.execute(
                f"""
                SELECT r.*,
                       m.id AS msg_live_id,
                       m.name AS msg_author_name,
                       m.text AS msg_live_text,
                       rm.name AS room_name
                FROM reports r
                LEFT JOIN messages m ON m.id = r.message_id
                LEFT JOIN rooms rm ON rm.room_id = r.room_id
                {where_clause}
                ORDER BY CASE WHEN r.status = 'pending' THEN 0 ELSE 1 END,
                         r.created_at DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
            return [self._report_dict_from_row(row) for row in rows]

    async def list_reports(self, status: str = "all", limit: int = 100) -> list[dict[str, Any]]:
        """List user reports for admin moderation review."""
        async with self._async_lock:
            return await asyncio.to_thread(self._list_reports_sync, status, limit)

    def _get_report_by_id_sync(self, report_id: str) -> dict[str, Any] | None:
        cleaned = (report_id or "").strip()
        if not cleaned:
            return None
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            row = conn.execute(
                """
                SELECT r.*,
                       m.id AS msg_live_id,
                       m.name AS msg_author_name,
                       m.text AS msg_live_text,
                       rm.name AS room_name
                FROM reports r
                LEFT JOIN messages m ON m.id = r.message_id
                LEFT JOIN rooms rm ON rm.room_id = r.room_id
                WHERE r.report_id = ?
                LIMIT 1
                """,
                (cleaned,),
            ).fetchone()
            return self._report_dict_from_row(row) if row is not None else None

    async def get_report_by_id(self, report_id: str) -> dict[str, Any] | None:
        """Fetch a single report record by report_id."""
        async with self._async_lock:
            return await asyncio.to_thread(self._get_report_by_id_sync, report_id)

    def _resolve_report_sync(
        self,
        report_id: str,
        status: str,
        resolution_note: str = "",
    ) -> dict[str, Any] | None:
        now = time.time()
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            cur = conn.execute(
                """
                UPDATE reports
                SET status = ?, resolution_note = ?, resolved_at = ?
                WHERE report_id = ?
                """,
                (status, (resolution_note or "").strip(), now, report_id),
            )
            conn.commit()
            if int(cur.rowcount or 0) == 0:
                return None
            return self._get_report_by_id_sync(report_id)

    async def resolve_report(
        self,
        report_id: str,
        status: str,
        resolution_note: str = "",
    ) -> dict[str, Any] | None:
        """Mark a report as resolved or dismissed."""
        async with self._async_lock:
            return await asyncio.to_thread(self._resolve_report_sync, report_id, status, resolution_note)

    def _log_moderation_event_sync(
        self,
        event_type: str,
        room_id: str = "",
        steam_id: str = "",
        pet_id: str = "",
        actor_name: str = "",
        raw_text: str = "",
        reason: str = "",
    ) -> str:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            event_id = f"mod_{uuid4().hex[:12]}"
            conn.execute(
                """
                INSERT INTO moderation_events (
                    event_id, event_type, room_id, steam_id, pet_id,
                    actor_name, raw_text, reason, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    event_type,
                    room_id or "",
                    steam_id or "",
                    pet_id or "",
                    actor_name or "",
                    (raw_text or "")[:500],
                    (reason or "")[:300],
                    time.time(),
                ),
            )
            conn.commit()
            return event_id

    async def log_moderation_event(
        self,
        event_type: str,
        room_id: str = "",
        steam_id: str = "",
        pet_id: str = "",
        actor_name: str = "",
        raw_text: str = "",
        reason: str = "",
    ) -> str:
        """Persist a moderation interception/penalty event."""
        async with self._async_lock:
            return await asyncio.to_thread(
                self._log_moderation_event_sync,
                event_type,
                room_id,
                steam_id,
                pet_id,
                actor_name,
                raw_text,
                reason,
            )

    def _list_moderation_events_sync(
        self,
        event_type: str = "all",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            where_clause = ""
            params: list[Any] = []
            if event_type and event_type != "all":
                where_clause = "WHERE event_type = ?"
                params.append(event_type)
            params.append(int(limit))
            rows = conn.execute(
                f"""
                SELECT * FROM moderation_events
                {where_clause}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
            return [
                {
                    "event_id": r["event_id"],
                    "event_type": r["event_type"],
                    "room_id": r["room_id"],
                    "steam_id": r["steam_id"],
                    "pet_id": r["pet_id"],
                    "actor_name": r["actor_name"],
                    "raw_text": r["raw_text"],
                    "reason": r["reason"],
                    "created_at": float(r["created_at"]),
                }
                for r in rows
            ]

    async def list_moderation_events(
        self,
        event_type: str = "all",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """List moderation interception logs."""
        async with self._async_lock:
            return await asyncio.to_thread(self._list_moderation_events_sync, event_type, limit)

    def _upsert_ban_sync(
        self,
        target_type: str,
        target_id: str,
        target_name: str = "",
        reason: str = "",
        expires_at: float | None = None,
        created_by: str = "admin",
    ) -> dict[str, Any]:
        target_key = f"{target_type}:{target_id}"
        now = time.time()
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            conn.execute(
                """
                INSERT INTO moderation_bans (
                    target_key, target_type, target_id, target_name,
                    reason, expires_at, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(target_key) DO UPDATE SET
                    target_name = excluded.target_name,
                    reason = excluded.reason,
                    expires_at = excluded.expires_at,
                    created_by = excluded.created_by,
                    created_at = excluded.created_at
                """,
                (
                    target_key,
                    target_type,
                    target_id,
                    target_name,
                    reason,
                    expires_at,
                    created_by,
                    now,
                ),
            )
            conn.commit()
            return {
                "target_key": target_key,
                "target_type": target_type,
                "target_id": target_id,
                "target_name": target_name,
                "reason": reason,
                "expires_at": expires_at,
                "created_by": created_by,
                "created_at": now,
            }

    async def upsert_ban(
        self,
        target_type: str,
        target_id: str,
        target_name: str = "",
        reason: str = "",
        expires_at: float | None = None,
        created_by: str = "admin",
    ) -> dict[str, Any]:
        """Insert or update a mute/ban entry."""
        async with self._async_lock:
            return await asyncio.to_thread(
                self._upsert_ban_sync,
                target_type,
                target_id,
                target_name,
                reason,
                expires_at,
                created_by,
            )

    def _remove_ban_sync(self, target_key: str) -> bool:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            cur = conn.execute("DELETE FROM moderation_bans WHERE target_key = ?", (target_key,))
            conn.commit()
            return int(cur.rowcount or 0) > 0

    async def remove_ban(self, target_key: str) -> bool:
        """Remove a ban/mute entry by target_key."""
        async with self._async_lock:
            return await asyncio.to_thread(self._remove_ban_sync, target_key)

    def _list_bans_sync(self, active_only: bool = True) -> list[dict[str, Any]]:
        now = time.time()
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            if active_only:
                rows = conn.execute(
                    """
                    SELECT * FROM moderation_bans
                    WHERE expires_at IS NULL OR expires_at > ?
                    ORDER BY created_at DESC
                    """,
                    (now,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM moderation_bans ORDER BY created_at DESC"
                ).fetchall()
            return [
                {
                    "target_key": r["target_key"],
                    "target_type": r["target_type"],
                    "target_id": r["target_id"],
                    "target_name": r["target_name"],
                    "reason": r["reason"],
                    "expires_at": float(r["expires_at"]) if r["expires_at"] is not None else None,
                    "created_by": r["created_by"],
                    "created_at": float(r["created_at"]),
                }
                for r in rows
            ]

    async def list_bans(self, active_only: bool = True) -> list[dict[str, Any]]:
        """List active or all bans."""
        async with self._async_lock:
            return await asyncio.to_thread(self._list_bans_sync, active_only)

    def _list_blocked_keywords_sync(self) -> list[dict[str, Any]]:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            rows = conn.execute(
                "SELECT keyword, category, created_at FROM blocked_keywords ORDER BY created_at DESC"
            ).fetchall()
            return [
                {
                    "keyword": r["keyword"],
                    "category": r["category"],
                    "created_at": float(r["created_at"]),
                }
                for r in rows
            ]

    async def list_blocked_keywords(self) -> list[dict[str, Any]]:
        """List all admin-defined blocked keywords."""
        async with self._async_lock:
            return await asyncio.to_thread(self._list_blocked_keywords_sync)

    def _add_blocked_keyword_sync(self, keyword: str, category: str = "ad") -> dict[str, Any]:
        cleaned = (keyword or "").strip().lower()
        if not cleaned:
            raise ValueError("敏感词不能为空")
        now = time.time()
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            conn.execute(
                """
                INSERT INTO blocked_keywords (keyword, category, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(keyword) DO UPDATE SET
                    category = excluded.category,
                    created_at = excluded.created_at
                """,
                (cleaned, category, now),
            )
            conn.commit()
            return {"keyword": cleaned, "category": category, "created_at": now}

    async def add_blocked_keyword(self, keyword: str, category: str = "ad") -> dict[str, Any]:
        """Add or update a custom blocked keyword."""
        async with self._async_lock:
            return await asyncio.to_thread(self._add_blocked_keyword_sync, keyword, category)

    def _remove_blocked_keyword_sync(self, keyword: str) -> bool:
        cleaned = (keyword or "").strip().lower()
        if not cleaned:
            return False
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            cur = conn.execute("DELETE FROM blocked_keywords WHERE keyword = ?", (cleaned,))
            conn.commit()
            return int(cur.rowcount or 0) > 0

    async def remove_blocked_keyword(self, keyword: str) -> bool:
        """Delete a custom blocked keyword."""
        async with self._async_lock:
            return await asyncio.to_thread(self._remove_blocked_keyword_sync, keyword)

    def _record_online_metric_sync(
        self,
        ts: float,
        online_clients: int,
        online_steam_users: int,
        online_pets: int,
        active_rooms: int,
    ) -> None:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            total_users = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
            total_messages = int(conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0])
            total_reports_pending = int(
                conn.execute("SELECT COUNT(*) FROM reports WHERE status = 'pending'").fetchone()[0]
            )
            total_blocks = int(conn.execute("SELECT COUNT(*) FROM moderation_events").fetchone()[0])
            conn.execute(
                """
                INSERT INTO online_metrics (
                    ts, online_clients, online_steam_users, online_pets, active_rooms,
                    total_users, total_messages, total_reports_pending, total_blocks
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    float(ts),
                    int(online_clients),
                    int(online_steam_users),
                    int(online_pets),
                    int(active_rooms),
                    total_users,
                    total_messages,
                    total_reports_pending,
                    total_blocks,
                ),
            )
            conn.commit()

    async def record_online_metric(
        self,
        *,
        ts: float,
        online_clients: int,
        online_steam_users: int,
        online_pets: int,
        active_rooms: int,
    ) -> None:
        """Record a periodic online concurrency & platform metric sample."""
        async with self._async_lock:
            await asyncio.to_thread(
                self._record_online_metric_sync,
                ts,
                online_clients,
                online_steam_users,
                online_pets,
                active_rooms,
            )

    def _list_online_metrics_sync(self, since_ts: float, limit: int = 500) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            rows = conn.execute(
                """
                SELECT * FROM online_metrics
                WHERE ts >= ?
                ORDER BY ts DESC
                LIMIT ?
                """,
                (float(since_ts), int(limit)),
            ).fetchall()
            rows.reverse()
            return [
                {
                    "id": int(r["id"]),
                    "ts": float(r["ts"]),
                    "online_clients": int(r["online_clients"]),
                    "online_steam_users": int(r["online_steam_users"]),
                    "online_pets": int(r["online_pets"]),
                    "active_rooms": int(r["active_rooms"]),
                    "total_users": int(r["total_users"]),
                    "total_messages": int(r["total_messages"]),
                    "total_reports_pending": int(r["total_reports_pending"]),
                    "total_blocks": int(r["total_blocks"]),
                }
                for r in rows
            ]

    async def list_online_metrics(self, since_ts: float, limit: int = 500) -> list[dict[str, Any]]:
        """Fetch time-series online metrics since `since_ts` in chronological order."""
        async with self._async_lock:
            return await asyncio.to_thread(self._list_online_metrics_sync, since_ts, limit)

    def _prune_old_metrics_sync(self, before_ts: float) -> int:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            cur = conn.execute("DELETE FROM online_metrics WHERE ts < ?", (float(before_ts),))
            conn.commit()
            return int(cur.rowcount or 0)

    async def prune_old_metrics(self, before_ts: float) -> int:
        """Delete metric samples older than `before_ts`."""
        async with self._async_lock:
            return await asyncio.to_thread(self._prune_old_metrics_sync, before_ts)

    def _get_admin_db_stats_sync(self) -> dict[str, Any]:
        now = time.time()
        cutoff_24h = now - 86400.0
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            total_users = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
            active_users_24h = int(
                conn.execute("SELECT COUNT(*) FROM users WHERE last_seen_at >= ?", (cutoff_24h,)).fetchone()[0]
            )
            total_messages = int(conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0])
            messages_24h = int(
                conn.execute("SELECT COUNT(*) FROM messages WHERE ts >= ?", (cutoff_24h,)).fetchone()[0]
            )
            total_dms = int(conn.execute("SELECT COUNT(*) FROM direct_messages").fetchone()[0])
            pending_reports = int(
                conn.execute("SELECT COUNT(*) FROM reports WHERE status = 'pending'").fetchone()[0]
            )
            total_reports = int(conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0])
            blocks_24h = int(
                conn.execute(
                    "SELECT COUNT(*) FROM moderation_events WHERE created_at >= ?", (cutoff_24h,)
                ).fetchone()[0]
            )
            total_blocks = int(conn.execute("SELECT COUNT(*) FROM moderation_events").fetchone()[0])
            active_bans_count = int(
                conn.execute(
                    "SELECT COUNT(*) FROM moderation_bans WHERE expires_at IS NULL OR expires_at > ?",
                    (now,),
                ).fetchone()[0]
            )
            blocked_keywords_count = int(
                conn.execute("SELECT COUNT(*) FROM blocked_keywords").fetchone()[0]
            )
            feedback_row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COALESCE(SUM(CASE WHEN status = 'unread' THEN 1 ELSE 0 END), 0) AS unread
                FROM user_feedback
                """
            ).fetchone()
            unread_feedback = int(feedback_row["unread"] or 0) if feedback_row else 0
            total_feedback = int(feedback_row["total"] or 0) if feedback_row else 0
            peak_row = conn.execute(
                """
                SELECT
                    COALESCE(MAX(online_clients), 0) AS peak_clients,
                    COALESCE(MAX(online_steam_users), 0) AS peak_steam,
                    COALESCE(MAX(online_pets), 0) AS peak_pets
                FROM online_metrics
                """
            ).fetchone()
            return {
                "total_users": total_users,
                "active_users_24h": active_users_24h,
                "total_messages": total_messages,
                "messages_24h": messages_24h,
                "total_dms": total_dms,
                "pending_reports": pending_reports,
                "total_reports": total_reports,
                "blocks_24h": blocks_24h,
                "total_blocks": total_blocks,
                "active_bans_count": active_bans_count,
                "blocked_keywords_count": blocked_keywords_count,
                "unread_feedback": unread_feedback,
                "total_feedback": total_feedback,
                "peak_online_clients": int(peak_row["peak_clients"]) if peak_row else 0,
                "peak_online_steam_users": int(peak_row["peak_steam"]) if peak_row else 0,
                "peak_online_pets": int(peak_row["peak_pets"]) if peak_row else 0,
            }

    async def get_admin_db_stats(self) -> dict[str, Any]:
        """Return aggregate database counts and peak concurrency stats for /admin."""
        async with self._async_lock:
            return await asyncio.to_thread(self._get_admin_db_stats_sync)

    # ------------------------------------------------------------------
    # User feedback inbox
    # ------------------------------------------------------------------

    @staticmethod
    def _feedback_dict_from_row(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "feedback_id": row["feedback_id"],
            "category": row["category"] or "feature",
            "nickname": row["nickname"] or "匿名玩家",
            "contact": row["contact"] or "",
            "steam_id": row["steam_id"] or "",
            "content": row["content"] or "",
            "source": row["source"] or "web",
            "status": row["status"] or "unread",
            "admin_note": row["admin_note"] or "",
            "created_at": float(row["created_at"]),
            "updated_at": float(row["updated_at"]),
        }

    def _create_feedback_sync(
        self,
        *,
        category: str,
        nickname: str,
        contact: str,
        steam_id: str,
        content: str,
        source: str = "web",
    ) -> dict[str, Any]:
        clean_category = _sanitize_feedback_line(category, 32).lower()
        if clean_category not in VALID_FEEDBACK_CATEGORIES:
            clean_category = "feature" if not clean_category else "other"
        clean_nickname = _sanitize_feedback_line(nickname, 40) or "匿名玩家"
        clean_contact = _sanitize_feedback_line(contact, 120)
        clean_steam_id = _sanitize_feedback_line(steam_id, 32)
        clean_content = _sanitize_feedback_multiline(content, 1500)
        if not clean_content:
            raise ValueError("反馈内容不能为空")
        clean_source = _sanitize_feedback_line(source, 32) or "web"
        feedback_id = f"fb_{uuid4().hex[:10]}"
        now = time.time()
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            conn.execute(
                """
                INSERT INTO user_feedback (
                    feedback_id, category, nickname, contact, steam_id,
                    content, source, status, admin_note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'unread', '', ?, ?)
                """,
                (
                    feedback_id,
                    clean_category,
                    clean_nickname,
                    clean_contact,
                    clean_steam_id,
                    clean_content,
                    clean_source,
                    now,
                    now,
                ),
            )
            conn.commit()
            return {
                "feedback_id": feedback_id,
                "category": clean_category,
                "nickname": clean_nickname,
                "contact": clean_contact,
                "steam_id": clean_steam_id,
                "content": clean_content,
                "source": clean_source,
                "status": "unread",
                "admin_note": "",
                "created_at": now,
                "updated_at": now,
            }

    async def create_feedback(
        self,
        *,
        category: str,
        nickname: str,
        contact: str,
        steam_id: str,
        content: str,
        source: str = "web",
    ) -> dict[str, Any]:
        """Persist a new user feedback item and return the created row dict."""
        async with self._async_lock:
            return await asyncio.to_thread(
                self._create_feedback_sync,
                category=category,
                nickname=nickname,
                contact=contact,
                steam_id=steam_id,
                content=content,
                source=source,
            )

    def _list_feedback_sync(
        self,
        status: str = "all",
        category: str = "all",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            clauses: list[str] = []
            params: list[Any] = []
            if status in VALID_FEEDBACK_STATUSES:
                clauses.append("status = ?")
                params.append(status)
            if category in VALID_FEEDBACK_CATEGORIES:
                clauses.append("category = ?")
                params.append(category)
            where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            params.append(int(limit))
            rows = conn.execute(
                f"""
                SELECT * FROM user_feedback
                {where_sql}
                ORDER BY
                    CASE
                        WHEN status = 'unread' THEN 0
                        WHEN status = 'read' THEN 1
                        ELSE 2
                    END,
                    created_at DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
            return [self._feedback_dict_from_row(row) for row in rows]

    async def list_feedback(
        self,
        status: str = "all",
        category: str = "all",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """List user feedback records ordered with unread items first."""
        async with self._async_lock:
            return await asyncio.to_thread(self._list_feedback_sync, status, category, limit)

    def _update_feedback_status_sync(
        self,
        feedback_id: str,
        *,
        status: str,
        admin_note: str | None = None,
    ) -> dict[str, Any] | None:
        cleaned_id = (feedback_id or "").strip()
        if not cleaned_id:
            return None
        if status not in VALID_FEEDBACK_STATUSES:
            raise ValueError(f"Invalid feedback status: {status!r}")
        now = time.time()
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            if admin_note is not None:
                clean_note = _sanitize_feedback_multiline(admin_note, 500)
                cur = conn.execute(
                    """
                    UPDATE user_feedback
                    SET status = ?, admin_note = ?, updated_at = ?
                    WHERE feedback_id = ?
                    """,
                    (status, clean_note, now, cleaned_id),
                )
            else:
                cur = conn.execute(
                    """
                    UPDATE user_feedback
                    SET status = ?, updated_at = ?
                    WHERE feedback_id = ?
                    """,
                    (status, now, cleaned_id),
                )
            conn.commit()
            if int(cur.rowcount or 0) == 0:
                return None
            row = conn.execute(
                "SELECT * FROM user_feedback WHERE feedback_id = ? LIMIT 1",
                (cleaned_id,),
            ).fetchone()
            return self._feedback_dict_from_row(row) if row is not None else None

    async def update_feedback_status(
        self,
        feedback_id: str,
        *,
        status: str,
        admin_note: str | None = None,
    ) -> dict[str, Any] | None:
        """Update status (and optionally admin_note) for a user feedback item."""
        async with self._async_lock:
            return await asyncio.to_thread(
                self._update_feedback_status_sync,
                feedback_id,
                status=status,
                admin_note=admin_note,
            )

    def _count_feedback_stats_sync(self) -> dict[str, int]:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COALESCE(SUM(CASE WHEN status = 'unread' THEN 1 ELSE 0 END), 0) AS unread
                FROM user_feedback
                """
            ).fetchone()
            if row is None:
                return {"unread": 0, "total": 0}
            return {
                "unread": int(row["unread"] or 0),
                "total": int(row["total"] or 0),
            }

    async def count_feedback_stats(self) -> dict[str, int]:
        """Return unread and total user feedback counts."""
        async with self._async_lock:
            return await asyncio.to_thread(self._count_feedback_stats_sync)

    # ------------------------------------------------------------------
    # Steam users & session tokens
    # ------------------------------------------------------------------

    def _generate_unique_friend_code_sync(self, conn: sqlite3.Connection) -> str:
        for _ in range(50):
            candidate = str(random.randint(100002, 999999))
            if candidate == RESERVED_NPC_FRIEND_CODE:
                continue
            exists = conn.execute(
                "SELECT 1 FROM users WHERE friend_code = ? LIMIT 1",
                (candidate,),
            ).fetchone()
            if exists is None:
                return candidate
        raise RuntimeError("Failed to allocate unique 6-digit friend_code")

    def _upsert_steam_user_sync(
        self,
        steam_id: str,
        persona_name: str | None = None,
        avatar_char_id: str | None = None,
        avatar_url: str | None = None,
        friend_code: str | None = None,
        personal_room_id: str | None = None,
        rotate_token: bool = False,
        allow_existing: bool = True,
    ) -> SteamUser:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            now = time.time()
            existing = conn.execute(
                "SELECT * FROM users WHERE steam_id = ?",
                (steam_id,),
            ).fetchone()

            if existing is not None:
                if not allow_existing:
                    raise FileExistsError(f"Steam user already exists: {steam_id}")
                resolved_name = (
                    persona_name.strip()
                    if isinstance(persona_name, str) and persona_name.strip()
                    else existing["persona_name"]
                )
                resolved_char = (
                    avatar_char_id.strip()
                    if isinstance(avatar_char_id, str) and avatar_char_id.strip()
                    else existing["avatar_char_id"]
                )
                resolved_avatar_url = (
                    avatar_url.strip()
                    if isinstance(avatar_url, str) and avatar_url.strip()
                    else (existing["avatar_url"] or "")
                )
                resolved_token = (
                    f"cp_{secrets.token_urlsafe(32)}"
                    if (rotate_token or not existing["session_token"])
                    else existing["session_token"]
                )
                resolved_personal_room = (
                    personal_room_id
                    if personal_room_id is not None
                    else existing["personal_room_id"]
                )
                resolved_code = (
                    friend_code.strip()
                    if isinstance(friend_code, str) and friend_code.strip()
                    else existing["friend_code"]
                )
                conn.execute(
                    """
                    UPDATE users
                    SET friend_code = ?,
                        persona_name = ?,
                        avatar_char_id = ?,
                        avatar_url = ?,
                        session_token = ?,
                        personal_room_id = ?,
                        last_seen_at = ?
                    WHERE steam_id = ?
                    """,
                    (
                        resolved_code,
                        resolved_name,
                        resolved_char,
                        resolved_avatar_url,
                        resolved_token,
                        resolved_personal_room,
                        now,
                        steam_id,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM users WHERE steam_id = ?",
                    (steam_id,),
                ).fetchone()
                assert row is not None
                return _user_from_row(row)

            resolved_name = (
                persona_name.strip()
                if isinstance(persona_name, str) and persona_name.strip()
                else f"Steam玩家_{steam_id[-4:]}"
            )
            resolved_char = (
                avatar_char_id.strip()
                if isinstance(avatar_char_id, str) and avatar_char_id.strip()
                else "gemini"
            )
            resolved_avatar_url = avatar_url.strip() if isinstance(avatar_url, str) else ""
            resolved_token = f"cp_{secrets.token_urlsafe(32)}"

            for attempt in range(10):
                resolved_code = (
                    friend_code.strip()
                    if (attempt == 0 and isinstance(friend_code, str) and friend_code.strip())
                    else self._generate_unique_friend_code_sync(conn)
                )
                try:
                    conn.execute(
                        """
                        INSERT INTO users (
                            steam_id, friend_code, persona_name, avatar_char_id,
                            avatar_url, session_token, personal_room_id,
                            created_at, last_seen_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            steam_id,
                            resolved_code,
                            resolved_name,
                            resolved_char,
                            resolved_avatar_url,
                            resolved_token,
                            personal_room_id,
                            now,
                            now,
                        ),
                    )
                    conn.commit()
                    row = conn.execute(
                        "SELECT * FROM users WHERE steam_id = ?",
                        (steam_id,),
                    ).fetchone()
                    assert row is not None
                    return _user_from_row(row)
                except sqlite3.IntegrityError:
                    conn.rollback()
                    # Re-check if concurrent insert created the user
                    race_row = conn.execute(
                        "SELECT * FROM users WHERE steam_id = ?",
                        (steam_id,),
                    ).fetchone()
                    if race_row is not None:
                        if not allow_existing:
                            raise FileExistsError(f"Steam user already exists: {steam_id}")
                        return _user_from_row(race_row)
                    if friend_code:
                        raise
            raise RuntimeError("Failed to insert Steam user after retries")

    async def upsert_steam_user(
        self,
        steam_id: str,
        persona_name: str | None = None,
        avatar_char_id: str | None = None,
        avatar_url: str | None = None,
        friend_code: str | None = None,
        personal_room_id: str | None = None,
        rotate_token: bool = False,
        allow_existing: bool = True,
    ) -> SteamUser:
        """Create or update a Steam user record while preserving existing friend_code & token."""
        async with self._async_lock:
            return await asyncio.to_thread(
                self._upsert_steam_user_sync,
                steam_id,
                persona_name,
                avatar_char_id,
                avatar_url,
                friend_code,
                personal_room_id,
                rotate_token,
                allow_existing,
            )

    def _update_personal_room_sync(self, steam_id: str, room_id: str) -> None:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            conn.execute(
                "UPDATE users SET personal_room_id = ?, last_seen_at = ? WHERE steam_id = ?",
                (room_id, time.time(), steam_id),
            )
            conn.commit()

    async def update_personal_room(self, steam_id: str, room_id: str) -> None:
        """Update a user's personal_room_id column."""
        async with self._async_lock:
            await asyncio.to_thread(self._update_personal_room_sync, steam_id, room_id)

    def _get_user_by_token_sync(self, token: str) -> SteamUser | None:
        cleaned = (token or "").strip()
        if not cleaned:
            return None
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            row = conn.execute(
                "SELECT * FROM users WHERE session_token = ?",
                (cleaned,),
            ).fetchone()
            return _user_from_row(row) if row is not None else None

    async def get_user_by_token(self, token: str) -> SteamUser | None:
        """Look up a Steam user by Bearer session_token."""
        async with self._async_lock:
            return await asyncio.to_thread(self._get_user_by_token_sync, token)

    def _get_user_by_steam_id_sync(self, steam_id: str) -> SteamUser | None:
        cleaned = (steam_id or "").strip()
        if not cleaned:
            return None
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            row = conn.execute(
                "SELECT * FROM users WHERE steam_id = ?",
                (cleaned,),
            ).fetchone()
            return _user_from_row(row) if row is not None else None

    async def get_user_by_steam_id(self, steam_id: str) -> SteamUser | None:
        """Look up a Steam user by 17-digit SteamID64."""
        async with self._async_lock:
            return await asyncio.to_thread(self._get_user_by_steam_id_sync, steam_id)

    def _get_user_by_friend_code_sync(self, friend_code: str) -> SteamUser | None:
        cleaned = (friend_code or "").strip()
        if not cleaned:
            return None
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            row = conn.execute(
                "SELECT * FROM users WHERE friend_code = ?",
                (cleaned,),
            ).fetchone()
            return _user_from_row(row) if row is not None else None

    async def get_user_by_friend_code(self, friend_code: str) -> SteamUser | None:
        """Look up a Steam user by 6-digit friend_code."""
        async with self._async_lock:
            return await asyncio.to_thread(self._get_user_by_friend_code_sync, friend_code)

    def _search_users_sync(
        self,
        query: str,
        exclude_steam_id: str | None = None,
        limit: int = 20,
    ) -> list[SteamUser]:
        cleaned = (query or "").strip()
        if not cleaned or limit <= 0:
            return []
        like_term = f"%{_escape_like(cleaned)}%"
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            params: list[Any] = [
                cleaned,
                cleaned,
                like_term,
            ]
            exclude_clause = ""
            if exclude_steam_id:
                exclude_clause = "AND steam_id != ?"
                params.append(exclude_steam_id)
            params.extend([cleaned, cleaned, int(limit)])
            rows = conn.execute(
                f"""
                SELECT * FROM users
                WHERE (
                    friend_code = ?
                    OR steam_id = ?
                    OR LOWER(persona_name) LIKE LOWER(?) ESCAPE '\\'
                )
                {exclude_clause}
                ORDER BY
                    CASE WHEN friend_code = ? OR steam_id = ? THEN 0 ELSE 1 END,
                    last_seen_at DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
            return [_user_from_row(row) for row in rows]

    async def search_users(
        self,
        query: str,
        exclude_steam_id: str | None = None,
        limit: int = 20,
    ) -> list[SteamUser]:
        """Search users by exact friend_code/steam_id or partial persona_name."""
        async with self._async_lock:
            return await asyncio.to_thread(
                self._search_users_sync,
                query,
                exclude_steam_id,
                limit,
            )

    # ------------------------------------------------------------------
    # Friends & friend requests
    # ------------------------------------------------------------------

    def _are_friends_sync(self, steam_a: str, steam_b: str) -> bool:
        if not steam_a or not steam_b or steam_a == steam_b:
            return False
        user_a, user_b = (steam_a, steam_b) if steam_a < steam_b else (steam_b, steam_a)
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            row = conn.execute(
                "SELECT 1 FROM friendships WHERE user_a = ? AND user_b = ? LIMIT 1",
                (user_a, user_b),
            ).fetchone()
            return row is not None

    async def are_friends(self, steam_a: str, steam_b: str) -> bool:
        """Return True when two Steam users have an accepted friendship."""
        async with self._async_lock:
            return await asyncio.to_thread(self._are_friends_sync, steam_a, steam_b)

    def _add_friendship_direct_sync(self, steam_a: str, steam_b: str) -> None:
        if not steam_a or not steam_b or steam_a == steam_b:
            return
        user_a, user_b = (steam_a, steam_b) if steam_a < steam_b else (steam_b, steam_a)
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            conn.execute(
                "INSERT OR IGNORE INTO friendships (user_a, user_b, created_at) VALUES (?, ?, ?)",
                (user_a, user_b, time.time()),
            )
            conn.commit()

    async def add_friendship_direct(self, steam_a: str, steam_b: str) -> None:
        """Directly create a symmetric friendship between two Steam users."""
        async with self._async_lock:
            await asyncio.to_thread(self._add_friendship_direct_sync, steam_a, steam_b)

    def _list_friend_ids_sync(self, steam_id: str) -> set[str]:
        if not steam_id:
            return set()
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            rows = conn.execute(
                """
                SELECT CASE WHEN user_a = ? THEN user_b ELSE user_a END AS friend_id
                FROM friendships
                WHERE user_a = ? OR user_b = ?
                """,
                (steam_id, steam_id, steam_id),
            ).fetchall()
            return {row["friend_id"] for row in rows}

    async def list_friend_ids(self, steam_id: str) -> set[str]:
        """Return the set of friend SteamIDs for `steam_id`."""
        async with self._async_lock:
            return await asyncio.to_thread(self._list_friend_ids_sync, steam_id)

    def _list_friendships_for_owners_sync(self, owner_ids: set[str]) -> dict[str, set[str]]:
        """Batch-fetch friendships involving any room owner for fast room visibility filtering."""
        if not owner_ids:
            return {}
        owners = sorted(owner_ids)
        placeholders = ",".join("?" for _ in owners)
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            rows = conn.execute(
                f"""
                SELECT user_a, user_b
                FROM friendships
                WHERE user_a IN ({placeholders}) OR user_b IN ({placeholders})
                """,
                (*owners, *owners),
            ).fetchall()
            mapping: dict[str, set[str]] = {}
            for row in rows:
                ua, ub = row["user_a"], row["user_b"]
                mapping.setdefault(ua, set()).add(ub)
                mapping.setdefault(ub, set()).add(ua)
            return mapping

    async def list_friendships_for_owners(self, owner_ids: set[str]) -> dict[str, set[str]]:
        """Batch-fetch friendships involving any room owner without blocking the event loop."""
        if not owner_ids:
            return {}
        async with self._async_lock:
            return await asyncio.to_thread(self._list_friendships_for_owners_sync, owner_ids)

    def _list_friends_sync(self, steam_id: str) -> list[SteamUser]:
        if not steam_id:
            return []
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            rows = conn.execute(
                """
                SELECT u.*
                FROM friendships f
                JOIN users u
                    ON u.steam_id = CASE WHEN f.user_a = ? THEN f.user_b ELSE f.user_a END
                WHERE f.user_a = ? OR f.user_b = ?
                ORDER BY f.created_at DESC, u.persona_name ASC
                """,
                (steam_id, steam_id, steam_id),
            ).fetchall()
            return [_user_from_row(row) for row in rows]

    async def list_friends(self, steam_id: str) -> list[SteamUser]:
        """List all accepted friends for `steam_id`."""
        async with self._async_lock:
            return await asyncio.to_thread(self._list_friends_sync, steam_id)

    def _fetch_friend_request_sync(self, conn: sqlite3.Connection, request_id: str) -> FriendRequestInfo | None:
        row = conn.execute(
            """
            SELECT fr.*,
                   uf.persona_name AS from_name,
                   uf.friend_code AS from_friend_code,
                   uf.avatar_char_id AS from_avatar_char_id,
                   uf.avatar_url AS from_avatar_url,
                   ut.persona_name AS to_name,
                   ut.friend_code AS to_friend_code
            FROM friend_requests fr
            LEFT JOIN users uf ON uf.steam_id = fr.from_steam_id
            LEFT JOIN users ut ON ut.steam_id = fr.to_steam_id
            WHERE fr.request_id = ?
            """,
            (request_id,),
        ).fetchone()
        return _friend_request_from_row(row) if row is not None else None

    def _create_friend_request_sync(
        self,
        from_steam_id: str,
        to_steam_id: str,
        message: str = "",
    ) -> FriendRequestInfo:
        if not from_steam_id or not to_steam_id or from_steam_id == to_steam_id:
            raise ValueError("Invalid friend request participants")
        now = time.time()
        cleaned_msg = (message or "").strip()
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            existing = conn.execute(
                """
                SELECT request_id FROM friend_requests
                WHERE from_steam_id = ? AND to_steam_id = ? AND status = 'pending'
                LIMIT 1
                """,
                (from_steam_id, to_steam_id),
            ).fetchone()
            if existing is not None:
                request_id = existing["request_id"]
                if cleaned_msg:
                    conn.execute(
                        "UPDATE friend_requests SET message = ?, updated_at = ? WHERE request_id = ?",
                        (cleaned_msg, now, request_id),
                    )
                    conn.commit()
                req = self._fetch_friend_request_sync(conn, request_id)
                assert req is not None
                return req

            request_id = f"freq_{uuid4().hex[:12]}"
            conn.execute(
                """
                INSERT INTO friend_requests (
                    request_id, from_steam_id, to_steam_id, message, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'pending', ?, ?)
                """,
                (request_id, from_steam_id, to_steam_id, cleaned_msg, now, now),
            )
            conn.commit()
            req = self._fetch_friend_request_sync(conn, request_id)
            assert req is not None
            return req

    async def create_friend_request(
        self,
        from_steam_id: str,
        to_steam_id: str,
        message: str = "",
    ) -> FriendRequestInfo:
        """Create or reuse a pending friend request."""
        async with self._async_lock:
            return await asyncio.to_thread(
                self._create_friend_request_sync,
                from_steam_id,
                to_steam_id,
                message,
            )

    def _respond_friend_request_sync(
        self,
        request_id: str,
        responder_steam_id: str,
        accept: bool,
    ) -> FriendRequestInfo:
        now = time.time()
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            row = conn.execute(
                "SELECT * FROM friend_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            if row is None:
                raise LookupError("Friend request not found")
            if row["to_steam_id"] != responder_steam_id:
                raise PermissionError("Not authorized to respond to this friend request")
            if row["status"] != "pending":
                raise ValueError(f"Friend request is already {row['status']}")

            new_status = "accepted" if accept else "rejected"
            conn.execute(
                "UPDATE friend_requests SET status = ?, updated_at = ? WHERE request_id = ?",
                (new_status, now, request_id),
            )
            if accept:
                from_id = row["from_steam_id"]
                to_id = row["to_steam_id"]
                user_a, user_b = (from_id, to_id) if from_id < to_id else (to_id, from_id)
                conn.execute(
                    "INSERT OR IGNORE INTO friendships (user_a, user_b, created_at) VALUES (?, ?, ?)",
                    (user_a, user_b, now),
                )
            conn.commit()
            req = self._fetch_friend_request_sync(conn, request_id)
            assert req is not None
            return req

    async def respond_friend_request(
        self,
        request_id: str,
        responder_steam_id: str,
        accept: bool,
    ) -> FriendRequestInfo:
        """Accept or reject a pending friend request and create friendship on acceptance."""
        async with self._async_lock:
            return await asyncio.to_thread(
                self._respond_friend_request_sync,
                request_id,
                responder_steam_id,
                accept,
            )

    def _list_pending_requests_sync(self, steam_id: str) -> list[FriendRequestInfo]:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            rows = conn.execute(
                """
                SELECT fr.*,
                       uf.persona_name AS from_name,
                       uf.friend_code AS from_friend_code,
                       uf.avatar_char_id AS from_avatar_char_id,
                       uf.avatar_url AS from_avatar_url,
                       ut.persona_name AS to_name,
                       ut.friend_code AS to_friend_code
                FROM friend_requests fr
                LEFT JOIN users uf ON uf.steam_id = fr.from_steam_id
                LEFT JOIN users ut ON ut.steam_id = fr.to_steam_id
                WHERE fr.to_steam_id = ? AND fr.status = 'pending'
                ORDER BY fr.created_at DESC
                """,
                (steam_id,),
            ).fetchall()
            return [_friend_request_from_row(row) for row in rows]

    async def list_pending_requests(self, steam_id: str) -> list[FriendRequestInfo]:
        """List incoming pending friend requests addressed to `steam_id`."""
        async with self._async_lock:
            return await asyncio.to_thread(self._list_pending_requests_sync, steam_id)

    def _list_outgoing_requests_sync(self, steam_id: str) -> list[FriendRequestInfo]:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            rows = conn.execute(
                """
                SELECT fr.*,
                       uf.persona_name AS from_name,
                       uf.friend_code AS from_friend_code,
                       uf.avatar_char_id AS from_avatar_char_id,
                       uf.avatar_url AS from_avatar_url,
                       ut.persona_name AS to_name,
                       ut.friend_code AS to_friend_code
                FROM friend_requests fr
                LEFT JOIN users uf ON uf.steam_id = fr.from_steam_id
                LEFT JOIN users ut ON ut.steam_id = fr.to_steam_id
                WHERE fr.from_steam_id = ? AND fr.status = 'pending'
                ORDER BY fr.created_at DESC
                """,
                (steam_id,),
            ).fetchall()
            return [_friend_request_from_row(row) for row in rows]

    async def list_outgoing_requests(self, steam_id: str) -> list[FriendRequestInfo]:
        """List outgoing pending friend requests sent by `steam_id`."""
        async with self._async_lock:
            return await asyncio.to_thread(self._list_outgoing_requests_sync, steam_id)

    # ------------------------------------------------------------------
    # Direct messages
    # ------------------------------------------------------------------

    def _save_dm_sync(self, dm: DirectMessage) -> DirectMessage:
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            invite_json = json.dumps(dm.invite_payload or {}, ensure_ascii=False)
            conn.execute(
                """
                INSERT OR REPLACE INTO direct_messages (
                    id, from_steam_id, to_steam_id, msg_type, text, invite_json, read_at, ts
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dm.id,
                    dm.from_steam_id,
                    dm.to_steam_id,
                    dm.msg_type,
                    dm.text,
                    invite_json,
                    dm.read_at,
                    float(dm.ts),
                ),
            )
            conn.commit()
            row = conn.execute(
                """
                SELECT dm.*, u.persona_name AS from_name, u.avatar_char_id AS from_avatar_char_id
                FROM direct_messages dm
                LEFT JOIN users u ON u.steam_id = dm.from_steam_id
                WHERE dm.id = ?
                """,
                (dm.id,),
            ).fetchone()
            return _dm_from_row(row) if row is not None else dm

    async def save_dm(
        self,
        dm: DirectMessage | None = None,
        *,
        from_steam_id: str | None = None,
        to_steam_id: str | None = None,
        text: str = "",
        msg_type: str = "text",
        invite_payload: dict[str, Any] | None = None,
        ts: float | None = None,
    ) -> DirectMessage:
        """Persist a DirectMessage (accepts DirectMessage model or explicit kwargs)."""
        if dm is None:
            if not from_steam_id or not to_steam_id:
                raise ValueError("from_steam_id and to_steam_id are required")
            dm = DirectMessage(
                id=f"dm_{uuid4().hex[:12]}",
                from_steam_id=from_steam_id,
                to_steam_id=to_steam_id,
                msg_type="tank_invite" if msg_type == "tank_invite" else "text",
                text=text,
                invite_payload=invite_payload or {},
                ts=ts if ts is not None else time.time(),
            )
        async with self._async_lock:
            return await asyncio.to_thread(self._save_dm_sync, dm)

    def _list_dms_sync(self, steam_a: str, steam_b: str, limit: int = 80) -> list[DirectMessage]:
        if limit <= 0 or not steam_a or not steam_b:
            return []
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            rows = conn.execute(
                """
                SELECT dm.*, u.persona_name AS from_name, u.avatar_char_id AS from_avatar_char_id
                FROM direct_messages dm
                LEFT JOIN users u ON u.steam_id = dm.from_steam_id
                WHERE (dm.from_steam_id = ? AND dm.to_steam_id = ?)
                   OR (dm.from_steam_id = ? AND dm.to_steam_id = ?)
                ORDER BY dm.ts DESC, dm.rowid DESC
                LIMIT ?
                """,
                (steam_a, steam_b, steam_b, steam_a, int(limit)),
            ).fetchall()
            rows.reverse()
            return [_dm_from_row(row) for row in rows]

    async def list_dms(self, steam_a: str, steam_b: str, limit: int = 80) -> list[DirectMessage]:
        """Return direct messages between two users in chronological order."""
        async with self._async_lock:
            return await asyncio.to_thread(self._list_dms_sync, steam_a, steam_b, limit)

    def _mark_dms_read_sync(self, reader_steam_id: str, peer_steam_id: str) -> int:
        if not reader_steam_id or not peer_steam_id:
            return 0
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            cur = conn.execute(
                """
                UPDATE direct_messages
                SET read_at = ?
                WHERE to_steam_id = ? AND from_steam_id = ? AND read_at IS NULL
                """,
                (time.time(), reader_steam_id, peer_steam_id),
            )
            conn.commit()
            return int(cur.rowcount or 0)

    async def mark_dms_read(self, reader_steam_id: str, peer_steam_id: str) -> int:
        """Mark unread direct messages from `peer_steam_id` to `reader_steam_id` as read."""
        async with self._async_lock:
            return await asyncio.to_thread(self._mark_dms_read_sync, reader_steam_id, peer_steam_id)

    def _count_unread_dms_sync(self, steam_id: str, from_steam_id: str | None = None) -> int:
        if not steam_id:
            return 0
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            if from_steam_id:
                row = conn.execute(
                    """
                    SELECT COUNT(*) AS cnt FROM direct_messages
                    WHERE to_steam_id = ? AND from_steam_id = ? AND read_at IS NULL
                    """,
                    (steam_id, from_steam_id),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT COUNT(*) AS cnt FROM direct_messages
                    WHERE to_steam_id = ? AND read_at IS NULL
                    """,
                    (steam_id,),
                ).fetchone()
            return int(row["cnt"]) if row is not None else 0

    async def count_unread_dms(self, steam_id: str, from_steam_id: str | None = None) -> int:
        """Return unread DM count for `steam_id` (total or from a specific sender)."""
        async with self._async_lock:
            return await asyncio.to_thread(self._count_unread_dms_sync, steam_id, from_steam_id)

    def _get_unread_dm_counts_by_sender_sync(self, steam_id: str) -> dict[str, int]:
        if not steam_id:
            return {}
        with self._thread_lock:
            conn = self._ensure_ready_sync()
            rows = conn.execute(
                """
                SELECT from_steam_id, COUNT(*) AS cnt
                FROM direct_messages
                WHERE to_steam_id = ? AND read_at IS NULL
                GROUP BY from_steam_id
                """,
                (steam_id,),
            ).fetchall()
            return {row["from_steam_id"]: int(row["cnt"]) for row in rows}

    async def get_unread_dm_counts_by_sender(self, steam_id: str) -> dict[str, int]:
        """Return per-sender unread DM counts for `steam_id`."""
        async with self._async_lock:
            return await asyncio.to_thread(self._get_unread_dm_counts_by_sender_sync, steam_id)
