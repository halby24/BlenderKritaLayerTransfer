#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""ワーカースレッドで非同期処理を実行するモジュール"""

import asyncio
import threading
import queue
from typing import Any, Callable, Coroutine, TypeVar, Optional, Dict, Tuple, Literal
from uuid import uuid4
from grpclib.exceptions import GRPCError

# パッケージインポートと直接インポートの両方に対応
try:
    from .error_formatter import GRPCErrorFormatter
except ImportError:
    from error_formatter import GRPCErrorFormatter

T = TypeVar("T")


class WorkerRunner:
    """専用ワーカースレッドでasync処理を実行するクラス"""

    def __init__(self, logger: Callable[[str, str], None], error_formatter: GRPCErrorFormatter):
        """
        Args:
            logger: ログ出力用コールバック
            error_formatter: gRPCエラーフォーマッター
        """
        self._log = logger
        self._error_formatter = error_formatter
        self.task_queue: queue.Queue = queue.Queue()
        self.result_dict: Dict[str, Tuple[Literal["success", "error"], Any]] = {}
        self._shutdown_flag = threading.Event()
        self.worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker_thread.start()

    def _worker_loop(self):
        """ワーカースレッドのメインループ"""
        asyncio.run(self._async_worker_loop())

    async def _async_worker_loop(self):
        """ワーカースレッド内の非同期ループ"""
        while not self._shutdown_flag.is_set():
            try:
                # タイムアウト付きでキューからタスクを取得
                task_id, coro, result_event = await asyncio.to_thread(
                    self.task_queue.get, timeout=0.1
                )
            except queue.Empty:
                continue

            try:
                result = await coro
                self.result_dict[task_id] = ("success", result)
            except Exception as e:
                self.result_dict[task_id] = ("error", e)
            finally:
                result_event.set()

    def run_and_wait(
        self,
        coro: Coroutine[Any, Any, T],
        timeout_sec: float,
        operation_name: str,
        context: Optional[Dict[str, Any]] = None
    ) -> T:
        """非同期関数をワーカースレッドで実行し、結果を同期的に待機

        Args:
            coro: 実行する非同期関数(コルーチン)
            timeout_sec: タイムアウト時間(秒)
            operation_name: 操作名(ログ・エラーメッセージ用)
            context: エラーコンテキスト(host, port等)

        Returns:
            非同期関数の実行結果

        Raises:
            TimeoutError: タイムアウト時
            GRPCError: gRPC通信エラー時
            Exception: その他のエラー時
        """
        if self._shutdown_flag.is_set():
            raise RuntimeError("WorkerRunner is already shut down")

        task_id = str(uuid4())
        result_event = threading.Event()

        # タスクをキューに投入
        self.task_queue.put((task_id, coro, result_event))

        # 結果を待機
        if not result_event.wait(timeout=timeout_sec):
            # タイムアウト
            self.result_dict.pop(task_id, None)
            error_context = context or {}
            error_context["timeout"] = timeout_sec
            error_context["operation_name"] = operation_name
            self._log(f"タイムアウト: {operation_name} ({timeout_sec}秒)", "ERROR")
            raise TimeoutError(f"Operation {operation_name} timed out after {timeout_sec} seconds")

        # 結果を取得
        status, value = self.result_dict.pop(task_id)

        if status == "success":
            return value
        else:
            # エラー処理
            exception = value
            error_context = context or {}
            error_context["operation_name"] = operation_name

            if isinstance(exception, GRPCError):
                error_msg = self._error_formatter.format(exception, error_context)
                self._log(error_msg, "ERROR")

                # デバッグ用スタックトレース
                import traceback
                self._log(f"スタックトレース:\n{traceback.format_exception(type(exception), exception, exception.__traceback__)}", "ERROR")
            else:
                self._log(f"エラーが発生しました: {str(exception)}", "ERROR")
                import traceback
                self._log(f"スタックトレース:\n{traceback.format_exception(type(exception), exception, exception.__traceback__)}", "ERROR")

            raise exception

    def shutdown(self, timeout_sec: float = 5.0):
        """ワーカースレッドを安全にシャットダウン

        Args:
            timeout_sec: シャットダウン待機のタイムアウト
        """
        self._shutdown_flag.set()
        self.worker_thread.join(timeout=timeout_sec)
