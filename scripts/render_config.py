#!/usr/bin/env python3
"""
从统一配置 client/config.json 读取自建服务器参数（支持环境变量 / GitHub Secrets 覆盖），
同步渲染到 Windows Inno Setup、macOS PKG、macOS/Windows 辅助脚本与说明页中。

环境变量覆盖（优先级高于 client/config.json）：
  - RUSTDESK_HOST
  - RUSTDESK_KEY
  - RUSTDESK_ALLOW_IDS          （逗号/空格/换行分隔）
  - RUSTDESK_VERSION            （默认 1.5.5）
  - RUSTDESK_LEGACY_MAC_VERSION （默认 1.1.9）
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "client" / "config.json"


def normalize_allow_ids(raw) -> str:
    if isinstance(raw, list):
        items = [str(x).strip() for x in raw if str(x).strip()]
    else:
        items = [x.strip() for x in re.split(r"[\s,;]+", str(raw or "")) if x.strip()]
    return ",".join(items)


def load_config() -> dict[str, str]:
    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

    host = (os.environ.get("RUSTDESK_HOST") or data.get("host") or "").strip()
    key = (os.environ.get("RUSTDESK_KEY") or data.get("key") or "").strip()
    allow_ids_raw = os.environ.get("RUSTDESK_ALLOW_IDS")
    if allow_ids_raw is not None and allow_ids_raw.strip():
        allow_ids = normalize_allow_ids(allow_ids_raw)
    else:
        allow_ids = normalize_allow_ids(data.get("allow_ids", []))

    rd_ver = (
        os.environ.get("RUSTDESK_VERSION") or data.get("rustdesk_version") or "1.5.5"
    ).strip()
    legacy_ver = (
        os.environ.get("RUSTDESK_LEGACY_MAC_VERSION")
        or data.get("rustdesk_legacy_mac_version")
        or "1.1.9"
    ).strip()

    if not host or not key:
        raise ValueError("配置缺少 host 或 key，请检查 client/config.json 或环境变量。")

    return {
        "host": host,
        "key": key,
        "allow_ids": allow_ids,
        "rustdesk_version": rd_ver,
        "rustdesk_legacy_mac_version": legacy_ver,
    }


def replace_required(text: str, pattern: str, repl: str, label: str) -> str:
    new_text, count = re.subn(pattern, lambda _m: repl, text, flags=re.MULTILINE)
    if count == 0:
        raise RuntimeError(f"未在目标文件中匹配到需要替换的字段: {label}")
    return new_text


def write_text_exact(path: Path, text: str, newline: str, bom: bool = False) -> bool:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if newline == "\r\n":
        normalized = normalized.replace("\n", "\r\n")
    raw = normalized.encode("utf-8-sig" if bom else "utf-8")
    if path.exists() and path.read_bytes() == raw:
        return False
    path.write_bytes(raw)
    return True


def sync_all(cfg: dict[str, str], check_only: bool = False) -> list[Path]:
    host = cfg["host"]
    key = cfg["key"]
    allow_ids = cfg["allow_ids"]
    rd_ver = cfg["rustdesk_version"]
    legacy_ver = cfg["rustdesk_legacy_mac_version"]
    rd_ver_4 = rd_ver if rd_ver.count(".") >= 3 else f"{rd_ver}.0"

    changed: list[Path] = []

    def apply(rel_path: str, transform, newline: str = "\n", bom: bool = False) -> None:
        path = ROOT / rel_path
        if not path.is_file():
            raise FileNotFoundError(f"缺少目标文件: {path}")
        old_bytes = path.read_bytes()
        text = old_bytes.decode("utf-8-sig")
        new_text = transform(text)
        normalized = new_text.replace("\r\n", "\n").replace("\r", "\n")
        if newline == "\r\n":
            normalized = normalized.replace("\n", "\r\n")
        new_bytes = normalized.encode("utf-8-sig" if bom else "utf-8")
        if new_bytes != old_bytes:
            changed.append(path)
            if not check_only:
                path.write_bytes(new_bytes)

    # 1. Windows Inno Setup (UTF-8 with BOM，确保英文 Locale CI 构建中文界面不乱码)
    def patch_iss(t: str) -> str:
        t = replace_required(t, r'^#define\s+HOST\s+"[^"]*"', f'#define HOST "{host}"', "setup.iss HOST")
        t = replace_required(t, r'^#define\s+SKEY\s+"[^"]*"', f'#define SKEY "{key}"', "setup.iss SKEY")
        t = replace_required(
            t, r'^#define\s+ALLOW_IDS\s+"[^"]*"', f'#define ALLOW_IDS "{allow_ids}"', "setup.iss ALLOW_IDS"
        )
        t = replace_required(
            t, r'^#define\s+RD_VERSION\s+"[^"]*"', f'#define RD_VERSION "{rd_ver}"', "setup.iss RD_VERSION"
        )
        t = replace_required(
            t, r'^VersionInfoVersion=.*$', f"VersionInfoVersion={rd_ver_4}", "setup.iss VersionInfoVersion"
        )
        return t

    apply("client/sfx/setup.iss", patch_iss, newline="\r\n", bom=True)

    # 2. macOS PKG postinstall & command scripts (强制 LF)
    def patch_shell_vars(t: str) -> str:
        t = replace_required(t, r'^HOST="[^"]*"', f'HOST="{host}"', "shell HOST")
        t = replace_required(t, r'^KEY="[^"]*"', f'KEY="{key}"', "shell KEY")
        t = replace_required(t, r'^ALLOW_IDS="[^"]*"', f'ALLOW_IDS="{allow_ids}"', "shell ALLOW_IDS")
        return t

    apply("client/macos/pkg/scripts/postinstall", patch_shell_vars, newline="\n")
    apply("client/macos/Install-RustDesk.command", patch_shell_vars, newline="\n")
    apply("client/macos/Fix-RustDesk-Server.command", patch_shell_vars, newline="\n")

    # 3. 白名单单文件更新脚本
    apply(
        "client/macos/更新白名单.command",
        lambda t: replace_required(t, r'^IDS="[^"]*"', f'IDS="{allow_ids}"', "更新白名单.command IDS"),
        newline="\n",
    )
    apply(
        "client/whitelist-update/Update-Whitelist.ps1",
        lambda t: replace_required(t, r"^\$Ids\s*=\s*'[^']*'", f"$Ids  = '{allow_ids}'", "Update-Whitelist.ps1 Ids"),
        newline="\r\n",
        bom=True,
    )

    # 4. macOS PKG 安装向导文案与 Distribution XML
    def patch_welcome(t: str) -> str:
        t = replace_required(
            t,
            r"维护服务器\s*<strong>[^<]+</strong>",
            f"维护服务器 <strong>{host}</strong>",
            "welcome.html host",
        )
        t = replace_required(
            t,
            r"同时包含\s*[0-9.]+\s*（M 芯片 / Intel）与\s*[0-9.]+\s*（老系统）",
            f"同时包含 {rd_ver}（M 芯片 / Intel）与 {legacy_ver}（老系统）",
            "welcome.html version",
        )
        return t

    apply("client/macos/pkg/welcome.html", patch_welcome, newline="\n")

    apply(
        "client/macos/pkg/conclusion.html",
        lambda t: replace_required(
            t,
            r"ID 服务器为\s*<strong>[^<]+</strong>",
            f"ID 服务器为 <strong>{host}</strong>",
            "conclusion.html host",
        ),
        newline="\n",
    )

    def patch_dist_universal(t: str) -> str:
        t = re.sub(
            r'(<pkg-ref id="com\.rustdesk\.custom\.arm" version=")[^"]+(")',
            rf"\g<1>{rd_ver}\2",
            t,
        )
        t = re.sub(
            r'(<pkg-ref id="com\.rustdesk\.custom\.intel" version=")[^"]+(")',
            rf"\g<1>{rd_ver}\2",
            t,
        )
        t = re.sub(
            r'(<pkg-ref id="com\.rustdesk\.custom\.old" version=")[^"]+(")',
            rf"\g<1>{legacy_ver}\2",
            t,
        )
        t = re.sub(
            r'(title="RustDesk )[0-9.]+(（M 芯片 / Apple 芯片）")',
            rf"\g<1>{rd_ver}\2",
            t,
        )
        t = re.sub(
            r'(title="RustDesk )[0-9.]+(（Intel 芯片 / M 芯片低于 12\.3）")',
            rf"\g<1>{rd_ver}\2",
            t,
        )
        t = re.sub(
            r'(title="RustDesk )[0-9.]+(（Intel 老系统 10\.14 / 10\.15）")',
            rf"\g<1>{legacy_ver}\2",
            t,
        )
        return t

    apply("client/macos/pkg/Distribution-universal.xml", patch_dist_universal, newline="\n")

    apply(
        "client/macos/pkg/Distribution.xml",
        lambda t: re.sub(
            r'(<pkg-ref id="PKG_ID_PLACEHOLDER" version=")[^"]+(")',
            rf"\g<1>{rd_ver}\2",
            t,
        ),
        newline="\n",
    )

    return changed


def export_github_env(cfg: dict[str, str]) -> None:
    gh_env = os.environ.get("GITHUB_ENV")
    if not gh_env:
        return
    with open(gh_env, "a", encoding="utf-8") as f:
        f.write(f"RUSTDESK_VERSION={cfg['rustdesk_version']}\n")
        f.write(f"RUSTDESK_LEGACY_MAC_VERSION={cfg['rustdesk_legacy_mac_version']}\n")
        f.write(f"RUSTDESK_HOST={cfg['host']}\n")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="同步 client/config.json 配置到所有打包脚本")
    parser.add_argument("--check", action="store_true", help="仅检查是否有文件未同步，不写入修改")
    parser.add_argument("--github-env", action="store_true", help="将非敏感版本变量写入 GITHUB_ENV")
    args = parser.parse_args()

    cfg = load_config()
    changed = sync_all(cfg, check_only=args.check)
    if args.github_env:
        export_github_env(cfg)

    id_count = len([x for x in cfg["allow_ids"].split(",") if x])
    print(
        f"[CONFIG] host={cfg['host']} version={cfg['rustdesk_version']} "
        f"legacy_mac={cfg['rustdesk_legacy_mac_version']} whitelist_count={id_count}",
        flush=True,
    )
    if args.check:
        if changed:
            print("[CONFIG] 以下文件与 client/config.json 不一致：", flush=True)
            for p in changed:
                print(f"  - {p.relative_to(ROOT)}", flush=True)
            return 1
        print("[CONFIG] 校验通过，所有脚本配置均已同步。", flush=True)
        return 0

    if changed:
        print(f"[CONFIG] 已同步更新 {len(changed)} 个文件：", flush=True)
        for p in changed:
            print(f"  - {p.relative_to(ROOT)}", flush=True)
    else:
        print("[CONFIG] 所有目标文件已是最新状态，无需修改。", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
