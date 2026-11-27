"""MAM CLI: search, info, get (.torrent), save (.torrent batch), send (to a client), test."""

from __future__ import annotations

import argparse
import os
import sys

from . import store
from .api import MamResult, download_torrent_bytes, search as api_search, test_connection
from .base import MamError, resolve_session
from .clients import save_torrent_file, send_qb_torrent, send_transmission_torrent

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TORRENT_DIR_DEFAULT = os.path.join(PROJECT_ROOT, "para-miguel")
BASE_DEFAULT = os.environ.get("MAM_BASE_URL", "https://www.myanonamouse.net")


def _session(args) -> str:
    s = resolve_session(getattr(args, "session", "") or "")
    if not s:
        sys.exit("Missing mam_id. Set MAM_SESSION env var or pass --session <mam_id>.\n"
                 "How to get it: log into MAM → Preferences → Security → Create session.")
    return s


def _base(args) -> str:
    return (getattr(args, "base_url", "") or os.environ.get("MAM_BASE_URL")
            or BASE_DEFAULT or "https://www.myanonamouse.net").rstrip("/")


def _print_table(results: list[MamResult]) -> None:
    print(f"{'#':>3}  {'SEED':>5}  {'SIZE':>10}  {'CAT':<10}  TITLE")
    print("-" * 100)
    for i, r in enumerate(results, 1):
        title = r.title
        extra = []
        if r.author:
            extra.append(r.author)
        if r.freeleech:
            extra.append("FL")
        suffix = f" ({'; '.join(extra)})" if extra else ""
        full = (title + suffix)
        if len(full) > 72:
            full = full[:69] + "..."
        print(f"{i:>3}  {r.seeders:>5}  {r.size_str:>10}  {r.main_cat[:10]:<10}  {full}")


def _pick(idx: int) -> MamResult:
    try:
        _, _, results = store.load()
    except (FileNotFoundError, ValueError):
        sys.exit("No saved results — run `search` first.")
    if not results:
        sys.exit("No saved results — run `search` first.")
    if not 1 <= idx <= len(results):
        sys.exit(f"Number out of range (1–{len(results)}).")
    return results[idx - 1]


def cmd_test(args) -> None:
    try:
        data = test_connection(_session(args), _base(args))
    except MamError as e:
        sys.exit(f"Auth FAILED: {e}")
    print(f"OK — logged in as {data.get('username')} "
          f"(ratio {data.get('ratio')}, bonus {data.get('seedbonus')}, wedges {data.get('wedges')})")


def cmd_search(args) -> None:
    search_type = "all"
    if args.fl_only:
        search_type = "fl"
    elif args.active_only:
        search_type = "active"
    try:
        results, meta = api_search(
            args.query, _session(args), _base(args), cat=args.cat,
            perpage=args.limit, start=args.offset, sort=args.sort,
            search_type=search_type, timeout=args.timeout)
    except MamError as e:
        sys.exit(f"Search failed: {e}")
    if args.min_seeds:
        results = [r for r in results if r.seeders >= args.min_seeds]
    if not results:
        print("No results.")
        return
    store.save(results, args.query, args.cat)
    _print_table(results)
    if meta.get("total_found") is not None:
        print(f"-- total found: {meta['total_found']} (showing {len(results)}, "
              f"--offset {args.offset} for more)")


def cmd_info(args) -> None:
    r = _pick(args.n)
    print(f"Title:    {r.title}")
    if r.author:
        print(f"Author:   {r.author}")
    if r.narrator:
        print(f"Narrator: {r.narrator}")
    if r.series:
        print(f"Series:   {r.series}")
    print(f"Size:     {r.size_str} ({r.size_bytes} B)")
    print(f"Seeders:  {r.seeders}  Leechers: {r.leechers}  Snatched: {r.snatched}")
    print(f"Cat:      {r.main_cat} / {r.category}  Lang: {r.lang or '-'}")
    print(f"FL:       {'yes' if r.freeleech else 'no'}  VIP: {'yes' if r.vip else 'no'}")
    print(f"Page:     {r.info_url}")
    print(f"Torrent:  {r.torrent_url}")


