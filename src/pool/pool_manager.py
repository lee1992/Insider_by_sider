"""
股票池管理器 (核心)
==================
职责：
1. 加载 abnormal_pool / manual_pool
2. 合并 Wikipedia 指数数据
3. 按优先级去重
4. 30 天滚动窗口保护
5. 输出最终池 + 历史归档
"""

from __future__ import annotations

import glob
import os
import shutil
from datetime import datetime, timedelta
from typing import Optional

import pandas as pd

from config.settings import PATHS, POOL, TIER, DEFAULT_MANUAL_TICKERS
from src.utils.logger import get_logger

logger = get_logger("pool_mgr")

# ──────────────────────────────────────────────
# 时间戳常量
# ──────────────────────────────────────────────
_NOW = datetime.now()
_TS = _NOW.strftime("%Y%m%d_%H%M%S")
_TODAY_STR = _NOW.strftime("%Y-%m-%d %H:%M:%S")

# ──────────────────────────────────────────────
# 异常池加载
# ──────────────────────────────────────────────

def load_abnormal_pool() -> pd.DataFrame:
    """
    加载异常池 CSV。
    文件不存在时创建空文件并返回空 DataFrame。
    """
    path = PATHS.abnormal_pool_csv
    required_cols = ["ticker", "add_time", "reason"]

    if not os.path.isfile(path):
        logger.info(f"异常池文件不存在，创建空文件: {path}")
        df = pd.DataFrame(columns=required_cols)
        df.to_csv(path, index=False, encoding="utf-8-sig")
        return _tag_abnormal(df)

    df = pd.read_csv(path, dtype=str).fillna("")
    for col in required_cols:
        if col not in df.columns:
            df[col] = ""

    df["ticker"] = df["ticker"].str.strip().str.upper()
    df = df[df["ticker"] != ""].drop_duplicates(subset=["ticker"], keep="first")
    logger.info(f"异常池加载: {len(df)} 只标的")
    return _tag_abnormal(df)


def _tag_abnormal(df: pd.DataFrame) -> pd.DataFrame:
    df["tier"] = TIER.ABNORMAL
    df["tier_name"] = TIER.name_map[TIER.ABNORMAL]
    df["company_name"] = df.get("reason", "")
    df["exchange"] = ""
    return df


# ──────────────────────────────────────────────
# 手动池加载
# ──────────────────────────────────────────────

def load_manual_pool() -> pd.DataFrame:
    """
    加载手动添加池 TXT（每行一个代码）。
    文件不存在时用 DEFAULT_MANUAL_TICKERS 初始化。
    """
    path = PATHS.manual_pool_txt

    if not os.path.isfile(path):
        logger.info(f"手动池文件不存在，使用默认列表初始化: {path}")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(DEFAULT_MANUAL_TICKERS))

    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    tickers = []
    for line in lines:
        t = line.strip().upper()
        # 跳过空行和注释
        if t and not t.startswith("#"):
            tickers.append(t)

    tickers = list(dict.fromkeys(tickers))  # 去重保序

    df = pd.DataFrame({"ticker": tickers})
    df["company_name"] = ""
    df["exchange"] = ""
    df["tier"] = TIER.MANUAL
    df["tier_name"] = TIER.name_map[TIER.MANUAL]
    logger.info(f"手动池加载: {len(df)} 只标的")
    return df


# ──────────────────────────────────────────────
# 合并与去重
# ──────────────────────────────────────────────

