#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Blender用RPCサービスの実装
"""

import logging
import time
from typing import Optional
import bpy
from . import layer_sync
from .error_handler import handle_grpc_errors
import asyncio
from .main_thread_dispatcher import MainThreadDispatcher
from .gen.layer_transfer import (
    BlenderBase,
    PingRequest,
    PingResponse,
    PushStructureRequest,
    PushStructureResponse,
    SaveAllImagesRequest,
    SaveAllImagesResponse,
)

logger = logging.getLogger(__name__)


class BlenderService(BlenderBase):
    """Blender側のRPCサービス実装"""

    def __init__(self):
        super().__init__()
        self.working_directory: Optional[str] = None

    @handle_grpc_errors
    async def ping(self, ping_request: PingRequest) -> PingResponse:
        return PingResponse(
            timestamp=int(time.time() * 1000)  # ミリ秒単位のタイムスタンプ
        )

    @handle_grpc_errors
    async def push_structure(
        self, push_structure_request: PushStructureRequest
    ) -> PushStructureResponse:
        """レイヤー構造を受信してucupaintに同期"""
        layers = push_structure_request.structure
        directory = push_structure_request.directory
        logger.info(f"レイヤー構造受信: {len(layers)}個のレイヤー")
        logger.info(f"ディレクトリ: {directory}")

        # レイヤーを平坦化
        flattened_layers = layer_sync.flatten_layers(layers)
        logger.info(f"平坦化されたレイヤー数: {len(flattened_layers)}")

        # メインスレッドでレイヤー作成処理を実行
        def create_layers_task():
            current_mode = bpy.context.mode
            bpy.ops.object.mode_set(mode="OBJECT")
            layer_sync.create_layers(bpy.context, flattened_layers, directory)
            bpy.ops.object.mode_set(mode=current_mode)

        # ディスパッチャーを作成してタスク実行（タイムアウト適用）
        dispatcher = MainThreadDispatcher(create_layers_task)
        await asyncio.wait_for(dispatcher.run(), timeout=layer_sync.TIMEOUT_UCUPAINT_API)

        # 結果サマリーをログ出力
        print(f"📊 レイヤー同期完了")
        return PushStructureResponse(success=True)

    @handle_grpc_errors
    async def save_all_images(
        self, save_all_images_request: SaveAllImagesRequest
    ) -> SaveAllImagesResponse:
        """すべての画像を保存"""
        def save_images_task():
            for img in bpy.data.images:
                if img.is_dirty and img.filepath:
                    img.save()

        dispatcher = MainThreadDispatcher(save_images_task)
        await asyncio.wait_for(dispatcher.run(), timeout=layer_sync.TIMEOUT_FILE_IO)

        logger.info("画像保存完了")
        return SaveAllImagesResponse(success=True)
