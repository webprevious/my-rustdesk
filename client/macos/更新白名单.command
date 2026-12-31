#!/bin/bash
# 更新 RustDesk id-whitelist（只改这一行，保留本机 ID 与密码；1.5.5 与 1.1.9 通用）
# 双击运行（如被拦：右键 → 打开）
IDS="500841411,217154298,242858664,365879337,34219835,342370931,117678878,341157559,313484663,489824325,247555552,76141631,61741074,13570484,134222114,448199152,37465756,315784129"
LINE="id-whitelist = '$IDS'"

update_file() {
  local f="$1"
  [ -f "$f" ] || return 1
  chmod u+w "$f" 2>/dev/null || true
  if grep -q '^id-whitelist' "$f"; then
    sed -i '' "s|^id-whitelist.*|$LINE|" "$f"
  elif grep -q '^\[options\]' "$f"; then
    sed -i '' "/^\[options\]/a\\
$LINE" "$f"
  else
    printf '\n[options]\n%s\n' "$LINE" >> "$f"
  fi
  chmod 444 "$f" 2>/dev/null || true
  return 0
}

PREF_DIR="$HOME/Library/Preferences/com.carriez.RustDesk"
USER2="$PREF_DIR/RustDesk2.toml"
USER1="$PREF_DIR/RustDesk.toml"

if [ ! -f "$USER2" ] && [ ! -f "$USER1" ]; then
  echo "未找到 RustDesk 配置，请先安装并打开一次 RustDesk。"
  read -r _
  exit 1
fi

update_file "$USER2"
update_file "$USER1"
echo "已更新本机配置（ID 不变）。"

echo "需要输入开机密码，把配置同步给后台服务并重启服务。"
sudo mkdir -p /var/root/Library/Preferences/com.carriez.RustDesk
if [ -f "$USER2" ]; then
  sudo cp -f "$USER2" /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk2.toml
  sudo chmod 444 /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk2.toml
fi
if [ -f "$USER1" ]; then
  sudo cp -f "$USER1" /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk.toml 2>/dev/null || true
  sudo chmod 444 /var/root/Library/Preferences/com.carriez.RustDesk/RustDesk.toml 2>/dev/null || true
fi

sudo launchctl kickstart -k system/com.carriez.RustDesk_service 2>/dev/null || true
pkill -f "/Applications/RustDesk.app" 2>/dev/null || true
sleep 1
open /Applications/RustDesk.app 2>/dev/null || true

echo "完成：白名单已更新（本机 ID 不变）。"
read -r _
