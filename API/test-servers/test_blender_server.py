"""Blenderサーバーのテスト起動用スクリプト"""
import sys
import time
from pathlib import Path
from typing import List, Optional, Dict, Any

# APIディレクトリをパスに追加
api_dir = Path(__file__).parent.parent
sys.path.insert(0, str(api_dir))

from rpc_servers import BlenderServer, ServerStatus
from protocols import BlenderServerProtocol
from layer_models import LayerNode, LayerType
from rpc_models import SetDirectoryInput, SetDirectoryResult, PullStructureInput


class BlenderTestImplementation(BlenderServerProtocol):
    """Blenderサーバーのテスト用実装"""
    
    def __init__(self):
        self.directory = None
    
    async def set_directory(self, inp: SetDirectoryInput) -> SetDirectoryResult:
        """画像ディレクトリを設定"""
        self.directory = inp.directory
        print(f"ディレクトリ設定: {inp.directory}")
        return SetDirectoryResult(success=True)
    
    async def layers_pull_structure(self, inp: PullStructureInput) -> List[LayerNode]:
        """レイヤー構造を返す（テスト用ダミーデータ）"""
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
                type=LayerType.PAINT,
                visible=False,
                opacity=0.5,
                children=[]
            )
        ]


def status_callback(status: ServerStatus, details: Optional[Dict[str, Any]] = None):
    """サーバー状態変更時のコールバック"""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] サーバー状態: {status.value}")
    if details:
        for key, value in details.items():
            print(f"  {key}: {value}")


def main():
    """テスト用Blenderサーバーを起動"""
    print("=" * 50)
    print("Blenderテストサーバー")
    print("=" * 50)
    
    # テスト実装でサーバーを作成
    implementation = BlenderTestImplementation()
    server = BlenderServer(
        implementation=implementation,
        host="localhost",
        port=9002,
        status_callback=status_callback
    )
    
    print(f"\nサーバー起動中...")
    print(f"URL: http://localhost:9002")
    print(f"停止するには Ctrl+C を押してください\n")
    
    try:
        # サーバーを実行（メインスレッドをブロック）
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n\n停止処理中...")
        server.stop()
        print("サーバーを停止しました")


if __name__ == "__main__":
    main()