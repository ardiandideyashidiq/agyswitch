import ctypes
import json
import os
import shutil
import subprocess
import sys

from loguru import logger

from agyswitch.config import HOME, TOKEN_FILE, ensure_directories

_WIN_CRED_TARGET = "gemini:antigravity"
_WIN_CRED_TARGETS = ("gemini:antigravity", "antigravity-auth", "gemini/antigravity", "antigravity")


def _win32_read_credential() -> str | None:
    """Read generic credential from Windows Credential Manager using ctypes (advapi32.dll)."""
    if sys.platform != "win32":
        return None
    try:
        from ctypes import POINTER, Structure, byref, c_char, c_void_p, cast
        from ctypes.wintypes import DWORD, FILETIME, LPWSTR

        class CREDENTIALW(Structure):
            _fields_ = [
                ("Flags", DWORD),
                ("Type", DWORD),
                ("TargetName", LPWSTR),
                ("Comment", LPWSTR),
                ("LastWritten", FILETIME),
                ("CredentialBlobSize", DWORD),
                ("CredentialBlob", POINTER(c_char)),
                ("Persist", DWORD),
                ("AttributeCount", DWORD),
                ("Attributes", c_void_p),
                ("TargetAlias", LPWSTR),
                ("UserName", LPWSTR),
            ]

        advapi32 = ctypes.windll.advapi32  # type: ignore[attr-defined]
        advapi32.CredReadW.argtypes = [LPWSTR, DWORD, DWORD, POINTER(POINTER(CREDENTIALW))]
        advapi32.CredReadW.restype = ctypes.c_bool
        advapi32.CredFree.argtypes = [c_void_p]

        CRED_TYPE_GENERIC = 1
        for target in _WIN_CRED_TARGETS:
            pcred = POINTER(CREDENTIALW)()
            if advapi32.CredReadW(target, CRED_TYPE_GENERIC, 0, byref(pcred)):
                try:
                    cred = pcred.contents
                    size = cred.CredentialBlobSize
                    raw_bytes = ctypes.string_at(cast(cred.CredentialBlob, c_void_p), size)
                    # Try UTF-8 first (Go/CLI tools), then UTF-16LE (native Windows CredWrite)
                    for enc in ("utf-8", "utf-16-le"):
                        try:
                            text = raw_bytes.decode(enc).strip("\x00").strip()
                            if text.startswith("{"):
                                return text
                        except UnicodeDecodeError:
                            continue
                finally:
                    advapi32.CredFree(pcred)
    except Exception as e:
        logger.debug(f"Windows Credential Manager read error: {e}")
    return None


def _win32_write_credential(raw_json: str) -> bool:
    """Write generic credential to Windows Credential Manager using ctypes (advapi32.dll)."""
    if sys.platform != "win32":
        return False
    try:
        from ctypes import POINTER, Structure, byref, c_char, c_void_p, create_string_buffer
        from ctypes.wintypes import DWORD, FILETIME, LPWSTR

        class CREDENTIALW(Structure):
            _fields_ = [
                ("Flags", DWORD),
                ("Type", DWORD),
                ("TargetName", LPWSTR),
                ("Comment", LPWSTR),
                ("LastWritten", FILETIME),
                ("CredentialBlobSize", DWORD),
                ("CredentialBlob", POINTER(c_char)),
                ("Persist", DWORD),
                ("AttributeCount", DWORD),
                ("Attributes", c_void_p),
                ("TargetAlias", LPWSTR),
                ("UserName", LPWSTR),
            ]

        advapi32 = ctypes.windll.advapi32  # type: ignore[attr-defined]
        advapi32.CredWriteW.argtypes = [POINTER(CREDENTIALW), DWORD]
        advapi32.CredWriteW.restype = ctypes.c_bool

        blob = raw_json.encode("utf-8")
        buf = create_string_buffer(blob, len(blob))
        cred = CREDENTIALW()
        cred.Type = 1  # CRED_TYPE_GENERIC
        cred.TargetName = _WIN_CRED_TARGET
        cred.UserName = "antigravity"
        cred.Comment = "Password for 'antigravity' on 'gemini'"
        cred.CredentialBlobSize = len(blob)
        cred.CredentialBlob = ctypes.cast(buf, POINTER(c_char))
        cred.Persist = 2  # CRED_PERSIST_LOCAL_MACHINE

        ok = bool(advapi32.CredWriteW(byref(cred), 0))
        if ok:
            logger.debug("Successfully updated Windows Credential Manager entry")
        return ok
    except Exception as e:
        logger.warning(f"Could not store credential in Windows Credential Manager: {e}")
        return False


