#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MainThreadDispatcher: gRPCスレッドからBlenderメインスレッドへのタスクディスパッチャー

Blenderのbpy.context、bpy.data、bpy.opsはメインスレッドからのみアクセス可能なため、
gRPCサーバースレッドから受信した処理をメインスレッドで実行するためのディスパッチャー。
"""

import asyncio
import logging
from queue import Queue
from threading import Lock
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


class MainThreadDispatcher:
    """gRPCスレッドからBlenderメインスレッドへのタスクディスパッチャー"""

    def __init__(self):
        """ディスパッチャーを初期化"""
        self._task_queue: Queue[tuple[Callable, asyncio.Future]] = Queue()
        self._lock: Lock = Lock()
        self._is_running: bool = False

    def start(self):
        """bpy.app.timers.registerでタイマーコールバックを登録

        Raises:
            ImportError: bpyモジュールがインポートできない場合
        """
        import bpy

        with self._lock:
            if self._is_running:
                logger.warning("MainThreadDispatcher is already running")
                return

            self._is_running = True
            bpy.app.timers.register(self._process_queue, first_interval=0.01, persistent=True)
            logger.info("MainThreadDispatcher started")

    def stop(self):
        """タイマー登録を解除、キューに残ったタスクをキャンセル"""
        import bpy

        with self._lock:
            if not self._is_running:
                logger.warning("MainThreadDispatcher is not running")
                return

            self._is_running = False

            # タイマー登録を解除
            if bpy.app.timers.is_registered(self._process_queue):
                bpy.app.timers.unregister(self._process_queue)

            # 残存タスクをキャンセル
            while not self._task_queue.empty():
                try:
                    _, future = self._task_queue.get_nowait()
                    if not future.done():
                        future.cancel()
                except Exception as e:
                    logger.error(f"Error cancelling task: {e}")

            logger.info("MainThreadDispatcher stopped")

    async def enqueue(self, task: Callable[[], Any]) -> Any:
        """タスクをキューに追加し、結果を待機

        Args:
            task: メインスレッドで実行するタスク（引数なしのCallable）

        Returns:
            タスクの実行結果

        Raises:
            RuntimeError: ディスパッチャーが起動していない場合
            Exception: タスク実行中に発生した例外
        """
        if not self._is_running:
            raise RuntimeError("MainThreadDispatcher is not running")

        # asyncio.Futureを作成
        loop = asyncio.get_event_loop()
        future = loop.create_future()

        # タスクとFutureをキューに追加
        self._task_queue.put((task, future))

        # 結果を待機
        return await future

    def _process_queue(self) -> Optional[float]:
        """メインスレッドでキューからタスクを取り出して実行

        bpy.app.timers.registerから呼び出されるコールバック関数。

        Returns:
            次回のタイマー実行タイミング（0.01秒）、停止時はNone
        """
        if not self._is_running:
            return None

        # キューから全てのタスクを取り出して実行
        while not self._task_queue.empty():
            try:
                task, future = self._task_queue.get_nowait()

                # タスクがキャンセルされていたらスキップ
                if future.cancelled():
                    continue

                try:
                    # タスクを実行
                    result = task()
                    # 結果をFutureに設定
                    future.set_result(result)
                except Exception as e:
                    # エラーをFutureに設定
                    logger.error(f"Task execution failed: {e}", exc_info=True)
                    future.set_exception(e)
            except Exception as e:
                logger.error(f"Error processing queue: {e}", exc_info=True)

        # 次回のタイマー実行タイミング（0.01秒間隔）
        return 0.01
