"""ペイントツールサーバーのテスト起動用スクリプト"""
import sys
import time
from pathlib import Path
from typing import Optional, Dict, Any

# APIディレクトリをパスに追加
api_dir = Path(__file__).parent.parent
sys.path.insert(0, str(api_dir))

from rpc_servers import PainterServer, ServerStatus
from protocols import PainterServerProtocol
from rpc_models import SetDirectoryInput, SetDirectoryResult, PushStructureInput, PushStructureResult


class PainterTestImplementation(PainterServerProtocol):
    """ペイントツールサーバーのテスト用実装"""
    
    def __init__(self):
        self.directory = None
        self.layers = []
    
    async def set_directory(self, inp: SetDirectoryInput) -> SetDirectoryResult:
        """画像ディレクトリを設定"""
        self.directory = inp.directory
        print(f"ディレクトリ設定: {inp.directory}")
        return SetDirectoryResult(success=True)
    
    async def layers_push_structure(self, inp: PushStructureInput) -> PushStructureResult:
        """レイヤー構造を受信"""
        self.layers = inp.structure
        print(f"レイヤー構造受信: {len(inp.structure)} レイヤー")
        for layer in inp.structure:
            print(f"  - {layer.name} (ID: {layer.id})")
        return PushStructureResult(
            success=True,
            received_layer_count=len(inp.structure)
        )


def status_callback(status: ServerStatus, details: Optional[Dict[str, Any]] = None):
    """サーバー状態変更時のコールバック"""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] サーバー状態: {status.value}")
    if details:
        for key, value in details.items():
            print(f"  {key}: {value}")


def main():
    """テスト用ペイントツールサーバーを起動"""
    print("=" * 50)
    print("ペイントツールテストサーバー（Krita/Photoshop等）")
    print("=" * 50)
    
    # テスト実装でサーバーを作成
    implementation = PainterTestImplementation()
    server = PainterServer(
        implementation=implementation,
        host="localhost",
        port=9001,
        status_callback=status_callback
    )
    
    print(f"\nサーバー起動中...")
    print(f"URL: http://localhost:9001")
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