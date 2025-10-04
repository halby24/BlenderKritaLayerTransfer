"""ペイントツール側のクライアントProtocol実装"""
from typing import List, Optional
from httpx import AsyncClient
from layer_models import LayerNode
from rpc_models import (
    SetDirectoryInput, SetDirectoryResult,
    PushStructureInput, PushStructureResult, PushStructureOptions
)
from protocols import PainterClientProtocol


class PainterClientImplementation(PainterClientProtocol):
    """ペイントツール クライアントProtocol実装"""
    
    def __init__(self, base_url: str = "http://localhost:9001"):
        self.base_url = base_url
        self.client = AsyncClient(base_url=base_url)
    
    async def set_directory(self, directory: str) -> SetDirectoryResult:
        """画像ディレクトリを設定"""
        inp = SetDirectoryInput(directory=directory)
        response = await self.client.post(
            "/",
            json={
                "jsonrpc": "2.0",
                "method": "set_directory",
                "params": inp.model_dump(),
                "id": 1
            }
        )
        data = response.json()
        if "error" in data:
            return SetDirectoryResult(success=False)
        return SetDirectoryResult(**data["result"])
    
    async def layers_push_structure(
        self, 
        structure: List[LayerNode], 
        options: Optional[PushStructureOptions] = None
    ) -> PushStructureResult:
        """レイヤー構造全体を送信"""
        inp = PushStructureInput(structure=structure, options=options)
        response = await self.client.post(
            "/",
            json={
                "jsonrpc": "2.0",
                "method": "layers.pushStructure",
                "params": inp.model_dump(exclude_none=True),
                "id": 1
            }
        )
        data = response.json()
        if "error" in data:
            raise Exception(f"RPC Error: {data['error']}")
        return PushStructureResult(**data["result"])
    
    async def close(self):
        """クライアントを閉じる"""
        await self.client.aclose()