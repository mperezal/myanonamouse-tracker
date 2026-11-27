"""Shared model and stdlib HTTP helpers (MAM cookie auth)."""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request

USER_AGENT = "mam-tracker-cli/1.0 (+local)"

MAIN_CATS = {
    "audiobooks": 13,
    "audiobook": 13,
    "audio": 13,
    "ebooks": 14,
    "ebook": 14,
    "e-book": 14,
    "music": 15,
    "musicology": 15,
    "radio": 16,
}

MAIN_CAT_NAMES = {13: "AudioBooks", 14: "E-Books", 15: "Musicology", 16: "Radio"}


class MamError(RuntimeError):
    pass


def resolve_session(explicit: str = "") -> str:
    """Order: --session flag > MAM_SESSION env > state file > MAM_STATE_FILE env."""
    if explicit:
        return explicit.strip()
    env = (os.environ.get("MAM_SESSION") or "").strip()
    if env:
        return env
    for p in (
        os.environ.get("MAM_STATE_FILE") or "",
        os.path.join(os.path.expanduser("~"), ".config", "mam", "state.json"),
        os.path.join(os.path.expanduser("~"), ".cache", "mam", "state.json"),
    ):
        if p and os.path.isfile(p):
            try:
                with open(p, encoding="utf-8") as f:
                    data = json.load(f)
                v = str(data.get("mam_id") or data.get("MAM_SESSION") or "").strip()
                if v:
                    return v
            except (OSError, ValueError):
                pass
    return ""


def save_state_file(mam_id: str) -> None:
    path = os.environ.get("MAM_STATE_FILE") or os.path.join(
        os.path.expanduser("~"), ".cache", "mam", "state.json")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"mam_id": mam_id}, f)
    except OSError:
        pass


def _cookie_header(mam_id: str) -> str:
    v = mam_id.strip()
    # MAM docs: trailing %3D sometimes needs to be "="
    if v.endswith("%3D"):
        v = v[: -len("%3D")] + "="
    return f"mam_id={v}"


def http_get(url: str, mam_id: str, timeout: int = 20) -> tuple[bytes, str]:
    """GET with mam_id cookie. Returns (body, rotated_mam_id_or_empty)."""
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Cookie": _cookie_header(mam_id),
        "Accept": "application/json",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read()
        rotated = ""
        for h in (resp.headers.get_all("Set-Cookie") or []):
            m = re.search(r"\bmam_id=([^;]+)", h)
            if m and m.group(1).strip() and m.group(1).strip() != mam_id.strip():
                rotated = urllib.parse.unquote(m.group(1).strip())
        return body, rotated


def http_get_json(url: str, mam_id: str, timeout: int = 20):
    raw, rotated = http_get(url, mam_id, timeout)
    if rotated:
        save_state_file(rotated)
    try:
        text = raw.decode("utf-8", "replace")
    except Exception as e:
        raise MamError(f"cannot decode response: {e}") from e
    stripped = text.lstrip()
    if stripped.startswith("<"):
        raise MamError("MAM returned HTML instead of JSON — mam_id invalid/expired "
                       "or wrong session type (create an API session, not a browser cookie)")
    try:
        return json.loads(text)
    except ValueError as e:
        raise MamError(f"invalid JSON from MAM: {e}") from e


_SIZE_RE = re.compile(r"([\d.,]+)\s*([KMGT]?i?B)", re.IGNORECASE)
_MULT = {"B": 1, "KB": 1000, "MB": 1000 ** 2, "GB": 1000 ** 3, "TB": 1000 ** 4,
         "KIB": 1024, "MIB": 1024 ** 2, "GIB": 1024 ** 3, "TIB": 1024 ** 4}


def parse_size(s: str) -> int:
    m = _SIZE_RE.search((s or "").replace(",", ""))
    if not m:
        return 0
    try:
        num = float(m.group(1))
    except ValueError:
        return 0
    return int(num * _MULT.get(m.group(2).upper(), 1))


def human_size(n: int) -> str:
    f = float(n or 0)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if f < 1024 or unit == "TiB":
            return f"{f:.1f} {unit}" if unit != "B" else f"{int(f)} B"
        f /= 1024
    return f"{f:.1f} TiB"


def id_name_map(raw) -> str:
    """author_info / narrator_info arrive as JSON object id:name or plain string."""
    if not raw:
        return ""
    if isinstance(raw, dict):
        return ", ".join(str(v) for v in raw.values() if v)
    if isinstance(raw, list):
        return ", ".join(str(v) for v in raw if v)
    s = str(raw).strip()
    if s.startswith("{"):
        try:
            d = json.loads(s)
            if isinstance(d, dict):
                return ", ".join(str(v) for v in d.values() if v)
        except ValueError:
            pass
    return s
