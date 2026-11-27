"""Remember last MAM search (separate cache from torrents/)."""

from __future__ import annotations

import json
import os

from .api import MamResult


def cache_path() -> str:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    d = os.path.join(base, "mam")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "last.json")


def save(results: list[MamResult], query: str, cat: str = "") -> str:
    path = cache_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"query": query, "cat": cat, "results": [r.to_dict() for r in results]}, f)
    return path


def load() -> tuple[str, str, list[MamResult]]:
    path = cache_path()
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return (data.get("query", ""), data.get("cat", ""),
            [MamResult.from_dict(d) for d in data.get("results", [])])
