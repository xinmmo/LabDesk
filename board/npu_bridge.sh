#!/bin/sh
# 把 RKNPU debugfs 的实时负载写到 /run，供 LabDesk 用户态读取。
# rknpu_ondemand 的 devfreq load 会恒为 100%，不能作为真实占用率。
while true; do
    if [ -r /sys/kernel/debug/rknpu/load ]; then
        if cat /sys/kernel/debug/rknpu/load > /run/labdesk-npu-load.tmp 2>/dev/null; then
            chmod 644 /run/labdesk-npu-load.tmp
            mv -f /run/labdesk-npu-load.tmp /run/labdesk-npu-load
        fi
    fi
    sleep 1
done
