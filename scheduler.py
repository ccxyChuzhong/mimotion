# -*- coding: utf8 -*-
"""
定时任务调度器
"""
import schedule
import time
import threading
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from models import db, ScheduledTask, ExecutionLog, MiAccount, User, now_utc
from main import MiMotionRunner
import traceback
import json
import random

# 配置日志
logger = logging.getLogger(__name__)

# 时区
UTC = timezone.utc
BEIJING_TZ = ZoneInfo("Asia/Shanghai")


def now_beijing():
    """返回北京时间"""
    return datetime.now(BEIJING_TZ)


class TaskScheduler:
    """任务调度器"""

    def __init__(self, app):
        self.app = app
        self.running = False
        self.scheduler_thread = None
        self.loaded_task_ids = set()  # 记录已加载的任务ID
        
    def start(self):
        """启动调度器"""
        if not self.running:
            self.running = True
            self.scheduler_thread = threading.Thread(target=self._run_scheduler, daemon=True)
            self.scheduler_thread.start()
            # 立即加载一次任务
            with self.app.app_context():
                self._load_and_schedule_tasks()
            print("定时任务调度器已启动")
    
    def stop(self):
        """停止调度器"""
        self.running = False
        if self.scheduler_thread:
            self.scheduler_thread.join()
        print("定时任务调度器已停止")
    
    def _run_scheduler(self):
        """运行调度器主循环"""
        loop_count = 0
        while self.running:
            try:
                with self.app.app_context():
                    loop_count += 1
                    # 加载并调度任务（仅在有变化时）
                    self._load_and_schedule_tasks()
                    # 检查是否有任务到期执行
                    schedule.run_pending()

                    # 每60秒打印一次状态（每6个循环）
                    if loop_count % 6 == 0:
                        pending_jobs = schedule.jobs
                        print(f"\n调度器状态 - {datetime.now(BEIJING_TZ).strftime('%H:%M:%S')}:")
                        if pending_jobs:
                            print(f"  已调度任务数: {len(pending_jobs)}")
                            for i, job in enumerate(pending_jobs, 1):
                                next_run = job.next_run
                                if next_run:
                                    print(f"  任务{i}: 下次执行 {next_run.strftime('%H:%M:%S')}")
                        else:
                            print("  没有已调度的任务")
                # 每10秒检查一次，提高精度
                time.sleep(10)
            except Exception as e:
                print(f"调度器运行异常: {e}")
                time.sleep(60)

    def _load_and_schedule_tasks(self):
        """加载并调度任务"""
        # 获取所有活跃的定时任务
        tasks = ScheduledTask.query.filter_by(is_active=True).all()

        # 检查是否有任务发生变化
        current_task_ids = {task.id for task in tasks}

        if current_task_ids == self.loaded_task_ids:
            # 任务没有变化，不需要重新调度
            return

        # 有任务变化，清除并重新调度
        print(f"\n任务列表发生变化，重新调度...")
        print(f"之前任务数: {len(self.loaded_task_ids)}")
        print(f"当前任务数: {len(current_task_ids)}")

        schedule.clear()
        self.loaded_task_ids.clear()

        if not tasks:
            print("没有活跃的任务")
            return

        print(f"开始调度 {len(tasks)} 个任务:")
        for i, task in enumerate(tasks, 1):
            try:
                # 解析cron表达式并创建任务
                self._schedule_task(task)
                self.loaded_task_ids.add(task.id)
            except Exception as e:
                print(f"调度任务失败 {task.name}: {e}")

        print(f"调度完成，共 {len(self.loaded_task_ids)} 个任务已加载\n")

    def _schedule_task(self, task):
        """调度单个任务"""
        cron_parts = task.cron_expression.split()

        # 支持Quartz格式（6字段）和标准格式（5字段）
        is_quartz_format = False
        if len(cron_parts) == 6:
            # Quartz格式：秒 分 时 日 月 星期
            is_quartz_format = True
            second, minute, hour, day, month, weekday = cron_parts
            # 如果是指定秒数（如每秒0秒），则忽略，在分钟级别调度
        elif len(cron_parts) == 5:
            # 标准格式：分 时 日 月 星期
            minute, hour, day, month, weekday = cron_parts
        else:
            print(f"无效的cron表达式: {task.cron_expression}")
            print(f"支持的格式：标准格式(5字段) 或 Quartz格式(6字段)")
            return

        # 处理Quartz格式中的?（表示"不指定"，等价于*）
        # 将?替换为*，以便统一处理
        if day == '?':
            day = '*'
        if weekday == '?':
            weekday = '*'

        # 简化的cron解析（支持常见格式）
        try:
            # 每X分钟执行（支持*/间隔且能整除60的情况）
            if minute.startswith('*/') and hour == '*' and day == '*' and month == '*' and weekday == '*':
                try:
                    minute_interval = int(minute[2:])
                    if minute_interval <= 0:
                        raise ValueError('minute interval must be positive')

                    if 60 % minute_interval == 0:
                        offsets = list(range(0, 60, minute_interval))
                        for offset in offsets:
                            schedule.every().hour.at(f":{offset:02d}").do(self._execute_task, task.id)
                        minute_marks = ', '.join(f"{o:02d}" for o in offsets)
                        print(f"任务 '{task.name}' 已调度：每{minute_interval}分钟执行（分钟点: {minute_marks}）")
                    else:
                        schedule.every(minute_interval).minutes.do(self._execute_task, task.id)
                        print(f"任务 '{task.name}' 已调度：每{minute_interval}分钟执行（相对当前时间）")
                except ValueError:
                    schedule.every().hour.do(self._execute_task, task.id)
                    print(f"任务 '{task.name}' 调度时解析分钟间隔失败，退化为每小时执行")

            # 每X小时执行（支持*/间隔，精准对齐到指定分钟）
            elif minute.isdigit() and hour.startswith('*/') and day == '*' and month == '*' and weekday == '*':
                try:
                    hour_interval = int(hour[2:])
                    if hour_interval <= 0:
                        raise ValueError('hour interval must be positive')

                    minute_point = int(minute)
                    at_time = f":{minute_point:02d}"
                    if hour_interval == 1:
                        schedule.every().hour.at(at_time).do(self._execute_task, task.id)
                    else:
                        schedule.every(hour_interval).hours.at(at_time).do(self._execute_task, task.id)
                    print(f"任务 '{task.name}' 已调度：每{hour_interval}小时执行（整点 {at_time}）")
                except ValueError:
                    schedule.every().hour.do(self._execute_task, task.id)
                    print(f"任务 '{task.name}' 调度时解析小时间隔失败，退化为每小时执行")

            # 每小时固定分钟执行（如 0 * * * *）
            elif minute.isdigit() and hour == '*' and day == '*' and month == '*' and weekday == '*':
                minute_point = int(minute)
                at_time = f":{minute_point:02d}"
                schedule.every().hour.at(at_time).do(self._execute_task, task.id)
                print(f"任务 '{task.name}' 已调度：每小时执行（整点 {at_time}）")

            # 每小时执行
            elif minute == '*' and hour == '*' and day == '*' and month == '*' and weekday == '*':
                schedule.every().hour.do(self._execute_task, task.id)
                print(f"任务 '{task.name}' 已调度：每小时执行")

            # 每天指定时间执行（小时:分钟）- 支持标准和Quartz格式
            # 这个条件要放在所有其他条件之后，确保能匹配到所有"每天固定时间"的表达式
            elif day == '*' and month == '*' and weekday == '*' and hour != '*' and minute != '*':
                # 确保是固定时间（如 09:00, 12:30）
                if minute.isdigit() and hour.isdigit():
                    time_str = f"{int(hour):02d}:{int(minute):02d}"
                    schedule.every().day.at(time_str).do(self._execute_task, task.id)
                    if is_quartz_format:
                        print(f"任务 '{task.name}' 已调度：每天 {time_str} 执行（Quartz格式）")
                    else:
                        print(f"任务 '{task.name}' 已调度：每天 {time_str} 执行")
                else:
                    # 如果minute或hour包含特殊字符（如逗号），尝试解析
                    if ',' in hour or ',' in minute:
                        # 处理多时间点（暂不支持，默认每小时执行）
                        schedule.every().hour.do(self._execute_task, task.id)
                        print(f"任务 '{task.name}' 已调度：每小时执行（多时间点暂不支持）")
                    else:
                        # 其他情况，默认每小时执行
                        schedule.every().hour.do(self._execute_task, task.id)
                        print(f"任务 '{task.name}' 已调度：每小时执行")

            # 如果无法解析，使用简化的调度策略
            else:
                # 默认：如果是分钟级别调度，使用最小间隔
                if minute != '*' and hour == '*':
                    # 计算最小分钟间隔
                    if minute.startswith('*/'):
                        interval = int(minute[2:])
                        if interval < 60:
                            # 转换为小时
                            schedule.every(interval).minutes.do(self._execute_task, task.id)
                            print(f"任务 '{task.name}' 已调度：每{interval}分钟执行")
                        else:
                            schedule.every().hour.do(self._execute_task, task.id)
                            print(f"任务 '{task.name}' 已调度：每1小时执行")
                    else:
                        schedule.every().hour.do(self._execute_task, task.id)
                        print(f"任务 '{task.name}' 已调度：每1小时执行")

        except Exception as e:
            print(f"调度任务 '{task.name}' 时出错: {e}")
            # 发生错误时，默认每小时执行
            schedule.every().hour.do(self._execute_task, task.id)
    
    def _execute_task(self, task_id):
        """执行任务"""
        with self.app.app_context():
            try:
                task = ScheduledTask.query.get(task_id)
                if not task or not task.is_active:
                    return

                # 记录开始执行
                print(f"\n{'='*50}")
                print(f"开始执行定时任务: {task.name}")
                print(f"当前时间: {datetime.now(BEIJING_TZ).strftime('%Y-%m-%d %H:%M:%S')}")
                print(f"任务ID: {task.id}")
                print(f"任务状态: {'启用' if task.is_active else '禁用'}")

                # 计算实际要执行的步数
                actual_steps = self._calculate_actual_steps(task)

                # 获取要执行的账号
                if task.account_ids:
                    # 如果任务指定了账号列表，只执行选中的账号
                    import json
                    account_ids = json.loads(task.account_ids) if task.account_ids else []
                    accounts = MiAccount.query.filter(
                        MiAccount.id.in_(account_ids),
                        MiAccount.user_id == task.user_id,
                        MiAccount.is_active == True
                    ).all()
                else:
                    # 如果没有指定账号，执行用户的所有活跃账号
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
                
                # 多账号间隔时间（秒），可以通过任务配置调整
                account_interval = getattr(task, 'account_interval', 10) or 10
                
                print(f"将执行 {total_count} 个账号，账号间隔: {account_interval} 秒")

                for idx, account in enumerate(accounts):
                    try:
                        print(f"\n[账号执行] {idx + 1}/{total_count} - {account.username}")
                        
                        # 每次执行前从数据库获取可用的代理
                        try:
                            from util import zepp_helper
                            from util.proxy_checker import ProxyChecker
                            from util.proxy_pool_manager import get_proxy_manager

                            manager = get_proxy_manager()
                            proxy_url = manager.get_active_proxy()

                            if proxy_url:
                                proxy_config = {
                                    'http': proxy_url,
                                    'https': proxy_url
                                }

                                if ProxyChecker.check_proxy(proxy_config):
                                    zepp_helper.set_proxy(proxy_url)
                                    print(f"[任务代理] ✓ 使用代理: {proxy_url}")
                                else:
                                    print(f"[任务代理] ✗ 代理不可用，回退直连: {proxy_url}")
                                    zepp_helper.set_proxy(None)
                            else:
                                # 未配置代理，保持直连模式
                                zepp_helper.set_proxy(None)
                                print("[任务代理] ⚪ 未配置代理，使用直连")
                        except Exception as proxy_err:
                            logger.error(f"[任务代理] ✗ 代理处理异常: {proxy_err}")
                            zepp_helper.set_proxy(None)
                        
                        # 设置全局变量
                        import main
                        main.user_tokens = {}
                        main.aes_key = b'default_aes_key16'
                        main.encrypt_support = True

                        runner = MiMotionRunner(account.username, account.password)
                        result_msg, success = runner.login_and_post_step(actual_steps, actual_steps)

                        if success:
                            success_count += 1
                            self._log_execution(task, account, 'success', result_msg, actual_steps)
                            print(f"[账号结果] ✓ {account.username} 执行成功")
                        else:
                            self._log_execution(task, account, 'failed', result_msg)
                            print(f"[账号结果] ✗ {account.username} 执行失败: {result_msg}")

                    except Exception as e:
                        self._log_execution(task, account, 'failed', f'执行异常: {str(e)}')
                        print(f"[账号结果] ✗ {account.username} 执行异常: {str(e)}")
                    
                    # 多账号间隔，避免频繁请求触发小米 API 限流
                    if idx < len(accounts) - 1:
                        print(f"[间隔等待] 等待 {account_interval} 秒后执行下一个账号...")
                        time.sleep(account_interval)

                # 更新任务状态
                task.last_run = now_utc()
                task.last_steps = actual_steps  # 记录本次执行的步数
                task.next_run = self._calculate_next_run(task)
                db.session.commit()

                print(f"定时任务执行完成: {task.name} ({success_count}/{total_count} 成功) - 步数: {actual_steps}")

            except Exception as e:
                print(f"执行定时任务异常: {e}")
                traceback.print_exc()

    def _calculate_actual_steps(self, task):
        """计算实际要执行的步数"""
        if task.increment_type == 'random':
            base_steps = task.steps or 0
            base_steps = min(max(1, base_steps), 99880)
            min_increment = task.min_increment or 500
            max_increment = task.max_increment or 1000

            # 兜底处理异常配置
            min_increment = max(1, min_increment)
            max_increment = max(min_increment, max_increment)

            last_run = task.last_run
            last_steps = task.last_steps

            # 若从未执行过或跨天执行，直接使用基础步数
            if not last_steps or not last_run:
                return base_steps

            last_run_date = last_run.astimezone(BEIJING_TZ).date()
            current_date = now_beijing().date()

            if last_run_date < current_date:
                return base_steps

            # 同一天内，基于上次步数增加随机增量
            increment = random.randint(min_increment, max_increment)
            next_steps = last_steps + increment

            # 限制上限，避免超出设备允许值
            return min(max(1, next_steps), 99880)
        else:
            # 固定步数模式
            return task.steps
    
    def _calculate_next_run(self, task):
        """计算下次运行时间"""
        try:
            cron_parts = task.cron_expression.split()
            if len(cron_parts) == 5:
                minute, hour, day, month, weekday = cron_parts
                if minute != '*' and hour != '*':
                    # 计算下次运行时间
                    now = now_beijing()
                    next_run = now.replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)
                    if next_run <= now:
                        next_run += timedelta(days=1)
                    return next_run.astimezone(UTC)
        except:
            pass
        return now_utc() + timedelta(hours=1)
    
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
                created_at=now_utc()
            )
            db.session.add(log)
            db.session.commit()
        except Exception as e:
            print(f"记录日志失败: {e}")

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
