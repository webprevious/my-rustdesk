#!/bin/bash
# 安装 RustDesk 并写入自建服务器（须运行本脚本，不要只拖 DMG）。
set -u

HOST="111.228.54.106"
KEY="ILOoo4oixP0L93k4jEKFnXvMsI6K+9NL1AArESkb5bU="
ALLOW_IDS="500841411,217154298,242858664,365879337,34219835,342370931,117678878,341157559,313484663,489824325,247555552,76141631,61741074,13570484,134222114,448199152,37465756,315784129"

say_err() {
  echo ""
  echo "安装没有完成：$1"
  echo "按回车关闭。"
  read -r _
  exit 1
}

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
  chmod 644 "$dest"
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

sync_server_config() {
  local user_toml="$HOME/Library/Preferences/com.carriez.RustDesk/RustDesk2.toml"
  local pref_dir="$HOME/Library/Preferences/com.carriez.RustDesk"
  write_rustdesk_toml "$user_toml"
  upsert_toml_opt "$pref_dir/RustDesk_local.toml" enable-udp-punch Y
  upsert_toml_opt "$pref_dir/RustDesk_local.toml" enable-ipv6-punch Y
  upsert_toml_opt "$pref_dir/RustDesk_default.toml" image_quality low
  upsert_toml_opt "$pref_dir/RustDesk_default.toml" view_style adaptive
  echo "已写入：$user_toml"
}

cd "$(dirname "$0")" || say_err "找不到安装脚本所在的文件夹。"
HERE="$(pwd)"

ver="$(sw_vers -productVersion)"
machine="$(uname -m)"
if [ "$machine" = "arm64" ]; then
  DMG="$HERE/rustdesk-1.5.5-aarch64.dmg"
  MIN="12.3"
  LABEL="Apple 芯片"
else
  DMG="$HERE/rustdesk-1.5.5-x86_64.dmg"
  MIN="10.14"
  LABEL="Intel"
fi

version_ge() {
  lowest="$(printf '%s\n%s\n' "$1" "$2" | sort -t. -k1,1n -k2,2n -k3,3n | head -n 1)"
  [ "$lowest" = "$2" ]
}

echo "正在安装 RustDesk（${LABEL}，系统 ${ver}）"
echo "服务器：$HOST"
echo ""
echo "重要：请运行本脚本安装。若只从 DMG 拖进“应用程序”，不会连到您的服务器。"

if ! version_ge "$ver" "$MIN"; then
  say_err "这台 Mac 是 ${ver}。${LABEL} 安装包需要 macOS $MIN 或更高版本。"
fi
if [ ! -f "$DMG" ]; then
  say_err "缺少 $(basename "$DMG")。请把压缩包里的文件放在同一个文件夹后再运行。"
fi

sync_server_config

MOUNT="$(mktemp -d /tmp/rustdesk-mnt.XXXXXX)"
cleanup() {
  hdiutil detach "$MOUNT" >/dev/null 2>&1 || true
  rm -rf "$MOUNT"
  rm -f /tmp/rustdesk-root-install.sh
}
trap cleanup EXIT

echo "正在打开安装镜像……"
hdiutil attach -nobrowse -readonly -mountpoint "$MOUNT" "$DMG" >/dev/null || say_err "无法打开安装镜像。"
APP="$(find "$MOUNT" -maxdepth 3 -name "RustDesk.app" -print -quit)"
if [ -z "$APP" ]; then
  say_err "安装镜像里没有 RustDesk.app。"
fi

USER_TOML="$HOME/Library/Preferences/com.carriez.RustDesk/RustDesk2.toml"
USER_ID="$(id -u)"

cat > /tmp/rustdesk-root-install.sh <<EOF
#!/bin/bash
set -e
pkill -f "/Applications/RustDesk.app/Contents/MacOS/RustDesk" >/dev/null 2>&1 || true
pkill -f "/Applications/RustDesk.app/Contents/MacOS/service" >/dev/null 2>&1 || true
sleep 1
rm -rf /Applications/RustDesk.app
ditto "$APP" /Applications/RustDesk.app
chown -R root:wheel /Applications/RustDesk.app
xattr -dr com.apple.quarantine /Applications/RustDesk.app >/dev/null 2>&1 || true

mkdir -p /var/root/Library/Preferences/com.carriez.RustDesk
cp -f "$USER_TOML" /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk2.toml
chown root:wheel /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk2.toml
chmod 444 /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk2.toml

cat > /Library/LaunchDaemons/com.carriez.RustDesk_service.plist <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.carriez.RustDesk_service</string>
    <key>AssociatedBundleIdentifiers</key>
    <string>com.carriez.rustdesk</string>
    <key>KeepAlive</key>
    <true/>
    <key>ThrottleInterval</key>
    <integer>1</integer>
    <key>ProgramArguments</key>
    <array>
        <string>/Applications/RustDesk.app/Contents/MacOS/service</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>WorkingDirectory</key>
    <string>/Applications/RustDesk.app/Contents/MacOS/</string>
    <key>StandardErrorPath</key>
    <string>/var/log/rustdesk_service.err</string>
    <key>StandardOutPath</key>
    <string>/var/log/rustdesk_service.out</string>
