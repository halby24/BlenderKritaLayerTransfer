"""KritaのgRPCクライアント"""

import asyncio
from typing import Optional, List
from grpclib.client import Channel
import sys
from pathlib import Path

# 生成されたスタブを追加
api_path = Path(__file__).parent.parent.parent / "API" / "gen" / "python"
sys.path.insert(0, str(api_path))

from layer_transfer import (
    BlenderStub,
    PingRequest,
    SetDirectoryRequest,
    PushStructureRequest,
    SaveAllImagesRequest,
    LayerNode,
    ErrorInfo
)


class BlenderRPCClient:
    """Blender gRPCクライアント"""

    def __init__(self, host: str = "localhost", port: int = 50051):
        """
        初期化

        Args:
            host: ホスト名
            port: ポート番号
        """
        self.host = host
        self.port = port

    async def _execute_with_connection(self, func):
        """接続して実行後、切断する"""
        channel = Channel(self.host, self.port)
        stub = BlenderStub(channel)
        try:
            return await func(stub)
        finally:
            channel.close()

    async def ping(self, message: str = "ping") -> tuple[str, int]:
        """
        Pingリクエスト

        Args:
            message: メッセージ

        Returns:
            (メッセージ, タイムスタンプ)のタプル
        """
        async def _ping(stub):
            request = PingRequest(message=message)
            response = await stub.ping(request)
            return response.message, response.timestamp
        
        return await self._execute_with_connection(_ping)

    async def set_directory(self, directory: str) -> bool:
        """
        保存ディレクトリを設定

        Args:
            directory: ディレクトリパス

        Returns:
            成功時True
        """
        async def _set_directory(stub):
            request = SetDirectoryRequest(directory=directory)
            response = await stub.set_directory(request)
            return response.success
        
        return await self._execute_with_connection(_set_directory)

    async def push_structure(self, layers: List[LayerNode]) -> tuple[bool, int, List[LayerNode], List[ErrorInfo]]:
        """
        レイヤー構造を送信

        Args:
            layers: レイヤーノードのリスト

        Returns:
            (成功, レイヤー数, 操作リスト, エラーリスト)のタプル
        """
        async def _push_structure(stub):
            request = PushStructureRequest(structure=layers)
            response = await stub.push_structure(request)
            return (
                response.success,
                response.received_layer_count,
                response.operations,
                response.errors
            )
        
        return await self._execute_with_connection(_push_structure)

    async def save_all_images(self, directory: str, format: str = "png") -> tuple[bool, int, List[str], List[ErrorInfo]]:
        """
        全画像を保存

        Args:
            directory: ディレクトリ
            format: 画像フォーマット (png, jpgなど)

        Returns:
            (成功, 保存数, 保存パスリスト, エラーリスト)のタプル
        """
        async def _save_all_images(stub):
            request = SaveAllImagesRequest(directory=directory, format=format)
            response = await stub.save_all_images(request)
            return (
                response.success,
                response.saved_count,
                response.saved_paths,
                response.errors
            )
        
        return await self._execute_with_connection(_save_all_images)