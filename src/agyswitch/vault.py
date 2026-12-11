from __future__ import annotations

import sqlite3
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta

from loguru import logger

from agyswitch.db import get_db


@dataclass
class Profile:
    name: str
    email: str
    access_token: str
    refresh_token: str
    expiry: str = ""
    token_type: str = "Bearer"
    auth_method: str = "consumer"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def to_token_payload(self) -> dict:
        """Returns the format expected by Antigravity CLI and Google OAuth storage."""
        return {
            "token": {
                "access_token": self.access_token,
                "token_type": self.token_type,
                "refresh_token": self.refresh_token,
                "expiry": self.expiry,
            },
            "auth_method": self.auth_method,
            "id_token_email": self.email,
        }

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> Profile:
        return cls(
            name=data["name"],
            email=data.get("email", ""),
            access_token=data.get("access_token", ""),
            refresh_token=data.get("refresh_token", ""),
            expiry=data.get("expiry", ""),
            token_type=data.get("token_type", "Bearer"),
            auth_method=data.get("auth_method", "consumer"),
            created_at=data.get("created_at", time.time()),
            updated_at=data.get("updated_at", time.time()),
        )

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> Profile:
        return cls(
            name=row["name"],
            email=row["email"],
            access_token=row["access_token"],
            refresh_token=row["refresh_token"],
            expiry=row["expiry"],
            token_type=row["token_type"],
            auth_method=row["auth_method"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @classmethod
    def from_token_payload(cls, name: str, payload: dict) -> Profile:
        tok = payload.get("token", {}) if isinstance(payload.get("token"), dict) else payload
        email = (
            payload.get("id_token_email")
            or payload.get("email")
            or (tok.get("email") if isinstance(tok, dict) else "")
            or ""
        )
        return cls(
            name=name,
            email=email,
            access_token=tok.get("access_token", ""),
            refresh_token=tok.get("refresh_token", ""),
            expiry=str(tok.get("expiry", "")),
            token_type=tok.get("token_type", "Bearer"),
            auth_method=payload.get("auth_method", "consumer"),
        )

    def is_expired(self, buffer_seconds: int = 300) -> bool:
        """Check if token is expired or close to expiring (within buffer_seconds threshold)."""
        if not self.expiry:
            return False
        try:
            exp_dt = datetime.fromisoformat(self.expiry.replace("Z", "+00:00"))
            return exp_dt - timedelta(seconds=buffer_seconds) <= datetime.now(UTC)
        except Exception:
            return False


def save_profile(profile: Profile) -> None:
    profile.updated_at = time.time()
    try:
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO profiles
                    (name, email, access_token, refresh_token, expiry, token_type, auth_method, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    email = excluded.email,
                    access_token = excluded.access_token,
                    refresh_token = excluded.refresh_token,
                    expiry = excluded.expiry,
                    token_type = excluded.token_type,
                    auth_method = excluded.auth_method,
                    updated_at = excluded.updated_at
                """,
                (
                    profile.name,
                    profile.email,
                    profile.access_token,
                    profile.refresh_token,
                    profile.expiry,
                    profile.token_type,
                    profile.auth_method,
                    profile.created_at,
                    profile.updated_at,
                ),
            )
        logger.debug(f"Saved profile '{profile.name}' to SQLite")
    except Exception as e:
        logger.error(f"Failed to save profile '{profile.name}': {e}")
        raise


def load_profile(name: str) -> Profile | None:
    try:
        with get_db() as conn:
            row = conn.execute("SELECT * FROM profiles WHERE name = ?", (name,)).fetchone()
            return Profile.from_row(row) if row else None
    except Exception as e:
        logger.error(f"Failed to load profile '{name}' from SQLite: {e}")
        return None


def list_profiles() -> list[Profile]:
    try:
        with get_db() as conn:
            rows = conn.execute("SELECT * FROM profiles ORDER BY name ASC").fetchall()
            return [Profile.from_row(r) for r in rows]
    except Exception as e:
        logger.error(f"Failed to list profiles from SQLite: {e}")
        return []


def delete_profile(name: str) -> bool:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM profiles WHERE name = ?", (name,))
        if cur.rowcount > 0:
            row = conn.execute(
                "SELECT value FROM app_state WHERE key = 'active_profile'"
            ).fetchone()
            if row and row["value"] == name:
                conn.execute("DELETE FROM app_state WHERE key = 'active_profile'")
            return True
    return False


def rename_profile(old_name: str, new_name: str) -> bool:
    with get_db() as conn:
        existing = conn.execute("SELECT name FROM profiles WHERE name = ?", (old_name,)).fetchone()
        if not existing:
            return False
        conn.execute(
            "UPDATE profiles SET name = ?, updated_at = ? WHERE name = ?",
            (new_name, time.time(), old_name),
        )
        row = conn.execute(
            "SELECT value FROM app_state WHERE key = 'active_profile'"
        ).fetchone()
        if row and row["value"] == old_name:
            conn.execute(
                "INSERT OR REPLACE INTO app_state (key, value) VALUES ('active_profile', ?)",
                (new_name,),
            )
    return True


def get_active_profile() -> str | None:
    try:
        with get_db() as conn:
            row = conn.execute(
                """
                SELECT s.value
                FROM app_state s
                INNER JOIN profiles p ON p.name = s.value
                WHERE s.key = 'active_profile'
                """
            ).fetchone()
            return str(row["value"]) if row and row["value"] else None
    except Exception:
        return None


def set_active_profile(name: str) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO app_state (key, value) VALUES ('active_profile', ?)",
            (name,),
        )


def clear_active_profile() -> None:
    with get_db() as conn:
        conn.execute("DELETE FROM app_state WHERE key = 'active_profile'")