</dict>
</plist>
PLIST

cat > /Library/LaunchAgents/com.carriez.RustDesk_server.plist <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.carriez.RustDesk_server</string>
    <key>AssociatedBundleIdentifiers</key>
    <string>com.carriez.rustdesk</string>
    <key>LimitLoadToSessionType</key>
    <array>
        <string>LoginWindow</string>
        <string>Aqua</string>
    </array>
    <key>KeepAlive</key>
    <dict>
        <key>SuccessfulExit</key>
        <false/>
        <key>AfterInitialDemand</key>
        <false/>
    </dict>
    <key>ThrottleInterval</key>
    <integer>1</integer>
    <key>RunAtLoad</key>
    <true/>
    <key>ProgramArguments</key>
    <array>
        <string>/Applications/RustDesk.app/Contents/MacOS/RustDesk</string>
        <string>--server</string>
    </array>
    <key>WorkingDirectory</key>
    <string>/Applications/RustDesk.app/Contents/MacOS/</string>
    <key>ProcessType</key>
    <string>Interactive</string>
</dict>
</plist>
PLIST

chown root:wheel /Library/LaunchDaemons/com.carriez.RustDesk_service.plist /Library/LaunchAgents/com.carriez.RustDesk_server.plist
chmod 644 /Library/LaunchDaemons/com.carriez.RustDesk_service.plist /Library/LaunchAgents/com.carriez.RustDesk_server.plist

launchctl bootout system/com.carriez.RustDesk_service >/dev/null 2>&1 || true
launchctl bootstrap system /Library/LaunchDaemons/com.carriez.RustDesk_service.plist
launchctl enable system/com.carriez.RustDesk_service >/dev/null 2>&1 || true
launchctl kickstart -k system/com.carriez.RustDesk_service >/dev/null 2>&1 || true

launchctl bootout gui/${USER_ID}/com.carriez.RustDesk_server >/dev/null 2>&1 || true
launchctl bootstrap gui/${USER_ID} /Library/LaunchAgents/com.carriez.RustDesk_server.plist >/dev/null 2>&1 || true
launchctl bootout loginwindow/com.carriez.RustDesk_server >/dev/null 2>&1 || true
launchctl bootstrap loginwindow /Library/LaunchAgents/com.carriez.RustDesk_server.plist >/dev/null 2>&1 || true
EOF
chmod 700 /tmp/rustdesk-root-install.sh

echo "需要输入这台 Mac 的开机密码，用来安装到“应用程序”。"
if ! osascript -e 'do shell script "/bin/bash /tmp/rustdesk-root-install.sh" with administrator privileges'; then
  say_err "管理员安装步骤没有完成。如果刚才取消了密码，请重新运行；否则把窗口里的文字留存下来。"
fi

BIN="/Applications/RustDesk.app/Contents/MacOS/RustDesk"
if [ ! -x "$BIN" ]; then
  BIN="/Applications/RustDesk.app/Contents/MacOS/rustdesk"
fi
if [ ! -x "$BIN" ]; then
  say_err "程序已复制，但找不到可执行文件。"
fi

pkill -x RustDesk >/dev/null 2>&1 || true
pkill -f "/Applications/RustDesk.app" >/dev/null 2>&1 || true
sleep 1

sync_server_config
"$BIN" --config "host=${HOST},key=${KEY},relay=${HOST}," >/tmp/rustdesk-config.log 2>&1 &
CFG_PID=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do
  kill -0 "$CFG_PID" >/dev/null 2>&1 || break
  sleep 1
done

sync_server_config
chmod 444 "$USER_TOML"
osascript -e "do shell script \"cp -f '$USER_TOML' /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk2.toml && chmod 444 /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk2.toml && launchctl kickstart -k system/com.carriez.RustDesk_service\" with administrator privileges" >/dev/null 2>&1 || true

open /Applications/RustDesk.app >/dev/null 2>&1 || true

echo ""
if grep -q "$HOST" "$USER_TOML" 2>/dev/null; then
  echo "安装完成。服务器已设为 ${HOST}（配置已锁定，避免被改回官方服务器）。"
else
  echo "安装完成，但请打开 RustDesk → 设置 → 网络，确认 ID 服务器为 ${HOST}。"
fi
echo "请在“系统设置 → 隐私与安全性”中允许 RustDesk 的屏幕录制与辅助功能（见界面红色提示）。"
echo "若之前只安装过 DMG，请把本压缩包里的 Fix-RustDesk-Server.command 也运行一次。"
echo "这个窗口可以关闭。"
sleep 10
exit 0