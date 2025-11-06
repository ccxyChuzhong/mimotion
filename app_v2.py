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
import sqlite3
from functools import wraps

# 导入自定义模块
from database import create_app, get_system_config, get_user_stats
from models import db, User, MiAccount, ScheduledTask, ExecutionLog, SystemConfig, now_utc
from scheduler import create_scheduler
from main import MiMotionRunner, get_beijing_time, get_time
from util import zepp_helper
from util.proxy_checker import ProxyChecker
from util.proxy_pool_manager import get_proxy_manager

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
        user.last_login = now_utc()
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
        
        if not data:
            return jsonify({'success': False, 'message': '请求体为空或格式错误'}), 400
        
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
                error_msg = runner.log_str if runner.log_str else '账号验证失败，请检查用户名和密码'
                # 如果是限流错误，给出友好提示
                if "429" in error_msg:
                    return jsonify({'success': False, 'message': f'小米服务器限流中，请稍后再试。错误信息: {error_msg}'}), 429
                return jsonify({'success': False, 'message': f'账号验证失败: {error_msg}'}), 400
                
        except Exception as e:
            error_detail = f'{str(e)}\n{traceback.format_exc()}'
            return jsonify({'success': False, 'message': f'账号验证异常: {error_detail}'}), 400
        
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
        error_detail = f'{str(e)}\n{traceback.format_exc()}'
        return jsonify({'success': False, 'message': f'添加账号异常: {error_detail}'}), 500

