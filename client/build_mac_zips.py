#!/usr/bin/env python3
"""Rebuild RustDesk-macOS-Apple.zip / Intel.zip from client/macos/."""
import os
import shutil
import stat
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
# 在 client/ 下运行，或拷到 Mac「打包工具」夹根目录运行
MAC = os.path.join(ROOT, "macos") if os.path.isdir(os.path.join(ROOT, "macos")) else ROOT
OUT = ROOT
INSTALL_APP = "RustDesk安装.app"

PACKAGES = [
    (
        "RustDesk-macOS-Apple.zip",
        "RustDesk-macOS-Apple",
        [
            "Install-RustDesk.command",
            "Fix-RustDesk-Server.command",
            "使用说明.txt",
            "README-打包说明.txt",
            "rustdesk-1.5.5-aarch64.dmg",
        ],
    ),
    (
        "RustDesk-macOS-Intel.zip",
        "RustDesk-macOS-Intel",
        [
            "Install-RustDesk.command",
            "Fix-RustDesk-Server.command",
            "使用说明.txt",
            "README-打包说明.txt",
            "rustdesk-1.5.5-x86_64.dmg",
        ],
    ),
]


def copy_install_app(dest_dir: str) -> None:
    src_app = os.path.join(MAC, INSTALL_APP)
    dst_app = os.path.join(dest_dir, INSTALL_APP)
    if os.path.isdir(dst_app):
        shutil.rmtree(dst_app)
    shutil.copytree(src_app, dst_app)
    install_bin = os.path.join(dst_app, "Contents", "MacOS", "install")
    if os.path.isfile(install_bin):
        mode = os.stat(install_bin).st_mode
        os.chmod(install_bin, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def main() -> None:
    for zip_name, folder, files in PACKAGES:
        staging = os.path.join(OUT, f"_staging_{folder}")
        if os.path.isdir(staging):
            shutil.rmtree(staging)
        dest_root = os.path.join(staging, folder)
        os.makedirs(dest_root, exist_ok=True)
        for name in files:
            src = os.path.join(MAC, name)
            if not os.path.isfile(src):
                raise SystemExit(f"Missing: {src}")
            dst = os.path.join(dest_root, name)
            shutil.copy2(src, dst)
            if name.endswith(".command"):
                os.chmod(dst, 0o755)
        copy_install_app(dest_root)

        out_path = os.path.join(OUT, zip_name)
        if os.path.isfile(out_path):
            os.remove(out_path)
        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, _dirs, fnames in os.walk(staging):
                for fn in fnames:
                    full = os.path.join(root, fn)
                    arc = os.path.relpath(full, staging).replace("\\", "/")
                    zf.write(full, arc)
        shutil.rmtree(staging)
        print("Wrote", out_path, os.path.getsize(out_path))


if __name__ == "__main__":
    main()