#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
汎用gRPCサーバー実装

betterproto生成されたServiceBaseの派生クラスを受け取ってgrpclibでサーバーを起動
"""

import sys
import os
from pathlib import Path
import asyncio
import logging
from typing import Type, Optional, Any, Callable
import signal
import threading

# APIディレクトリのパスを追加
api_dir = Path(__file__).parent.parent / "API" / "gen" / "python"
sys.path.insert(0, str(api_dir))

try:
    import grpclib.server
    from layer_transfer import BlenderBase
except ImportError as e:
    print(f"エラー: betterproto生成ファイルまたはgrpclibが見つかりません: {e}")
    print("API/generate_stubs.py を実行してスタブを生成し、grpclibをインストールしてください")
    sys.exit(1)

# ログ設定
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class GrpcServer:
    """汎用gRPCサーバー"""

    def __init__(self, service_impl: BlenderBase, host: str = '0.0.0.0', port: int = 50051):
        """サーバー初期化

        Args:
            service_impl: BlenderBaseの派生クラスのインスタンス
            host: バインドするホスト
            port: バインドするポート
        """
        self.service_impl = service_impl
        self.host = host
        self.port = port
        self.server = None
        self._shutdown_event = asyncio.Event()

    async def start(self) -> None:
        """サーバーを開始"""
        self.server = grpclib.server.Server([self.service_impl])

        # シグナルハンドラーを設定
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, self._signal_handler)

        # サーバーを開始
        await self.server.start(self.host, self.port)
        logger.info(f"gRPCサーバーが開始されました: {self.host}:{self.port}")

        # 終了まで待機
        await self._shutdown_event.wait()

    async def stop(self) -> None:
        """サーバーを停止"""
        if self.server:
            self.server.close()
            await self.server.wait_closed()
            logger.info("gRPCサーバーが停止されました")

    def _signal_handler(self, signum, frame):
        """シグナルハンドラー"""
        logger.info(f"シグナル {signum} を受信しました。サーバーを停止中...")
        self._shutdown_event.set()



# グローバル変数でサーバーハンドルを管理
_server_handle: Optional["_ServerHandle"] = None


class _ServerHandle:
    """内部用サーバーハンドル"""

    def __init__(self, server: GrpcServer, thread: threading.Thread, loop: asyncio.AbstractEventLoop):
        """
        Args:
            server: GrpcServerインスタンス
            thread: サーバー実行スレッド
            loop: イベントループ
        """
        self.server = server
        self.thread = thread
        self.loop = loop
        self._stopped = False

    def stop(self) -> None:
        """サーバーを停止"""
        if not self._stopped:
            self._stopped = True
            # イベントループ内でshutdown_eventを設定
            asyncio.run_coroutine_threadsafe(
                self._stop_server(),
                self.loop
            ).result()
            # スレッドの終了を待つ
            self.thread.join(timeout=5.0)
            logger.info("サーバースレッドが停止しました")

    async def _stop_server(self) -> None:
        """サーバー停止の内部実装"""
        await self.server.stop()

    def is_alive(self) -> bool:
        """サーバーが稼働中か確認"""
        return self.thread.is_alive() and not self._stopped


def start_server(
    service_impl: BlenderBase,
    host: str = 'localhost',
    port: int = 50051,
    on_exit: Optional[Callable[[], None]] = None
) -> bool:
    """サーバーを起動

    Args:
        service_impl: BlenderBaseの派生クラスのインスタンス
        host: バインドするホスト
        port: バインドするポート
        on_state_change: 状態変化時に呼ばれるコールバック（引数: is_running）

    Returns:
        bool: 起動成功時True
    """
    global _server_handle

    # 既に起動している場合
    if _server_handle and _server_handle.is_alive():
        logger.warning("サーバーは既に起動しています")
        return False

    server = GrpcServer(service_impl, host, port)
    loop = None
    ready_event = threading.Event()

    def run_server():
        nonlocal loop
        try:
            # 新しいイベントループを作成
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            # サーバー開始タスクを作成
            async def start_and_signal():
                server.host = host
                server.port = port
                await server.start()
                logger.info(f"スレッド内でgRPCサーバーが開始されました: {host}:{port}")
                ready_event.set()  # サーバー起動完了を通知

            # サーバーを初期化
            server.server = grpclib.server.Server([service_impl])

            # サーバーを実行
            loop.run_until_complete(start_and_signal())
        except Exception as e:
            logger.error(f"サーバースレッドでエラー: {e}")
        finally:
            if loop is not None:
                loop.close()
            if on_exit:
                on_exit()

    # スレッドを作成・開始
    thread = threading.Thread(target=run_server, daemon=True)
    thread.start()

    # サーバー起動を待つ
    if not ready_event.wait(timeout=5.0):
        logger.error("サーバーの起動がタイムアウトしました")
        if on_exit:
            on_exit()
        return False

    # ハンドルを保存
    if loop is not None:
        _server_handle = _ServerHandle(server, thread, loop)
        return True
    return False


def stop_server() -> bool:
    """サーバーを停止

    Returns:
        bool: 停止成功時True
    """
    global _server_handle

    if not _server_handle:
        logger.warning("起動しているサーバーがありません")
        return False

    if not _server_handle.is_alive():
        logger.warning("サーバーは既に停止しています")
        _server_handle = None
        return False

    _server_handle.stop()
    _server_handle = None
    return True


def is_server_running() -> bool:
    """サーバーが起動中か確認

    Returns:
        bool: 起動中の場合True
    """
    global _server_handle
    return _server_handle is not None and _server_handle.is_alive()


# # 使用例・テスト用の実装
# class TestBlenderService(BlenderBase):
#     """テスト用のBlenderサービス実装"""

#     async def set_directory(self, request) -> "SetDirectoryResponse":
#         """ディレクトリ設定のテスト実装"""
#         from layer_transfer import SetDirectoryResponse

#         logger.info(f"テスト: ディレクトリ設定要求 - {request.directory}")

#         # 簡単なバリデーション
#         if not request.directory:
#             return SetDirectoryResponse(success=False)

#         return SetDirectoryResponse(success=True)

#     async def push_structure(self, request) -> "PushStructureResponse":
#         """レイヤー構造プッシュのテスト実装"""
#         from layer_transfer import PushStructureResponse, ErrorInfo

#         logger.info(f"テスト: レイヤー構造受信 - {len(request.structure)}個のレイヤー")

#         # レイヤー情報をログ出力
#         for layer in request.structure:
#             logger.info(f"  - レイヤー: {layer.name} (ID: {layer.id})")

#         return PushStructureResponse(
#             success=True,
#             received_layer_count=len(request.structure),
#             operations=[],  # 実際の処理結果を返す
#             errors=[]
#         )

