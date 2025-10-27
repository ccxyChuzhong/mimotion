# -*- coding: utf8 -*-
"""
定时任务调度器
"""
import schedule
import time
import threading
from datetime import datetime, timedelta
from models import db, ScheduledTask, ExecutionLog, MiAccount, User
from main import MiMotionRunner
import traceback
import json

class TaskScheduler:
    """任务调度器"""
    
    def __init__(self, app):
        self.app = app
        self.running = False
        self.scheduler_thread = None
        
    def start(self):
        """启动调度器"""
        if not self.running:
            self.running = True
            self.scheduler_thread = threading.Thread(target=self._run_scheduler, daemon=True)
            self.scheduler_thread.start()
            print("✅ 定时任务调度器已启动")
    
    def stop(self):
        """停止调度器"""
        self.running = False
        if self.scheduler_thread:
            self.scheduler_thread.join()
        print("🛑 定时任务调度器已停止")
    
    def _run_scheduler(self):
        """运行调度器主循环"""
        while self.running:
            try:
                with self.app.app_context():
                    self._load_and_schedule_tasks()
                    schedule.run_pending()
                time.sleep(60)  # 每分钟检查一次
            except Exception as e:
                print(f"❌ 调度器运行异常: {e}")
                time.sleep(60)
    
    def _load_and_schedule_tasks(self):
        """加载并调度任务"""
        # 清除所有现有任务
        schedule.clear()
        
        # 获取所有活跃的定时任务
        tasks = ScheduledTask.query.filter_by(is_active=True).all()
        
        for task in tasks:
            try:
                # 解析cron表达式并创建任务
                self._schedule_task(task)
            except Exception as e:
                print(f"❌ 调度任务失败 {task.name}: {e}")
    
    def _schedule_task(self, task):
        """调度单个任务"""
        cron_parts = task.cron_expression.split()
        if len(cron_parts) != 5:
            print(f"❌ 无效的cron表达式: {task.cron_expression}")
            return
        
        minute, hour, day, month, weekday = cron_parts
        
        # 简化的cron解析（支持常见格式）
        if minute == '*' and hour == '*':
            # 每小时执行
            schedule.every().hour.do(self._execute_task, task.id)
        elif minute == '0' and hour != '*':
            # 每天指定小时执行
            schedule.every().day.at(f"{hour}:00").do(self._execute_task, task.id)
        elif minute != '*' and hour != '*':
            # 每天指定时间执行
            schedule.every().day.at(f"{hour}:{minute.zfill(2)}").do(self._execute_task, task.id)
        else:
            # 默认每小时执行
            schedule.every().hour.do(self._execute_task, task.id)
    
    def _execute_task(self, task_id):
        """执行任务"""
        with self.app.app_context():
            try:
                task = ScheduledTask.query.get(task_id)
                if not task or not task.is_active:
                    return
                
                print(f"🚀 开始执行定时任务: {task.name}")
                
                # 获取用户的所有活跃账号
                accounts = MiAccount.query.filter_by(
                    user_id=task.user_id, 
                    is_active=True
                ).all()
                
                if not accounts:
                    self._log_execution(task, None, 'failed', '没有可用的账号')
                    return
                
                # 执行刷步数
                success_count = 0
                total_count = len(accounts)
                
                for account in accounts:
                    try:
                        # 设置全局变量
                        import main
                        main.user_tokens = {}
                        main.aes_key = b'default_aes_key16'
                        main.encrypt_support = True
                        
                        runner = MiMotionRunner(account.username, account.password)
                        result_msg, success = runner.login_and_post_step(task.steps, task.steps)
                        
                        if success:
                            success_count += 1
                            self._log_execution(task, account, 'success', result_msg, task.steps)
                        else:
                            self._log_execution(task, account, 'failed', result_msg)
                            
                    except Exception as e:
                        self._log_execution(task, account, 'failed', f'执行异常: {str(e)}')
                
                # 更新任务最后运行时间
                task.last_run = datetime.utcnow()
                task.next_run = self._calculate_next_run(task)
                db.session.commit()
                
                print(f"✅ 定时任务执行完成: {task.name} ({success_count}/{total_count} 成功)")
                
            except Exception as e:
                print(f"❌ 执行定时任务异常: {e}")
                traceback.print_exc()
    
    def _calculate_next_run(self, task):
        """计算下次运行时间"""
        try:
            cron_parts = task.cron_expression.split()
            if len(cron_parts) == 5:
                minute, hour, day, month, weekday = cron_parts
                if minute != '*' and hour != '*':
                    # 计算下次运行时间
                    now = datetime.now()
                    next_run = now.replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)
                    if next_run <= now:
                        next_run += timedelta(days=1)
                    return next_run
        except:
            pass
        return datetime.utcnow() + timedelta(hours=1)
    
    def _log_execution(self, task, account, status, message, steps=None):
        """记录执行日志"""
        try:
            log = ExecutionLog(
                user_id=task.user_id,
                mi_account_id=account.id if account else None,
                scheduled_task_id=task.id,
                execution_type='scheduled',
                steps=steps,
                status=status,
                message=message,
                created_at=datetime.utcnow()
            )
            db.session.add(log)
            db.session.commit()
        except Exception as e:
            print(f"❌ 记录日志失败: {e}")

def create_scheduler(app):
    """创建调度器实例"""
    return TaskScheduler(app)

if __name__ == '__main__':
    from database import create_app
    app = create_app()
    scheduler = create_scheduler(app)
    scheduler.start()
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        scheduler.stop()
