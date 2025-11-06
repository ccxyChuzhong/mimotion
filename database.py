# -*- coding: utf8 -*-
"""
数据库管理工具
"""
import os
from datetime import datetime, timedelta, timezone
from flask import Flask
from models import db, User, MiAccount, ScheduledTask, ExecutionLog, SystemConfig, now_utc
from werkzeug.security import generate_password_hash
import json
import sqlite3

def create_app():
    """创建Flask应用并初始化数据库"""
    app = Flask(__name__)
    
    # 数据库配置
    basedir = os.path.abspath(os.path.dirname(__file__))
    app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{os.path.join(basedir, "mimotion.db")}'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['SECRET_KEY'] = 'mimotion_secret_key_2024'
    
    # 初始化数据库
    db.init_app(app)
    
    with app.app_context():
        # 创建所有表
        db.create_all()
        
        # 执行数据库迁移
        migrate_database_if_needed()
        
        # 初始化系统配置
        init_system_config()
        
        # 创建默认管理员用户
        create_default_admin()
    
    return app

def migrate_database_if_needed():
    """检查并执行必要的数据库迁移"""
    try:
        basedir = os.path.abspath(os.path.dirname(__file__))
        db_path = os.path.join(basedir, "mimotion.db")
        
        if not os.path.exists(db_path):
            return  # 新数据库，不需要迁移
        
        # 连接到SQLite数据库
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # 检查 scheduled_tasks 表是否存在
        cursor.execute("""
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name='scheduled_tasks'
        """)
        
        if cursor.fetchone():
            # 表存在，检查是否需要添加 account_interval 列
            cursor.execute("PRAGMA table_info(scheduled_tasks)")
            columns = {col[1] for col in cursor.fetchall()}
            
            if 'account_interval' not in columns:
                print("[数据库迁移] 添加 account_interval 列到 scheduled_tasks 表...")
                cursor.execute("""
                    ALTER TABLE scheduled_tasks 
                    ADD COLUMN account_interval INTEGER DEFAULT 10
                """)
                conn.commit()
                print("[数据库迁移] ✓ account_interval 列已添加")
        
        conn.close()
    
    except Exception as e:
        print(f"[数据库迁移] 警告: {e}")
        # 不中断程序执行



def init_system_config():
    """初始化系统配置"""
    configs = [
        {'key': 'aes_key', 'value': 'mimotion_aes_key', 'description': 'AES加密密钥'},
        {'key': 'max_accounts_per_user', 'value': '10', 'description': '每个用户最大账号数量'},
        {'key': 'max_tasks_per_user', 'value': '20', 'description': '每个用户最大任务数量'},
        {'key': 'log_retention_days', 'value': '30', 'description': '日志保留天数'},
        {'key': 'default_steps_min', 'value': '1000', 'description': '默认最小步数'},
        {'key': 'default_steps_max', 'value': '50000', 'description': '默认最大步数'},
    ]
    
    for config_data in configs:
        existing = SystemConfig.query.filter_by(key=config_data['key']).first()
        if not existing:
            config = SystemConfig(**config_data)
            db.session.add(config)
    
    db.session.commit()

def create_default_admin():
    """创建默认管理员用户"""
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        admin = User(
            username='admin',
            email='admin@mimotion.com',
            is_active=True
        )
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()
        print("默认管理员用户已创建: admin/admin123")

def get_system_config(key, default_value=None):
    """获取系统配置"""
    config = SystemConfig.query.filter_by(key=key).first()
    return config.value if config else default_value

def set_system_config(key, value, description=None):
    """设置系统配置"""
    config = SystemConfig.query.filter_by(key=key).first()
    if config:
        config.value = value
        if description:
            config.description = description
        config.updated_at = now_utc()
    else:
        config = SystemConfig(key=key, value=value, description=description)
        db.session.add(config)
    
    db.session.commit()
    return config

def cleanup_old_logs():
    """清理过期日志"""
    retention_days = int(get_system_config('log_retention_days', '30'))
    cutoff_date = now_utc() - timedelta(days=retention_days)
    
    old_logs = ExecutionLog.query.filter(ExecutionLog.created_at < cutoff_date).all()
    for log in old_logs:
        db.session.delete(log)
    
    db.session.commit()
    return len(old_logs)

def get_user_stats(user_id):
    """获取用户统计信息"""
    user = User.query.get(user_id)
    if not user:
        return None
    
    stats = {
        'total_accounts': MiAccount.query.filter_by(user_id=user_id).count(),
        'active_accounts': MiAccount.query.filter_by(user_id=user_id, is_active=True).count(),
        'total_tasks': ScheduledTask.query.filter_by(user_id=user_id).count(),
        'active_tasks': ScheduledTask.query.filter_by(user_id=user_id, is_active=True).count(),
        'total_logs': ExecutionLog.query.filter_by(user_id=user_id).count(),
        'success_logs': ExecutionLog.query.filter_by(user_id=user_id, status='success').count(),
        'failed_logs': ExecutionLog.query.filter_by(user_id=user_id, status='failed').count(),
    }
    
    # 最近7天的执行统计
    week_ago = now_utc() - timedelta(days=7)
    recent_logs = ExecutionLog.query.filter(
        ExecutionLog.user_id == user_id,
        ExecutionLog.created_at >= week_ago
    ).all()
    
    stats['recent_executions'] = len(recent_logs)
    stats['recent_success'] = len([log for log in recent_logs if log.status == 'success'])
    
    return stats

if __name__ == '__main__':
    app = create_app()
    print("数据库初始化完成")
    print("数据库文件位置:", os.path.join(os.path.dirname(__file__), "mimotion.db"))
