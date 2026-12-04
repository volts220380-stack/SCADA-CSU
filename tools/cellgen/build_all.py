"""Пересобирает все библиотеки блоков ячеек (запуск из корня репозитория):

    python tools/cellgen/build_all.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import hmh, kru, krue_adapter, krus, kso_t, sm6  # noqa: E402

for mod in (krue_adapter, kso_t, krus, kru, sm6, hmh):
    mod.main()
