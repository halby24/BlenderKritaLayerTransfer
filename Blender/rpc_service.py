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

# layer_syncモジュールとerror_handlerをインポート
from . import layer_sync
from .error_handler import handle_grpc_errors

try:
    from .gen.layer_transfer import (
        BlenderBase,
        PingRequest,
        PingResponse,
        PushStructureRequest,
        PushStructureResponse,
        SaveAllImagesRequest,
        SaveAllImagesResponse,
    )
except ImportError as e:
    print(f"エラー: betterproto生成ファイルが見つかりません: {e}")
    print("API/generate_stubs.py を実行してスタブを生成してください")
    sys.exit(1)

logger = logging.getLogger(__name__)


def _mode_to_operator_argument(mode: str) -> str:
    """Map context mode names to bpy.ops.object.mode_set arguments."""
    if mode.startswith("EDIT_") and mode != "EDIT_GPENCIL":
        return "EDIT"

    mapping = {
        "PAINT_TEXTURE": "TEXTURE_PAINT",
        "PAINT_VERTEX": "VERTEX_PAINT",
        "PAINT_WEIGHT": "WEIGHT_PAINT",
    }

    return mapping.get(mode, mode)


class BlenderService(BlenderBase):
    """Blender側のRPCサービス実装"""

    def __init__(self):
        super().__init__()
        self.working_directory: Optional[str] = None

    @handle_grpc_errors
    async def ping(self, ping_request: PingRequest) -> PingResponse:
        """Pingリクエストを処理"""
        return PingResponse(
            timestamp=int(time.time() * 1000)  # ミリ秒単位のタイムスタンプ
        )

    @handle_grpc_errors
    async def push_structure(
        self, push_structure_request: PushStructureRequest
    ) -> PushStructureResponse:
        """レイヤー構造を受信してucupaintに同期"""
        import asyncio
        from .main_thread_dispatcher import MainThreadDispatcher

        layers = push_structure_request.structure
        directory = push_structure_request.directory
        logger.info(f"レイヤー構造受信: {len(layers)}個のレイヤー")
        logger.info(f"ディレクトリ: {directory}")

        # レイヤーを平坦化
        flattened_layers = layer_sync.flatten_layers(layers)
        logger.info(f"平坦化されたレイヤー数: {len(flattened_layers)}")

        # メインスレッドでレイヤー作成処理を実行
        def create_layers_task():
            import bpy

            context = bpy.context
            original_mode = context.mode
            mode_changed = False

            if original_mode != "OBJECT":
                if not bpy.ops.object.mode_set.poll():
                    raise layer_sync.LayerSyncError(
                        f"Object Mode switch is not available for the current context (mode='{original_mode}')."
                    )

                try:
                    bpy.ops.object.mode_set(mode="OBJECT")
                    mode_changed = True
                except Exception as change_error:
                    raise layer_sync.LayerSyncError(
                        f"Failed to switch to Object Mode: {change_error}"
                    )

            try:
                layer_sync.create_layers(context, flattened_layers, directory)
            finally:
                if mode_changed:
                    restore_mode = _mode_to_operator_argument(original_mode)
                    if restore_mode != "OBJECT" and bpy.ops.object.mode_set.poll():
                        try:
                            bpy.ops.object.mode_set(mode=restore_mode)
                        except Exception as restore_error:
                            logger.warning(
                                "Failed to restore mode '%s' after Object Mode operations: %s",
                                original_mode,
                                restore_error,
                            )
                    elif restore_mode != "OBJECT":
                        logger.warning(
                            "Skipping mode restore to '%s'; mode_set operator is not available.",
                            original_mode,
                        )

        # ディスパッチャーを作成してタスク実行（タイムアウト適用）
        dispatcher = MainThreadDispatcher(create_layers_task)
        try:
            await asyncio.wait_for(
                dispatcher.run(), timeout=layer_sync.TIMEOUT_UCUPAINT_API
            )
        except asyncio.TimeoutError:
            raise asyncio.TimeoutError(
                f"レイヤー作成処理がタイムアウトしました（制限: {layer_sync.TIMEOUT_UCUPAINT_API}秒）"
            )

        # 結果サマリーをログ出力
        print(f"📊 レイヤー同期完了")

        return PushStructureResponse(success=True)

    @handle_grpc_errors
    async def save_all_images(
        self, save_all_images_request: SaveAllImagesRequest
    ) -> SaveAllImagesResponse:
        """すべての画像を保存"""
        import asyncio
        from .main_thread_dispatcher import MainThreadDispatcher

        # メインスレッドで画像保存処理を実行
        def save_images_task():
            import bpy
            bpy.ops.image.save_all_modified()

        # ディスパッチャーを作成してタスク実行（タイムアウト適用）
        dispatcher = MainThreadDispatcher(save_images_task)
        try:
            await asyncio.wait_for(
                dispatcher.run(), timeout=layer_sync.TIMEOUT_FILE_IO
            )
        except asyncio.TimeoutError:
            raise asyncio.TimeoutError(
                f"画像保存処理がタイムアウトしました（制限: {layer_sync.TIMEOUT_FILE_IO}秒）"
            )

        logger.info("画像保存完了")
        return SaveAllImagesResponse(success=True)
