"""ペイントツール用RPCサーバー実装（Krita/Photoshop等）"""
from typing import List, Optional
import os
from tabella import Tabella
from layer_models import LayerNode
from rpc_models import (
    SetDirectoryInput, SetDirectoryResult,
    PushStructureInput, PushStructureResult
)
from protocols import PainterServerProtocol


class PainterServer(PainterServerProtocol):
    """ペイントツール RPCサーバー実装"""
    
    def __init__(self):
        self.image_directory: str = ""
        self.app = Tabella(title="Painter RPC Server", version="1.0.0")
        self.current_structure: Optional[List[LayerNode]] = None
        self._register_methods()
    
    def _register_methods(self):
        """Tabellaメソッドを登録"""
        # 共通メソッド
        self.app.method()(self.set_directory)
        
        # Painter固有メソッド
        self.app.method(name="layers.pushStructure")(self.layers_push_structure)
    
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
    
    async def layers_push_structure(self, inp: PushStructureInput) -> PushStructureResult:
        """
        ペイントツールからレイヤー構造を受信して処理
        TODO: 実際のペイントツールAPIとの統合を実装
        """
        try:
            # 受信したレイヤー構造を保存
            self.current_structure = inp.structure
            
            # 再帰的に全レイヤー数をカウント
            def count_all_layers(nodes: List[LayerNode]) -> int:
                count = 0
                for node in nodes:
                    count += 1
                    if node.children:
                        count += count_all_layers(node.children)
                return count
            
            total_layers = count_all_layers(inp.structure)
            
            # 同期モードに応じた処理
            if inp.options:
                sync_mode = inp.options.sync_mode
                
                if sync_mode == "replace":
                    # 完全置換
                    print(f"レイヤー構造を完全置換: {total_layers}レイヤー")
                elif sync_mode == "merge":
                    # マージ処理
                    print(f"レイヤー構造をマージ: {total_layers}レイヤー")
                elif sync_mode == "update":
                    # 更新のみ
                    print(f"レイヤー構造を更新: {total_layers}レイヤー")
                
                # 画像データ処理
                if inp.options.include_image_data:
                    print("画像データを含む処理を実行")
            
            # レイヤー情報をログ出力
            def log_layer_tree(nodes: List[LayerNode], indent: int = 0):
                for node in nodes:
                    prefix = "  " * indent
                    print(f"{prefix}- {node.name} (type: {node.type}, id: {node.id})")
                    if node.children:
                        log_layer_tree(node.children, indent + 1)
            
            print("受信したレイヤー構造:")
            log_layer_tree(inp.structure)
            
            return PushStructureResult(
                success=True,
                received_layer_count=total_layers,
                operations=None,  # TODO: 実際の操作履歴を記録
                errors=None
            )
            
        except Exception as e:
            print(f"レイヤー構造の処理エラー: {e}")
            return PushStructureResult(
                success=False,
                received_layer_count=0,
                operations=None,
                errors=[{
                    "code": "PUSH_ERROR",
                    "message": str(e),
                    "details": None
                }]
            )


# サーバーインスタンスを作成
server = PainterServer()
app = server.app