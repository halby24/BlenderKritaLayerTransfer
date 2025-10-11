#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MainThreadDispatcher: gRPCスレッドからBlenderメインスレッドへのタスクディスパッチャー

Blenderのbpy.context、bpy.data、bpy.opsはメインスレッドからのみアクセス可能なため、
gRPCサーバースレッドから受信した処理をメインスレッドで実行するためのディスパッチャー。
"""

import asyncio
import logging
from threading import Event
from typing import Any, Callable

logger = logging.getLogger(__name__)


class MainThreadDispatcher:
    """1タスク1インスタンスの使い捨てディスパッチャー"""

    def __init__(self, task: Callable[[], Any]):
        self.task = task
        self.done = Event()
        self.result: Any = None
        self.exception: Exception | None = None

    async def run(self) -> Any:
        """タスクをメインスレッドで実行し、結果を待機

        Returns:
            タスクの実行結果

        Raises:
            Exception: メインスレッドでタスク実行中に発生した例外
        """
        import bpy

        # メインスレッドで実行されるよう登録
        bpy.app.timers.register(self._execute, first_interval=0.0)

        # 別スレッドから安全に待機
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self.done.wait)

        # 例外が発生していた場合は再raise
        if self.exception is not None:
            raise self.exception

        return self.result

    def _execute(self) -> None:
        """メインスレッドでタスクを実行"""
        try:
            self.result = self.task()
        except Exception as e:
            logger.error(f"Task execution failed: {e}", exc_info=True)
            self.exception = e
        finally:
            self.done.set()
