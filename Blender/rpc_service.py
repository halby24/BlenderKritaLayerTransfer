#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Blender用RPCサービスの実装
"""

import sys
import logging
from pathlib import Path
from typing import List, Optional

from layer_transfer import PushStructureRequest, SetDirectoryRequest

# APIディレクトリのパスを追加
api_dir = Path(__file__).parent.parent / "API" / "gen" / "python"
sys.path.insert(0, str(api_dir))

try:
    from layer_transfer import (
        BlenderBase,
        SetDirectoryResponse,
        PushStructureResponse,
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

    async def set_directory(self, set_directory_request: SetDirectoryRequest) -> SetDirectoryResponse:
        """作業ディレクトリを設定"""
        try:
            directory = set_directory_request.directory
            logger.info(f"ディレクトリ設定: {directory}")

            # ディレクトリの存在確認
            path = Path(directory)
            if not path.exists():
                logger.error(f"ディレクトリが存在しません: {directory}")
                return SetDirectoryResponse(success=False)

            if not path.is_dir():
                logger.error(f"パスがディレクトリではありません: {directory}")
                return SetDirectoryResponse(success=False)

            self.working_directory = str(path.resolve())
            logger.info(f"作業ディレクトリを設定しました: {self.working_directory}")
            return SetDirectoryResponse(success=True)

        except Exception as e:
            logger.error(f"ディレクトリ設定エラー: {e}")
            return SetDirectoryResponse(success=False)

    async def push_structure(self, push_structure_request: PushStructureRequest) -> PushStructureResponse:
        """レイヤー構造を受信して処理"""
        try:
            layers = push_structure_request.structure
            logger.info(f"レイヤー構造受信: {len(layers)}個のレイヤー")

            operations: List[LayerOperationResult] = []
            errors: List[ErrorInfo] = []

            # 各レイヤーをログ出力（ダミー処理）
            for layer in layers:
                logger.info(f"  レイヤー: {layer.name}")
                logger.info(f"    ID: {layer.id}")
                logger.info(f"    タイプ: {layer.type}")
                logger.info(f"    可視性: {layer.visible}")
                logger.info(f"    不透明度: {layer.opacity}")

                if layer.parent_id:
                    logger.info(f"    親ID: {layer.parent_id}")

                # ダミーの操作結果を追加
                operations.append(
                    LayerOperationResult(
                        layer_id=layer.id,
                        operation="create",
                        success=True,
                        message=f"レイヤー '{layer.name}' を作成しました"
                    )
                )

            return PushStructureResponse(
                success=True,
                received_layer_count=len(layers),
                operations=operations,
                errors=errors
            )

        except Exception as e:
            logger.error(f"レイヤー構造処理エラー: {e}")
            return PushStructureResponse(
                success=False,
                received_layer_count=0,
                operations=[],
                errors=[
                    ErrorInfo(
                        code="INTERNAL_ERROR",
                        message=str(e),
                        layer_id=""
                    )
                ]
            )
