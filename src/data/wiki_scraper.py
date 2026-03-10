"""
Wikipedia 数据爬取器
====================
从 Wikipedia 抓取 S&P 500 / NASDAQ-100 / DJIA 成分股列表。

设计原则
--------
- 每个指数一个独立函数，返回统一的 ``pd.DataFrame``。
- 所有函数内部已完成数据清洗（ticker / company_name 拆分，非法代码过滤）。
- 网络异常由调用方统一处理（此处只负责抓取 + 解析）。
"""

from __future__ import annotations

import re
from typing import List

import pandas as pd
from bs4 import BeautifulSoup

from config.settings import WIKI_URLS, TIER
from src.utils.logger import get_logger
from src.utils.network import safe_get

logger = get_logger("wiki_scraper")

# ──────────────────────────────────────────────
# 通用清洗
# ──────────────────────────────────────────────
_TICKER_PATTERN = re.compile(r"^[A-Z]{1,8}(\.[A-Z])?$")  # e.g. BRK.B


def _is_valid_ticker(text: str) -> bool:
    """判断是否为合法的美股 ticker（<= 8 字符，无空格，纯大写字母/点号）。"""
    text = text.strip()
    if not text or " " in text:
        return False
    return bool(_TICKER_PATTERN.match(text))


def _clean_ticker(raw: str) -> str:
    """清洗 ticker 原始文本（去除注脚、换行等）。"""
    # Wikipedia 有时会附带脚注引用，如 "AMZN[note 1]"
    cleaned = re.sub(r"\[.*?]", "", raw).strip().upper()
    # 部分页面会用 Class B 等后缀
    cleaned = cleaned.replace("\n", "").replace("\r", "")
    return cleaned


def _build_df(
    tickers: List[str],
    company_names: List[str],
    tier: int,
    exchange: str = "",
) -> pd.DataFrame:
    """构造统一的 DataFrame 结构。"""
    records = []
    for t, c in zip(tickers, company_names):
        t_clean = _clean_ticker(t)
        if not _is_valid_ticker(t_clean):
            logger.debug(f"丢弃非法 ticker: '{t}' (清洗后: '{t_clean}'), company='{c}'")
            continue
        records.append(
            {
                "ticker": t_clean,
                "company_name": c.strip(),
                "exchange": exchange,
                "tier": tier,
                "tier_name": TIER.name_map.get(tier, "unknown"),
            }
        )
    df = pd.DataFrame(records)
    df = df.drop_duplicates(subset=["ticker"], keep="first").reset_index(drop=True)
    logger.info(f"[Tier {tier}] 解析完成: {len(df)} 只有效标的")
    return df


# ──────────────────────────────────────────────
# S&P 500
# ──────────────────────────────────────────────
def fetch_sp500() -> pd.DataFrame:
    """从 Wikipedia 抓取 S&P 500 成分股。"""
    logger.info(f"正在抓取 S&P 500 ... URL: {WIKI_URLS.sp500}")
    resp = safe_get(WIKI_URLS.sp500)
    soup = BeautifulSoup(resp.text, "lxml")

    # 第一个 wikitable 即为成分股表
    table = soup.find("table", {"id": "constituents"})
    if table is None:
        # 回退：取页面中第一个 wikitable
        table = soup.find("table", {"class": "wikitable"})
    if table is None:
        raise ValueError("未找到 S&P 500 成分股表格，Wikipedia 页面结构可能已变更。")

    rows = table.find_all("tr")[1:]  # 跳过表头
    tickers, names = [], []
    for row in rows:
        cols = row.find_all("td")
        if len(cols) >= 2:
            tickers.append(cols[0].get_text())
            names.append(cols[1].get_text())

    return _build_df(tickers, names, tier=TIER.SP500, exchange="NYSE/NASDAQ")


