import sys
import os
from pathlib import Path
from constants import PLUGIN_NAME

# .venv内のパッケージをパスに追加
venv_site_packages = Path(os.path.dirname(__file__)) / ".venv" / "Lib" / "site-packages"
print(venv_site_packages)
if venv_site_packages.exists() and str(venv_site_packages) not in sys.path:
    sys.path.insert(0, str(venv_site_packages))

from typing import Optional
from .ui import BLTDocker
from .context import ctx
from krita import *
from PyKrita.krita import *
from PyQt5.QtCore import *

class BLTExtension(Extension):
    def __init__(self, parent: Optional[QObject]):
        # これは親クラスを初期化します。サブクラス化の際に重要です。
        super().__init__(parent)

    def setup(self):
        pass

    def createActions(self, window: Window):
        pass


# そして拡張機能を Krita の拡張機能一覧に追加します:
Krita.instance().addExtension(BLTExtension(Krita.instance()))

Krita.instance().addDockWidgetFactory(
    DockWidgetFactory(
        PLUGIN_NAME, DockWidgetFactoryBase.DockPosition.DockRight, BLTDocker
    )
)
