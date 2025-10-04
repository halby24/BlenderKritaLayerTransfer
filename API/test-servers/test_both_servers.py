"""両方のサーバーを同時に起動するテストスクリプト"""
import sys
import time
from pathlib import Path
from typing import List, Optional, Dict, Any

# APIディレクトリをパスに追加
api_dir = Path(__file__).parent.parent
sys.path.insert(0, str(api_dir))

from rpc_servers import BlenderServer, PainterServer, ServerStatus
from protocols import BlenderServerProtocol, PainterServerProtocol
from layer_models import LayerNode, LayerType
from rpc_models import (
    SetDirectoryInput, SetDirectoryResult,
    PullStructureInput, PushStructureInput, PushStructureResult
)


class BlenderTestImplementation(BlenderServerProtocol):
    """テスト用Blenderサーバー実装"""
    
    def __init__(self):
        self.directory = None
    
    async def set_directory(self, inp: SetDirectoryInput) -> SetDirectoryResult:
        self.directory = inp.directory
        print(f"[Blender] ディレクトリ設定: {inp.directory}")
        return SetDirectoryResult(success=True)
    
    async def layers_pull_structure(self, inp: PullStructureInput) -> List[LayerNode]:
        return [
            LayerNode(
                id="layer1",
                name="テストレイヤー1",
                type=LayerType.PAINT,
                visible=True,
                opacity=1.0,
                children=[]
            ),
            LayerNode(
                id="layer2",
                name="テストレイヤー2",
                type=LayerType.GROUP,
                visible=True,
                opacity=1.0,
                children=[
                    LayerNode(
                        id="layer2-1",
                        name="サブレイヤー",
                        type=LayerType.PAINT,
                        visible=True,
                        opacity=0.8,
                        children=[]
                    )
                ]
            )
        ]


class PainterTestImplementation(PainterServerProtocol):
    """テスト用ペイントツールサーバー実装"""
    
    def __init__(self):
        self.directory = None
        self.layers = []
    
    async def set_directory(self, inp: SetDirectoryInput) -> SetDirectoryResult:
        self.directory = inp.directory
        print(f"[Painter] ディレクトリ設定: {inp.directory}")
        return SetDirectoryResult(success=True)
    
    async def layers_push_structure(self, inp: PushStructureInput) -> PushStructureResult:
        self.layers = inp.structure
        print(f"[Painter] レイヤー構造受信: {len(inp.structure)} レイヤー")
        for layer in inp.structure:
            print(f"  - {layer.name} (ID: {layer.id})")
        return PushStructureResult(
            success=True,
            received_layer_count=len(inp.structure)
        )


def blender_status_callback(status: ServerStatus, details: Optional[Dict[str, Any]] = None):
    """Blenderサーバー状態変更時のコールバック"""
    timestamp = time.strftime("%H:%M:%S")
    print(f"[{timestamp}] [Blender] {status.value}", end="")
    if details:
        print(f" - {details}")
    else:
        print()


def painter_status_callback(status: ServerStatus, details: Optional[Dict[str, Any]] = None):
    """ペイントツールサーバー状態変更時のコールバック"""
    timestamp = time.strftime("%H:%M:%S")
    print(f"[{timestamp}] [Painter] {status.value}", end="")
    if details:
        print(f" - {details}")
    else:
        print()


def main():
    """両方のテストサーバーを起動"""
    print("=" * 60)
    print("統合テストサーバー（Blender + ペイントツール）")
    print("=" * 60)
    
    # Blenderサーバーを作成
    blender_impl = BlenderTestImplementation()
    blender_server = BlenderServer(
        implementation=blender_impl,
        host="localhost",
        port=9002,
        status_callback=blender_status_callback
    )
    
    # ペイントツールサーバーを作成
    painter_impl = PainterTestImplementation()
    painter_server = PainterServer(
        implementation=painter_impl,
        host="localhost",
        port=9001,
        status_callback=painter_status_callback
    )
    
    print(f"\n両サーバー起動完了:")
    print(f"  Blender: http://localhost:9002")
    print(f"  Painter: http://localhost:9001")
    print(f"\n停止するには Ctrl+C を押してください\n")
    
    try:
        # メインスレッドをブロック
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n\n両サーバーの停止処理中...")
        blender_server.stop()
        painter_server.stop()
        time.sleep(0.5)
        print("全てのサーバーを停止しました")


if __name__ == "__main__":
    main()