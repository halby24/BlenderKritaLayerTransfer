#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""WorkerRunnerとGRPCErrorFormatterの手動検証スクリプト"""

import sys
import os
import asyncio
import time
import importlib.util

# 親ディレクトリからモジュールを直接ロード
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def load_module_from_path(module_name: str, file_path: str):
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module

# error_formatterを先にロード
error_formatter = load_module_from_path(
    "error_formatter",
    os.path.join(parent_dir, "error_formatter.py")
)

# worker_runnerをロード
worker_runner = load_module_from_path(
    "worker_runner",
    os.path.join(parent_dir, "worker_runner.py")
)

from grpclib.exceptions import GRPCError
from grpclib.const import Status

WorkerRunner = worker_runner.WorkerRunner
GRPCErrorFormatter = error_formatter.GRPCErrorFormatter


def test_1_simple_async_function():
    """単純な非同期関数を実行できる"""
    print("Test 1: 単純な非同期関数の実行...")
    logs = []
    def logger(msg: str, level: str):
        logs.append((msg, level))

    runner = WorkerRunner(logger, GRPCErrorFormatter())

    async def simple_task():
        await asyncio.sleep(0.01)
        return "success"

    result = runner.run_and_wait(simple_task(), timeout_sec=1.0, operation_name="test")
    assert result == "success", f"Expected 'success', got {result}"
    runner.shutdown(timeout_sec=1.0)
    print("[PASS] Test 1 passed")


def test_2_async_function_with_exception():
    """非同期関数内の例外が正しく伝播する"""
    print("Test 2: 例外の伝播...")
    logs = []
    def logger(msg: str, level: str):
        logs.append((msg, level))

    runner = WorkerRunner(logger, GRPCErrorFormatter())

    async def failing_task():
        raise ValueError("test error")

    try:
        runner.run_and_wait(failing_task(), timeout_sec=1.0, operation_name="test")
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "test error" in str(e)
    runner.shutdown(timeout_sec=1.0)
    print("[PASS] Test 2 passed")


def test_3_timeout_handling():
    """タイムアウトが正しく処理される"""
    print("Test 3: タイムアウト処理...")
    logs = []
    def logger(msg: str, level: str):
        logs.append((msg, level))

    runner = WorkerRunner(logger, GRPCErrorFormatter())

    async def slow_task():
        await asyncio.sleep(10.0)
        return "never reached"

    try:
        runner.run_and_wait(slow_task(), timeout_sec=0.1, operation_name="test")
        assert False, "Should have raised TimeoutError"
    except TimeoutError:
        pass
    runner.shutdown(timeout_sec=1.0)
    print("[PASS] Test 3 passed")


def test_4_multiple_sequential_tasks():
    """複数のタスクを順次実行できる"""
    print("Test 4: 複数タスクの順次実行...")
    logs = []
    def logger(msg: str, level: str):
        logs.append((msg, level))

    runner = WorkerRunner(logger, GRPCErrorFormatter())

    async def task(n: int):
        await asyncio.sleep(0.01)
        return n * 2

    result1 = runner.run_and_wait(task(5), timeout_sec=1.0, operation_name="test")
    result2 = runner.run_and_wait(task(10), timeout_sec=1.0, operation_name="test")

    assert result1 == 10
    assert result2 == 20
    runner.shutdown(timeout_sec=1.0)
    print("[PASS] Test 4 passed")


def test_5_grpc_error_handling():
    """gRPCエラーが正しく処理される"""
    print("Test 5: gRPCエラー処理...")
    logs = []
    def logger(msg: str, level: str):
        logs.append((msg, level))

    runner = WorkerRunner(logger, GRPCErrorFormatter())

    async def grpc_failing_task():
        raise GRPCError(Status.UNAVAILABLE, "connection failed")

    try:
        runner.run_and_wait(
            grpc_failing_task(),
            timeout_sec=1.0,
            operation_name="test",
            context={"host": "localhost", "port": 50051}
        )
        assert False, "Should have raised GRPCError"
    except GRPCError as e:
        assert e.status == Status.UNAVAILABLE
        # エラーログが出力されていることを確認
        assert len(logs) > 0
        assert any("ERROR" in log[1] for log in logs)
    runner.shutdown(timeout_sec=1.0)
    print("[PASS] Test 5 passed")


def test_6_error_formatter_deadline_exceeded():
    """DEADLINE_EXCEEDEDエラーを正しくフォーマット"""
    print("Test 6: DEADLINE_EXCEEDEDフォーマット...")
    error = GRPCError(Status.DEADLINE_EXCEEDED, "timeout")
    context = {"timeout": 10.0, "operation_name": "ping"}

    formatter = GRPCErrorFormatter()
    message = formatter.format(error, context)

    assert "タイムアウト" in message
    assert "10" in message
    print("[PASS] Test 6 passed")


def test_7_error_formatter_unavailable():
    """UNAVAILABLEエラーを正しくフォーマット"""
    print("Test 7: UNAVAILABLEフォーマット...")
    error = GRPCError(Status.UNAVAILABLE, "connection refused")
    context = {"host": "localhost", "port": 50051, "operation_name": "ping"}

    formatter = GRPCErrorFormatter()
    message = formatter.format(error, context)

    assert "接続できません" in message
    assert "localhost" in message
    assert "50051" in message
    print("[PASS] Test 7 passed")


if __name__ == "__main__":
    print("=== WorkerRunner Manual Tests ===\n")
    try:
        test_1_simple_async_function()
        test_2_async_function_with_exception()
        test_3_timeout_handling()
        test_4_multiple_sequential_tasks()
        test_5_grpc_error_handling()
        test_6_error_formatter_deadline_exceeded()
        test_7_error_formatter_unavailable()
        print("\n=== All Tests Passed ===")
    except Exception as e:
        print(f"\n[FAIL] Test Failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
