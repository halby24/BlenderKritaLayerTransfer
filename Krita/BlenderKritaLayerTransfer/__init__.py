from .ui import BLTDocker
from krita import *

class BLTExtension(Extension):

    def __init__(self, parent):
        # これは親クラスを初期化します。サブクラス化の際に重要です。
        super().__init__(parent)

    def setup(self):
        pass

    def createActions(self, window):
        pass


# そして拡張機能を Krita の拡張機能一覧に追加します:
Krita.instance().addExtension(BLTExtension(Krita.instance()))

Krita.instance().addDockWidgetFactory(
    DockWidgetFactory(
        "BlenderLayerTransfer", DockWidgetFactoryBase.DockRight, BLTDocker
    )
)
