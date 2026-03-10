"""
全局参数配置
============
所有可调参数集中管理，禁止在业务代码中硬编码魔法数字。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List

# ──────────────────────────────────────────────
# 路径解析（兼容脚本 / Jupyter / IPython）
# ──────────────────────────────────────────────
try:
    _THIS_DIR = os.path.dirname(os.path.abspath(__file__))
    PROJECT_ROOT = os.path.dirname(_THIS_DIR)
except NameError:
    # 交互环境中 __file__ 不存在
    PROJECT_ROOT = os.getcwd()

# 如果用户需要手动覆盖，可在此处硬编码：
# PROJECT_ROOT = r"D:\projects\informer_identify"


@dataclass(frozen=True)
class PathConfig:
    """路径配置（全部基于 PROJECT_ROOT 派生）"""
    root: str = PROJECT_ROOT

    # 人工维护池
    pools_dir: str = field(default_factory=lambda: os.path.join(PROJECT_ROOT, "pools"))
    abnormal_pool_csv: str = field(
        default_factory=lambda: os.path.join(PROJECT_ROOT, "pools", "abnormal_pool.csv")
    )
    manual_pool_txt: str = field(
        default_factory=lambda: os.path.join(PROJECT_ROOT, "pools", "manual_pool.txt")
    )

    # 输出
    output_dir: str = field(default_factory=lambda: os.path.join(PROJECT_ROOT, "output"))
    last_update_file: str = field(
        default_factory=lambda: os.path.join(PROJECT_ROOT, "output", "last_update.txt")
    )

    # 历史归档
    history_dir: str = field(default_factory=lambda: os.path.join(PROJECT_ROOT, "history"))

    # 日志
    logs_dir: str = field(default_factory=lambda: os.path.join(PROJECT_ROOT, "logs"))


@dataclass(frozen=True)
class ProxyConfig:
    """V2rayN 代理配置"""
    http: str = "http://127.0.0.1:10809"
    https: str = "http://127.0.0.1:10809"

    @property
    def as_dict(self) -> Dict[str, str]:
        return {"http": self.http, "https": self.https}


@dataclass(frozen=True)
class PoolConfig:
    """股票池业务参数"""
    # 富途订阅硬限制
    futu_hard_limit: int = 1000
    # 安全阈值
    safe_limit: int = 900
    # 滚动窗口（天）
    rolling_window_days: int = 30
    # 历史归档最大保留数量
    max_history_versions: int = 30


@dataclass(frozen=True)
class TierConfig:
    """优先级定义（数值越小优先级越高）"""
    ABNORMAL: int = 1
    MANUAL: int = 2
    NASDAQ100: int = 3
    DJIA: int = 4
    SP500: int = 5

    # 层级名称映射
    @property
    def name_map(self) -> Dict[int, str]:
        return {
            self.ABNORMAL: "abnormal_pool",
            self.MANUAL: "manual_pool",
            self.NASDAQ100: "nasdaq100",
            self.DJIA: "djia",
            self.SP500: "sp500",
        }


@dataclass(frozen=True)
class WikiURLConfig:
    """Wikipedia 数据源 URL"""
    sp500: str = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    nasdaq100: str = "https://en.wikipedia.org/wiki/Nasdaq-100"
    djia: str = "https://en.wikipedia.org/wiki/Dow_Jones_Industrial_Average"


# ──────────────────────────────────────────────
# 全局单例
# ──────────────────────────────────────────────
PATHS = PathConfig()
PROXY = ProxyConfig()
POOL = PoolConfig()
TIER = TierConfig()
WIKI_URLS = WikiURLConfig()

# 手动池默认内容（首次生成时写入文件）
DEFAULT_MANUAL_TICKERS: List[str] = [
    # --- FAANG / Mega Cap ---
    "AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "TSLA",
    # --- 中概股 ---
    "BABA", "JD", "PDD", "BIDU", "NIO", "XPEV", "LI", "TME", "BILI",
    # --- 热门 ETF ---
    "SPY", "QQQ", "IWM", "DIA", "XLF", "XLE", "XLK",
    "ARKK", "SOXL", "TQQQ", "UVXY", "VIX",
    # --- 其他关注 ---
    "AMD", "INTC", "MU", "SMCI", "ARM", "COIN", "MSTR",
]