"""
日志工厂
========
统一的日志格式；同时输出到文件和控制台。
"""

from __future__ import annotations

import logging
import os
import sys
from datetime import datetime

from config.settings import PATHS


def get_logger(name: str = "layer1") -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger  # 避免重复添加 handler

    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter(
        "[%(asctime)s] %(levelname)-8s %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # 控制台
    sh = logging.StreamHandler(sys.stdout)
    sh.setLevel(logging.INFO)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    # 文件
    os.makedirs(PATHS.logs_dir, exist_ok=True)
    log_file = os.path.join(
        PATHS.logs_dir, f"layer1_{datetime.now():%Y%m%d}.log"
    )
    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger