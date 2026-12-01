import json
import urllib.error
import urllib.parse
import urllib.request


def post_form(url: str, data: dict, timeout: int = 10) -> tuple[int, str]:
    """Send an application/x-www-form-urlencoded POST request and return (status, body)."""
    encoded = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=encoded,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")


def post_json(url: str, payload: dict, headers: dict[str, str], timeout: int = 10) -> dict | None:
    """Send a JSON POST request and return parsed JSON on HTTP 200, or None."""
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    return None


def get_json(url: str, timeout: int = 5) -> dict | None:
    """Send a GET request and return parsed JSON on HTTP 200, or None."""
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    return None
