@echo off
chcp 65001 >nul
title B站批量收藏 - 一键运行
cd /d "%~dp0"

echo ============================================================
echo  B站批量收藏工具（一键自动）
echo ============================================================
echo.
echo  使用前：把视频列表 txt 放到上一级目录，和「双击这里开始.py」放在一起。
echo  每行一个：av81604818 / 81604818 / BV1xx411c7mD / B站视频链接
echo  首次运行会显示二维码，用手机 B 站 App 扫码并点「确认登录」
echo  之后自动完成：扫描列表 -^> 登录 -^> 探测通道 -^> 批量收藏
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 未找到 Python，请安装 Python 3.8+ 并勾选 "Add Python to PATH"
  echo        下载: https://www.python.org/downloads/
  pause
  exit /b 1
)

python -m pip install -q requests qrcode pillow
if errorlevel 1 echo [提示] 依赖安装可能失败，如脚本报错请手动执行: pip install requests qrcode pillow

echo.
python "%~dp0bili_batch_fav.py" auto %*
echo.
pause
