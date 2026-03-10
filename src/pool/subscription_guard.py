"""
富途订阅限额守卫
================
负责：
- 30 天滚动窗口内标的数量的校验
- 超量时生成 over_limit 清单并终止自动流程
"""

from __future__ import annotations

import os
from datetime import datetime

import pandas as pd

from config.settings import POOL, PATHS, TIER
from src.utils.logger import get_logger

logger = get_logger("sub_guard")


def check_subscription_limit(pool_df: pd.DataFrame) -> pd.DataFrame:
    """
    校验合并后的池是否超过安全阈值 (900)。

    - 未超限：原样返回 DataFrame。
    - 超限：导出 over_limit_tickers CSV，抛出 OverLimitError。
    """
    total = len(pool_df)
    logger.info(f"当前合并后标的总数: {total} | 安全阈值: {POOL.safe_limit}")

    if total <= POOL.safe_limit:
        logger.info(f"✅ 未超限，剩余额度: {POOL.safe_limit - total}")
        return pool_df

    # ── 超限处理 ──
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = os.path.join(PATHS.output_dir, f"over_limit_tickers_{ts}.csv")

    # 按优先级排序，方便人工从低优先级末尾删减
    over_df = pool_df.sort_values(["tier", "ticker"]).reset_index(drop=True)
    over_df.to_csv(out_path, index=False, encoding="utf-8-sig")

    excess = total - POOL.safe_limit
    tier_counts = pool_df.groupby("tier_name").size().to_dict()

    msg = (
        f"\n{'=' * 60}\n"
        f"  ⚠️  超量警告！\n"
        f"  当前标的数: {total}，安全阈值: {POOL.safe_limit}，超出: {excess}\n"
        f"  各层级数量: {tier_counts}\n"
        f"  超量清单已导出: {out_path}\n"
        f"  请人工删减低优先级标的后重新运行。\n"
        f"{'=' * 60}\n"
    )
    logger.error(msg)
    raise OverLimitError(msg)


class OverLimitError(RuntimeError):
    """标的数超过富途订阅安全阈值时抛出。"""
    pass