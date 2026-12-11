from __future__ import annotations

import json
import os
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from loguru import logger

import agyswitch.config as config

_INITIALIZED_PATHS: set[Path] = set()

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS profiles (
    name TEXT PRIMARY KEY,
    email TEXT NOT NULL DEFAULT '',
    access_token TEXT NOT NULL DEFAULT '',
    refresh_token TEXT NOT NULL DEFAULT '',
    expiry TEXT NOT NULL DEFAULT '',
    token_type TEXT NOT NULL DEFAULT 'Bearer',
    auth_method TEXT NOT NULL DEFAULT 'consumer',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS app_state (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS switch_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    profile TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'manual'
);

CREATE TABLE IF NOT EXISTS tier_cache (
    profile_name TEXT PRIMARY KEY,
    tier TEXT NOT NULL,
    proj_id TEXT NOT NULL DEFAULT 'aicode-consumers',
    updated_at REAL NOT NULL,
    FOREIGN KEY (profile_name) REFERENCES profiles(name) ON DELETE CASCADE ON UPDATE CASCADE
);
"""


def _open_connection(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not db_path.exists()
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    if is_new:
        try:
            os.chmod(db_path, 0o600)
        except OSError:
            pass
    return conn


def _migrate_legacy_json(conn: sqlite3.Connection, base_dir: Path) -> None:
    """One-time migration from legacy JSON/text files into SQLite."""
    row = conn.execute(
        "SELECT value FROM app_state WHERE key = 'migrated_from_json'"
    ).fetchone()
    if row and row["value"] == "1":
        return

    migrated_profiles = 0
    profiles_dir = base_dir / "profiles"
    if profiles_dir.is_dir():
        for json_file in sorted(profiles_dir.glob("*.json")):
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
                name = data.get("name") or json_file.stem
                now = time.time()
                conn.execute(
                    """
                    INSERT OR IGNORE INTO profiles
                        (name, email, access_token, refresh_token, expiry, token_type, auth_method, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        name,
                        data.get("email", ""),
                        data.get("access_token", ""),
                        data.get("refresh_token", ""),
                        str(data.get("expiry", "")),
                        data.get("token_type", "Bearer"),
                        data.get("auth_method", "consumer"),
                        float(data.get("created_at", now)),
                        float(data.get("updated_at", now)),
                    ),
                )
                migrated_profiles += 1
            except Exception as e:
                logger.warning(f"Failed migrating legacy profile {json_file}: {e}")

    active_file = base_dir / "active_profile"
    if active_file.is_file():
        try:
            active_name = active_file.read_text(encoding="utf-8").strip()
            if active_name:
                conn.execute(
                    "INSERT OR IGNORE INTO app_state (key, value) VALUES ('active_profile', ?)",
                    (active_name,),
                )
        except Exception as e:
            logger.warning(f"Failed migrating active_profile: {e}")

    history_file = base_dir / "switch_history.json"
    if history_file.is_file():
        try:
            entries = json.loads(history_file.read_text(encoding="utf-8"))
            if isinstance(entries, list):
                # Legacy file stored newest-first; insert oldest-first so autoincrement IDs match chronological order
                for entry in reversed(entries):
                    if isinstance(entry, dict):
                        conn.execute(
                            """
                            INSERT INTO switch_history (timestamp, profile, email, source)
                            VALUES (?, ?, ?, ?)
                            """,
                            (
                                str(entry.get("timestamp", "")),
                                str(entry.get("profile", "")),
                                str(entry.get("email", "")),
                                str(entry.get("source", "manual")),
                            ),
                        )
        except Exception as e:
            logger.warning(f"Failed migrating switch_history.json: {e}")

    cache_dir = base_dir / "cache"
    if cache_dir.is_dir():
        existing_profiles = {
            r["name"] for r in conn.execute("SELECT name FROM profiles").fetchall()
        }
        for cache_file in sorted(cache_dir.glob("tier_*.json")):
            prof_name = cache_file.stem.removeprefix("tier_")
            if prof_name not in existing_profiles:
                continue
            try:
                cdata = json.loads(cache_file.read_text(encoding="utf-8"))
                tier = cdata.get("tier")
                if tier:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO tier_cache (profile_name, tier, proj_id, updated_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            prof_name,
                            str(tier),
                            str(cdata.get("proj_id", "aicode-consumers")),
                            float(cdata.get("time", 0.0)),
                        ),
                    )
            except Exception as e:
                logger.warning(f"Failed migrating tier cache {cache_file}: {e}")

    conn.execute(
        "INSERT OR REPLACE INTO app_state (key, value) VALUES ('migrated_from_json', '1')"
    )
    if migrated_profiles:
        logger.debug(f"Migrated {migrated_profiles} legacy JSON profile(s) into SQLite at {base_dir / 'agyswitch.db'}")


def init_db(db_path: Path | None = None) -> Path:
    """Ensure the SQLite database schema exists and legacy JSON data is migrated."""
    target = (db_path or config.DB_FILE).resolve()
    conn = _open_connection(target)
    try:
        with conn:
            conn.executescript(SCHEMA_SQL)
            _migrate_legacy_json(conn, target.parent)
        _INITIALIZED_PATHS.add(target)
    finally:
        conn.close()
    return target


@contextmanager
def get_db(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager yielding an initialized SQLite connection with automatic commit/rollback."""
    target = (db_path or config.DB_FILE).resolve()
    if target not in _INITIALIZED_PATHS or not target.exists():
        init_db(target)
    conn = _open_connection(target)
    try:
        with conn:
            yield conn
    finally:
        conn.close()
