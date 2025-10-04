"""RPC通信用のProtocol定義"""
from typing import Protocol, List, Optional
from abc import abstractmethod
from rpc_models import (
    SetDirectoryInput, SetDirectoryResult,
    PushStructureInput, PushStructureResult,
    PullStructureInput
)
from layer_models import LayerNode


class CommonServerProtocol(Protocol):
    """共通サーバーProtocol"""

    @abstractmethod
    async def set_directory(self, inp: SetDirectoryInput) -> SetDirectoryResult:
        """画像ディレクトリを設定"""
        ...


class BlenderServerProtocol(CommonServerProtocol):
    """Blender側サーバーProtocol"""

    @abstractmethod
    async def layers_pull_structure(self, inp: PullStructureInput) -> List[LayerNode]:
        """レイヤー構造全体を取得"""
        ...


class PainterServerProtocol(CommonServerProtocol):
    """ペイントツール側サーバーProtocol"""

    @abstractmethod
    async def layers_push_structure(self, inp: PushStructureInput) -> PushStructureResult:
        """レイヤー構造全体を送信"""
        ...


# クライアントProtocol

class CommonClientProtocol(Protocol):
    """共通クライアントProtocol"""

    @abstractmethod
    async def set_directory(self, directory: str) -> SetDirectoryResult:
        """画像ディレクトリを設定"""
        ...


class BlenderClientProtocol(CommonClientProtocol):
    """Blender側クライアントProtocol"""

    @abstractmethod
    async def layers_pull_structure(self, options: Optional[PullStructureInput] = None) -> List[LayerNode]:
        """レイヤー構造全体を取得"""
        ...


class PainterClientProtocol(CommonClientProtocol):
    """ペイントツール側クライアントProtocol"""

    @abstractmethod
    async def layers_push_structure(
        self,
        structure: List[LayerNode],
        options: Optional[PushStructureInput] = None
    ) -> PushStructureResult:
        """レイヤー構造全体を送信"""
        ...
