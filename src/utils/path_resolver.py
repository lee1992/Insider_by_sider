"""
路径解析器
==========
确保所有必需目录存在；兼容脚本 / 交互环境。
"""

from __future__ import annotations

import os
from config.settings import PATHS


def ensure_dirs() -> None:
    """创建全部必需目录（幂等操作）。"""
    for d in [PATHS.pools_dir, PATHS.output_dir, PATHS.history_dir, PATHS.logs_dir]:
        os.makedirs(d, exist_ok=True)