"""pytestの設定とモック"""

import sys
import os
from unittest.mock import MagicMock

# まずモックモジュールをロード(他のインポートより前に実行)
sys.modules['PyQt5'] = MagicMock()
sys.modules['PyQt5.QtWidgets'] = MagicMock()
sys.modules['PyQt5.QtCore'] = MagicMock()
sys.modules['PyQt5.QtGui'] = MagicMock()
sys.modules['krita'] = MagicMock()
sys.modules['PyKrita'] = MagicMock()
sys.modules['PyKrita.krita'] = MagicMock()

# 親ディレクトリをPYTHONPATHに追加
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)
