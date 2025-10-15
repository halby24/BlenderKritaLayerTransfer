"""pytestの設定とモック"""

import importlib
import os
import sys
from unittest.mock import MagicMock


def _ensure_module(name: str):
    """Import the module if available, otherwise register a MagicMock."""

    if name in sys.modules:
        return
    try:
        importlib.import_module(name)
    except ModuleNotFoundError:
        sys.modules[name] = MagicMock()


# Kritaはテスト環境に存在しないためモックする
for module_name in ["krita", "PyKrita", "PyKrita.krita"]:
    _ensure_module(module_name)

# PyQt5は依存として追加済み。もし環境に存在しなければモックする。
for module_name in ["PyQt5", "PyQt5.QtWidgets", "PyQt5.QtCore", "PyQt5.QtGui"]:
    _ensure_module(module_name)

# 親ディレクトリをPYTHONPATHに追加
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)
