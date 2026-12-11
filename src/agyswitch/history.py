from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from loguru import logger

from agyswitch.config import CONVERSATION_SUMMARIES_DB
from agyswitch.db import get_db


def record_switch(profile_name: str, email: str = "", source: str = "manual") -> None:
    """Record a profile switch event to history."""
    try:
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO switch_history (timestamp, profile, email, source)
                VALUES (?, ?, ?, ?)
                """,
                (datetime.now(UTC).isoformat(), profile_name, email, source),
            )
            # Keep maximum 200 entries
            conn.execute(
                """
                DELETE FROM switch_history
                WHERE id NOT IN (
                    SELECT id FROM switch_history ORDER BY id DESC LIMIT 200
                )
                """
            )
    except Exception as e:
        logger.debug(f"Failed to record switch history: {e}")


def get_switch_history(limit: int = 100) -> list[dict]:
    """Retrieve switch history records."""
    try:
        with get_db() as conn:
            rows = conn.execute(
                """
                SELECT timestamp, profile, email, source
                FROM switch_history
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]
    except Exception as e:
        logger.debug(f"Failed to read switch history: {e}")
        return []


def get_conversation_summaries(limit: int = 50) -> list[dict]:
    """Retrieve recent conversations from Antigravity summaries database."""
    if not CONVERSATION_SUMMARIES_DB.exists():
        return []

    try:
        conn = sqlite3.connect(f"file:{CONVERSATION_SUMMARIES_DB}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute(
            """
            SELECT 
                conversation_id, 
                title, 
                preview, 
                step_count, 
                last_modified_time, 
                workspace_uris, 
                status, 
                project_id 
            FROM conversation_summaries 
            ORDER BY last_modified_time DESC 
            LIMIT ?
            """,
            (limit,),
        )
        rows = cur.fetchall()
        results = [dict(row) for row in rows]
        conn.close()
        return results
    except Exception as e:
        logger.debug(f"Failed to read conversation summaries: {e}")
        return []
