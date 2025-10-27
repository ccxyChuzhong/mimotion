# -*- coding: utf8 -*-
from flask import Flask, request, jsonify
from flask_cors import CORS
import json
import os
import uuid
from datetime import datetime
import pytz
from main import MiMotionRunner, get_beijing_time, get_time, prepare_user_tokens, persist_user_tokens
from util.aes_help import encrypt_data, decrypt_data

app = Flask(__name__)
CORS(app)

# 全局变量存储用户token信息
user_tokens = {}
aes_key = None
encrypt_support = False

def init_app():
    """初始化应用"""
    global user_tokens, aes_key, encrypt_support
    
    # 检查AES密钥
    if os.environ.get("AES_KEY"):
        aes_key = os.environ.get("AES_KEY").encode('utf-8')
        if len(aes_key) == 16:
            encrypt_support = True
            user_tokens = prepare_user_tokens()
        else:
            print("AES_KEY长度不正确，使用默认密钥")
            aes_key = b'default_aes_key16'  # 16位默认密钥
            encrypt_support = True
    else:
        print("未设置AES_KEY，使用默认密钥")
        aes_key = b'default_aes_key16'  # 16位默认密钥
        encrypt_support = True

@app.route('/api/login', methods=['POST'])
def login():
    """用户登录接口"""
    try:
        data = request.get_json()
        username = data.get('username', '').strip()
        password = data.get('password', '').strip()
        
        if not username or not password:
            return jsonify({
                'success': False,
                'message': '用户名和密码不能为空'
            }), 400
        
        # 创建MiMotionRunner实例
        runner = MiMotionRunner(username, password)
        
        # 设置全局变量供MiMotionRunner使用
        import main
        main.user_tokens = user_tokens
        main.aes_key = aes_key
        main.encrypt_support = encrypt_support
        
        # 尝试登录
        app_token = runner.login()
        
        if app_token is None:
            return jsonify({
                'success': False,
                'message': runner.log_str or '登录失败，请检查用户名和密码'
            }), 401
        
        # 登录成功，返回用户信息
        return jsonify({
            'success': True,
            'message': '登录成功',
            'user_id': runner.user_id,
            'username': username
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'登录异常: {str(e)}'
        }), 500

@app.route('/api/update_steps', methods=['POST'])
def update_steps():
    """更新步数接口"""
    try:
        data = request.get_json()
        username = data.get('username', '').strip()
        password = data.get('password', '').strip()
        steps = data.get('steps', 0)
        
        if not username or not password:
            return jsonify({
                'success': False,
                'message': '用户名和密码不能为空'
            }), 400
        
        if not isinstance(steps, int) or steps < 1 or steps > 99880:
            return jsonify({
                'success': False,
                'message': '步数必须在1-99880之间'
            }), 400
        
        # 设置全局变量供MiMotionRunner使用
        import main
        main.user_tokens = user_tokens
        main.aes_key = aes_key
        main.encrypt_support = encrypt_support
        
        # 创建MiMotionRunner实例
        runner = MiMotionRunner(username, password)
        
        # 执行刷步数
        result_msg, success = runner.login_and_post_step(steps, steps)
        
        if success:
            return jsonify({
                'success': True,
                'message': result_msg,
                'steps': steps
            })
        else:
            return jsonify({
                'success': False,
                'message': result_msg
            }), 400
            
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'更新步数异常: {str(e)}'
        }), 500

@app.route('/api/batch_update', methods=['POST'])
def batch_update():
    """批量更新步数接口"""
    try:
        data = request.get_json()
        accounts = data.get('accounts', [])
        steps = data.get('steps', 0)
        
        if not accounts:
            return jsonify({
                'success': False,
                'message': '账号列表不能为空'
            }), 400
        
        if not isinstance(steps, int) or steps < 1 or steps > 99880:
            return jsonify({
                'success': False,
                'message': '步数必须在1-99880之间'
            }), 400
        
        results = []
        success_count = 0
        
        for account in accounts:
            username = account.get('username', '').strip()
            password = account.get('password', '').strip()
            
            if not username or not password:
                results.append({
                    'username': username,
                    'success': False,
                    'message': '用户名或密码为空'
                })
                continue
            
            try:
                # 设置全局变量供MiMotionRunner使用
                import main
                main.user_tokens = user_tokens
                main.aes_key = aes_key
                main.encrypt_support = encrypt_support
                
                runner = MiMotionRunner(username, password)
                result_msg, success = runner.login_and_post_step(steps, steps)
                
                results.append({
                    'username': username,
                    'success': success,
                    'message': result_msg,
                    'steps': steps if success else 0
                })
                
                if success:
                    success_count += 1
                    
            except Exception as e:
                results.append({
                    'username': username,
                    'success': False,
                    'message': f'执行异常: {str(e)}'
                })
        
        return jsonify({
            'success': True,
            'message': f'批量更新完成，成功: {success_count}/{len(accounts)}',
            'results': results,
            'summary': {
                'total': len(accounts),
                'success': success_count,
                'failed': len(accounts) - success_count
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'批量更新异常: {str(e)}'
        }), 500

@app.route('/api/health', methods=['GET'])
def health():
    """健康检查接口"""
    return jsonify({
        'status': 'ok',
        'timestamp': get_time(),
        'encrypt_support': encrypt_support
    })

@app.route('/')
def index():
    """提供主页面"""
    try:
        with open('index.html', 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        return "页面文件未找到", 404

if __name__ == '__main__':
    init_app()
    app.run(host='0.0.0.0', port=5000, debug=True)
