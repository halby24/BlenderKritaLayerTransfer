import os
from typing import Optional
from .ui import BLTDocker
from .context import ctx
from krita import *
from PyKrita.krita import *

class BLTExtension(Extension):

    def __init__(self, parent: Optional[QObject]):
        # これは親クラスを初期化します。サブクラス化の際に重要です。
        super().__init__(parent)
        
        # ImageMagickパスを設定
        current_dir = os.path.dirname(os.path.abspath(__file__))
        imagemagick_path = os.path.join(current_dir, "bin")
        ctx.set('image_magic_path', imagemagick_path)

    def setup(self):
        pass

    def createActions(self, window: Window):
        pass


# そして拡張機能を Krita の拡張機能一覧に追加します:
Krita.instance().addExtension(BLTExtension(Krita.instance()))

Krita.instance().addDockWidgetFactory(
    DockWidgetFactory(
        "BlenderLayerTransfer", DockWidgetFactoryBase.DockPosition.DockRight, BLTDocker
    )
)
