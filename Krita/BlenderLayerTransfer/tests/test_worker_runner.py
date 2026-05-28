#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""WorkerRunnerのユニットテスト"""

from integration_services.error_formatter import GRPCErrorFormatter
from integration_services.worker_runner import WorkerRunner
import asyncio
import pytest
import time
from grpclib.exceptions import GRPCError
from grpclib.const import Status


class TestWorkerRunner:
    """WorkerRunnerクラスのテスト"""

    def setup_method(self):
        """各テストの前処理"""
        self.logs = []
        def logger(msg: str, level: str):
            self.logs.append((msg, level))
        self.error_formatter = GRPCErrorFormatter()
        self.runner = WorkerRunner(logger, self.error_formatter)

    def teardown_method(self):
        """各テストの後処理"""
        if hasattr(self, 'runner'):
            self.runner.shutdown(timeout_sec=1.0)

    def test_run_simple_async_function(self):
        """単純な非同期関数を実行できる"""
        async def simple_task():
            await asyncio.sleep(0.01)
            return "success"

        result = self.runner.run_and_wait(simple_task(), timeout_sec=1.0, operation_name="test")
        assert result == "success"

    def test_run_async_function_with_exception(self):
        """非同期関数内の例外が正しく伝播する"""
        async def failing_task():
            raise ValueError("test error")

        with pytest.raises(ValueError, match="test error"):
            self.runner.run_and_wait(failing_task(), timeout_sec=1.0, operation_name="test")

    def test_timeout_handling(self):
        """タイムアウトが正しく処理される"""
        async def slow_task():
            await asyncio.sleep(10.0)
            return "never reached"

        with pytest.raises(TimeoutError):
            self.runner.run_and_wait(slow_task(), timeout_sec=0.1, operation_name="test")

    def test_multiple_sequential_tasks(self):
        """複数のタスクを順次実行できる"""
        async def task(n: int):
            await asyncio.sleep(0.01)
            return n * 2

        result1 = self.runner.run_and_wait(task(5), timeout_sec=1.0, operation_name="test")
        result2 = self.runner.run_and_wait(task(10), timeout_sec=1.0, operation_name="test")

        assert result1 == 10
        assert result2 == 20

    def test_grpc_error_handling(self):
        """gRPCエラーが正しく処理される"""
        async def grpc_failing_task():
            raise GRPCError(Status.UNAVAILABLE, "connection failed")

        with pytest.raises(GRPCError) as exc_info:
            self.runner.run_and_wait(
                grpc_failing_task(),
                timeout_sec=1.0,
                operation_name="test",
                context={"host": "localhost", "port": 50051}
            )

        assert exc_info.value.status == Status.UNAVAILABLE
        # エラーログが出力されていることを確認
        assert len(self.logs) > 0
        assert any("ERROR" in log[1] for log in self.logs)

    def test_shutdown_with_active_task(self):
        """実行中のタスクがある状態でシャットダウンできる"""
        async def long_task():
            await asyncio.sleep(5.0)
            return "completed"

        # タスクを別スレッドで開始
        import threading
        result_holder = [None]
        exception_holder = [None]

        def run_task():
            try:
                result_holder[0] = self.runner.run_and_wait(
                    long_task(), timeout_sec=10.0, operation_name="test"
                )
            except Exception as e:
                exception_holder[0] = e

        task_thread = threading.Thread(target=run_task)
        task_thread.start()

        # 少し待ってからシャットダウン
        time.sleep(0.1)
        self.runner.shutdown(timeout_sec=1.0)
        task_thread.join(timeout=2.0)

        # タスクがキャンセルされたことを確認
        assert exception_holder[0] is not None or not task_thread.is_alive()
