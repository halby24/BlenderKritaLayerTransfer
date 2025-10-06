#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Blender用RPCサービスの実装
"""

import sys
import logging
import time
from pathlib import Path
from typing import List, Optional

# APIディレクトリのパスを追加
api_dir = Path(__file__).parent.parent / "API" / "gen" / "python"
sys.path.insert(0, str(api_dir))

try:
    from layer_transfer import (
        BlenderBase,
        PingRequest,
        PingResponse,
        PushStructureRequest,
        PushStructureResponse,
        SaveAllImagesRequest,
        SaveAllImagesResponse,
        LayerNode,
        ErrorInfo
    )
except ImportError as e:
    print(f"エラー: betterproto生成ファイルが見つかりません: {e}")
    print("API/generate_stubs.py を実行してスタブを生成してください")
    sys.exit(1)

logger = logging.getLogger(__name__)


class BlenderService(BlenderBase):
    """Blender側のRPCサービス実装"""

    def __init__(self):
        super().__init__()
        self.working_directory: Optional[str] = None

    async def ping(self, ping_request: PingRequest) -> PingResponse:
        """Pingリクエストを処理"""
        return PingResponse(
            timestamp=int(time.time() * 1000)  # ミリ秒単位のタイムスタンプ
        )

    async def push_structure(self, push_structure_request: PushStructureRequest) -> PushStructureResponse:
        """レイヤー構造を受信して処理"""
        try:
            layers = push_structure_request.structure
            directory = push_structure_request.directory
            logger.info(f"レイヤー構造受信: {len(layers)}個のレイヤー")
            logger.info(f"ディレクトリ: {directory}")

            errors: List[ErrorInfo] = []

            # 各レイヤーを再帰的に処理
            def process_layer(layer: LayerNode, level: int = 0):
                indent = "  " * level
                logger.info(f"{indent}レイヤー: {layer.name}")
                logger.info(f"{indent}  ID: {layer.id}")
                logger.info(f"{indent}  タイプ: {layer.layer_type}")
                logger.info(f"{indent}  可視性: {layer.visible}")
                logger.info(f"{indent}  不透明度: {layer.opacity}")
                logger.info(f"{indent}  ブレンドモード: {layer.blend_mode}")
                
                if layer.mask:
                    logger.info(f"{indent}  マスク: ID={layer.mask.id}, enabled={layer.mask.enabled}, linked={layer.mask.linked}")
                
                # 子レイヤーを処理
                for child in layer.children:
                    process_layer(child, level + 1)

            for layer in layers:
                process_layer(layer)

            return PushStructureResponse(
                success=True,
                errors=errors
            )

        except Exception as e:
            logger.error(f"レイヤー構造処理エラー: {e}")
            return PushStructureResponse(
                success=False,
                errors=[
                    ErrorInfo(
                        code="INTERNAL_ERROR",
                        message=str(e),
                        details=""
                    )
                ]
            )

    async def save_all_images(self, save_all_images_request: SaveAllImagesRequest) -> SaveAllImagesResponse:
        """すべての画像を保存"""
        try:
            logger.info("すべての画像を保存")
            
            # TODO: 実際の画像保存処理を実装
            
            return SaveAllImagesResponse(
                success=True,
                errors=[]
            )
        except Exception as e:
            logger.error(f"画像保存エラー: {e}")
            return SaveAllImagesResponse(
                success=False,
                errors=[
                    ErrorInfo(
                        code="SAVE_ERROR",
                        message=str(e),
                        details=""
                    )
                ]
            )
