#!/usr/bin/env python3
"""
GitHub Actions 自动发布同步脚本（参考 macos-u）：
1. 将 release-assets/ 中的 Windows (.exe) 与 macOS (.pkg) 安装包并行上传至腾讯 CNB Release；
2. 校验无登录态公开直链可达（HTTP 200 / 206）；
3. 若配置了服务器 SSH Secrets（DEPLOY_HOST / DEPLOY_PASSWORD），自动原子更新首页
   /opt/www/html/index.html 中的 RustDesk Windows / macOS 下载链接并校验上线生效。

默认目标 CNB 仓库：xiaoguo2015/macos-download（可通过 CNB_REPO 覆盖）。
敏感凭据（CNB_TOKEN / DEPLOY_HOST / DEPLOY_PASSWORD）均通过环境变量传入，源码中不包含任何密钥。
"""

from __future__ import annotations

import argparse
import concurrent.futures
import http.client
import ipaddress
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CNB_ACCEPT = "application/vnd.cnb.api+json"
DEFAULT_CNB_REPO = "xiaoguo2015/macos-download"
DEFAULT_REMOTE_INDEX = "/opt/www/html/index.html"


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


def patch_homepage_html(html: str, win_url: str | None, mac_url: str | None) -> str:
    """精准替换首页 index.html 中的 RustDesk Win/Mac 下载链接（JS RUSTDESK 对象 + Mac 按钮 href）。"""
    updated = html

    block_re = re.compile(r"(var\s+RUSTDESK\s*=\s*\{)([^}]*)(\};)", re.DOTALL)
    match = block_re.search(updated)
    if not match:
        raise RuntimeError("远程首页未找到 `var RUSTDESK = { ... };` 配置块，已中止替换")

    block_body = match.group(2)
    if win_url:
        block_body, win_cnt = re.subn(
            r"(\bwin\s*:\s*)(['\"])([^'\"]*)(\2)",
            lambda m: f"{m.group(1)}{m.group(2)}{win_url}{m.group(4)}",
            block_body,
            count=1,
        )
        if win_cnt == 0:
            raise RuntimeError("RUSTDESK 配置块中未找到 win 字段")
        print(f"[PAGE] 已替换 RUSTDESK.win -> {win_url}", flush=True)

    if mac_url:
        block_body, mac_cnt = re.subn(
            r"(\bmacIntel\s*:\s*)(['\"])([^'\"]*)(\2)",
            lambda m: f"{m.group(1)}{m.group(2)}{mac_url}{m.group(4)}",
            block_body,
            count=1,
        )
        if mac_cnt == 0:
            raise RuntimeError("RUSTDESK 配置块中未找到 macIntel 字段")
        print(f"[PAGE] 已替换 RUSTDESK.macIntel -> {mac_url}", flush=True)

    updated = (
        updated[: match.start()]
        + match.group(1)
        + block_body
        + match.group(3)
        + updated[match.end() :]
    )

    if mac_url:
        mac_btn_re = re.compile(
            r'(<div\b[^>]*\bfeatured-actions-mac\b[^>]*>\s*<a\b[^>]*\bhref=")(.*?)(")',
            re.DOTALL,
        )
        updated, btn_cnt = mac_btn_re.subn(
            lambda m: f"{m.group(1)}{mac_url}{m.group(3)}",
            updated,
            count=1,
        )
        if btn_cnt == 0:
            raise RuntimeError("远程首页未找到 .featured-actions-mac 下载按钮链接")
        print(f"[PAGE] 已替换 .featured-actions-mac 按钮链接 -> {mac_url}", flush=True)

    return updated


def _is_ip_host(url: str) -> bool:
    host = urllib.parse.urlparse(url).hostname or ""
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def update_remote_homepage(win_url: str | None, mac_url: str | None) -> None:
    host = os.environ.get("DEPLOY_HOST", "").strip()
    user = os.environ.get("DEPLOY_USER", "root").strip() or "root"
    password = os.environ.get("DEPLOY_PASSWORD", "").strip()
    port = int(os.environ.get("DEPLOY_PORT", "22").strip() or "22")
    remote_index = (
        os.environ.get("DEPLOY_REMOTE_INDEX", DEFAULT_REMOTE_INDEX).strip()
        or DEFAULT_REMOTE_INDEX
    )
    verify_url = os.environ.get("DEPLOY_VERIFY_URL", "").strip()

    if not (host and password):
        print(
            "[DEPLOY] 未配置 DEPLOY_HOST / DEPLOY_PASSWORD Secret，已跳过首页自动更新（CNB 上传已完成）。",
            flush=True,
        )
        return

    if not (win_url or mac_url):
        print("[DEPLOY] 无可用的新直链，跳过首页更新。", flush=True)
        return

    import paramiko

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(host, port=port, username=user, password=password, timeout=20)
    try:
        sftp = ssh.open_sftp()
        with sftp.open(remote_index, "r") as rf:
            original_html = rf.read().decode("utf-8")

        new_html = patch_homepage_html(original_html, win_url, mac_url)
        if new_html == original_html:
            print(f"[DEPLOY] {remote_index} 已是最新直链，无需覆盖。", flush=True)
        else:
            tmp_path = remote_index + ".tmp"
            with sftp.open(tmp_path, "w") as wf:
                wf.write(new_html.encode("utf-8"))
            sftp.chmod(tmp_path, 0o644)
            sftp.posix_rename(tmp_path, remote_index)
            print(f"[DEPLOY] 已原子更新远程文件: {remote_index}", flush=True)
        sftp.close()
    finally:
        ssh.close()

    check_url = verify_url or f"https://{host}/"
    ssl_ctx = (
        ssl._create_unverified_context()
        if check_url.startswith("https://") and _is_ip_host(check_url)
        else None
    )
    req = urllib.request.Request(check_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20, context=ssl_ctx) as resp:
        body = resp.read().decode("utf-8", "replace")
        if resp.status != 200:
            raise RuntimeError(f"首页上线校验失败: HTTP {resp.status}")
        if win_url and win_url not in body:
            raise RuntimeError(f"首页上线校验失败，页面中未找到新 Win 链接: {win_url}")
        if mac_url and mac_url not in body:
            raise RuntimeError(f"首页上线校验失败，页面中未找到新 Mac 链接: {mac_url}")
    print(f"[DEPLOY] 首页上线校验通过: {check_url}", flush=True)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="同步安装包到 CNB Release 并自动更新首页直链")
    parser.add_argument(
        "--update-homepage-only",
        action="store_true",
        help="跳过 CNB 上传，直接用 --win-url / --mac-url 更新远程首页",
    )
    parser.add_argument("--win-url", default="", help="Windows 直链（配合 --update-homepage-only）")
    parser.add_argument("--mac-url", default="", help="macOS 直链（配合 --update-homepage-only）")
    args = parser.parse_args()

    if args.update_homepage_only:
        update_remote_homepage(args.win_url.strip() or None, args.mac_url.strip() or None)
        return 0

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

    update_remote_homepage(uploaded_urls.get("win"), uploaded_urls.get("mac"))
    print(
        "[DONE] CNB 同步与首页更新完成:",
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
