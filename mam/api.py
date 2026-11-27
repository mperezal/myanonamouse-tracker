"""MAM JSON search + .torrent download (stdlib only, mam_id cookie auth)."""

from __future__ import annotations

import urllib.parse
from dataclasses import asdict, dataclass

from .base import (MAIN_CAT_NAMES, MAIN_CATS, MamError, http_get, http_get_json,
                   human_size, id_name_map, parse_size, save_state_file)


@dataclass
class MamResult:
    tid: int = 0
    title: str = ""
    author: str = ""
    narrator: str = ""
    series: str = ""
    size_bytes: int = 0
    size_str: str = ""
    seeders: int = 0
    leechers: int = 0
    snatched: int = 0
    main_cat: str = ""
    category: str = ""
    freeleech: bool = False
    vip: bool = False
    lang: str = ""
    dl_hash: str = ""
    torrent_url: str = ""
    info_url: str = ""
    added: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "MamResult":
        kwargs = {}
        for f in ("tid", "title", "author", "narrator", "series", "size_bytes",
                  "size_str", "seeders", "leechers", "snatched", "main_cat",
                  "category", "freeleech", "vip", "lang", "dl_hash",
                  "torrent_url", "info_url", "added"):
            v = d.get(f, "")
            if f in ("tid", "size_bytes", "seeders", "leechers", "snatched"):
                try:
                    kwargs[f] = int(v or 0)
                except (TypeError, ValueError):
                    kwargs[f] = 0
            elif f in ("freeleech", "vip"):
                kwargs[f] = bool(v)
            else:
                kwargs[f] = v if isinstance(v, str) else ("" if v is None else str(v))
        return cls(**kwargs)


SORTS = {
    "default": "default",
    "seeders": "seedersDesc",
    "newest": "dateDesc",
    "oldest": "dateAsc",
    "size": "sizeDesc",
    "snatched": "snatchedDesc",
    "title": "titleAsc",
}


def _to_int(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def build_search_url(base: str, query: str, cat: str = "all", perpage: int = 25,
                     start: int = 0, sort: str = "default",
                     search_type: str = "all") -> str:
    base = (base or "https://www.myanonamouse.net").rstrip("/")
    params: list[tuple[str, str]] = [
        ("tor[text]", query),
        ("tor[srchIn][title]", "true"),
        ("tor[srchIn][author]", "true"),
        ("tor[srchIn][narrator]", "true"),
        ("tor[srchIn][series]", "true"),
        ("tor[srchIn][tags]", "true"),
        ("tor[searchIn]", "torrents"),
        ("tor[searchType]", search_type or "all"),
        ("tor[sortType]", SORTS.get(sort, sort or "default")),
        ("tor[startNumber]", str(max(0, start))),
        ("tor[perpage]", str(min(100, max(5, perpage)))),
        ("dlLink", ""),
        ("description", ""),
    ]
    c = (cat or "all").lower()
    if c not in ("all", "todos", "todo", ""):
        cid = MAIN_CATS.get(c)
        if cid is None:
            raise MamError(f"unknown category {cat!r} — use: all, audiobooks, ebooks, music, radio")
        params.append(("tor[main_cat][]", str(cid)))
    qs = urllib.parse.urlencode(params)
    return base + "/tor/js/loadSearchJSONbasic.php?" + qs


def _row_to_result(base: str, t: dict) -> MamResult | None:
    if not isinstance(t, dict):
        return None
    tid = _to_int(t.get("id"))
    if not tid:
        return None
    title = str(t.get("title") or "").strip()
    if not title:
        title = f"MAM #{tid}"
    size_bytes = parse_size(str(t.get("size") or ""))
    mc = _to_int(t.get("main_cat"))
    author = id_name_map(t.get("author_info") or t.get("author"))
    narrator = id_name_map(t.get("narrator_info") or t.get("narrator"))
    series = id_name_map(t.get("series_info") or t.get("series"))
    dl = str(t.get("dl") or "").strip()
    base = base.rstrip("/")
    return MamResult(
        tid=tid,
        title=title,
        author=author,
        narrator=narrator,
        series=series,
        size_bytes=size_bytes,
        size_str=str(t.get("size") or "") or human_size(size_bytes),
        seeders=_to_int(t.get("seeders")),
        leechers=_to_int(t.get("leechers")),
        snatched=_to_int(t.get("times_completed")),
        main_cat=MAIN_CAT_NAMES.get(mc, str(mc) if mc else ""),
        category=str(t.get("catname") or t.get("cat") or ""),
        freeleech=bool(t.get("free") in (1, True, "1") or t.get("fl_vip") in (1, True, "1")),
        vip=bool(t.get("vip") in (1, True, "1")),
        lang=str(t.get("lang_code") or ""),
        dl_hash=dl,
        torrent_url=f"{base}/tor/download.php/{dl}" if dl else f"{base}/tor/download.php?tid={tid}",
        info_url=f"{base}/t/{tid}",
        added=str(t.get("added") or ""),
    )


def search(query: str, mam_id: str, base: str, cat: str = "all", perpage: int = 25,
           start: int = 0, sort: str = "default", search_type: str = "all",
           timeout: int = 20) -> tuple[list[MamResult], dict]:
    url = build_search_url(base, query, cat, perpage, start, sort, search_type)
    data = http_get_json(url, mam_id, timeout)
    if isinstance(data, dict) and data.get("error"):
        raise MamError(str(data["error"]))
    rows = data.get("data") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise MamError(f"unexpected search response: {str(data)[:200]}")
    out = []
    for t in rows:
        r = _row_to_result(base, t)
        if r:
            out.append(r)
    meta = {"total": data.get("total"), "total_found": data.get("total_found", data.get("found"))}
    return out, meta


def test_connection(mam_id: str, base: str, timeout: int = 15) -> dict:
    url = (base or "https://www.myanonamouse.net").rstrip("/") + "/jsonLoad.php"
    data = http_get_json(url, mam_id, timeout)
    if not isinstance(data, dict) or not data.get("username"):
        raise MamError("no username in response — mam_id invalid/expired")
    return data


def download_torrent_bytes(result: MamResult, mam_id: str, timeout: int = 30) -> bytes:
    from .base import USER_AGENT
    import urllib.request
    from .base import _cookie_header
    req = urllib.request.Request(result.torrent_url, headers={
        "User-Agent": USER_AGENT, "Cookie": _cookie_header(mam_id)})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        for h in (resp.headers.get_all("Set-Cookie") or []):
            import re, urllib.parse as up
            m = re.search(r"\bmam_id=([^;]+)", h)
            if m and m.group(1).strip() and m.group(1).strip() != mam_id.strip():
                save_state_file(up.unquote(m.group(1).strip()))
    if body.lstrip().startswith(b"<!DOCTYPE") or (b"<html" in body[:500].lower() and len(body) < 20000
            and ctype.startswith("text/html")):
        raise MamError("MAM returned HTML instead of a .torrent — mam_id invalid/expired")
    if not body.startswith(b"d8:announce") and not body.startswith(b"d"):
        # private torrents are still bencoded dicts; HTML error pages start with "<"
        if body.lstrip().startswith(b"<"):
            raise MamError("MAM returned an error page instead of a .torrent")
    return body
