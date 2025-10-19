import sys
import os
from pathlib import Path
from .constants import PLUGIN_NAME

# .venv内のパッケージをパスに追加
venv_site_packages_dir = Path(os.path.dirname(__file__)) / ".." / ".venv" / "Lib" / "site-packages"
modules_dir = Path(os.path.dirname(__file__)) / ".." / "modules"
if venv_site_packages_dir.exists() and str(venv_site_packages_dir) not in sys.path:
    sys.path.insert(0, str(venv_site_packages_dir))
    sys.path.insert(0, str(modules_dir))

from typing import Optional
from .ui import BLTDocker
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


def main():
    Krita.instance().addExtension(BLTExtension(Krita.instance()))

    Krita.instance().addDockWidgetFactory(
        DockWidgetFactory(
            PLUGIN_NAME, DockWidgetFactoryBase.DockPosition.DockRight, BLTDocker
        )
    )
