#!/bin/bash
# 已安装 RustDesk 但未连自建服务器时，运行本脚本修复配置（无需重装 DMG）。
# 注意：本脚本会重建配置，本机 RustDesk ID 可能变化；
#       只想更新白名单（保留 ID）请改用同目录的 更新白名单.command。
set -u

echo "注意：本脚本会重建服务器配置，本机 RustDesk ID 可能变化。"
echo "如果只是要更新白名单（保留 ID），请改用 更新白名单.command。"
echo "3 秒后继续……"
sleep 3

HOST="111.228.54.106"
KEY="ILOoo4oixP0L93k4jEKFnXvMsI6K+9NL1AArESkb5bU="
ALLOW_IDS="500841411,217154298,242858664,365879337,34219835,342370931,117678878,341157559,313484663,489824325,247555552,76141631,61741074,13570484,134222114,448199152,37465756,315784129"

write_rustdesk_toml() {
  local dest="$1"
  mkdir -p "$(dirname "$dest")"
  cat > "$dest" <<EOF
rendezvous_server = '${HOST}:21116'
nat_type = 1
serial = 0

[options]
custom-rendezvous-server = '${HOST}'
relay-server = '${HOST}'
key = '${KEY}'
id-whitelist = '${ALLOW_IDS}'
allow-remote-config-modification = 'N'
EOF
}

# 打洞开关在 RustDesk_local.toml，画质默认在 RustDesk_default.toml
# 有则替换、无则插入到 [options] 表内；文件不存在则创建
upsert_toml_opt() {
  local file="$1" key="$2" val="$3"
  /bin/mkdir -p "$(/usr/bin/dirname "$file")"
  local line="${key} = '${val}'"
  if [ ! -f "$file" ]; then
    { echo '[options]'; echo "$line"; } > "$file"
    return 0
  fi
  local tmp="${file}.tmp.$$"
  /usr/bin/awk -v k="$key" -v l="$line" '
    {
      if ($0 ~ /^\[/) {
        if (inopt && !done) { print l; done=1 }
        inopt = ($0 == "[options]")
      }
      if (inopt && !done && $0 ~ ("^[[:space:]]*" k "[[:space:]]*=")) { print l; done=1; next }
      print
    }
    END {
      if (!done) {
        if (inopt) print l
        else { print "[options]"; print l }
      }
    }
  ' "$file" > "$tmp" && /bin/mv "$tmp" "$file"
}

USER_TOML="$HOME/Library/Preferences/com.carriez.RustDesk/RustDesk2.toml"
BIN="/Applications/RustDesk.app/Contents/MacOS/RustDesk"
[ -x "$BIN" ] || BIN="/Applications/RustDesk.app/Contents/MacOS/rustdesk"

if [ ! -x "$BIN" ]; then
  echo "未找到 RustDesk，请先运行 Install-RustDesk.command 安装。"
  read -r _
  exit 1
fi

echo "正在把 RustDesk 指向服务器 $HOST ……"
chmod u+w "$USER_TOML" >/dev/null 2>&1 || true
write_rustdesk_toml "$USER_TOML"

pkill -x RustDesk >/dev/null 2>&1 || true
pkill -f "/Applications/RustDesk.app" >/dev/null 2>&1 || true
sleep 1

"$BIN" --config "host=${HOST},key=${KEY},relay=${HOST}," >/tmp/rustdesk-fix-config.log 2>&1 &
sleep 3

write_rustdesk_toml "$USER_TOML"
PREF_DIR="$(dirname "$USER_TOML")"
upsert_toml_opt "$PREF_DIR/RustDesk_local.toml" enable-udp-punch Y
upsert_toml_opt "$PREF_DIR/RustDesk_local.toml" enable-ipv6-punch Y
upsert_toml_opt "$PREF_DIR/RustDesk_default.toml" image_quality low
upsert_toml_opt "$PREF_DIR/RustDesk_default.toml" view_style adaptive
chmod 444 "$USER_TOML" "$PREF_DIR/RustDesk_local.toml" "$PREF_DIR/RustDesk_default.toml" 2>/dev/null || chmod 444 "$USER_TOML"

osascript -e "do shell script \"
  mkdir -p /var/root/Library/Preferences/com.carriez.RustDesk
  cp -f '$USER_TOML' /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk2.toml
  cp -f '$PREF_DIR/RustDesk_local.toml' /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk_local.toml 2>/dev/null || true
  cp -f '$PREF_DIR/RustDesk_default.toml' /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk_default.toml 2>/dev/null || true
  chmod 444 /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk2.toml /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk_local.toml /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk_default.toml 2>/dev/null || true
  launchctl kickstart -k system/com.carriez.RustDesk_service 2>/dev/null || true
\" with administrator privileges" >/dev/null 2>&1 || echo "（未同步 root 配置：请手动输入密码，或稍后重新运行本脚本）"

open -a RustDesk >/dev/null 2>&1 || true
echo "完成。请在 RustDesk → 设置 → 网络 中确认 ID 服务器为 $HOST"
echo "按回车关闭。"
read -r _