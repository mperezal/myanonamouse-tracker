"""Download helpers + send .torrent bytes to qBittorrent / Transmission (stdlib only)."""

from __future__ import annotations

import base64
import http.cookiejar
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from .api import MamResult
from .base import USER_AGENT


def sanitize(name: str) -> str:
    name = re.sub(r"[^\w\-. ]+", "_", name).strip()
    return (name[:120] or "download").strip()


def torrent_filename(result: MamResult) -> str:
    base = sanitize(result.title)
    if result.tid:
        base += f".[MAM-{result.tid}]"
    return base + ".torrent"


def save_torrent_file(data: bytes, result: MamResult, outdir: str = ".") -> str:
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, sanitize(torrent_filename(result)))
    with open(path, "wb") as f:
        f.write(data)
    return path


# --- qBittorrent Web API (file upload) ---------------------------------------

def _qb_opener(base: str, user: str, password: str):
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    login = urllib.parse.urlencode({"username": user or "", "password": password or ""}).encode()
    req = urllib.request.Request(base.rstrip("/") + "/api/v2/auth/login", data=login,
                                 headers={"User-Agent": USER_AGENT})
    with opener.open(req, timeout=15) as resp:
        if resp.read().strip() not in (b"Ok.", b""):
            raise RuntimeError("qBittorrent login failed — check user/password")
    return opener


def send_qb_torrent(data: bytes, filename: str, url: str, user: str = "",
                    password: str = "", savepath: str = "") -> None:
    opener = _qb_opener(url, user, password)
    boundary = "----mamcli1234"
    body = b""
    if savepath:
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"savepath\"\r\n\r\n"
                 f"{savepath}\r\n").encode()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"torrents\"; "
             f"filename=\"{filename}\"\r\nContent-Type: application/x-bittorrent\r\n\r\n").encode()
    body += data + b"\r\n" + f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        url.rstrip("/") + "/api/v2/torrents/add", data=body,
        headers={"User-Agent": USER_AGENT,
                 "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with opener.open(req, timeout=20):
        pass


# --- Transmission RPC (base64 metainfo) --------------------------------------

def send_transmission_torrent(data: bytes, url: str, user: str = "",
                              password: str = "", download_dir: str = "") -> None:
    endpoint = url or "http://localhost:9091/transmission/rpc"

    def call(payload: dict, session: str = "") -> tuple[int, bytes, str]:
        raw = json.dumps(payload).encode()
        headers = {"User-Agent": USER_AGENT, "Content-Type": "application/json"}
        if session:
            headers["X-Transmission-Session-Id"] = session
        req = urllib.request.Request(endpoint, data=raw, headers=headers)
        if user:
            pm = urllib.request.HTTPPasswordMgrWithDefaultRealm()
            pm.add_password(None, endpoint, user, password or "")
            opener = urllib.request.build_opener(urllib.request.HTTPBasicAuthHandler(pm))
        else:
            opener = urllib.request.build_opener()
        try:
            with opener.open(req, timeout=20) as resp:
                return resp.status, resp.read(), ""
        except urllib.error.HTTPError as e:
            if e.code == 409:
                return 409, b"", e.headers.get("X-Transmission-Session-Id", "")
            raise

    args = {"metainfo": base64.b64encode(data).decode()}
    if download_dir:
        args["download-dir"] = download_dir
    status, body, new_session = call({"method": "torrent-add", "arguments": args})
    if status == 409 and new_session:
        status, body, _ = call({"method": "torrent-add", "arguments": args}, new_session)
    if status != 200:
        raise RuntimeError(f"Transmission RPC failed (HTTP {status})")
    res = json.loads(body.decode())
    if res.get("result") != "success":
        raise RuntimeError(f"Transmission refused the torrent: {res.get('result')}")
