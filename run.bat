@echo off
echo 🚀 启动小米运动步数管理系统...
echo.

REM 设置环境变量
set AES_KEY=mimotion_aes_key
set CONFIG={"USER":"","PWD":""}

echo ✅ 环境变量已设置
echo ✅ AES加密功能已启用
echo.

REM 启动Flask应用
python app.py

pause
