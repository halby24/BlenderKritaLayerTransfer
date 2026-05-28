"""BlenderStubを継承した最終版BlenderRPCClient"""

from typing import Optional, Any
from grpclib.client import Channel
from ..gen.layer_transfer import BlenderStub


class BlenderRPCClient(BlenderStub):
    def __init__(self, host: str = "localhost", port: int = 50051):
        self.host = host
        self.port = port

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
                metadata=metadata,
            )
        finally:
            channel.close()
