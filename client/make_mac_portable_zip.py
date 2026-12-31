#!/usr/bin/env python3
"""Pack everything needed on a Mac to build .pkg and optional zip releases."""
import os
import shutil
import stat
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
MAC = os.path.join(ROOT, "macos")
OUT_ZIP = os.path.join(ROOT, "RustDesk-macOS-打包工具.zip")
STAGE_NAME = "RustDesk-macOS-打包工具"
STAGE = os.path.join(ROOT, f"_stage_{STAGE_NAME}")

# (relative to macos/, destination under stage)
MAC_FILES = [
    "rustdesk-1.5.5-aarch64.dmg",
    "rustdesk-1.5.5-x86_64.dmg",
    "Install-RustDesk.command",
    "Fix-RustDesk-Server.command",
    "使用说明.txt",
    "README-打包说明.txt",
]
ROOT_FILES = ["build_mac_zips.py"]

PKG_ITEMS = [
    "pkg/build_pkg.sh",
    "pkg/Distribution.xml",
    "pkg/welcome.html",
    "pkg/conclusion.html",
    "pkg/scripts/preinstall",
    "pkg/scripts/postinstall",
]

README = """RustDesk macOS 打包工具（拷到 2015 Mac 上使用）

【第一步】安装命令行工具（只需一次）
  终端执行： xcode-select --install

【第二步】生成 .pkg（推荐上传小飞机给用户）
  先进入 pkg 子文件夹（build_pkg.sh 在这里，不在上一层）：
  cd pkg
  chmod +x build_pkg.sh
  ./build_pkg.sh all
  （不需要 sudo chmod，用普通用户即可）

  完成后，本文件夹内会出现：
    RustDesk-macOS-Apple.pkg
    RustDesk-macOS-Intel.pkg

【备用】生成 zip 分发包（含 RustDesk安装.app）：
  python3 build_mac_zips.py
  （会生成 RustDesk-macOS-Apple.zip / Intel.zip）

【在你这台 2015 Intel Mac 上自测安装】
  双击「RustDesk安装.app」或 Install-RustDesk.command

服务器：111.228.54.106

【PKG 安装失败时】
  2015 Intel Mac 必须装 RustDesk-macOS-Intel.pkg（不要装 Apple 版）
  日志（任一存在即可）：
    sudo cat /var/log/rustdesk-pkg-postinstall.log
    sudo cat /tmp/rustdesk-pkg-install.log
    grep -i rustdesk /var/log/install.log | tail -40

  重新打包前：
  cd pkg && sed -i '' $'s/\\r$//' build_pkg.sh scripts/postinstall
  确认 postinstall 为 v3：grep -q 'postinstall v3' scripts/postinstall || echo '请更新 postinstall'
"""


def copy_install_app(dest_root: str) -> None:
    src = os.path.join(MAC, "RustDesk安装.app")
    dst = os.path.join(dest_root, "RustDesk安装.app")
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    install_bin = os.path.join(dst, "Contents", "MacOS", "install")
    if os.path.isfile(install_bin):
        data = open(install_bin, "rb").read().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        open(install_bin, "wb").write(data)
        os.chmod(install_bin, stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH | stat.S_IRUSR | stat.S_IWUSR)


def write_lf_copy(src: str, dst: str) -> None:
    data = open(src, "rb").read().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, "wb").write(data)


def main() -> None:
    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(STAGE, exist_ok=True)

    open(os.path.join(STAGE, "README-请先读我.txt"), "w", encoding="utf-8").write(README)

    for name in MAC_FILES:
        src = os.path.join(MAC, name)
        if not os.path.isfile(src):
            raise SystemExit(f"缺少文件: {src}")
        dst = os.path.join(STAGE, name)
        if name.endswith(".command"):
            write_lf_copy(src, dst)
        else:
            shutil.copy2(src, dst)
        if name.endswith(".command"):
            os.chmod(dst, os.stat(dst).st_mode | stat.S_IXUSR)

    for name in ROOT_FILES:
        src = os.path.join(ROOT, name)
        if not os.path.isfile(src):
            raise SystemExit(f"缺少文件: {src}")
        shutil.copy2(src, os.path.join(STAGE, name))

    for rel in PKG_ITEMS:
        src = os.path.join(MAC, rel)
        if not os.path.isfile(src):
            raise SystemExit(f"缺少文件: {src}")
        dst = os.path.join(STAGE, rel.replace("/", os.sep))
        write_lf_copy(src, dst)
        if rel.endswith("postinstall") or rel.endswith("build_pkg.sh"):
            os.chmod(dst, os.stat(dst).st_mode | stat.S_IXUSR)

    copy_install_app(STAGE)

    if os.path.isfile(OUT_ZIP):
        os.remove(OUT_ZIP)

    with zipfile.ZipFile(OUT_ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _dirs, files in os.walk(STAGE):
            for fn in files:
                full = os.path.join(root, fn)
                arc = os.path.join(STAGE_NAME, os.path.relpath(full, STAGE)).replace("\\", "/")
                zf.write(full, arc)

    shutil.rmtree(STAGE)
    size_mb = os.path.getsize(OUT_ZIP) / (1024 * 1024)
    print(f"已生成: {OUT_ZIP}")
    print(f"大小: {size_mb:.1f} MB")


if __name__ == "__main__":
    main()