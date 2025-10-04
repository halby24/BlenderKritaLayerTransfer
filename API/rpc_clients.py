"""RPCクライアント実装（Blender/ペイントツール共通）"""
from typing import Optional
from httpx import AsyncClient
from protocols import BlenderClientProtocol, PainterClientProtocol, CommonClientProtocol


class BaseRPCClient:
    """RPCクライアント基底クラス"""

    def __init__(
        self,
        implementation: CommonClientProtocol,
        host: str = "localhost",
        port: int = 9000,
        use_https: bool = False
    ):
        self.impl = implementation
        self.host = host
        self.port = port
        self._client: Optional[AsyncClient] = None

    def set_host_port(self, host: str, port: int):
        """ホストとポートを変更"""
        self.host = host
        self.port = port

        # 既存のクライアントがあれば新しいURLで再作成
        if hasattr(self.impl, 'base_url'):
            self.impl.base_url = self.base_url  # type: ignore
        if hasattr(self.impl, 'client') and self.impl.client:  # type: ignore
            # 新しいAsyncClientを作成
            self.impl.client = AsyncClient(base_url=self.base_url)  # type: ignore

    async def close(self):
        """クライアントを閉じる"""
        if hasattr(self.impl, 'close'):
            await self.impl.close()  # type: ignore


class BlenderClient(BaseRPCClient):
    """Blender RPCクライアント（Protocol実装を注入）"""

    def __init__(
        self,
        implementation: BlenderClientProtocol,
        host: str = "localhost",
        port: int = 9002,
    ):
        super().__init__(implementation, host, port)
        self.impl: BlenderClientProtocol = implementation


class PainterClient(BaseRPCClient):
    """ペイントツールRPCクライアント（Protocol実装を注入）"""

    def __init__(
        self,
        implementation: PainterClientProtocol,
        host: str = "localhost",
        port: int = 9001,
    ):
        super().__init__(implementation, host, port)
        self.impl: PainterClientProtocol = implementation
