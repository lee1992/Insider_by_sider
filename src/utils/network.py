"""
网络 & 代理工具
===============
代理连通性检查；带重试的 GET 请求。
"""

from __future__ import annotations

import requests
from config.settings import PROXY
from src.utils.logger import get_logger

logger = get_logger("network")

# ──────────────────────────────────────────────
# ANSI 颜色 （终端醒目提示）
# ──────────────────────────────────────────────
_RED = "\033[91m"
_YELLOW = "\033[93m"
_RESET = "\033[0m"


class ProxyError(RuntimeError):
    """代理不可用时抛出，携带人类可读的排查步骤。"""
    pass


def check_proxy(timeout: int = 10) -> bool:
    """
    检测 V2rayN 代理是否可用。
    成功返回 True；失败抛出 ProxyError（含排查提示）。
    """
    test_url = "https://en.wikipedia.org/wiki/Main_Page"
    try:
        resp = requests.get(test_url, proxies=PROXY.as_dict, timeout=timeout)
        resp.raise_for_status()
        logger.info("✅ 代理连通性检查通过 (Wikipedia 可达)")
        return True
    except Exception as exc:
        msg = (
            f"\n{_RED}{'=' * 60}\n"
            f"  ❌ 代理连接失败！无法访问 Wikipedia\n"
            f"{'=' * 60}{_RESET}\n"
            f"{_YELLOW}"
            f"  请逐项排查：\n"
            f"  1. V2rayN 是否已启动？\n"
            f"  2. 代理端口是否为 10809？（当前配置: {PROXY.http}）\n"
            f"  3. 系统代理模式是否为 '全局' 或 '规则'？\n"
            f"  4. 防火墙 / 杀毒软件是否拦截了本地代理？\n"
            f"{_RESET}\n"
            f"  原始错误: {exc}\n"
        )
        logger.error(msg)
        raise ProxyError(msg) from exc


def safe_get(url: str, retries: int = 3, timeout: int = 30) -> requests.Response:
    """带重试的 GET 请求（自动走代理）。"""
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, proxies=PROXY.as_dict, timeout=timeout)
            resp.raise_for_status()
            return resp
        except Exception as exc:
            last_exc = exc
            logger.warning(f"请求失败 (第 {attempt}/{retries} 次): {url} -> {exc}")
    raise RuntimeError(f"请求 {url} 在 {retries} 次重试后仍然失败: {last_exc}")