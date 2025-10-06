"""BlenderStubを継承した最終版BlenderRPCClient"""

from typing import Optional, Any
from grpclib.client import Channel
import sys
from pathlib import Path

# 生成されたスタブを追加
api_path = Path(__file__).parent.parent.parent / "API" / "gen" / "python"
sys.path.insert(0, str(api_path))

from layer_transfer import (
    BlenderStub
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
