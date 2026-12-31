#!/usr/bin/env python3
"""
GitHub Actions 自动发布同步脚本（参考 macos-u）：
1. 将 release-assets/ 中的 Windows (.exe) 与 macOS (.pkg) 安装包并行上传至腾讯 CNB Release；
2. 校验无登录态公开直链可达（HTTP 200 / 206）。

默认目标 CNB 仓库：xiaoguo2015/macos-download（可通过 CNB_REPO 覆盖）。
敏感凭据 CNB_TOKEN 必须通过 GitHub Actions Secrets 传入，源码中不包含任何密钥。
"""

from __future__ import annotations

import concurrent.futures
import http.client
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CNB_ACCEPT = "application/vnd.cnb.api+json"
DEFAULT_CNB_REPO = "xiaoguo2015/macos-download"


def cnb_request(method: str, url: str, token: str, payload: dict | None = None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Authorization": f"Bearer {token}", "Accept": CNB_ACCEPT}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return resp.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode("utf-8", "replace")}


def find_installers(assets_dir: str) -> dict[str, Path]:
    found: dict[str, Path] = {}
    root = Path(assets_dir)
    if not root.is_dir():
        return found
    for p in sorted(root.iterdir()):
        if not p.is_file():
            continue
        low = p.name.lower()
        if low.endswith(".exe"):
            found["win"] = p
        elif low.endswith(".pkg"):
            found["mac"] = p
    return found


def stream_put_file(upload_url: str, file_path: Path) -> None:
    parsed = urllib.parse.urlparse(upload_url)
    file_size = file_path.stat().st_size
    path_q = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    conn = http.client.HTTPSConnection(
        parsed.hostname,
        parsed.port or 443,
        timeout=600,
        context=ssl.create_default_context(),
    )
    try:
        conn.putrequest("PUT", path_q)
        conn.putheader("Content-Length", str(file_size))
        conn.putheader("Content-Type", "application/octet-stream")
        conn.endheaders()
        with file_path.open("rb") as f:
            while True:
                buf = f.read(1024 * 1024)
                if not buf:
                    break
                conn.send(buf)
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", "replace")
        if resp.status not in (200, 201, 204):
            raise RuntimeError(f"PUT HTTP {resp.status}: {body[:300]}")
    finally:
        conn.close()


def upload_one_asset(
    api_base: str,
    web_base: str,
    repo: str,
    token: str,
    release_id: str,
    tag_name: str,
    key: str,
    file_path: Path,
) -> tuple[str, str]:
    name = file_path.name
    size = file_path.stat().st_size
    print(f"[CNB:{key}] 开始上传 {name} ({size / 1048576:.2f} MB)", flush=True)

    st, info = cnb_request(
        "POST",
        f"{api_base}/{repo}/-/releases/{release_id}/asset-upload-url",
        token,
        {"asset_name": name, "size": size, "overwrite": True},
    )
    if st not in (200, 201) or not info.get("upload_url"):
        raise RuntimeError(f"申请上传链接失败 (HTTP {st}): {info}")

    stream_put_file(info["upload_url"], file_path)

    vst, vdata = cnb_request("POST", info["verify_url"], token)
    if vst not in (200, 201, 204):
        raise RuntimeError(f"上传确认失败 (HTTP {vst}): {vdata}")

    direct_url = (
        f"{web_base}/{repo}/-/releases/download/"
        f"{urllib.parse.quote(tag_name, safe='')}/{urllib.parse.quote(name, safe='')}"
    )

    req = urllib.request.Request(
        direct_url, headers={"User-Agent": "Mozilla/5.0", "Range": "bytes=0-0"}
    )
    with urllib.request.urlopen(req, timeout=30) as chk:
        if chk.status not in (200, 206):
            raise RuntimeError(f"公开直链校验失败 (HTTP {chk.status}): {direct_url}")

    print(f"[CNB:{key}] 上传并校验成功: {direct_url}", flush=True)
    return key, direct_url


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    cnb_token = os.environ.get("CNB_TOKEN", "").strip()
    cnb_repo = os.environ.get("CNB_REPO", "").strip() or DEFAULT_CNB_REPO
    tag_name = os.environ.get("TAG_NAME", "").strip()
    assets_dir = os.environ.get("ASSETS_DIR", "release-assets").strip()
    notes_file = os.environ.get("NOTES_FILE", "release-notes.md").strip()

    if not cnb_token:
        print(
            "[CNB] 未配置 CNB_TOKEN Secret，已跳过 CNB Release 自动同步。"
            "请在 GitHub 仓库 Settings -> Secrets and variables -> Actions 中添加 CNB_TOKEN。",
            flush=True,
        )
        return 0

    if not tag_name:
        raise RuntimeError("缺少 TAG_NAME 环境变量")

    installers = find_installers(assets_dir)
    if not installers:
        raise RuntimeError(f"在 {assets_dir} 中未找到可上传的安装包文件 (.exe / .pkg)")
    print(
        "[CNB] 目标仓库:",
        cnb_repo,
        "待上传安装包:",
        {k: v.name for k, v in installers.items()},
        flush=True,
    )

    api_base = os.environ.get("CNB_API_BASE", "https://api.cnb.cool").rstrip("/")
    web_base = os.environ.get("CNB_WEB_BASE", "https://cnb.cool").rstrip("/")
    body = (
        Path(notes_file).read_text(encoding="utf-8")
        if Path(notes_file).is_file()
        else f"RustDesk 远程协助安装包 {tag_name}"
    )

    tag_enc = urllib.parse.quote(tag_name, safe="")
    st, rel = cnb_request("GET", f"{api_base}/{cnb_repo}/-/releases/tags/{tag_enc}", cnb_token)
    if st != 200 or not rel.get("id"):
        st, rel = cnb_request(
            "POST",
            f"{api_base}/{cnb_repo}/-/releases",
            cnb_token,
            {
                "tag_name": tag_name,
                "target_commitish": "main",
                "name": f"RustDesk 远程协助 {tag_name}",
                "body": body,
                "draft": False,
                "prerelease": False,
                "make_latest": "true",
            },
        )
        if st not in (200, 201) or not rel.get("id"):
            raise RuntimeError(f"创建 CNB Release 失败 (HTTP {st}): {rel}")
    release_id = rel["id"]
    print(f"[CNB] Release {tag_name} 就绪 (id={release_id})", flush=True)

    uploaded_urls: dict[str, str] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = [
            ex.submit(
                upload_one_asset,
                api_base,
                web_base,
                cnb_repo,
                cnb_token,
                release_id,
                tag_name,
                k,
                fpath,
            )
            for k, fpath in installers.items()
        ]
        for fut in concurrent.futures.as_completed(futs):
            k, u = fut.result()
            uploaded_urls[k] = u

    print(
        "[DONE] CNB Release 同步完成:",
        json.dumps({"repo": cnb_repo, "tag": tag_name, "urls": uploaded_urls}, ensure_ascii=False),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
