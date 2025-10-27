# -*- coding: utf8 -*-
"""
小米运动步数管理系统 v2.0 - 完整版
包含数据库、用户管理、定时任务、日志等功能
"""
from flask import Flask, request, jsonify, render_template_string
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import json
import os
import uuid
import traceback
from functools import wraps

# 导入自定义模块
from database import create_app, get_system_config, get_user_stats
from models import db, User, MiAccount, ScheduledTask, ExecutionLog, SystemConfig
from scheduler import create_scheduler
from main import MiMotionRunner, get_beijing_time, get_time

# 创建Flask应用
app = create_app()
CORS(app)

# 创建调度器
scheduler = create_scheduler(app)

def login_required(f):
    """登录验证装饰器"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user_id = request.headers.get('X-User-ID')
        if not user_id:
            return jsonify({'success': False, 'message': '请先登录'}), 401
        return f(*args, **kwargs)
    return decorated_function

def get_current_user():
    """获取当前用户"""
    user_id = request.headers.get('X-User-ID')
    if user_id:
        return User.query.get(int(user_id))
    return None

# ==================== 用户认证相关 ====================

@app.route('/api/auth/register', methods=['POST'])
def register():
    """用户注册"""
    try:
        data = request.get_json()
        username = data.get('username', '').strip()
        password = data.get('password', '').strip()
        email = data.get('email', '').strip()
        
        if not username or not password:
            return jsonify({'success': False, 'message': '用户名和密码不能为空'}), 400
        
        # 检查用户名是否已存在
        if User.query.filter_by(username=username).first():
            return jsonify({'success': False, 'message': '用户名已存在'}), 400
        
        # 检查邮箱是否已存在
        if email and User.query.filter_by(email=email).first():
            return jsonify({'success': False, 'message': '邮箱已存在'}), 400
        
        # 创建用户
        user = User(username=username, email=email, is_active=True)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '注册成功',
            'user': user.to_dict()
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'注册异常: {str(e)}'}), 500

@app.route('/api/auth/login', methods=['POST'])
def login():
    """用户登录"""
    try:
        data = request.get_json()
        username = data.get('username', '').strip()
        password = data.get('password', '').strip()
        
        if not username or not password:
            return jsonify({'success': False, 'message': '用户名和密码不能为空'}), 400
        
        # 查找用户
        user = User.query.filter_by(username=username).first()
        if not user or not user.check_password(password):
            return jsonify({'success': False, 'message': '用户名或密码错误'}), 401
        
        if not user.is_active:
            return jsonify({'success': False, 'message': '账户已被禁用'}), 401
        
        # 更新最后登录时间
        user.last_login = datetime.utcnow()
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '登录成功',
            'user': user.to_dict()
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'登录异常: {str(e)}'}), 500

@app.route('/api/auth/logout', methods=['POST'])
@login_required
def logout():
    """用户登出"""
    return jsonify({'success': True, 'message': '登出成功'})

# ==================== 账号管理相关 ====================

@app.route('/api/accounts', methods=['GET'])
@login_required
def get_accounts():
    """获取用户的所有账号"""
    try:
        user = get_current_user()
        accounts = MiAccount.query.filter_by(user_id=user.id).all()
        
        return jsonify({
            'success': True,
            'accounts': [account.to_dict() for account in accounts]
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'获取账号列表异常: {str(e)}'}), 500

@app.route('/api/accounts', methods=['POST'])
@login_required
def add_account():
    """添加小米运动账号"""
    try:
        user = get_current_user()
        data = request.get_json()
        
        username = data.get('username', '').strip()
        password = data.get('password', '').strip()
        nickname = data.get('nickname', '').strip()
        
        if not username or not password:
            return jsonify({'success': False, 'message': '用户名和密码不能为空'}), 400
        
        # 检查账号是否已存在
        existing = MiAccount.query.filter_by(user_id=user.id, username=username).first()
        if existing:
            return jsonify({'success': False, 'message': '该账号已存在'}), 400
        
        # 验证账号有效性
        try:
            # 设置全局变量
            import main
            main.user_tokens = {}
            main.aes_key = b'default_aes_key16'
            main.encrypt_support = True
            
            runner = MiMotionRunner(username, password)
            app_token = runner.login()
            
            if app_token is None:
                return jsonify({'success': False, 'message': '账号验证失败，请检查用户名和密码'}), 400
                
        except Exception as e:
            return jsonify({'success': False, 'message': f'账号验证异常: {str(e)}'}), 400
        
        # 创建账号记录
        account = MiAccount(
            user_id=user.id,
            username=username,
            password=password,  # 实际应用中应该加密存储
            nickname=nickname or username,
            is_active=True
        )
        db.session.add(account)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '账号添加成功',
            'account': account.to_dict()
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'添加账号异常: {str(e)}'}), 500

@app.route('/api/accounts/<int:account_id>', methods=['PUT'])
@login_required
def update_account(account_id):
    """更新账号信息"""
    try:
        user = get_current_user()
        account = MiAccount.query.filter_by(id=account_id, user_id=user.id).first()
        
        if not account:
            return jsonify({'success': False, 'message': '账号不存在'}), 404
        
        data = request.get_json()
        account.nickname = data.get('nickname', account.nickname)
        account.is_active = data.get('is_active', account.is_active)
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '账号更新成功',
            'account': account.to_dict()
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'更新账号异常: {str(e)}'}), 500

@app.route('/api/accounts/<int:account_id>', methods=['DELETE'])
@login_required
def delete_account(account_id):
    """删除账号"""
    try:
        user = get_current_user()
        account = MiAccount.query.filter_by(id=account_id, user_id=user.id).first()
        
        if not account:
            return jsonify({'success': False, 'message': '账号不存在'}), 404
        
        db.session.delete(account)
        db.session.commit()
        
        return jsonify({'success': True, 'message': '账号删除成功'})
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'删除账号异常: {str(e)}'}), 500

# ==================== 步数操作相关 ====================

@app.route('/api/steps/execute', methods=['POST'])
@login_required
def execute_steps():
    """执行刷步数"""
    try:
        user = get_current_user()
        data = request.get_json()
        
        steps = data.get('steps', 0)
        account_ids = data.get('account_ids', [])
        
        if not isinstance(steps, int) or steps < 1 or steps > 99880:
            return jsonify({'success': False, 'message': '步数必须在1-99880之间'}), 400
        
        # 获取要执行的账号
        if account_ids:
            accounts = MiAccount.query.filter(
                MiAccount.id.in_(account_ids),
                MiAccount.user_id == user.id,
                MiAccount.is_active == True
            ).all()
        else:
            accounts = MiAccount.query.filter_by(user_id=user.id, is_active=True).all()
        
        if not accounts:
            return jsonify({'success': False, 'message': '没有可用的账号'}), 400
        
        results = []
        success_count = 0
        
        # 设置全局变量
        import main
        main.user_tokens = {}
        main.aes_key = b'default_aes_key16'
        main.encrypt_support = True
        
        for account in accounts:
            try:
                runner = MiMotionRunner(account.username, account.password)
                result_msg, success = runner.login_and_post_step(steps, steps)
                
                # 记录执行日志
                log = ExecutionLog(
                    user_id=user.id,
                    mi_account_id=account.id,
                    execution_type='manual',
                    steps=steps if success else None,
                    status='success' if success else 'failed',
                    message=result_msg,
                    created_at=datetime.utcnow()
                )
                db.session.add(log)
                
                if success:
                    success_count += 1
                    account.last_sync = datetime.utcnow()
                
                results.append({
                    'account_id': account.id,
                    'username': account.username,
                    'nickname': account.nickname,
                    'success': success,
                    'message': result_msg,
                    'steps': steps if success else 0
                })
                
            except Exception as e:
                # 记录异常日志
                log = ExecutionLog(
                    user_id=user.id,
                    mi_account_id=account.id,
                    execution_type='manual',
                    status='failed',
                    message=f'执行异常: {str(e)}',
                    created_at=datetime.utcnow()
                )
                db.session.add(log)
                
                results.append({
                    'account_id': account.id,
                    'username': account.username,
                    'nickname': account.nickname,
                    'success': False,
                    'message': f'执行异常: {str(e)}',
                    'steps': 0
                })
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'执行完成，成功: {success_count}/{len(accounts)}',
            'results': results,
            'summary': {
                'total': len(accounts),
                'success': success_count,
                'failed': len(accounts) - success_count
            }
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'执行异常: {str(e)}'}), 500

# ==================== 定时任务相关 ====================

@app.route('/api/tasks', methods=['GET'])
@login_required
def get_tasks():
    """获取用户的定时任务"""
    try:
        user = get_current_user()
        tasks = ScheduledTask.query.filter_by(user_id=user.id).all()
        
        return jsonify({
            'success': True,
            'tasks': [task.to_dict() for task in tasks]
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'获取任务列表异常: {str(e)}'}), 500

@app.route('/api/tasks', methods=['POST'])
@login_required
def create_task():
    """创建定时任务"""
    try:
        user = get_current_user()
        data = request.get_json()
        
        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        cron_expression = data.get('cron_expression', '').strip()
        steps = data.get('steps', 0)
        
        if not name or not cron_expression:
            return jsonify({'success': False, 'message': '任务名称和cron表达式不能为空'}), 400
        
        if not isinstance(steps, int) or steps < 1 or steps > 99880:
            return jsonify({'success': False, 'message': '步数必须在1-99880之间'}), 400
        
        # 创建任务
        task = ScheduledTask(
            user_id=user.id,
            name=name,
            description=description,
            cron_expression=cron_expression,
            steps=steps,
            is_active=True
        )
        db.session.add(task)
        db.session.commit()
        
        # 重新加载调度器
        scheduler._load_and_schedule_tasks()
        
        return jsonify({
            'success': True,
            'message': '任务创建成功',
            'task': task.to_dict()
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'创建任务异常: {str(e)}'}), 500

@app.route('/api/tasks/<int:task_id>', methods=['PUT'])
@login_required
def update_task(task_id):
    """更新定时任务"""
    try:
        user = get_current_user()
        task = ScheduledTask.query.filter_by(id=task_id, user_id=user.id).first()
        
        if not task:
            return jsonify({'success': False, 'message': '任务不存在'}), 404
        
        data = request.get_json()
        task.name = data.get('name', task.name)
        task.description = data.get('description', task.description)
        task.cron_expression = data.get('cron_expression', task.cron_expression)
        task.steps = data.get('steps', task.steps)
        task.is_active = data.get('is_active', task.is_active)
        
        db.session.commit()
        
        # 重新加载调度器
        scheduler._load_and_schedule_tasks()
        
        return jsonify({
            'success': True,
            'message': '任务更新成功',
            'task': task.to_dict()
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'更新任务异常: {str(e)}'}), 500

@app.route('/api/tasks/<int:task_id>', methods=['DELETE'])
@login_required
def delete_task(task_id):
    """删除定时任务"""
    try:
        user = get_current_user()
        task = ScheduledTask.query.filter_by(id=task_id, user_id=user.id).first()
        
        if not task:
            return jsonify({'success': False, 'message': '任务不存在'}), 404
        
        db.session.delete(task)
        db.session.commit()
        
        # 重新加载调度器
        scheduler._load_and_schedule_tasks()
        
        return jsonify({'success': True, 'message': '任务删除成功'})
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'删除任务异常: {str(e)}'}), 500

# ==================== 日志相关 ====================

@app.route('/api/logs', methods=['GET'])
@login_required
def get_logs():
    """获取执行日志"""
    try:
        user = get_current_user()
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        log_type = request.args.get('type', 'all')
        
        query = ExecutionLog.query.filter_by(user_id=user.id)
        
        if log_type != 'all':
            query = query.filter_by(execution_type=log_type)
        
        logs = query.order_by(ExecutionLog.created_at.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
        
        return jsonify({
            'success': True,
            'logs': [log.to_dict() for log in logs.items],
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': logs.total,
                'pages': logs.pages,
                'has_next': logs.has_next,
                'has_prev': logs.has_prev
            }
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'获取日志异常: {str(e)}'}), 500

# ==================== 统计信息相关 ====================

@app.route('/api/stats', methods=['GET'])
@login_required
def get_stats():
    """获取用户统计信息"""
    try:
        user = get_current_user()
        stats = get_user_stats(user.id)
        
        return jsonify({
            'success': True,
            'stats': stats
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'获取统计信息异常: {str(e)}'}), 500

# ==================== 系统相关 ====================

@app.route('/api/health', methods=['GET'])
def health():
    """健康检查"""
    return jsonify({
        'status': 'ok',
        'timestamp': get_time(),
        'version': '2.0',
        'database': 'connected'
    })

@app.route('/')
def index():
    """主页面"""
    try:
        with open('index_v2.html', 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        return "页面文件未找到", 404

if __name__ == '__main__':
    # 启动调度器
    scheduler.start()
    
    try:
        app.run(host='0.0.0.0', port=5000, debug=True)
    finally:
        scheduler.stop()
