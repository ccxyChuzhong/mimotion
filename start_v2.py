#!/usr/bin/env python3
# -*- coding: utf8 -*-
"""
小米运动步数管理系统 v2.0 启动脚本
包含数据库、用户管理、定时任务、日志等功能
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
        import flask_sqlalchemy
        import requests
        import pytz
        from Crypto.Cipher import AES
        import schedule
        print("✅ 所有依赖已安装")
        return True
    except ImportError as e:
        print(f"❌ 缺少依赖: {e}")
        print("请运行: pip install -r requirements.txt")
        return False

def init_database():
    """初始化数据库"""
    try:
        from database import create_app
        app = create_app()
        print("✅ 数据库初始化完成")
        return True
    except Exception as e:
        print(f"❌ 数据库初始化失败: {e}")
        return False

def start_backend():
    """启动后端服务"""
    print("🚀 启动后端服务...")
    try:
        # 启动Flask应用
        subprocess.run([sys.executable, 'app_v2.py'], check=True)
    except subprocess.CalledProcessError as e:
        print(f"❌ 后端启动失败: {e}")
        return False
    except KeyboardInterrupt:
        print("\n🛑 后端服务已停止")
        return True

def open_browser():
    """打开浏览器"""
    time.sleep(3)  # 等待服务启动
    webbrowser.open('http://localhost:5000')
    print("🌐 浏览器已打开")

def main():
    """主函数"""
    print("=" * 60)
    print("🏃 小米运动步数管理系统 v2.0")
    print("=" * 60)
    
    # 检查依赖
    if not check_dependencies():
        return
    
    # 初始化数据库
    if not init_database():
        return
    
    print("\n📋 新功能特性:")
    print("✅ 用户注册登录系统")
    print("✅ SQLite数据库存储")
    print("✅ 账号管理（增删改查）")
    print("✅ 定时任务管理")
    print("✅ 执行日志记录")
    print("✅ 统计信息展示")
    print("✅ 现代化Web界面")
    
    print("\n🎯 使用流程:")
    print("1. 系统将自动启动后端服务")
    print("2. 浏览器会自动打开管理界面")
    print("3. 首次使用请先注册账号")
    print("4. 登录后添加小米运动账号")
    print("5. 设置定时任务或手动执行")
    print("6. 查看执行日志和统计信息")
    
    print("\n🔧 默认管理员账号:")
    print("用户名: admin")
    print("密码: admin123")
    
    print("=" * 60)
    
    # 启动浏览器
    Timer(2.0, open_browser).start()
    
    # 启动后端
    start_backend()

if __name__ == "__main__":
    main()
