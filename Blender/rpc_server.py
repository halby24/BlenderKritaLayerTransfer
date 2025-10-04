#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Blender gRPCサーバー実装

Kritaからのレイヤー構造転送を受信するgRPCサーバー（サーバー機能のみ）
"""

import sys
import os
from pathlib import Path
from concurrent import futures
import grpc
import logging
from typing import Optional, Callable, Dict, Any

import blender_pb2
import blender_pb2_grpc

# ログ設定
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class BlenderLayerService(blender_pb2_grpc.BlenderServicer):
    """Blenderレイヤー転送サービス（gRPCサーバー機能のみ）"""

    def __init__(self,
                 set_directory_handler: Optional[Callable[[str], tuple[bool, str]]] = None,
                 push_structure_handler: Optional[Callable[[Dict[str, Any], list], tuple[bool, str]]] = None):
        """サービス初期化

        Args:
            set_directory_handler: ディレクトリ設定時のコールバック関数
            push_structure_handler: レイヤー構造受信時のコールバック関数
        """
        self.image_directory: Optional[str] = None
        self.set_directory_handler = set_directory_handler
        self.push_structure_handler = push_structure_handler
        logger.info("BlenderLayerService が初期化されました")

    def SetDirectory(self, request: blender_pb2.SetDirectoryRequest, context) -> blender_pb2.SetDirectoryResponse:
        """画像ディレクトリを設定

        Args:
            request: ディレクトリ設定リクエスト
            context: gRPCコンテキスト

        Returns:
            SetDirectoryResponse: 設定結果
        """
        try:
            directory = request.directory
            logger.info(f"ディレクトリ設定要求: {directory}")

            # 外部ハンドラーが設定されている場合は呼び出し
            if self.set_directory_handler:
                try:
                    success, message = self.set_directory_handler(directory)
                    if not success:
                        logger.error(f"外部ハンドラーでエラー: {message}")
                        return blender_pb2.SetDirectoryResponse(
                            success=False,
                            message=message
                        )
                except Exception as e:
                    logger.error(f"外部ハンドラー実行エラー: {e}")
                    return blender_pb2.SetDirectoryResponse(
                        success=False,
                        message=f"外部ハンドラー実行エラー: {e}"
                    )

            logger.info(f"画像ディレクトリを設定しました: {directory}")

            return blender_pb2.SetDirectoryResponse(
                success=True,
                message=f"ディレクトリを設定しました: {directory}"
            )

        except Exception as e:
            error_msg = f"ディレクトリ設定中にエラーが発生: {e}"
            logger.error(error_msg)
            return blender_pb2.SetDirectoryResponse(
                success=False,
                message=error_msg
            )

    def PushStructure(self, request: blender_pb2.PushStructureRequest, context) -> blender_pb2.PushStructureResponse:
        """レイヤー構造全体を受信（Painterから送信）

        Args:
            request: レイヤー構造プッシュリクエスト
            context: gRPCコンテキスト

        Returns:
            PushStructureResponse: 処理結果
        """
        try:
            logger.info("レイヤー構造受信開始")

            # レイヤー構造情報を取得
            layer_structure = request.layer_structure
            if not layer_structure:
                error_msg = "レイヤー構造データが空です"
                logger.error(error_msg)
                return blender_pb2.PushStructureResponse(
                    success=False,
                    message=error_msg
                )

            # 外部ハンドラーが設定されている場合は呼び出し
            if self.push_structure_handler:
                try:
                    doc_dict = {
                        'name': doc_info.name,
                        'width': doc_info.width,
                        'height': doc_info.height
                    }
                    success, message = self.push_structure_handler(doc_dict, processed_layers)

                    if success:
                        logger.info(message)
                        return blender_pb2.PushStructureResponse(
                            success=True,
                            message=message
                        )
                    else:
                        logger.error(message)
                        return blender_pb2.PushStructureResponse(
                            success=False,
                            message=message
                        )

                except Exception as e:
                    error_msg = f"外部ハンドラー実行エラー: {e}"
                    logger.error(error_msg)
                    return blender_pb2.PushStructureResponse(
                        success=False,
                        message=error_msg
                    )
            else:
                # ハンドラーが設定されていない場合は成功として扱う
                message = f"レイヤー構造を受信しました。処理されたレイヤー数: {len(processed_layers)}"
                logger.info(message)
                return blender_pb2.PushStructureResponse(
                    success=True,
                    message=message
                )

        except Exception as e:
            error_msg = f"レイヤー構造処理中にエラーが発生: {e}"
            logger.error(error_msg, exc_info=True)
            return blender_pb2.PushStructureResponse(
                success=False,
                message=error_msg
            )


def serve(port: int = 50051,
          set_directory_handler: Optional[Callable[[str], tuple[bool, str]]] = None,
          push_structure_handler: Optional[Callable[[Dict[str, Any], list], tuple[bool, str]]] = None) -> None:
    """gRPCサーバーを起動

    Args:
        port: リスニングポート
        set_directory_handler: ディレクトリ設定時のコールバック関数
        push_structure_handler: レイヤー構造受信時のコールバック関数
    """
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))

    # サービスをサーバーに追加
    service = BlenderLayerService(set_directory_handler, push_structure_handler)
    blender_pb2_grpc.add_BlenderServicer_to_server(service, server)

    # ポートを設定
    listen_addr = f'[::]:{port}'
    server.add_insecure_port(listen_addr)

    # サーバー開始
    server.start()
    logger.info(f"Blender gRPCサーバーが開始されました: {listen_addr}")

    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        logger.info("サーバーを停止中...")
        server.stop(0)


def main() -> None:
    """メイン関数（テスト用）"""
    import argparse

    parser = argparse.ArgumentParser(description='Blender gRPCサーバー')
    parser.add_argument(
        '--port',
        type=int,
        default=50051,
        help='リスニングポート (default: 50051)'
    )

    args = parser.parse_args()

    # テスト用ハンドラー
    def test_set_directory(directory: str) -> tuple[bool, str]:
        print(f"テスト: ディレクトリ設定 - {directory}")
        return True, f"テスト用ディレクトリ設定完了: {directory}"

    def test_push_structure(doc_info: Dict[str, Any], layers: list) -> tuple[bool, str]:
        print(f"テスト: レイヤー構造受信 - {doc_info['name']}, {len(layers)}レイヤー")
        for layer in layers:
            print(f"  - {layer['name']}: {layer['image_path']}")
        return True, f"テスト用レイヤー処理完了: {len(layers)}個のレイヤー"

    logger.info("Blender gRPCサーバーを起動中...")
    serve(args.port, test_set_directory, test_push_structure)


if __name__ == '__main__':
    main()
