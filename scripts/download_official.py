#!/usr/bin/env python3
"""
从 RustDesk 官方 GitHub Releases 下载构建所需的官方基础安装包：
  - Windows: rustdesk-{ver}-x86_64.exe, rustdesk-{ver}-x86-sciter.exe -> client/sfx/
  - macOS:   rustdesk-{ver}-aarch64.dmg, rustdesk-{ver}-x86_64.dmg, rustdesk-{legacy_ver}.dmg -> client/macos/

若本地已存在且校验通过，则直接复用跳过下载。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "client" / "config.json"

KNOWN_SHA256 = {
    ("1.5.5", "rustdesk-1.5.5-x86_64.exe"): "24102101febd3cecd44a31b015c36221bb21bd5369a580435252b43353888cd9",
    ("1.5.5", "rustdesk-1.5.5-x86-sciter.exe"): "dca7952826f226cded9840240f47064acfa851dcfaadfb7d34db6cc46617b1d2",
    ("1.5.5", "rustdesk-1.5.5-aarch64.dmg"): "9ba7e31579d205f8e45aa2701f476f0bd42800f816a98167adec51202c98eb0a",
    ("1.5.5", "rustdesk-1.5.5-x86_64.dmg"): "394f9951c073bc5c6e26a99fe91da84f97287fb4ba933f626bd1afeb90a0120c",
    ("1.1.9", "rustdesk-1.1.9.dmg"): "48fd33e3ae6f41a747fe07fc0bad594b0b6a65ce4ea28dd0adfa527e18ccdb2d",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def load_versions() -> tuple[str, str]:
    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    ver = (os.environ.get("RUSTDESK_VERSION") or data.get("rustdesk_version") or "1.5.5").strip()
    legacy = (
        os.environ.get("RUSTDESK_LEGACY_MAC_VERSION")
        or data.get("rustdesk_legacy_mac_version")
        or "1.1.9"
    ).strip()
    return ver, legacy


def download_file(ver: str, filename: str, dest: Path) -> None:
    expected_sha = KNOWN_SHA256.get((ver, filename))
    dest.parent.mkdir(parents=True, exist_ok=True)

    if dest.is_file() and dest.stat().st_size > 1024 * 1024:
        if expected_sha:
            actual = sha256_file(dest)
            if actual == expected_sha:
                print(f"[SKIP] 已存在且 SHA256 校验通过: {dest.name}", flush=True)
                return
            print(f"[WARN] 本地 {dest.name} SHA256 不匹配，重新下载...", flush=True)
        else:
            print(f"[SKIP] 已存在: {dest.name} ({dest.stat().st_size / 1048576:.2f} MB)", flush=True)
            return

    url = f"https://github.com/rustdesk/rustdesk/releases/download/{ver}/{filename}"
    headers = {"User-Agent": "my-rustdesk-builder/1.0"}
    gh_token = os.environ.get("GITHUB_TOKEN", "").strip()
    if gh_token:
        headers["Authorization"] = f"Bearer {gh_token}"

    tmp = dest.with_suffix(dest.suffix + ".part")
    last_err: Exception | None = None
    for attempt in range(1, 4):
        try:
            print(f"[DOWN] ({attempt}/3) {url}", flush=True)
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=180) as resp, tmp.open("wb") as out:
                total = int(resp.headers.get("Content-Length") or 0)
                done = 0
                while True:
                    buf = resp.read(1024 * 512)
                    if not buf:
                        break
                    out.write(buf)
                    done += len(buf)
            if total and done != total:
                raise RuntimeError(f"下载不完整: {done}/{total} bytes")
            if expected_sha:
                actual = sha256_file(tmp)
                if actual != expected_sha:
                    raise RuntimeError(
                        f"SHA256 校验失败: expected={expected_sha}, actual={actual}"
                    )
            tmp.replace(dest)
            print(f"[OK] {dest.name} ({dest.stat().st_size / 1048576:.2f} MB)", flush=True)
            return
        except Exception as exc:
            last_err = exc
            if tmp.exists():
                tmp.unlink(missing_ok=True)
            print(f"[RETRY] 下载失败: {exc}", flush=True)
            if attempt < 3:
                time.sleep(3 * attempt)

    raise RuntimeError(f"下载 {filename} 失败: {last_err}")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="下载 RustDesk 官方基础安装包")
    parser.add_argument(
        "--target",
        choices=("windows", "macos", "all"),
        required=True,
        help="要下载的平台安装包集合",
    )
    args = parser.parse_args()

    ver, legacy = load_versions()
    tasks: list[tuple[str, str, Path]] = []

    if args.target in ("windows", "all"):
        sfx_dir = ROOT / "client" / "sfx"
        tasks.extend(
            [
                (ver, f"rustdesk-{ver}-x86_64.exe", sfx_dir / f"rustdesk-{ver}-x86_64.exe"),
                (ver, f"rustdesk-{ver}-x86-sciter.exe", sfx_dir / f"rustdesk-{ver}-x86-sciter.exe"),
            ]
        )

    if args.target in ("macos", "all"):
        mac_dir = ROOT / "client" / "macos"
        tasks.extend(
            [
                (ver, f"rustdesk-{ver}-aarch64.dmg", mac_dir / f"rustdesk-{ver}-aarch64.dmg"),
                (ver, f"rustdesk-{ver}-x86_64.dmg", mac_dir / f"rustdesk-{ver}-x86_64.dmg"),
                (legacy, f"rustdesk-{legacy}.dmg", mac_dir / f"rustdesk-{legacy}.dmg"),
            ]
        )

    for v, name, dest in tasks:
        download_file(v, name, dest)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
