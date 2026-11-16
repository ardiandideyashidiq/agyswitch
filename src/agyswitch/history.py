from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime

from loguru import logger

from agyswitch.config import CONFIG_DIR, CONVERSATION_SUMMARIES_DB, ensure_directories

SWITCH_HISTORY_FILE = CONFIG_DIR / "switch_history.json"


def record_switch(profile_name: str, email: str = "", source: str = "manual") -> None:
    """Record a profile switch event to history."""
    try:
        ensure_directories()
        history: list[dict] = []
        if SWITCH_HISTORY_FILE.exists():
            try:
                with open(SWITCH_HISTORY_FILE, encoding="utf-8") as f:
                    history = json.load(f)
            except Exception:
                history = []

        entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "profile": profile_name,
            "email": email,
            "source": source,
        }
        history.insert(0, entry)
        # Keep maximum 200 entries
        history = history[:200]

        with open(SWITCH_HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history, f, indent=2)
    except Exception as e:
        logger.debug(f"Failed to record switch history: {e}")


def get_switch_history(limit: int = 100) -> list[dict]:
    """Retrieve switch history records."""
    if not SWITCH_HISTORY_FILE.exists():
        return []
    try:
        with open(SWITCH_HISTORY_FILE, encoding="utf-8") as f:
            data = json.load(f)
            return data[:limit] if isinstance(data, list) else []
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
