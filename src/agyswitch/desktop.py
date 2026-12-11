from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from loguru import logger

import agyswitch.config as config
from agyswitch.vault import Profile

AUTH_STATUS_KEY = "antigravityAuthStatus"


def get_desktop_state_db() -> Path:
    """Return the path to Antigravity Desktop's state.vscdb."""
    return config.DESKTOP_STATE_DB


def find_desktop_executable() -> list[str] | None:
    """Locate the Antigravity Desktop IDE executable command for the current OS."""
    if sys.platform == "win32":
        for name in ("Antigravity.exe", "antigravity.exe", "Antigravity"):
            found = shutil.which(name)
            if found:
                return [found]
        local_app = os.environ.get("LOCALAPPDATA", "")
        prog_files = os.environ.get("ProgramFiles", "")
        candidates = [
            Path(local_app) / "Programs" / "Antigravity" / "Antigravity.exe",
            Path(prog_files) / "Antigravity" / "Antigravity.exe",
        ]
        for cand in candidates:
            if cand.is_file():
                return [str(cand)]
        return None

    if sys.platform == "darwin":
        app_path = Path("/Applications/Antigravity.app")
        if app_path.exists():
            return ["open", "-a", "Antigravity"]
        found = shutil.which("antigravity")
        return [found] if found else None

    # Linux
    for name in ("antigravity", "Antigravity"):
        found = shutil.which(name)
        if found:
            return [found]
    for cand in (
        Path("/usr/bin/antigravity"),
        Path("/usr/share/antigravity/antigravity"),
        Path.home() / ".local" / "bin" / "antigravity",
    ):
        if cand.is_file():
            return [str(cand)]
    return None


def is_desktop_installed(db_path: Path | None = None) -> bool:
    """Check whether Antigravity Desktop IDE appears to be installed."""
    target = db_path or get_desktop_state_db()
    return target.is_file() or find_desktop_executable() is not None


def read_desktop_auth(db_path: Path | None = None) -> dict | None:
    """Read active Antigravity Desktop auth credentials from state.vscdb."""
    target = db_path or get_desktop_state_db()
    if not target.is_file():
        return None

    try:
        conn = sqlite3.connect(f"file:{target}?mode=ro", uri=True, timeout=5.0)
        try:
            row = conn.execute(
                "SELECT value FROM ItemTable WHERE key = ?",
                (AUTH_STATUS_KEY,),
            ).fetchone()
        finally:
            conn.close()

        if not row or not row[0]:
            return None

        raw = row[0]
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None

        tok = data.get("token") if isinstance(data.get("token"), dict) else {}
        access_token = tok.get("access_token") or data.get("apiKey") or data.get("accessToken") or ""
        refresh_token = tok.get("refresh_token") or data.get("refreshToken") or ""
        expiry = tok.get("expiry") or data.get("expiry") or ""
        email = data.get("email") or data.get("id_token_email") or ""

        if not (access_token or refresh_token or email):
            return None

        return {
            "token": {
                "access_token": access_token,
                "token_type": tok.get("token_type", "Bearer"),
                "refresh_token": refresh_token,
                "expiry": str(expiry),
            },
            "auth_method": data.get("auth_method", "consumer"),
            "id_token_email": email,
        }
    except Exception as e:
        logger.debug(f"Failed reading Antigravity Desktop auth from {target}: {e}")
        return None


def sync_profile_to_desktop(profile: Profile, db_path: Path | None = None) -> bool:
    """Sync a profile's credentials into Antigravity Desktop's state.vscdb."""
    target = db_path or get_desktop_state_db()
    if not target.is_file():
        return False

    try:
        conn = sqlite3.connect(str(target), timeout=10.0)
        try:
            with conn:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS ItemTable (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)"
                )
                row = conn.execute(
                    "SELECT value FROM ItemTable WHERE key = ?",
                    (AUTH_STATUS_KEY,),
                ).fetchone()

                existing: dict = {}
                if row and row[0]:
                    try:
                        raw = row[0].decode("utf-8") if isinstance(row[0], bytes) else str(row[0])
                        parsed = json.loads(raw)
                        if isinstance(parsed, dict):
                            existing = parsed
                    except Exception:
                        existing = {}

                existing["email"] = profile.email
                existing["name"] = existing.get("name") or profile.name
                existing["apiKey"] = profile.access_token
                existing["refreshToken"] = profile.refresh_token
                existing["expiry"] = profile.expiry
                existing["token"] = {
                    "access_token": profile.access_token,
                    "token_type": profile.token_type,
                    "refresh_token": profile.refresh_token,
                    "expiry": profile.expiry,
                }
                existing["auth_method"] = profile.auth_method

                conn.execute(
                    "INSERT OR REPLACE INTO ItemTable (key, value) VALUES (?, ?)",
                    (AUTH_STATUS_KEY, json.dumps(existing)),
                )
        finally:
            conn.close()

        logger.debug(f"Synced profile '{profile.name}' to Antigravity Desktop ({target})")
        return True
    except Exception as e:
        logger.warning(f"Failed syncing profile '{profile.name}' to Antigravity Desktop: {e}")
        return False


def restart_desktop(launch_if_stopped: bool = True) -> bool:
    """Restart (or launch) Antigravity Desktop IDE so it picks up the switched account."""
    cmd = find_desktop_executable()

    # Gracefully stop running desktop instances
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/IM", "Antigravity.exe", "/F"],
                capture_output=True,
                timeout=5,
            )
        elif sys.platform == "darwin":
            subprocess.run(
                ["osascript", "-e", 'quit app "Antigravity"'],
                capture_output=True,
                timeout=5,
            )
        else:
            subprocess.run(
                ["pkill", "-x", "antigravity"],
                capture_output=True,
                timeout=5,
            )
        time.sleep(0.5)
    except Exception as e:
        logger.debug(f"Could not stop Antigravity Desktop process: {e}")

    if not launch_if_stopped:
        return True

    if not cmd:
        logger.warning("Antigravity Desktop executable not found; cannot launch.")
        return False

    try:
        if sys.platform == "win32":
            DETACHED_PROCESS = 0x00000008
            CREATE_NEW_PROCESS_GROUP = 0x00000200
            subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP,
            )
        else:
            subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        logger.debug(f"Launched Antigravity Desktop via {cmd}")
        return True
    except Exception as e:
        logger.warning(f"Failed to launch Antigravity Desktop: {e}")
        return False
