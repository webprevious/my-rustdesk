#!/bin/bash
# 在 Mac 上运行：默认生成一个 RustDesk-macOS.pkg（自动识别芯片与系统版本：
# Apple 芯片 + 12.3 及以上装 1.5.5 aarch64，Apple 芯片 + 低于 12.3 装 1.5.5 x86_64；
# Intel + 11.0 及以上装 1.5.5 x86_64，Intel + 10.14/10.15 装 1.1.9；识别异常时可手动勾选）
# 用法：./build_pkg.sh [all|universal|apple|intel]
set -euo pipefail

cd "$(dirname "$0")"
PKG_DIR="$(pwd)"
MACOS_DIR="$(cd .. && pwd)"
RD_VER="${RUSTDESK_VERSION:-1.5.5}"
RD_LEGACY_VER="${RUSTDESK_LEGACY_MAC_VERSION:-1.1.9}"
if [ -n "${OUTPUT_DIR:-}" ]; then
  mkdir -p "$OUTPUT_DIR"
elif [ -f "$MACOS_DIR/rustdesk-${RD_VER}-aarch64.dmg" ] || [ -f "$MACOS_DIR/rustdesk-${RD_VER}-x86_64.dmg" ]; then
  OUTPUT_DIR="$MACOS_DIR"
else
  OUTPUT_DIR="$(cd ../.. && pwd)"
fi

extract_app_from_dmg() {
  local dmg_src="$1"
  local dest_app="$2"
  local mount
  mount="$(mktemp -d /tmp/rustdesk-build-mnt.XXXXXX)"
  local app=""
  hdiutil attach -nobrowse -readonly -noverify -mountpoint "$mount" "$dmg_src" </dev/null >/dev/null
  app="$(find "$mount" -maxdepth 3 -name 'RustDesk.app' -print -quit)"
  if [ -z "$app" ]; then
    hdiutil detach "$mount" -force >/dev/null 2>&1 || true
    rm -rf "$mount"
    echo "DMG 内未找到 RustDesk.app: $dmg_src" >&2
    return 1
  fi
  rm -rf "$dest_app"
  mkdir -p "$(dirname "$dest_app")"
  ditto "$app" "$dest_app"
  hdiutil detach "$mount" -force >/dev/null 2>&1 || true
  rm -rf "$mount"
}

prepare_scripts() {
  local dest="$1"
  mkdir -p "$dest"
  local s
  for s in preinstall postinstall; do
    cp "scripts/$s" "$dest/$s"
    tr -d '\r' <"$dest/$s" >"$dest/$s.tmp" \
      && mv "$dest/$s.tmp" "$dest/$s"
    chmod 755 "$dest/$s"
    if [ ! -x "$dest/$s" ]; then
      echo "错误：$s 没有可执行权限" >&2
      exit 1
    fi
  done
  if grep -qE '^[[:space:]]*hdiutil[[:space:]]+attach' "$dest/postinstall"; then
    echo "错误：postinstall 仍在安装阶段挂 DMG，请更新 scripts/postinstall（v4）" >&2
    exit 1
  fi
}

build_component() {
  local dmg_name="$1"
  local pkg_id="$2"
  local pkg_ver="$3"
  local out_pkg="$4"

  local dmg_src="$MACOS_DIR/$dmg_name"
  if [ ! -f "$dmg_src" ]; then
    echo "缺少 $dmg_src" >&2
    exit 1
  fi

  local stage
  stage="$(mktemp -d)"
  mkdir -p "$stage/payload/Applications"
  mkdir -p "$stage/scripts"

  echo "从 DMG 解出 RustDesk.app（${dmg_name}）…"
  extract_app_from_dmg "$dmg_src" "$stage/payload/Applications/RustDesk.app"
  prepare_scripts "$stage/scripts"

  cat >"$stage/components.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<array>
  <dict>
    <key>BundleHasStrictIdentifier</key>
    <true/>
    <key>BundleIsRelocatable</key>
    <false/>
    <key>BundleIsVersionChecked</key>
    <false/>
    <key>BundleOverwriteAction</key>
    <string>upgrade</string>
    <key>RootRelativeBundlePath</key>
    <string>RustDesk.app</string>
  </dict>
</array>
</plist>
PLIST

  mkdir -p "$(dirname "$out_pkg")"
  pkgbuild \
    --root "$stage/payload/Applications" \
    --component-plist "$stage/components.plist" \
    --install-location /Applications \
    --scripts "$stage/scripts" \
    --identifier "$pkg_id" \
    --version "$pkg_ver" \
    "$out_pkg"

  rm -rf "$stage"
}

