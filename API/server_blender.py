"""Blender用RPCサーバー実装"""
from tabella import Tabella
from protocols import BlenderServerProtocol


class BlenderServer:
    """Blender RPCサーバー（Protocol実装を注入）"""

    def __init__(
        self,
        implementation: BlenderServerProtocol,
        title: str = "Blender RPC Server",
        version: str = "1.0.0"
    ):
        self.impl = implementation
        self.app = Tabella(title=title, version=version)
        self._register_methods()

    def _register_methods(self):
        """Tabellaメソッドを登録"""
        self.app.method()(self.impl.set_directory)
        self.app.method(name="layers.pullStructure")(self.impl.layers_pull_structure)
