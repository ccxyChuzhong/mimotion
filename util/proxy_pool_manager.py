# -*- coding: utf8 -*-
"""代理管理模块 - 支持手动代理配置与备选列表"""

import logging
from typing import List, Optional

logger = logging.getLogger(__name__)


class ProxyPoolManager:
    """代理管理器 - 仅支持手动配置代理"""

    def __init__(self) -> None:
        # 当前启用的代理地址，格式: http://ip:port
        self._active_proxy: Optional[str] = None
        # 备选代理列表，元素同样为 http://ip:port 格式
        self._proxy_list: List[str] = []

    # -------------------- 基础操作 --------------------
    def _normalize_proxy(self, proxy_url: str) -> Optional[str]:
        """标准化代理地址，确保以 http:// 或 https:// 开头"""
        if not proxy_url:
            return None

        proxy_url = proxy_url.strip()
        if not proxy_url:
            return None

        if not proxy_url.startswith("http://") and not proxy_url.startswith("https://"):
            proxy_url = f"http://{proxy_url}"

        return proxy_url

    def set_active_proxy(self, proxy_url: str) -> bool:
        """设置当前启用的代理"""
        normalized = self._normalize_proxy(proxy_url)
        if not normalized:
            logger.error("[代理管理] 设置代理失败：地址为空")
            return False

        self._active_proxy = normalized
        if normalized not in self._proxy_list:
            self._proxy_list.append(normalized)

        print(f"[代理管理] 当前代理已设置为: {normalized}")
        logger.info("当前代理已设置为 %s", normalized)
        return True

    def clear_active_proxy(self) -> None:
        """清除当前代理，回到直连模式"""
        self._active_proxy = None
        print("[代理管理] 已清除当前代理，切换为直连模式")
        logger.info("已清除当前代理")

    def get_active_proxy(self) -> Optional[str]:
        """获取当前启用的代理地址"""
        return self._active_proxy

    # -------------------- 备选列表操作 --------------------
    def add_backup_proxy(self, proxy_url: str) -> bool:
        """添加备选代理"""
        normalized = self._normalize_proxy(proxy_url)
        if not normalized:
            logger.error("[代理管理] 添加代理失败：地址为空")
            return False

        if normalized in self._proxy_list:
            print(f"[代理管理] 代理已存在: {normalized}")
            return True

        self._proxy_list.append(normalized)
        print(f"[代理管理] 已添加备选代理: {normalized}")
        logger.info("已添加备选代理 %s", normalized)
        return True

    def remove_backup_proxy(self, proxy_url: str) -> bool:
        """移除备选代理"""
        normalized = self._normalize_proxy(proxy_url)
        if not normalized:
            return False

        if normalized in self._proxy_list:
            self._proxy_list.remove(normalized)
            print(f"[代理管理] 已移除备选代理: {normalized}")
            logger.info("已移除备选代理 %s", normalized)

            if self._active_proxy == normalized:
                self._active_proxy = None
            return True

        return False

    def list_backups(self) -> List[str]:
        """返回备选代理列表副本"""
        return list(self._proxy_list)

    def clear_backups(self) -> None:
        """清空备选代理列表"""
        self._proxy_list.clear()
        print("[代理管理] 已清空备选代理列表")
        logger.info("已清空备选代理列表")

    # -------------------- 辅助方法 --------------------
    def ensure_active_in_list(self) -> None:
        """保证当前代理在备选列表中"""
        if self._active_proxy and self._active_proxy not in self._proxy_list:
            self._proxy_list.append(self._active_proxy)


# 全局代理管理器实例
_proxy_manager: Optional[ProxyPoolManager] = None


def get_proxy_manager() -> ProxyPoolManager:
    """获取全局代理管理器实例"""
    global _proxy_manager
    if _proxy_manager is None:
        _proxy_manager = ProxyPoolManager()
    return _proxy_manager