def get_system_token_raw() -> str | None:
    """Retrieve the raw token string from the system credential store or token files."""
    # 1. Linux Secret Service (via secret-tool)
    if sys.platform.startswith("linux") and shutil.which("secret-tool"):
        try:
            res = subprocess.run(
                ["secret-tool", "lookup", "service", "gemini", "username", "antigravity"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except Exception as e:
            logger.debug(f"secret-tool lookup error: {e}")

    # 2. macOS Keychain
    if sys.platform == "darwin" and shutil.which("security"):
        try:
            res = subprocess.run(
                ["security", "find-generic-password", "-s", "gemini", "-a", "antigravity", "-w"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except Exception as e:
            logger.debug(f"macOS security lookup error: {e}")

    # 3. Windows Credential Manager
    if sys.platform == "win32":
        win_tok = _win32_read_credential()
        if win_tok:
            return win_tok

    # 4. File fallback locations
    candidates = [
        TOKEN_FILE,
        HOME / "antigravity-oauth-token",
        HOME / ".gemini" / "antigravity-oauth-token",
    ]
    for p in candidates:
        if p.exists():
            try:
                content = p.read_text(encoding="utf-8-sig").strip()
                if content:
                    return content
            except Exception as e:
                logger.debug(f"Failed reading token from {p}: {e}")

    return None


def get_system_token() -> dict | None:
    """Get parsed JSON token payload from the system store."""
    raw = get_system_token_raw()
    if not raw:
        return None
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except Exception as e:
        logger.debug(f"Failed parsing system token JSON: {e}")
    return None


def set_system_token(payload: dict) -> bool:
    """Write token payload to system credential store and fallback files."""
    ensure_directories()
    raw_json = json.dumps(payload)
    success = False

    # 1. Linux Secret Service
    if sys.platform.startswith("linux") and shutil.which("secret-tool"):
        try:
            proc = subprocess.run(
                [
                    "secret-tool",
                    "store",
                    "--label=Password for 'antigravity' on 'gemini'",
                    "service",
                    "gemini",
                    "username",
                    "antigravity",
                ],
                input=raw_json,
                text=True,
                capture_output=True,
                timeout=5,
            )
            if proc.returncode == 0:
                success = True
                logger.debug("Successfully updated Secret Service credential via secret-tool")
        except Exception as e:
            logger.warning(f"Could not store credential via secret-tool: {e}")

    # 2. macOS Keychain
    if sys.platform == "darwin" and shutil.which("security"):
        try:
            proc = subprocess.run(
                [
                    "security",
                    "add-generic-password",
                    "-s",
                    "gemini",
                    "-a",
                    "antigravity",
                    "-w",
                    raw_json,
                    "-U",
                ],
                capture_output=True,
                timeout=5,
            )
            if proc.returncode == 0:
                success = True
                logger.debug("Successfully updated macOS Keychain credential")
        except Exception as e:
            logger.warning(f"Could not store credential in macOS Keychain: {e}")

    # 3. Windows Credential Manager
    if sys.platform == "win32":
        if _win32_write_credential(raw_json):
            success = True

    # 4. Always write to file fallback ~/.gemini/antigravity-cli/antigravity-oauth-token
    try:
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        # Write atomically via temp file
        temp_file = TOKEN_FILE.with_suffix(".tmp")
        temp_file.write_text(raw_json, encoding="utf-8")
        if sys.platform != "win32":
            os.chmod(temp_file, 0o600)
        temp_file.replace(TOKEN_FILE)
        success = True
        logger.debug(f"Successfully wrote fallback token to {TOKEN_FILE}")
    except Exception as e:
        logger.warning(f"Failed writing fallback token file: {e}")

    return success
