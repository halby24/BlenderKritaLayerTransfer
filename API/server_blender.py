"""Blender用RPCサーバー実装"""
from typing import List, Optional
import os
from tabella import Tabella
from layer_models import LayerNode, LayerType, BlendMode
from rpc_models import (
    SetDirectoryInput, SetDirectoryResult,
    PullStructureInput
)
from protocols import BlenderServerProtocol


class BlenderServer(BlenderServerProtocol):
    """Blender RPCサーバー実装"""
    
    def __init__(self):
        self.image_directory: str = ""
        self.app = Tabella(title="Blender RPC Server", version="1.0.0")
        self._register_methods()
    
    def _register_methods(self):
        """Tabellaメソッドを登録"""
        # 共通メソッド
        self.app.method()(self.set_directory)
        
        # Blender固有メソッド
        self.app.method(name="layers.pullStructure")(self.layers_pull_structure)
    
    async def set_directory(self, inp: SetDirectoryInput) -> SetDirectoryResult:
        """画像ディレクトリを設定"""
        try:
            # ディレクトリが存在するか確認
            if not os.path.exists(inp.directory):
                # ディレクトリを作成
                os.makedirs(inp.directory, exist_ok=True)
            
            self.image_directory = inp.directory
            return SetDirectoryResult(success=True)
        except Exception as e:
            print(f"ディレクトリ設定エラー: {e}")
            return SetDirectoryResult(success=False)
    
    async def layers_pull_structure(self, inp: PullStructureInput) -> List[LayerNode]:
        """
        Blenderから現在のレイヤー構造を取得
        TODO: 実際のBlender APIとの統合を実装
        """
        # ダミー実装: サンプルレイヤー構造を返す
        sample_structure = [
            LayerNode(
                id="layer_1",
                name="Background",
                type=LayerType.PAINT,
                visible=True,
                opacity=1.0,
                blend_mode=BlendMode.NORMAL
            ),
            LayerNode(
                id="group_1",
                name="Character",
                type=LayerType.GROUP,
                visible=True,
                opacity=1.0,
                blend_mode=BlendMode.PASS_THROUGH,
                children=[
                    LayerNode(
                        id="layer_2",
                        name="Line Art",
                        type=LayerType.PAINT,
                        visible=True,
                        opacity=1.0,
                        blend_mode=BlendMode.NORMAL
                    ),
                    LayerNode(
                        id="layer_3",
                        name="Base Color",
                        type=LayerType.PAINT,
                        visible=True,
                        opacity=0.8,
                        blend_mode=BlendMode.MULTIPLY
                    )
                ]
            )
        ]
        
        # 特定のレイヤーIDが指定されている場合はフィルタリング
        if inp.options and inp.options.layer_ids:
            filtered = []
            for layer in sample_structure:
                if layer.id in inp.options.layer_ids:
                    filtered.append(layer)
                # 子レイヤーもチェック
                if layer.children:
                    for child in layer.children:
                        if child.id in inp.options.layer_ids:
                            filtered.append(child)
            return filtered
        
        return sample_structure


# サーバーインスタンスを作成
server = BlenderServer()
app = server.app