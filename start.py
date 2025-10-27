#!/usr/bin/env python3
# -*- coding: utf8 -*-
"""
小米运动步数管理启动脚本
"""
import os
import sys
import subprocess
import webbrowser
import time
from threading import Timer

def check_dependencies():
    """检查依赖是否安装"""
    try:
        import flask
        import flask_cors
        import requests
        import pytz
        from Crypto.Cipher import AES
        print("✅ 所有依赖已安装")
        return True
    except ImportError as e:
        print(f"❌ 缺少依赖: {e}")
        print("请运行: pip install -r requirements.txt")
        return False

def start_backend():
    """启动后端服务"""
    print("🚀 启动后端服务...")
    try:
        # 设置环境变量
        os.environ['AES_KEY'] = 'mimotion_aes_key'  # 16位AES密钥
        os.environ['CONFIG'] = '{"USER":"","PWD":""}'  # 空配置，使用前端登录
        
        # 启动Flask应用
        subprocess.run([sys.executable, 'app.py'], check=True)
    except subprocess.CalledProcessError as e:
        print(f"❌ 后端启动失败: {e}")
        return False
    except KeyboardInterrupt:
        print("\n🛑 后端服务已停止")
        return True

def open_browser():
    """打开浏览器"""
    time.sleep(2)  # 等待服务启动
    webbrowser.open('http://localhost:5000')
    print("🌐 浏览器已打开")

def main():
    """主函数"""
    print("=" * 50)
    print("🏃 小米运动步数管理系统")
    print("=" * 50)
    
    # 检查依赖
    if not check_dependencies():
        return
    
    # 检查端口是否被占用
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    result = sock.connect_ex(('localhost', 5000))
    if result == 0:
        print("⚠️  端口5000已被占用，请先关闭其他服务")
        return
    sock.close()
    
    print("📋 使用说明:")
    print("1. 系统将自动启动后端服务")
    print("2. 浏览器会自动打开管理界面")
    print("3. 首次使用请先登录您的小米运动账号")
    print("4. 添加需要管理的账号信息")
    print("5. 设置目标步数并执行")
    print("=" * 50)
    
    # 启动浏览器
    Timer(1.0, open_browser).start()
    
    # 启动后端
    start_backend()

if __name__ == "__main__":
    main()