@app.route('/api/accounts/<int:account_id>', methods=['PUT'])
@login_required
def update_account(account_id):
    """修改账号"""
    try:
        user = get_current_user()
        account = MiAccount.query.filter_by(id=account_id, user_id=user.id).first()

        if not account:
            return jsonify({'success': False, 'message': '账号不存在'}), 404

        data = request.get_json()

        # 更新账号信息
        if 'username' in data:
            account.username = data['username'].strip()
        if 'password' in data and data['password']:
            account.password = data['password']  # 会自动加密
        if 'nickname' in data:
            account.nickname = data['nickname'].strip()
        if 'is_active' in data:
            account.is_active = data['is_active']

        db.session.commit()

        return jsonify({
            'success': True,
            'message': '账号修改成功',
            'account': account.to_dict()
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': f'修改账号异常: {str(e)}'}), 500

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
        
        # 多账号间隔时间（秒），手动执行默认为 10 秒
        account_interval = data.get('account_interval', 10) or 10
        
        # 设置全局变量
        import main
        import time
        main.user_tokens = {}
        main.aes_key = b'default_aes_key16'
        main.encrypt_support = True
        
        print(f"[手动执行] 将执行 {len(accounts)} 个账号，账号间隔: {account_interval} 秒")

        for idx, account in enumerate(accounts):
            try:
                print(f"\n[账号执行] {idx + 1}/{len(accounts)} - {account.username}")
                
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
                    created_at=now_utc()
                )
                db.session.add(log)
                
                if success:
                    success_count += 1
                    account.last_sync = now_utc()
                    print(f"[账号结果] ✓ {account.username} 执行成功")
                else:
                    print(f"[账号结果] ✗ {account.username} 执行失败: {result_msg}")
                
                results.append({
                    'account_id': account.id,
                    'username': account.username,
                    'nickname': account.nickname,
                    'success': success,
                    'message': result_msg,
                    'steps': steps if success else 0
                })
                
                # 多账号间隔，避免频繁请求触发小米 API 限流
                if idx < len(accounts) - 1:
                    print(f"[间隔等待] 等待 {account_interval} 秒后执行下一个账号...")
                    time.sleep(account_interval)
                
            except Exception as e:
                print(f"[账号结果] ✗ {account.username} 执行异常: {str(e)}")
                
                # 记录异常日志
                log = ExecutionLog(
                    user_id=user.id,
                    mi_account_id=account.id,
                    execution_type='manual',
                    status='failed',
                    message=f'执行异常: {str(e)}',
                    created_at=now_utc()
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
                
                # 异常后仍然等待间隔
                if idx < len(accounts) - 1:
                    print(f"[间隔等待] 等待 {account_interval} 秒后执行下一个账号...")
                    time.sleep(account_interval)
        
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
        increment_type = data.get('increment_type', 'fixed')
        min_increment = data.get('min_increment', 500)
        max_increment = data.get('max_increment', 1000)
        account_ids = data.get('account_ids', [])  # 选中的账号ID列表

        if not name or not cron_expression:
            return jsonify({'success': False, 'message': '任务名称和cron表达式不能为空'}), 400

        if not isinstance(steps, int) or steps < 1 or steps > 99880:
            return jsonify({'success': False, 'message': '步数必须在1-99880之间'}), 400

        # 验证随机增长参数
        if increment_type == 'random':
            if not isinstance(min_increment, int) or min_increment < 1:
                return jsonify({'success': False, 'message': '最小增长步数必须大于0'}), 400
            if not isinstance(max_increment, int) or max_increment < min_increment:
                return jsonify({'success': False, 'message': '最大增长步数必须大于等于最小增长步数'}), 400

        # 创建任务
        task = ScheduledTask(
            user_id=user.id,
            name=name,
            description=description,
            cron_expression=cron_expression,
            steps=steps,
            increment_type=increment_type,
            min_increment=min_increment,
            max_increment=max_increment,
            account_ids=json.dumps(account_ids) if account_ids else None,
            is_active=True
        )
        db.session.add(task)
        db.session.commit()

        # 强制重新加载调度器（清空缓存的任务ID列表，确保新任务被调度）
        scheduler.loaded_task_ids = set()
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

        # 更新随机增长相关字段
        if 'increment_type' in data:
            task.increment_type = data.get('increment_type', task.increment_type)
        if 'min_increment' in data:
            task.min_increment = data.get('min_increment', task.min_increment)
        if 'max_increment' in data:
            task.max_increment = data.get('max_increment', task.max_increment)
        if 'account_ids' in data:
            account_ids = data.get('account_ids', [])
            task.account_ids = json.dumps(account_ids) if account_ids else None

        db.session.commit()

        # 强制重新加载调度器（清空缓存的任务ID列表，确保新任务被调度）
        scheduler.loaded_task_ids = set()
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
        
        # 强制重新加载调度器（清空缓存的任务ID列表，确保新任务被调度）
        scheduler.loaded_task_ids = set()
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

# ========================================
# ========== 数据库迁移方法（一次性）==========
# 此方法仅在应用升级时使用，用于添加新字段
# 功能：自动检查并添加缺失的数据库字段
# 删除说明：字段添加完成后，可删除此整个方法和其调用
# ========================================

def migrate_database_if_needed():
    """
    数据库迁移：检查并添加缺失的字段
    注意：此方法为一次性使用，字段添加完成后可删除
    """
    db_path = os.path.join(os.path.dirname(__file__), 'mimotion.db')

    if not os.path.exists(db_path):
        print("数据库文件不存在，跳过迁移")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # 检查表结构
    cursor.execute("PRAGMA table_info(scheduled_tasks)")
    columns = [col[1] for col in cursor.fetchall()]

    # 需要添加的新字段
    new_columns = {
        'increment_type': "ALTER TABLE scheduled_tasks ADD COLUMN increment_type TEXT DEFAULT 'fixed'",
        'min_increment': "ALTER TABLE scheduled_tasks ADD COLUMN min_increment INTEGER DEFAULT 500",
        'max_increment': "ALTER TABLE scheduled_tasks ADD COLUMN max_increment INTEGER DEFAULT 1000",
        'last_steps': "ALTER TABLE scheduled_tasks ADD COLUMN last_steps INTEGER",
        'account_ids': "ALTER TABLE scheduled_tasks ADD COLUMN account_ids TEXT"
    }

    # 添加不存在的列
    for col_name, sql in new_columns.items():
        if col_name not in columns:
            try:
                cursor.execute(sql)
                print(f"数据库迁移：添加列 {col_name} 成功")
            except Exception as e:
                print(f"数据库迁移：添加列 {col_name} 失败 - {e}")
        # else:
        #     print(f"数据库迁移：列 {col_name} 已存在")

    conn.commit()
    conn.close()
    print("数据库迁移完成")

# ========================================
# ============== 迁移方法结束 ==============
# ========================================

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

# ==================== 代理管理相关 ====================

@app.route('/api/system/proxy-status', methods=['GET'])
@login_required
def get_proxy_status():
    """获取当前代理状态"""
    try:
        manager = get_proxy_manager()
        active_proxy = manager.get_active_proxy()
        backups = manager.list_backups()

        return jsonify({
            'success': True,
            'proxy_enabled': active_proxy is not None,
            'current_proxy': active_proxy,
            'backup_proxies': backups
        })
    except Exception as e:
        return jsonify({'success': False, 'message': f'获取代理状态异常: {str(e)}'}), 500



@app.route('/api/system/set-proxy', methods=['POST'])
@login_required
def set_proxy_manual():
    """手动设置或禁用代理"""
    try:
        data = request.get_json()
        proxy_url = data.get('proxy_url')
        manager = get_proxy_manager()

        if proxy_url:
            if not manager.set_active_proxy(proxy_url):
                return jsonify({'success': False, 'message': '代理地址格式无效'}), 400

            zepp_helper.set_proxy(proxy_url)
            manager.ensure_active_in_list()

            return jsonify({
                'success': True,
                'message': '代理已启用',
                'proxy': manager.get_active_proxy(),
                'backup_proxies': manager.list_backups()
            })
        else:
            manager.clear_active_proxy()
            zepp_helper.set_proxy(None)
            return jsonify({
                'success': True,
                'message': '已禁用代理（使用直连模式）',
                'backup_proxies': manager.list_backups()
            })
    except Exception as e:
        return jsonify({'success': False, 'message': f'设置代理异常: {str(e)}'}), 500


@app.route('/api/system/proxy-backups', methods=['POST'])
@login_required
def add_backup_proxy():
    """添加备选代理"""
    try:
        data = request.get_json() or {}
        proxy_url = data.get('proxy_url')

        if not proxy_url:
            return jsonify({'success': False, 'message': '代理地址不能为空'}), 400

        manager = get_proxy_manager()
        if manager.add_backup_proxy(proxy_url):
            return jsonify({
                'success': True,
                'message': '备选代理已添加',
                'backup_proxies': manager.list_backups()
            })

        return jsonify({'success': False, 'message': '添加备选代理失败'}), 400
    except Exception as e:
        return jsonify({'success': False, 'message': f'添加备选代理异常: {str(e)}'}), 500


@app.route('/api/system/proxy-backups', methods=['DELETE'])
@login_required
def remove_backup_proxy():
    """移除备选代理"""
    try:
        data = request.get_json() or {}
        proxy_url = data.get('proxy_url')

        if not proxy_url:
            return jsonify({'success': False, 'message': '代理地址不能为空'}), 400

        manager = get_proxy_manager()
        if manager.remove_backup_proxy(proxy_url):
            return jsonify({
                'success': True,
                'message': '备选代理已移除',
                'backup_proxies': manager.list_backups(),
                'current_proxy': manager.get_active_proxy()
            })

        return jsonify({'success': False, 'message': '备选代理不存在'}), 404
    except Exception as e:
        return jsonify({'success': False, 'message': f'移除备选代理异常: {str(e)}'}), 500


@app.route('/api/system/proxy-test', methods=['POST'])
@login_required
def test_proxy_availability():
    """测试指定代理是否可用"""
    try:
        data = request.get_json() or {}
        proxy_url = data.get('proxy_url')

        if not proxy_url:
            return jsonify({'success': False, 'message': '代理地址不能为空'}), 400

        proxy_url = proxy_url.strip()
        if not proxy_url.startswith('http://') and not proxy_url.startswith('https://'):
            proxy_url = f'http://{proxy_url}'

        proxy_config = {
            'http': proxy_url,
            'https': proxy_url
        }

        is_available = ProxyChecker.check_proxy(proxy_config)

        return jsonify({
            'success': True,
            'proxy': proxy_url,
            'available': is_available
        })
    except Exception as e:
        return jsonify({'success': False, 'message': f'检测代理异常: {str(e)}'}), 500


@app.route('/api/system/proxy-switch', methods=['POST'])
@login_required
def switch_proxy_from_backup():
    """从备选列表切换代理"""
    try:
        data = request.get_json() or {}
        proxy_url = data.get('proxy_url')

        if not proxy_url:
            return jsonify({'success': False, 'message': '代理地址不能为空'}), 400

        manager = get_proxy_manager()

        if proxy_url not in manager.list_backups():
            return jsonify({'success': False, 'message': '代理不在备选列表中'}), 404

        if not manager.set_active_proxy(proxy_url):
            return jsonify({'success': False, 'message': '设置代理失败'}), 400

        zepp_helper.set_proxy(proxy_url)
        manager.ensure_active_in_list()

        return jsonify({
            'success': True,
            'message': f'已切换代理: {proxy_url}',
            'current_proxy': manager.get_active_proxy(),
            'backup_proxies': manager.list_backups()
        })
    except Exception as e:
        return jsonify({'success': False, 'message': f'切换代理异常: {str(e)}'}), 500


# ==================== 代理管理相关 ====================


if __name__ == '__main__':
    # ========================================
    # ========== 调用数据库迁移方法 ==========
    # 说明：在应用启动时自动检查并添加缺失的数据库字段
    # 删除说明：字段添加完成后，请删除下面这一行
    # ========================================
    migrate_database_if_needed()

    # 启动调度器
    scheduler.start()

    try:
        app.run(host='0.0.0.0', port=5000, debug=True)
    finally:
        scheduler.stop()

# ========================================
# ========== 数据库迁移方法删除指南 ==========
# 当所有字段都已添加完成后，请执行以下操作：
# 1. 删除整个 migrate_database_if_needed() 方法（第553-593行）
# 2. 删除 migrate_database_if_needed() 的调用（第625行）
# 3. 导入语句中的 sqlite3 可保留，其他地方可能用到
# ========================================
