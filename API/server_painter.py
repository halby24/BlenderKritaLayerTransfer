"""ペイントツール用RPCサーバー実装（Krita/Photoshop等）"""
from typing import Optional
from tabella import Tabella
from protocols import PainterServerProtocol


class PainterServer:
    """ペイントツールRPCサーバー（Protocol実装を注入）"""

    def __init__(
        self,
        implementation: PainterServerProtocol,
        title: str = "Painter RPC Server",
        version: str = "1.0.0"
    ):
        self.impl = implementation
        self.app = Tabella(title=title, version=version)
        self._register_methods()

    def _register_methods(self):
        """Tabellaメソッドを登録"""
        self.app.method()(self.impl.set_directory)
        self.app.method(name="layers.pushStructure")(self.impl.layers_push_structure)
