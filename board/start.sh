#!/bin/sh
# 从安装目录运行 LabDesk 的 PyQt5 界面和后台服务。
# 日志追加到 data/desk.log，便于排查启动失败原因。
set -eu
cd "$(dirname "$0")"
umask 077
mkdir -p data
attempt=0
while :; do
    if [ -f data/desk.log ] && [ "$(wc -c <data/desk.log)" -gt 5242880 ]; then
        mv -f data/desk.log data/desk.log.1
    fi
    started=$(date +%s)
    /usr/bin/python3 -u desk.py >>data/desk.log 2>&1 && exit 0 || status=$?
    case "$status" in 129|130|143) exit "$status";; esac
    if [ $(( $(date +%s) - started )) -gt 300 ]; then attempt=0; fi
    attempt=$((attempt+1))
    echo "exit=$status restart=$attempt" >>data/desk.log
    if [ "$attempt" -gt 3 ]; then exit "$status"; fi
    sleep $((2 * attempt))
done
