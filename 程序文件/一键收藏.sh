#!/usr/bin/env bash
cd "$(dirname "$0")" || exit 1
echo "============================================================"
echo " B站批量收藏工具（一键自动）"
echo "============================================================"
echo " 使用前：把视频列表 txt 放到本文件夹（每行一个 av 号 / BV 号）"
echo " 首次运行会显示二维码，用手机 B 站 App 扫码并点确认"
echo ""
python3 -c "import requests, qrcode, PIL" 2>/dev/null || {
  echo "正在安装依赖 ..."
  python3 -m pip install --user -q requests qrcode pillow || true
}
python3 bili_batch_fav.py auto "$@"
