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
from typing import Optional, Callable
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


# グローバル変数でサーバー状態を管理
_server_thread: Optional[threading.Thread] = None
_server_loop: Optional[asyncio.AbstractEventLoop] = None
_grpc_server: Optional[grpclib.server.Server] = None
_shutdown_event: Optional[asyncio.Event] = None


def _run_server_thread(service_impl: BlenderBase, host: str, port: int, ready_event: threading.Event) -> None:
    """サーバー実行スレッド内部実装"""
    global _server_loop, _grpc_server, _shutdown_event
    
    try:
        # 新しいイベントループを作成
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        _server_loop = loop
        
        async def run_grpc_server():
            global _grpc_server, _shutdown_event
            
            _grpc_server = grpclib.server.Server([service_impl])
            _shutdown_event = asyncio.Event()
            
            # サーバーを開始
            await _grpc_server.start(host, port)
            logger.info(f"gRPCサーバーが開始されました: {host}:{port}")
            
            # 準備完了を通知
            ready_event.set()
            
            # 終了まで待機
            await _shutdown_event.wait()
            
            # サーバーを停止
            _grpc_server.close()
            await _grpc_server.wait_closed()
            logger.info("gRPCサーバーが停止されました")
        
        # サーバーを実行
        loop.run_until_complete(run_grpc_server())
        
    except Exception as e:
        logger.error(f"サーバースレッドでエラー: {e}")
        ready_event.set()  # エラーでも通知して無限待機を防ぐ
    finally:
        if _server_loop:
            _server_loop.close()
            _server_loop = None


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
        on_exit: 終了時に呼ばれるコールバック（未使用、互換性のため保持）

    Returns:
        bool: 起動成功時True
    """
    global _server_thread
    
    # 既に起動している場合
    if is_server_running():
        logger.warning("サーバーは既に起動しています")
        return False
    
    ready_event = threading.Event()
    
    # スレッドを作成・開始
    _server_thread = threading.Thread(
        target=_run_server_thread,
        args=(service_impl, host, port, ready_event),
        daemon=True
    )
    _server_thread.start()
    
    # サーバー起動を待つ
    if not ready_event.wait(timeout=10.0):
        logger.error("サーバーの起動がタイムアウトしました")
        return False
    
    # サーバーが正常に起動したかチェック
    if not is_server_running():
        logger.error("サーバーの起動に失敗しました")
        return False
    
    return True


def stop_server() -> bool:
    """サーバーを停止

    Returns:
        bool: 停止成功時True
    """
    global _server_thread, _server_loop, _grpc_server, _shutdown_event
    
    if not is_server_running():
        logger.warning("起動しているサーバーがありません")
        return False
    
    try:
        # シャットダウンイベントをセット
        if _shutdown_event and _server_loop:
            future = asyncio.run_coroutine_threadsafe(_shutdown_event.set(), _server_loop)
            future.result(timeout=5.0)
        
        # スレッドの終了を待つ
        if _server_thread:
            _server_thread.join(timeout=5.0)
            if _server_thread.is_alive():
                logger.warning("サーバースレッドの停止がタイムアウトしました")
                return False
        
        logger.info("サーバーが正常に停止されました")
        return True
        
    except Exception as e:
        logger.error(f"サーバー停止中にエラー: {e}")
        return False
    finally:
        # グローバル変数をクリア
        _server_thread = None
        _server_loop = None
        _grpc_server = None
        _shutdown_event = None


def is_server_running() -> bool:
    """サーバーが起動中か確認

    Returns:
        bool: 起動中の場合True
    """
    global _server_thread
    return _server_thread is not None and _server_thread.is_alive()
