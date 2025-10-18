#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""ワーカースレッドで非同期処理を実行するモジュール"""

import asyncio
import threading
from typing import Any, Coroutine, TypeVar


T = TypeVar("T")


class WorkerRunner:
    """専用ワーカースレッドでasync処理を実行するクラス"""
    def __init__(self):
        self._loop = asyncio.new_event_loop()
        self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker_thread.start()

    def _worker_loop(self):
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def run_and_wait(
        self,
        coro: Coroutine[Any, Any, T],
        timeout: float = 10
    ) -> T:
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        result = future.result(timeout=timeout)
        return result
