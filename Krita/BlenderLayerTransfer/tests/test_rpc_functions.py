#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""RPC専用関数のユニットテスト"""

import sys
import os
import importlib.util
from unittest.mock import MagicMock, AsyncMock, patch
import asyncio

# 親ディレクトリからモジュールを直接ロード
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def load_module_from_path(module_name: str, file_path: str):
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module

# Kritaモジュールのモックを事前に設定
sys.modules['krita'] = MagicMock()
sys.modules['PyKrita'] = MagicMock()
sys.modules['PyKrita.krita'] = MagicMock()

# BlenderRPCClient等のモック
rpc_client_mock = MagicMock()
rpc_client_mock.BlenderRPCClient = MagicMock
sys.modules['rpc_client'] = rpc_client_mock

layer_mock = MagicMock()
layer_mock.LayerManager = MagicMock
sys.modules['layer'] = layer_mock

metadata_service_mock = MagicMock()
metadata_service_mock.DocumentMetadataService = MagicMock
sys.modules['metadata_service'] = metadata_service_mock

worker_runner_mock = MagicMock()
worker_runner_mock.WorkerRunner = MagicMock
sys.modules['worker_runner'] = worker_runner_mock

error_formatter_mock = MagicMock()
error_formatter_mock.GRPCErrorFormatter = MagicMock
sys.modules['error_formatter'] = error_formatter_mock

# 必要なモジュールをロード
gen_layer_transfer = MagicMock()
sys.modules['gen'] = MagicMock()
sys.modules['gen.layer_transfer'] = gen_layer_transfer

# PingRequest, PingResponse等のモック
gen_layer_transfer.PingRequest = MagicMock
gen_layer_transfer.PingResponse = MagicMock
gen_layer_transfer.PushStructureRequest = MagicMock
gen_layer_transfer.PushStructureResponse = MagicMock
gen_layer_transfer.SaveAllImagesRequest = MagicMock
gen_layer_transfer.SaveAllImagesResponse = MagicMock
gen_layer_transfer.LayerNode = MagicMock

# operations.pyをロード
operations = load_module_from_path(
    "operations",
    os.path.join(parent_dir, "operations.py")
)

Operations = operations.Operations


class TestRPCFunctions:
    """純粋なRPC関数のテスト"""

    def setup_method(self):
        """各テストの前処理"""
        self.ops = Operations()

    def test_rpc_ping_success(self):
        """_rpc_ping関数が正しくPingRequestを送信し、タイムスタンプを返す"""
        # モックRPCクライアント
        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.timestamp = 12345
        mock_client.ping = AsyncMock(return_value=mock_response)

        # _get_clientをモック
        self.ops._get_client = MagicMock(return_value=mock_client)

        # RPC関数を実行
        async def run_test():
            result = await self.ops._rpc_ping(timeout=3.0)
            return result

        result = asyncio.run(run_test())

        # 検証
        assert result == 12345
        mock_client.ping.assert_called_once()

    def test_rpc_push_structure_success(self):
        """_rpc_push_structure関数が正しくレイヤー構造を送信し、成功フラグを返す"""
        # モックRPCクライアント
        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.success = True
        mock_client.push_structure = AsyncMock(return_value=mock_response)

        # _get_clientをモック
        self.ops._get_client = MagicMock(return_value=mock_client)

        # テストデータ
        layers = [MagicMock()]
        directory = "/test/dir"

        # RPC関数を実行
        async def run_test():
            result = await self.ops._rpc_push_structure(
                layers=layers,
                directory=directory,
                timeout=10.0
            )
            return result

        result = asyncio.run(run_test())

        # 検証
        assert result == True
        mock_client.push_structure.assert_called_once()

    def test_rpc_save_all_images_success(self):
        """_rpc_save_all_images関数が正しくSaveAllImagesRequestを送信し、レスポンスを返す"""
        # モックRPCクライアント
        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.success = True
        mock_client.save_all_images = AsyncMock(return_value=mock_response)

        # _get_clientをモック
        self.ops._get_client = MagicMock(return_value=mock_client)

        # RPC関数を実行
        async def run_test():
            result = await self.ops._rpc_save_all_images(timeout=10.0)
            return result

        result = asyncio.run(run_test())

        # 検証
        assert result.success == True
        mock_client.save_all_images.assert_called_once()


if __name__ == "__main__":
    print("=== RPC Functions Tests ===\n")
    try:
        test = TestRPCFunctions()

        # Test 1
        test.setup_method()
        test.test_rpc_ping_success()
        print("[PASS] Test 1: _rpc_ping success")

        # Test 2
        test.setup_method()
        test.test_rpc_push_structure_success()
        print("[PASS] Test 2: _rpc_push_structure success")

        # Test 3
        test.setup_method()
        test.test_rpc_save_all_images_success()
        print("[PASS] Test 3: _rpc_save_all_images success")

        print("\n=== All Tests Passed ===")
    except Exception as e:
        print(f"\n[FAIL] Test Failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
