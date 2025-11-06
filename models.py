# -*- coding: utf8 -*-
"""
数据库模型定义
"""
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
import json

db = SQLAlchemy()

# 时区设置
UTC = timezone.utc
BEIJING_TZ = ZoneInfo("Asia/Shanghai")


def now_utc():
    """返回UTC时间（timezone-aware）"""
    return datetime.now(tz=UTC)


def to_beijing(dt: Optional[datetime]):
    """将时间转换为北京时间并返回ISO字符串"""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(BEIJING_TZ).isoformat()

class User(db.Model):
    """系统用户表"""
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(120), unique=True)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime(timezone=True), default=now_utc)
    last_login = db.Column(db.DateTime(timezone=True))
    
    # 关联关系
    accounts = db.relationship('MiAccount', backref='user', lazy=True, cascade='all, delete-orphan')
    tasks = db.relationship('ScheduledTask', backref='user', lazy=True, cascade='all, delete-orphan')
    logs = db.relationship('ExecutionLog', backref='user', lazy=True, cascade='all, delete-orphan')
    
    def set_password(self, password):
        """设置密码"""
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        """验证密码"""
        return check_password_hash(self.password_hash, password)
    
    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'is_active': self.is_active,
            'created_at': to_beijing(self.created_at),
            'last_login': to_beijing(self.last_login)
        }

class MiAccount(db.Model):
    """小米运动账号表"""
    __tablename__ = 'mi_accounts'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    username = db.Column(db.String(100), nullable=False)
    password = db.Column(db.String(255), nullable=False)  # 加密存储
    nickname = db.Column(db.String(100))
    is_active = db.Column(db.Boolean, default=True)
    last_sync = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=now_utc)
    
    # 关联关系
    logs = db.relationship('ExecutionLog', backref='mi_account', lazy=True, cascade='all, delete-orphan')
    
    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'nickname': self.nickname,
            'is_active': self.is_active,
            'last_sync': to_beijing(self.last_sync),
            'created_at': to_beijing(self.created_at)
        }

class ScheduledTask(db.Model):
    """定时任务表"""
    __tablename__ = 'scheduled_tasks'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    cron_expression = db.Column(db.String(100), nullable=False)  # 如: "0 9 * * *" 表示每天9点
    steps = db.Column(db.Integer, nullable=False)  # 基础步数或固定步数
    increment_type = db.Column(db.String(20), default='fixed')  # 'fixed' 或 'random'
    min_increment = db.Column(db.Integer, default=500)  # 最小增长步数
    max_increment = db.Column(db.Integer, default=1000)  # 最大增长步数
    last_steps = db.Column(db.Integer)  # 上次执行的步数
    account_ids = db.Column(db.Text)  # JSON格式，存储选中的账号ID列表
    account_interval = db.Column(db.Integer, default=10)  # 多账号间隔时间（秒）
    is_active = db.Column(db.Boolean, default=True)
    last_run = db.Column(db.DateTime(timezone=True))
    next_run = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=now_utc)

    # 关联关系
    logs = db.relationship('ExecutionLog', backref='scheduled_task', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'cron_expression': self.cron_expression,
            'steps': self.steps,
            'increment_type': self.increment_type,
            'min_increment': self.min_increment,
            'max_increment': self.max_increment,
            'last_steps': self.last_steps,
            'account_ids': json.loads(self.account_ids) if self.account_ids else [],
            'account_interval': self.account_interval,
            'is_active': self.is_active,
            'last_run': to_beijing(self.last_run),
            'next_run': to_beijing(self.next_run),
            'created_at': to_beijing(self.created_at)
        }

class ExecutionLog(db.Model):
    """执行日志表"""
    __tablename__ = 'execution_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    mi_account_id = db.Column(db.Integer, db.ForeignKey('mi_accounts.id'))
    scheduled_task_id = db.Column(db.Integer, db.ForeignKey('scheduled_tasks.id'))
    execution_type = db.Column(db.String(20), nullable=False)  # 'manual', 'scheduled'
    steps = db.Column(db.Integer)
    status = db.Column(db.String(20), nullable=False)  # 'success', 'failed', 'running'
    message = db.Column(db.Text)
    execution_time = db.Column(db.Float)  # 执行耗时（秒）
    created_at = db.Column(db.DateTime(timezone=True), default=now_utc)
    
    def to_dict(self):
        account_info = None
        if self.mi_account:
            account_info = {
                'id': self.mi_account.id,
                'username': self.mi_account.username,
                'nickname': self.mi_account.nickname,
                'is_active': self.mi_account.is_active
            }

        task_info = None
        if self.scheduled_task:
            task_info = {
                'id': self.scheduled_task.id,
                'name': self.scheduled_task.name
            }

        return {
            'id': self.id,
            'mi_account_id': self.mi_account_id,
            'scheduled_task_id': self.scheduled_task_id,
            'execution_type': self.execution_type,
            'steps': self.steps,
            'status': self.status,
            'message': self.message,
            'execution_time': self.execution_time,
            'created_at': to_beijing(self.created_at),
            'account': account_info,
            'task': task_info
        }

class SystemConfig(db.Model):
    """系统配置表"""
    __tablename__ = 'system_config'
    
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.Text)
    description = db.Column(db.String(255))
    created_at = db.Column(db.DateTime(timezone=True), default=now_utc)
    updated_at = db.Column(db.DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    
    def to_dict(self):
        return {
            'id': self.id,
            'key': self.key,
            'value': self.value,
            'description': self.description,
            'created_at': to_beijing(self.created_at),
            'updated_at': to_beijing(self.updated_at)
        }


class ProxyPool(db.Model):
    """代理池表 - 存储从zdaye.com获取的代理IP"""
    __tablename__ = 'proxy_pool'
    
    id = db.Column(db.Integer, primary_key=True)
    ip = db.Column(db.String(15), nullable=False, index=True)
    port = db.Column(db.Integer, nullable=False)
    protocol = db.Column(db.String(20), default='http')  # http, https, socks4, socks5
    status = db.Column(db.String(20), default='unknown')  # unknown, available, unavailable
    last_check_time = db.Column(db.DateTime(timezone=True))
    test_count = db.Column(db.Integer, default=0)  # 测试次数
    success_count = db.Column(db.Integer, default=0)  # 成功次数
    success_rate = db.Column(db.Float, default=0.0)  # 成功率
    response_time = db.Column(db.Integer)  # 响应时间（毫秒）
    created_at = db.Column(db.DateTime(timezone=True), default=now_utc, index=True)
    updated_at = db.Column(db.DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    
    # 添加唯一约束
    __table_args__ = (
        db.UniqueConstraint('ip', 'port', name='uq_ip_port'),
    )
    
    def to_dict(self):
        return {
            'id': self.id,
            'ip': self.ip,
            'port': self.port,
            'protocol': self.protocol,
            'status': self.status,
            'last_check_time': to_beijing(self.last_check_time),
            'test_count': self.test_count,
            'success_count': self.success_count,
            'success_rate': self.success_rate,
            'response_time': self.response_time,
            'created_at': to_beijing(self.created_at),
            'updated_at': to_beijing(self.updated_at)
        }
    
    @property
    def proxy_url(self):
        """返回代理URL格式"""
        return f"http://{self.ip}:{self.port}"
    
    def is_available(self):
        """判断代理是否可用"""
        return self.status == 'available'