def merge_pools(
    abnormal_df: pd.DataFrame,
    manual_df: pd.DataFrame,
    wiki_df: pd.DataFrame,
    existing_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """
    合并全部层级，按优先级去重。

    去重规则：
    - 以 ticker 为主键（大写统一后）。
    - 同一 ticker 出现在多个层级时，只保留优先级最高（tier 值最小）的记录。
    - 如果存在历史池 (existing_df)，保留其 in_pool_time 以遵循 30 天滚动窗口。
    """
    frames = [abnormal_df, manual_df, wiki_df]
    combined = pd.concat(frames, ignore_index=True)

    # 统一 ticker 大写
    combined["ticker"] = combined["ticker"].str.strip().str.upper()

    # 按优先级排序后去重
    combined = combined.sort_values("tier").drop_duplicates(
        subset=["ticker"], keep="first"
    ).reset_index(drop=True)

    # ── 入池时间管理 ──
    if existing_df is not None and "in_pool_time" in existing_df.columns:
        existing_df["ticker"] = existing_df["ticker"].str.strip().str.upper()
        time_map = existing_df.set_index("ticker")["in_pool_time"].to_dict()
        combined["in_pool_time"] = combined["ticker"].map(time_map)
    else:
        combined["in_pool_time"] = pd.NaT

    # 新入池的标的赋当前时间
    combined["in_pool_time"] = combined["in_pool_time"].fillna(_TODAY_STR)

    logger.info(
        f"合并后去重: {len(combined)} 只标的 "
        f"(Tier1={len(combined[combined.tier == TIER.ABNORMAL])}, "
        f"Tier2={len(combined[combined.tier == TIER.MANUAL])}, "
        f"Tier3={len(combined[combined.tier == TIER.NASDAQ100])}, "
        f"Tier4={len(combined[combined.tier == TIER.DJIA])}, "
        f"Tier5={len(combined[combined.tier == TIER.SP500])})"
    )

    return combined


# ──────────────────────────────────────────────
# 30 天窗口保护
# ──────────────────────────────────────────────

def apply_rolling_window_protection(
    new_pool: pd.DataFrame,
    old_pool: Optional[pd.DataFrame],
) -> pd.DataFrame:
    """
    30 天滚动窗口保护：
    - 如果旧池中某标的入池不足 30 天，即使新池已删除它，也必须保留。
    - 防止频繁订阅 / 取消订阅触碰富途限制。
    """
    if old_pool is None or old_pool.empty:
        return new_pool

    cutoff = _NOW - timedelta(days=POOL.rolling_window_days)
    old_pool = old_pool.copy()
    old_pool["ticker"] = old_pool["ticker"].str.strip().str.upper()

    if "in_pool_time" not in old_pool.columns:
        return new_pool

    old_pool["in_pool_time_dt"] = pd.to_datetime(
        old_pool["in_pool_time"], errors="coerce"
    )

    # 入池不足 30 天的旧标的
    protected = old_pool[
        old_pool["in_pool_time_dt"] > cutoff
    ].copy()

    if protected.empty:
        return new_pool

    # 找出被新池删除但仍在保护期内的标的
    new_tickers = set(new_pool["ticker"].values)
    protected_missing = protected[~protected["ticker"].isin(new_tickers)]

    if protected_missing.empty:
        return new_pool

    logger.info(
        f"30 天窗口保护: {len(protected_missing)} 只标的仍在保护期，强制保留: "
        f"{protected_missing['ticker'].tolist()}"
    )

    # 保留必要列
    keep_cols = [c for c in new_pool.columns if c in protected_missing.columns]
    protected_to_add = protected_missing[keep_cols].copy()

    result = pd.concat([new_pool, protected_to_add], ignore_index=True)
    result = result.drop_duplicates(subset=["ticker"], keep="first").reset_index(drop=True)
    return result


# ──────────────────────────────────────────────
# 历史归档
# ──────────────────────────────────────────────

def archive_history() -> None:
    """
    在生成新池之前，将旧版本归档到 history/ 目录。
    同时归档异常池和手动池。
    自动保留最近 max_history_versions 个版本。
    """
    os.makedirs(PATHS.history_dir, exist_ok=True)

    # 归档 layer1 最终池
    latest_csv = os.path.join(PATHS.output_dir, "layer1_stock_pool_latest.csv")
    if os.path.isfile(latest_csv):
        dst = os.path.join(PATHS.history_dir, f"layer1_final_pool_{_TS}.csv")
        shutil.copy2(latest_csv, dst)
        logger.info(f"历史归档: {dst}")

    # 归档异常池
    if os.path.isfile(PATHS.abnormal_pool_csv):
        dst = os.path.join(PATHS.history_dir, f"abnormal_pool_{_TS}.csv")
        shutil.copy2(PATHS.abnormal_pool_csv, dst)

    # 归档手动池
    if os.path.isfile(PATHS.manual_pool_txt):
        dst = os.path.join(PATHS.history_dir, f"manual_pool_{_TS}.txt")
        shutil.copy2(PATHS.manual_pool_txt, dst)

    # 清理多余的历史版本
    _cleanup_old_history()


def _cleanup_old_history() -> None:
    """保留最近 N 个版本，删除最旧的。"""
    patterns = ["layer1_final_pool_*.csv", "abnormal_pool_*.csv", "manual_pool_*.txt"]
    for pattern in patterns:
        files = sorted(glob.glob(os.path.join(PATHS.history_dir, pattern)))
        if len(files) > POOL.max_history_versions:
            to_delete = files[: len(files) - POOL.max_history_versions]
            for f in to_delete:
                os.remove(f)
                logger.debug(f"清理旧归档: {f}")


# ──────────────────────────────────────────────
# 最终输出
# ──────────────────────────────────────────────

def save_final_pool(pool_df: pd.DataFrame) -> str:
    """
    保存最终股票池：
    1. layer1_stock_pool_latest.csv — 覆盖式最新版（供程序读取）
    2. layer1_stock_pool_latest.txt — 纯 ticker 列表（供 Layer 2 读取）
    3. layer1_stock_pool_{timestamp}.csv — 带时间戳的归档版

    返回 latest CSV 的路径。
    """
    os.makedirs(PATHS.output_dir, exist_ok=True)

    # 排序
    pool_df = pool_df.sort_values(["tier", "ticker"]).reset_index(drop=True)

    # CSV（完整数据）
    latest_csv = os.path.join(PATHS.output_dir, "layer1_stock_pool_latest.csv")
    pool_df.to_csv(latest_csv, index=False, encoding="utf-8-sig")

    # 带时间戳版本
    ts_csv = os.path.join(PATHS.output_dir, f"layer1_stock_pool_{_TS}.csv")
    pool_df.to_csv(ts_csv, index=False, encoding="utf-8-sig")

    # TXT（纯代码，每行一个）
    latest_txt = os.path.join(PATHS.output_dir, "layer1_stock_pool_latest.txt")
    with open(latest_txt, "w", encoding="utf-8") as f:
        for ticker in pool_df["ticker"].values:
            f.write(ticker + "\n")

    logger.info(
        f"✅ 最终股票池已保存:\n"
        f"   CSV: {latest_csv}\n"
        f"   TXT: {latest_txt}\n"
        f"   归档: {ts_csv}\n"
        f"   标的总数: {len(pool_df)}"
    )

    return latest_csv


# ──────────────────────────────────────────────
# 加载已有池（用于增量更新和故障回退）
# ──────────────────────────────────────────────

def load_existing_pool() -> Optional[pd.DataFrame]:
    """尝试加载上一次成功生成的池。"""
    path = os.path.join(PATHS.output_dir, "layer1_stock_pool_latest.csv")
    if not os.path.isfile(path):
        logger.info("未找到历史股票池文件，将从头生成。")
        return None
    try:
        df = pd.read_csv(path, dtype=str).fillna("")
        logger.info(f"已加载历史股票池: {len(df)} 只标的 ({path})")
        return df
    except Exception as exc:
        logger.warning(f"加载历史股票池失败: {exc}")
        return None