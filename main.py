#!/usr/bin/env python3
"""
main.py — Layer 1 股票池生成器统一入口
========================================
用法：
  1. 终端运行：      python main.py
  2. 强制更新：      python main.py --force
  3. PyCharm/Jupyter: 全选本文件代码运行即可
"""

from __future__ import annotations

import sys
import os

# ──────────────────────────────────────────────
# 交互环境路径兼容
# ──────────────────────────────────────────────
try:
    _SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:
    _SCRIPT_DIR = os.getcwd()

# 确保项目根目录在 sys.path 中
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

# ──────────────────────────────────────────────
# 初始化
# ──────────────────────────────────────────────
from src.utils.path_resolver import ensure_dirs  # noqa: E402
from src.utils.logger import get_logger  # noqa: E402

ensure_dirs()
logger = get_logger("main")

# ──────────────────────────────────────────────
# 主流程
# ──────────────────────────────────────────────

def main() -> None:
    """主入口函数。"""
    # 解析命令行参数
    force = "--force" in sys.argv or "-f" in sys.argv

    try:
        from src.strategies.layer1_pool_gen import run  # noqa: E402
        result = run(force=force)

        if result:
            logger.info(f"\n🎉 股票池已生成: {result}")
        else:
            logger.info("\n⏭️  本次未触发更新（未到周期），已使用缓存数据。")

    except Exception as exc:
        logger.exception(f"❌ Layer 1 执行异常: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()

# ──────────────────────────────────────────────
# Jupyter / IPython 兼容：直接 "全选运行" 时也能执行
# ──────────────────────────────────────────────
# 检测是否在交互环境中
try:
    _ip = get_ipython()  # type: ignore  # noqa: F821
    # 如果走到这里说明在 Jupyter/IPython 中
    logger.info("检测到交互环境 (Jupyter/IPython)，自动执行 main()...")
    main()
except NameError:
    # 标准 Python 解释器，已由 if __name__ == "__main__" 触发
    pass