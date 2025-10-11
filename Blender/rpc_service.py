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

# layer_syncモジュールとerror_handlerをインポート
from . import layer_sync
from .error_handler import handle_grpc_errors

try:
    from layer_transfer import (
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
    async def push_structure(self, push_structure_request: PushStructureRequest) -> PushStructureResponse:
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
            return layer_sync.create_layers(context, flattened_layers, directory)

        # ディスパッチャーを作成してタスク実行（タイムアウト適用）
        dispatcher = MainThreadDispatcher(create_layers_task)
        try:
            success_count, errors = await asyncio.wait_for(
                dispatcher.run(),
                timeout=layer_sync.TIMEOUT_UCUPAINT_API
            )
        except asyncio.TimeoutError:
            raise asyncio.TimeoutError(
                f"レイヤー作成処理がタイムアウトしました（制限: {layer_sync.TIMEOUT_UCUPAINT_API}秒）"
            )

        # 結果サマリーをログ出力
        print(f"📊 レイヤー同期完了: 成功 {success_count}件, 失敗 {len(errors)}件")

        return PushStructureResponse(
            success=(success_count > 0),
            errors=errors
        )

    @handle_grpc_errors
    async def save_all_images(self, save_all_images_request: SaveAllImagesRequest) -> SaveAllImagesResponse:
        """すべての画像を保存"""
        logger.info("すべての画像を保存")

        # TODO: 実際の画像保存処理を実装

        return SaveAllImagesResponse(
            success=True,
            errors=[]
        )
