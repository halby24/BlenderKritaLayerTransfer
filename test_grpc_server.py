#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gRPCサーバーのテストスクリプト
"""

import asyncio
import sys
from pathlib import Path

# APIディレクトリのパスを追加
api_dir = Path(__file__).parent / "API" / "gen" / "python"
sys.path.insert(0, str(api_dir))

from layer_transfer import (
    BlenderStub,
    PingRequest,
    PushStructureRequest,
    LayerNode,
    LayerType,
    BlendMode
)
import grpclib.client


async def test_server():
    """サーバーをテスト"""
    async with grpclib.client.Channel('localhost', 50051) as channel:
        client = BlenderStub(channel)
        
        # Pingテスト
        print("Pingテスト実行中...")
        ping_response = await client.ping(PingRequest())
        print(f"Pingレスポンス: timestamp={ping_response.timestamp}")
        
        # PushStructureテスト
        print("\nPushStructureテスト実行中...")
        
        # テスト用レイヤー構造を作成
        test_layers = [
            LayerNode(
                id="layer_1",
                name="レイヤー1",
                layer_type=LayerType.PAINT,
                visible=True,
                opacity=1.0,
                blend_mode=BlendMode.NORMAL,
                children=[
                    LayerNode(
                        id="layer_1_1",
                        name="子レイヤー1-1",
                        layer_type=LayerType.PAINT,
                        visible=True,
                        opacity=0.8,
                        blend_mode=BlendMode.MULTIPLY,
                        children=[]
                    )
                ]
            ),
            LayerNode(
                id="layer_2",
                name="レイヤー2",
                layer_type=LayerType.GROUP,
                visible=False,
                opacity=0.5,
                blend_mode=BlendMode.NORMAL,
                children=[]
            )
        ]
        
        push_request = PushStructureRequest(
            structure=test_layers,
            directory="/test/directory"
        )
        
        push_response = await client.push_structure(push_request)
        print(f"PushStructureレスポンス: success={push_response.success}")
        
        if push_response.errors:
            print("エラー:")
            for error in push_response.errors:
                print(f"  - {error.code}: {error.message}")
        
        print("\nテスト完了！")


if __name__ == "__main__":
    asyncio.run(test_server())