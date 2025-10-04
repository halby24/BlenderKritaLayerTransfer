"""Blender側のクライアントProtocol実装"""
from typing import List, Optional
from httpx import AsyncClient
from layer_models import LayerNode
from rpc_models import (
    SetDirectoryInput, SetDirectoryResult,
    PullStructureInput, PullStructureOptions
)
from protocols import BlenderClientProtocol


class BlenderClientImplementation(BlenderClientProtocol):
    """Blender クライアントProtocol実装"""
    
    def __init__(self, base_url: str = "http://localhost:9002"):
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
    
    async def layers_pull_structure(self, options: Optional[PullStructureOptions] = None) -> List[LayerNode]:
        """レイヤー構造全体を取得"""
        inp = PullStructureInput(options=options)
        response = await self.client.post(
            "/",
            json={
                "jsonrpc": "2.0",
                "method": "layers.pullStructure",
                "params": inp.model_dump(exclude_none=True),
                "id": 1
            }
        )
        data = response.json()
        if "error" in data:
            raise Exception(f"RPC Error: {data['error']}")
        
        # レスポンスをLayerNodeのリストに変換
        result = []
        for layer_data in data["result"]:
            result.append(LayerNode(**layer_data))
        return result
    
    async def close(self):
        """クライアントを閉じる"""
        await self.client.aclose()