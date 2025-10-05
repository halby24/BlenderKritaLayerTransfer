"""BlenderStubを継承した最終版BlenderRPCClient"""

import asyncio
from typing import Optional, List, Any
from grpclib.client import Channel
import sys
from pathlib import Path

# 生成されたスタブを追加
api_path = Path(__file__).parent.parent.parent / "API" / "gen" / "python"
sys.path.insert(0, str(api_path))

from layer_transfer import (
    BlenderStub,
    PingRequest,
    PingResponse,
    SetDirectoryRequest,
    SetDirectoryResponse,
    PushStructureRequest,
    PushStructureResponse,
    SaveAllImagesRequest,
    SaveAllImagesResponse,
    LayerNode,
    ErrorInfo
)


class BlenderRPCClient(BlenderStub):
    """BlenderStubを継承したRPCクライアント（都度接続版）"""
    
    def __init__(self, host: str = "localhost", port: int = 50051):
        """
        初期化
        
        Args:
            host: ホスト名
            port: ポート番号
        """
        self.host = host
        self.port = port
        # 親クラスの初期化はスキップ（Channelは都度作成するため）
    
    async def _unary_unary(
        self,
        route: str,
        request: Any,
        response_type: type,
        *,
        timeout: Optional[float] = None,
        deadline: Optional["Deadline"] = None,
        metadata: Optional["MetadataLike"] = None
    ) -> Any:
        """親クラスの_unary_unaryを上書きして都度接続を実現"""
        channel = Channel(self.host, self.port)
        stub = BlenderStub(channel)
        try:
            # 実際のスタブの_unary_unaryメソッドを呼ぶ
            return await stub._unary_unary(
                route,
                request,
                response_type,
                timeout=timeout,
                deadline=deadline,
                metadata=metadata
            )
        finally:
            channel.close()


# テスト
async def test():
    """動作確認用のテスト"""
    client = BlenderRPCClient("localhost", 50051)
    
    try:
        # Ping
        response = await client.ping(PingRequest(message="test"))
        print(f"✓ Ping成功: {response.message}, timestamp: {response.timestamp}")
        
        # ディレクトリ設定
        response = await client.set_directory(SetDirectoryRequest(directory="/tmp/test"))
        print(f"✓ ディレクトリ設定成功: {response.success}")
        
        # 構造送信
        layers = [
            LayerNode(
                id="1",
                name="TestLayer",
                layer_type=1,  # PAINT
                visible=True,
                opacity=1.0,
                blend_mode=1  # NORMAL
            )
        ]
        response = await client.push_structure(PushStructureRequest(structure=layers))
        print(f"✓ 構造送信成功: {response.success}")
        
        # 画像保存
        response = await client.save_all_images(SaveAllImagesRequest(directory="/tmp/images"))
        print(f"✓ 画像保存成功: {response.success}")
        
    except Exception as e:
        print(f"✗ エラー: {e}")


if __name__ == "__main__":
    asyncio.run(test())