build_single() {
  local dmg_name="$1"
  local pkg_id="$2"
  local host_arch="$3"
  local out_name="$4"

  local stage
  stage="$(mktemp -d)"
  mkdir -p "$stage/dist"
  build_component "$dmg_name" "$pkg_id" "$RD_VER" "$stage/dist/Component.pkg"

  sed -e "s/PKG_ID_PLACEHOLDER/$pkg_id/g" -e "s/ARCH_PLACEHOLDER/$host_arch/g" \
    Distribution.xml >"$stage/dist/Distribution.xml"
  tr -d '\r' <"$stage/dist/Distribution.xml" >"$stage/dist/Distribution.xml.tmp" \
    && mv "$stage/dist/Distribution.xml.tmp" "$stage/dist/Distribution.xml"
  cp welcome.html conclusion.html "$stage/dist/"

  productbuild \
    --distribution "$stage/dist/Distribution.xml" \
    --package-path "$stage/dist" \
    "$OUTPUT_DIR/$out_name"

  rm -rf "$stage"
  echo "已生成：$OUTPUT_DIR/$out_name"
}

build_universal() {
  local stage
  stage="$(mktemp -d)"
  mkdir -p "$stage/dist"

  if [ ! -f "$MACOS_DIR/rustdesk-${RD_LEGACY_VER}.dmg" ]; then
    echo "缺少 $MACOS_DIR/rustdesk-${RD_LEGACY_VER}.dmg（10.14/10.15 老系统用）" >&2
    exit 1
  fi

  build_component "rustdesk-${RD_VER}-aarch64.dmg" com.rustdesk.custom.arm "$RD_VER" "$stage/dist/Component-arm.pkg"
  build_component "rustdesk-${RD_VER}-x86_64.dmg" com.rustdesk.custom.intel "$RD_VER" "$stage/dist/Component-intel.pkg"
  build_component "rustdesk-${RD_LEGACY_VER}.dmg" com.rustdesk.custom.old "$RD_LEGACY_VER" "$stage/dist/Component-old.pkg"

  tr -d '\r' <Distribution-universal.xml >"$stage/dist/Distribution.xml"
  cp welcome.html conclusion.html "$stage/dist/"
  tr -d '\r' <"$stage/dist/welcome.html" >"$stage/dist/welcome.html.tmp" \
    && mv "$stage/dist/welcome.html.tmp" "$stage/dist/welcome.html"
  tr -d '\r' <"$stage/dist/conclusion.html" >"$stage/dist/conclusion.html.tmp" \
    && mv "$stage/dist/conclusion.html.tmp" "$stage/dist/conclusion.html"

  productbuild \
    --distribution "$stage/dist/Distribution.xml" \
    --package-path "$stage/dist" \
    "$OUTPUT_DIR/RustDesk-macOS.pkg"

  rm -rf "$stage"
  echo "已生成：$OUTPUT_DIR/RustDesk-macOS.pkg"
}

case "${1:-all}" in
  apple)
    build_single "rustdesk-${RD_VER}-aarch64.dmg" com.rustdesk.custom.arm arm64 RustDesk-macOS-Apple.pkg
    ;;
  intel)
    build_single "rustdesk-${RD_VER}-x86_64.dmg" com.rustdesk.custom.intel x86_64 RustDesk-macOS-Intel.pkg
    ;;
  all|universal)
    build_universal
    ;;
  *)
    echo "用法: $0 all|universal|apple|intel"
    echo "  all / universal  生成一个自动识别芯片的 RustDesk-macOS.pkg"
    echo "  apple / intel    仍可单独打拆分包"
    exit 1
    ;;
esac
