"""ch33 测试装配：把被守护模块目录注入 sys.path。

lab 口径是「单文件可跑」，不是包——不建 __init__.py，用 sys.path
注入让 tests/ 能 import 同级 gate_demo（ch21 conftest 同款手法）。
"""
from __future__ import annotations

import sys
from pathlib import Path

MODULE_DIR = Path(__file__).resolve().parent.parent
if str(MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(MODULE_DIR))