def _get_one(r: MamResult, args, outdir: str) -> str:
    data = download_torrent_bytes(r, _session(args))
    path = save_torrent_file(data, r, outdir)
    print(f"Saved: {path}")
    print(f"Page: {r.info_url}")
    return path


def cmd_get(args) -> None:
    r = _pick(args.n)
    try:
        _get_one(r, args, args.out)
    except MamError as e:
        sys.exit(f"Download failed: {e}")


def cmd_save(args) -> None:
    try:
        _, _, results = store.load()
    except (FileNotFoundError, ValueError):
        sys.exit("No saved results — run `search` first.")
    if not results:
        sys.exit("No saved results — run `search` first.")
    outdir = args.out or TORRENT_DIR_DEFAULT
    for n in args.ns:
        if not 1 <= n <= len(results):
            print(f"skip {n}: out of range (1–{len(results)})")
            continue
        try:
            _get_one(results[n - 1], args, outdir)
        except MamError as e:
            print(f"skip {n}: {e}")


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def cmd_send(args) -> None:
    r = _pick(args.n)
    try:
        data = download_torrent_bytes(r, _session(args))
    except MamError as e:
        sys.exit(f"Download failed (needed before send): {e}")
    from .clients import torrent_filename
    fname = torrent_filename(r)
    if args.to == "qb":
        url = args.url or _env("QB_URL", "http://localhost:8080")
        send_qb_torrent(data, fname, url,
                        user=args.user or _env("QB_USER"), password=args.password or _env("QB_PASS"),
                        savepath=args.dir or _env("QB_SAVEPATH"))
    else:
        url = args.url or _env("TR_URL", "http://localhost:9091/transmission/rpc")
        send_transmission_torrent(data, url,
                                  user=args.user or _env("TR_USER"),
                                  password=args.password or _env("TR_PASS"),
                                  download_dir=args.dir or _env("TR_DIR"))
    print(f"Sent to {args.to}: {r.title}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mam", description="Search MyAnonaMouse (mam_id cookie auth)")
    p.add_argument("--session", default="", help="mam_id value (default: $MAM_SESSION)")
    p.add_argument("--base-url", default="", help="MAM base URL (default: $MAM_BASE_URL)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("test", help="verify mam_id works")
    s.set_defaults(func=cmd_test)

    s = sub.add_parser("search", help="search torrents")
    s.add_argument("query")
    s.add_argument("--cat", default="all",
                   help="all, audiobooks, ebooks, music, radio")
    s.add_argument("--limit", type=int, default=25, help="results per page 5–100")
    s.add_argument("--offset", type=int, default=0, help="pagination offset (startNumber)")
    s.add_argument("--min-seeds", type=int, default=0)
    s.add_argument("--sort", default="default",
                   choices=["default", "seeders", "newest", "oldest", "size", "snatched", "title"])
    g = s.add_mutually_exclusive_group()
    g.add_argument("--fl-only", action="store_true", help="freeleech only")
    g.add_argument("--active-only", action="store_true", help="exclude dead (0 seeders)")
    s.add_argument("--timeout", type=int, default=20)
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("info", help="show details of result N from last search")
    s.add_argument("n", type=int)
    s.set_defaults(func=cmd_info)

    s = sub.add_parser("get", help="download the .torrent file of result N")
    s.add_argument("n", type=int)
    s.add_argument("-o", "--out", default=".")
    s.set_defaults(func=cmd_get)

    s = sub.add_parser("save", help="download .torrent files in batch (default: para-miguel/)")
    s.add_argument("ns", nargs="+", type=int, help="result numbers from last search")
    s.add_argument("-o", "--out", default="", help="destination folder (default: para-miguel/)")
    s.set_defaults(func=cmd_save)

    s = sub.add_parser("send", help="download .torrent of result N and send to a client")
    s.add_argument("n", type=int)
    s.add_argument("--to", choices=["qb", "tr"], required=True)
    s.add_argument("--url", default="")
    s.add_argument("--user", default="")
    s.add_argument("--password", default="")
    s.add_argument("--dir", default="", help="remote save path / download dir")
    s.set_defaults(func=cmd_send)

    return p


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
