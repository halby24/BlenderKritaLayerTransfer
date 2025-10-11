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

# layer_syncモジュールをインポート
from . import layer_sync

try:
    from layer_transfer import (
        BlenderBase,
        PingRequest,
        PingResponse,
        PushStructureRequest,
        PushStructureResponse,
        SaveAllImagesRequest,
        SaveAllImagesResponse,
        # LayerNode,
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
        """レイヤー構造を受信してucupaintに同期"""
        try:
            layers = push_structure_request.structure
            directory = push_structure_request.directory
            logger.info(f"レイヤー構造受信: {len(layers)}個のレイヤー")
            logger.info(f"ディレクトリ: {directory}")

            # レイヤーを平坦化
            flattened_layers = layer_sync.flatten_layers(layers)
            logger.info(f"平坦化されたレイヤー数: {len(flattened_layers)}")

            # MainThreadDispatcherを取得
            from . import get_dispatcher
            dispatcher = get_dispatcher()
            if dispatcher is None:
                raise RuntimeError("MainThreadDispatcher is not initialized")

            # メインスレッドでレイヤー作成処理を実行
            def create_layers_task():
                import bpy
                context = bpy.context
                return layer_sync.create_layers(context, flattened_layers, directory)

            # ディスパッチャー経由でタスクを実行
            success_count, errors = await dispatcher.enqueue(create_layers_task)

            # 結果サマリーをログ出力
            print(f"📊 レイヤー同期完了: 成功 {success_count}件, 失敗 {len(errors)}件")

            return PushStructureResponse(
                success=(success_count > 0),
                errors=errors
            )

        except Exception as e:
            logger.error(f"レイヤー構造処理エラー: {e}", exc_info=True)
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
