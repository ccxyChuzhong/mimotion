# -*- coding: utf8 -*-
"""
代理可用性检查模块
在执行请求前检查代理是否可用，如果不可用则使用直连
"""
import requests
import logging
import time

logger = logging.getLogger(__name__)


class ProxyChecker:
    """代理可用性检查器"""
    
    # 测试代理的多个URL，使用不同的服务确保可靠性
    TEST_URLS = [
        'https://www.baidu.com',
        'http://www.qq.com',
    ]
    
    # 连接超时时间（秒）
    TIMEOUT = 5
    
    # 代理检查结果缓存，避免频繁检查同一个代理
    _cache = {}
    _cache_expire = 300  # 缓存过期时间（秒）
    
    @classmethod
    def check_proxy(cls, proxy_config: dict, timeout: int = TIMEOUT) -> bool:
        """
        检查代理是否可用
        
        Args:
            proxy_config: 代理配置字典，格式为 {'http': '...', 'https': '...'}
            timeout: 检查超时时间（秒）
            
        Returns:
            True 如果代理可用，False 则代理不可用
        """
        if proxy_config is None:
            return True  # 直连模式始终可用
        
        # 生成缓存键
        cache_key = cls._get_cache_key(proxy_config)
        
        # 检查缓存
        if cache_key in cls._cache:
            cached_result, cached_time = cls._cache[cache_key]
            if time.time() - cached_time < cls._cache_expire:
                result_str = "✓ 可用" if cached_result else "✗ 不可用"
                print(f"[代理检查] {cls._get_proxy_addr(proxy_config)} {result_str} (缓存命中)")
                logger.info(f"代理 {cls._get_proxy_addr(proxy_config)} {result_str} (缓存命中)")
                return cached_result
        
        # 检查代理可用性
        for test_url in cls.TEST_URLS:
            try:
                print(f"[代理检查] 检测代理 {cls._get_proxy_addr(proxy_config)} 连接到 {test_url}...")
                response = requests.get(
                    test_url,
                    proxies=proxy_config,
                    timeout=timeout,
                    allow_redirects=False
                )
                
                # 如果获得任何 2xx 或 3xx 响应，则认为代理可用
                if 200 <= response.status_code < 400:
                    print(f"[代理检查] ✓ 代理 {cls._get_proxy_addr(proxy_config)} 可用 (状态码: {response.status_code})")
                    logger.info(f"代理 {cls._get_proxy_addr(proxy_config)} 可用")
                    
                    # 缓存结果
                    cls._cache[cache_key] = (True, time.time())
                    return True
                    
            except requests.exceptions.Timeout:
                logger.debug(f"代理连接超时: {test_url}")
                continue
            except requests.exceptions.ConnectionError:
                logger.debug(f"代理连接错误: {test_url}")
                continue
            except Exception as e:
                logger.debug(f"代理检查异常: {e}")
                continue
        
        # 所有测试都失败，代理不可用
        print(f"[代理检查] ✗ 代理 {cls._get_proxy_addr(proxy_config)} 不可用，将使用直连")
        logger.warning(f"代理 {cls._get_proxy_addr(proxy_config)} 不可用")
        
        # 缓存结果
        cls._cache[cache_key] = (False, time.time())
        return False
    
    @classmethod
    def get_effective_proxy(cls, proxy_config: dict, timeout: int = TIMEOUT) -> dict:
        """
        获取有效的代理配置
        如果代理不可用，自动返回 None (直连)
        
        Args:
            proxy_config: 代理配置字典
            timeout: 检查超时时间（秒）
            
        Returns:
            代理配置字典或 None (直连)
        """
        if proxy_config is None:
            return None
        
        if cls.check_proxy(proxy_config, timeout):
            return proxy_config
        else:
            # 代理不可用，返回 None 使用直连
            print(f"[代理检查] 已切换到直连模式")
            return None
    
    @classmethod
    def clear_cache(cls):
        """清除缓存"""
        cls._cache.clear()
        print("[代理检查] 已清除缓存")
    
    @classmethod
    def _get_cache_key(cls, proxy_config: dict) -> str:
        """生成缓存键"""
        if not proxy_config:
            return "direct"
        https_proxy = proxy_config.get('https', '')
        http_proxy = proxy_config.get('http', '')
        return f"{https_proxy}|{http_proxy}"
    
    @classmethod
    def _get_proxy_addr(cls, proxy_config: dict) -> str:
        """获取代理地址字符串"""
        if not proxy_config:
            return "直连"
        return proxy_config.get('https', proxy_config.get('http', '未知'))


def get_proxy_checker() -> ProxyChecker:
    """获取代理检查器实例"""
    return ProxyChecker
