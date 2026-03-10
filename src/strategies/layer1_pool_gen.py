"""
Layer 1 股票池生成器 — 策略入口
================================
编排全流程：
  更新周期检查 → 代理检查 → 归档历史 → 加载本地池
  → 抓取 Wikipedia → 合并去重 → 窗口保护 → 限额校验 → 保存输出
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

from config.settings import PATHS, POOL
from src.data.wiki_scraper import fetch_all_wiki_indices
from src.pool.pool_manager import (
    load_abnormal_pool,
    load_manual_pool,
    load_existing_pool,
    merge_pools,
    apply_rolling_window_protection,
    archive_history,
    save_final_pool,
)
from src.pool.subscription_guard import check_subscription_limit
from src.utils.logger import get_logger
from src.utils.network import check_proxy, ProxyError

logger = get_logger("layer1")


def _read_last_update() -> datetime | None:
    """读取上次成功更新的时间戳。"""
    if not os.path.isfile(PATHS.last_update_file):
        return None
    try:
        with open(PATHS.last_update_file, "r", encoding="utf-8") as f:
            ts_str = f.read().strip()
        return datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def _write_last_update() -> None:
    """写入本次更新时间戳。"""
    os.makedirs(os.path.dirname(PATHS.last_update_file), exist_ok=True)
    with open(PATHS.last_update_file, "w", encoding="utf-8") as f:
        f.write(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


def _should_update(force: bool = False) -> bool:
    """判断是否需要触发 Wikipedia 更新。"""
    if force:
        logger.info("🔄 强制更新模式")
        return True

    last = _read_last_update()
    if last is None:
        logger.info("首次运行，尚无更新记录。")
        return True

    elapsed = datetime.now() - last
    if elapsed >= timedelta(days=POOL.rolling_window_days):
        logger.info(
            f"距离上次更新已过 {elapsed.days} 天（阈值 {POOL.rolling_window_days} 天），触发更新。"
        )
        return True

    remaining = POOL.rolling_window_days - elapsed.days
    logger.info(
        f"距离上次更新仅 {elapsed.days} 天（阈值 {POOL.rolling_window_days} 天），"
        f"还需等待约 {remaining} 天。跳过 Wikipedia 抓取。"
    )
    return False


def run(force: bool = False) -> str | None:
    """
    执行 Layer 1 股票池生成。

    Parameters
    ----------
    force : bool
        为 True 时忽略 30 天周期检查，立即重新抓取。

    Returns
    -------
    str | None
        生成成功时返回最终 CSV 路径；跳过更新时返回 None。
    """
    logger.info("=" * 60)
    logger.info("Layer 1 股票池生成器启动")
    logger.info("=" * 60)

    # ── Step 0: 加载历史池 ──
    existing_pool = load_existing_pool()

    # ── Step 1: 更新周期检查 ──
    need_wiki_update = _should_update(force=force)

    # 即使不需要更新 Wiki，也重新加载本地的 abnormal / manual 池
    # 因为用户可能随时手动修改这些文件
    abnormal_df = load_abnormal_pool()
    manual_df = load_manual_pool()

    if not need_wiki_update:
        if existing_pool is not None:
            # 用旧的 wiki 数据 + 新的本地池做合并
            logger.info("使用缓存的 Wikipedia 数据 + 最新的本地池进行合并...")
            # 从旧池中提取 wiki 部分
            wiki_tiers = {3, 4, 5}
            old_wiki = existing_pool[
                existing_pool["tier"].astype(int).isin(wiki_tiers)
            ].copy() if "tier" in existing_pool.columns else __import__("pandas").DataFrame()

            pool_df = merge_pools(abnormal_df, manual_df, old_wiki, existing_pool)
            pool_df = apply_rolling_window_protection(pool_df, existing_pool)
            pool_df = check_subscription_limit(pool_df)
            archive_history()
            output_path = save_final_pool(pool_df)
            _summary(pool_df)
            return output_path
        else:
            logger.info("无历史缓存可用，必须执行首次抓取。")

    # ── Step 2: 代理检查 ──
    wiki_df = None
    try:
        check_proxy()
        # ── Step 3: 抓取 Wikipedia ──
        wiki_df = fetch_all_wiki_indices()
    except ProxyError:
        logger.warning("代理不可用，尝试回退到历史缓存...")
    except Exception as exc:
        logger.error(f"Wikipedia 抓取异常: {exc}，尝试回退到历史缓存...")

    # ── Step 3b: 回退到历史缓存 ──
    if wiki_df is None or wiki_df.empty:
        if existing_pool is not None:
            logger.warning("⚠️  使用历史缓存的 Wikipedia 数据（可能已过期）")
            wiki_tiers = {3, 4, 5}
            wiki_df = existing_pool[
                existing_pool["tier"].astype(int).isin(wiki_tiers)
            ].copy() if "tier" in existing_pool.columns else __import__("pandas").DataFrame()
        else:
            logger.error("❌ 无 Wikipedia 数据且无历史缓存，仅使用本地池（abnormal + manual）。")
            wiki_df = __import__("pandas").DataFrame()

    # ── Step 4: 归档历史 ──
    archive_history()

    # ── Step 5: 合并去重 ──
    pool_df = merge_pools(abnormal_df, manual_df, wiki_df, existing_pool)

    # ── Step 6: 30 天窗口保护 ──
    pool_df = apply_rolling_window_protection(pool_df, existing_pool)

    # ── Step 7: 订阅限额校验 ──
    pool_df = check_subscription_limit(pool_df)

    # ── Step 8: 保存 ──
    output_path = save_final_pool(pool_df)

    # ── Step 9: 更新时间戳 ──
    if wiki_df is not None and not wiki_df.empty:
        _write_last_update()

    _summary(pool_df)
    return output_path


def _summary(pool_df) -> None:
    """打印最终汇总。"""
    logger.info("\n" + "=" * 60)
    logger.info("📊 Layer 1 股票池生成完毕 — 汇总")
    logger.info("=" * 60)
    tier_summary = pool_df.groupby("tier_name").size()
    for name, count in tier_summary.items():
        logger.info(f"   {name:20s} : {count:>5d}")
    logger.info(f"   {'TOTAL':20s} : {len(pool_df):>5d}")
    logger.info(f"   安全阈值              : {POOL.safe_limit}")
    logger.info(f"   剩余额度              : {POOL.safe_limit - len(pool_df)}")
    logger.info("=" * 60)