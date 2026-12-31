# -*- coding: utf-8 -*-
# 重建 RustDesk-macOS-打包工具.zip：
#  - 按白名单收集 macos/ 下的文件（排除 rustdesk-1.1.9.dmg 等杂项）
#  - shell 脚本类强制 LF 行尾，避免在 Mac 上 "bad interpreter"
#  - dmg 直接存储（本身已压缩），其余 deflate
#  - 打包后回读校验：条目、行尾、大小
import os
import sys
import zipfile

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "macos")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "RustDesk-macOS-打包工具.zip")

INCLUDE = [
    ".gitattributes",
    "README-打包说明.txt",
    "使用说明.txt",
    "Install-RustDesk.command",
    "Fix-RustDesk-Server.command",
    "更新白名单.command",
    "rustdesk-1.5.5-aarch64.dmg",
    "rustdesk-1.5.5-x86_64.dmg",
    "rustdesk-1.1.9.dmg",
    "pkg/build_pkg.sh",
    "pkg/Distribution.xml",
    "pkg/Distribution-universal.xml",
    "pkg/welcome.html",
    "pkg/conclusion.html",
    "pkg/scripts/preinstall",
    "pkg/scripts/postinstall",
    "RustDesk安装.app/Contents/Info.plist",
    "RustDesk安装.app/Contents/MacOS/install",
]

LF_ONLY = {  # 这些条目写入 zip 前必须保证 LF
    "pkg/build_pkg.sh",
    "pkg/scripts/preinstall",
    "pkg/scripts/postinstall",
    "Install-RustDesk.command",
    "Fix-RustDesk-Server.command",
    "更新白名单.command",
    "RustDesk安装.app/Contents/MacOS/install",
    ".gitattributes",
    "pkg/Distribution.xml",
    "pkg/Distribution-universal.xml",
}

STORED_EXT = (".dmg",)

errors = []
entries = []
for rel in INCLUDE:
    path = os.path.join(SRC, rel.replace("/", os.sep))
    if not os.path.isfile(path):
        errors.append("缺少文件: " + rel)
        continue
    with open(path, "rb") as f:
        data = f.read()
    if rel in LF_ONLY:
        data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    entries.append((rel, data))

if errors:
    print("\n".join(errors))
    sys.exit(1)

if os.path.exists(OUT):
    os.remove(OUT)

with zipfile.ZipFile(OUT, "w") as z:
    for rel, data in entries:
        comp = zipfile.ZIP_STORED if rel.lower().endswith(STORED_EXT) else zipfile.ZIP_DEFLATED
        info = zipfile.ZipInfo(rel)
        info.compress_type = comp
        info.external_attr = (0o755 if rel in LF_ONLY and "/" in rel or rel.endswith((".sh", ".command")) else 0o644) << 16
        z.writestr(info, data)

# ---- 校验 ----
print("== 回读校验 ==")
ok = True
with zipfile.ZipFile(OUT) as z:
    names = z.namelist()
    for rel, data in entries:
        if rel not in names:
            print("缺失:", rel)
            ok = False
            continue
        zd = z.read(rel)
        if len(zd) != len(data):
            print("大小不符:", rel, len(zd), "!=", len(data))
            ok = False
        if rel in LF_ONLY and (b"\r" in zd):
            print("行尾不符(含CR):", rel)
            ok = False
    extra = [n for n in names if n not in dict.fromkeys(r for r, _ in entries)]
    if extra:
        print("多余条目:", extra)
        ok = False

    # 关键内容抽查
    sh = z.read("pkg/build_pkg.sh").decode("utf-8")
    for needle in ("preinstall", "build_universal", "RustDesk-macOS.pkg",
                   "rustdesk-1.1.9.dmg", "Component-old.pkg", "1.1.9"):
        if needle not in sh:
            print("build_pkg.sh 缺少关键内容:", needle)
            ok = False
    post = z.read("pkg/scripts/postinstall").decode("utf-8")
    for needle in ("111.228.54.106", "id-whitelist", "ILOoo4oixP0L93k4jEKFnXvMsI6K",
                   "RustDesk.toml", "OLD=", "v6", "SESSION_TYPES", "37465756", "315784129"):
        if needle not in post:
            print("postinstall 缺少关键内容:", needle)
            ok = False
    du = z.read("pkg/Distribution-universal.xml").decode("utf-8")
    for needle in ("detectArch", "detectOsVersion", "installationCheck",
                   "canSelectChoice", "hostArchitectures=\"x86_64,arm64\"",
                   "Component-arm.pkg", "Component-intel.pkg", "Component-old.pkg"):
        if needle not in du:
            print("Distribution-universal.xml 缺少关键内容:", needle)
            ok = False

size = os.path.getsize(OUT)
print("zip 大小: %.1f MB -> %s" % (size / 1048576, OUT))
print("校验结果:", "通过" if ok else "失败")
sys.exit(0 if ok else 1)