# ──────────────────────────────────────────────
# NASDAQ-100
# ──────────────────────────────────────────────
def fetch_nasdaq100() -> pd.DataFrame:
    """从 Wikipedia 抓取 NASDAQ-100 成分股。"""
    logger.info(f"正在抓取 NASDAQ-100 ... URL: {WIKI_URLS.nasdaq100}")
    resp = safe_get(WIKI_URLS.nasdaq100)
    soup = BeautifulSoup(resp.text, "lxml")

    # 尝试多个表的定位策略
    table = None
    # 策略1: 找 id="constituents" 的表
    table = soup.find("table", {"id": "constituents"})
    if table is None:
        # 策略2: 找所有 wikitable，选行数最接近100的
        all_tables = soup.find_all("table", {"class": "wikitable"})
        best_table, best_diff = None, float("inf")
        for t in all_tables:
            row_count = len(t.find_all("tr")) - 1
            diff = abs(row_count - 100)
            if diff < best_diff:
                best_diff = diff
                best_table = t
        table = best_table

    if table is None:
        raise ValueError("未找到 NASDAQ-100 成分股表格，Wikipedia 页面结构可能已变更。")

    rows = table.find_all("tr")[1:]
    tickers, names = [], []
    for row in rows:
        cols = row.find_all("td")
        if len(cols) >= 2:
            # NASDAQ-100 页面有时 ticker 在第二列, company 在第一列
            col0 = cols[0].get_text().strip()
            col1 = cols[1].get_text().strip()
            if _is_valid_ticker(_clean_ticker(col1)) and not _is_valid_ticker(_clean_ticker(col0)):
                tickers.append(col1)
                names.append(col0)
            else:
                tickers.append(col0)
                names.append(col1)

    return _build_df(tickers, names, tier=TIER.NASDAQ100, exchange="NASDAQ")


# ──────────────────────────────────────────────
# DJIA
# ──────────────────────────────────────────────
def fetch_djia() -> pd.DataFrame:
    """从 Wikipedia 抓取 DJIA 成分股。"""
    logger.info(f"正在抓取 DJIA ... URL: {WIKI_URLS.djia}")
    resp = safe_get(WIKI_URLS.djia)
    soup = BeautifulSoup(resp.text, "lxml")

    # DJIA 页面的成分股表格通常含 "Symbol" 列
    table = None
    all_tables = soup.find_all("table", {"class": "wikitable"})
    for t in all_tables:
        header = t.find("tr")
        if header:
            header_text = header.get_text().lower()
            if "symbol" in header_text or "ticker" in header_text:
                table = t
                break

    if table is None and all_tables:
        # 回退：行数最接近 30 的表
        best_table, best_diff = None, float("inf")
        for t in all_tables:
            row_count = len(t.find_all("tr")) - 1
            diff = abs(row_count - 30)
            if diff < best_diff:
                best_diff = diff
                best_table = t
        table = best_table

    if table is None:
        raise ValueError("未找到 DJIA 成分股表格，Wikipedia 页面结构可能已变更。")

    # 解析表头确定列索引
    header_row = table.find("tr")
    headers = [th.get_text().strip().lower() for th in header_row.find_all(["th", "td"])]

    symbol_idx, company_idx = None, None
    for i, h in enumerate(headers):
        if "symbol" in h or "ticker" in h:
            symbol_idx = i
        if "company" in h or "name" in h:
            company_idx = i

    if symbol_idx is None:
        # 默认假设第二列 symbol, 第一列 company
        symbol_idx, company_idx = 1, 0
    if company_idx is None:
        company_idx = 0 if symbol_idx != 0 else 1

    rows = table.find_all("tr")[1:]
    tickers, names = [], []
    for row in rows:
        cols = row.find_all(["td", "th"])
        if len(cols) > max(symbol_idx, company_idx):
            tickers.append(cols[symbol_idx].get_text())
            names.append(cols[company_idx].get_text())

    return _build_df(tickers, names, tier=TIER.DJIA, exchange="NYSE/NASDAQ")


# ──────────────────────────────────────────────
# 统一入口
# ──────────────────────────────────────────────
def fetch_all_wiki_indices() -> pd.DataFrame:
    """
    抓取全部三个指数并合并返回。
    如果某个指数抓取失败，记录错误但不中断（降级处理）。
    """
    frames: List[pd.DataFrame] = []
    for name, func in [
        ("NASDAQ-100", fetch_nasdaq100),
        ("DJIA", fetch_djia),
        ("S&P 500", fetch_sp500),
    ]:
        try:
            df = func()
            frames.append(df)
        except Exception as exc:
            logger.error(f"抓取 {name} 失败，跳过该指数: {exc}")

    if not frames:
        raise RuntimeError("所有 Wikipedia 指数均抓取失败，请检查网络 / 代理。")

    combined = pd.concat(frames, ignore_index=True)
    logger.info(f"Wikipedia 指数合计: {len(combined)} 条原始记录")
    return combined