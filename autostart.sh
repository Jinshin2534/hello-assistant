#!/bin/sh
# ヘッドホンがつながっている間だけアシスタントを動かす見張り役を、ログイン時に常駐させる。
#   ./autostart.sh install    入れる（すぐ動き始める）
#   ./autostart.sh uninstall  外す
#   ./autostart.sh status     いまの様子
set -e
cd "$(dirname "$0")"
ROOT="$(pwd)"
LABEL=local.hello-assistant.watch
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

case "$1" in
install)
  uv sync --quiet
  (cd tts_qwen && uv sync --quiet)
  mkdir -p data "$HOME/Library/LaunchAgents"
  cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array>
    <string>$ROOT/.venv/bin/python</string><string>-m</string><string>assistant.watch</string>
  </array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>EnvironmentVariables</key><dict>
    <key>PATH</key><string>$(dirname "$(command -v uv)"):$(dirname "$(command -v claude)"):/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>LANG</key><string>ja_JP.UTF-8</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$ROOT/data/watch.log</string>
  <key>StandardErrorPath</key><string>$ROOT/data/watch.log</string>
</dict></plist>
PL
  launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
  launchctl bootstrap "$DOMAIN" "$PLIST"
  echo "入れました。ヘッドホンをつなぐと起動します（記録: data/watch.log, data/assistant.log）"
  ;;
uninstall)
  launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "外しました"
  ;;
status)
  if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then echo "見張り: 動いている"; else echo "見張り: 入っていない"; fi
  tail -n 5 data/watch.log 2>/dev/null || true
  ;;
*)
  echo "使い方: $0 install | uninstall | status"; exit 1
  ;;
esac
