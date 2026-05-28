#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
error_handler.py のユニットテスト
"""

import asyncio
import sys
from pathlib import Path

# LayerSyncErrorのモック（bpyをインポートせずに使用できるように）
class LayerSyncError(Exception):
    """レイヤー同期処理固有のエラー"""
    pass

# Blenderモジュールのパスを追加
blender_path = Path(__file__).parent.parent / "Blender"
sys.path.insert(0, str(blender_path))

# LayerSyncErrorをlayer_syncモジュールとして登録
sys.modules['layer_sync'] = type(sys)('layer_sync')
sys.modules['layer_sync'].LayerSyncError = LayerSyncError

import pytest
from grpclib.const import Status

from error_handler import (
    map_exception_to_grpc_status,
    format_error_message,
    format_error_details,
    format_timeout_message,
    handle_grpc_errors,
)

from grpclib.exceptions import GRPCError


class TestMapExceptionToGrpcStatus:
    """map_exception_to_grpc_status() のテスト"""

    def test_file_not_found_error_maps_to_not_found(self):
        """FileNotFoundError → NOT_FOUND"""
        exc = FileNotFoundError("test.png not found")
        status, message = map_exception_to_grpc_status(exc)

        assert status == Status.NOT_FOUND
        assert "ファイルが見つかりません" in message
        assert "test.png" in message

    def test_value_error_maps_to_invalid_argument(self):
        """ValueError → INVALID_ARGUMENT"""
        exc = ValueError("invalid value")
        status, message = map_exception_to_grpc_status(exc)

        assert status == Status.INVALID_ARGUMENT
        assert "不正な引数" in message

    def test_timeout_error_maps_to_deadline_exceeded(self):
        """asyncio.TimeoutError → DEADLINE_EXCEEDED"""
        exc = asyncio.TimeoutError()
        status, message = map_exception_to_grpc_status(exc)

        assert status == Status.DEADLINE_EXCEEDED
        assert "タイムアウト" in message

    def test_layer_sync_error_with_ucupaint_maps_to_failed_precondition(self):
        """LayerSyncError (Ucupaint) → FAILED_PRECONDITION"""
        exc = LayerSyncError("Ucupaintアドオンが有効化されていません")
        status, message = map_exception_to_grpc_status(exc)

        assert status == Status.FAILED_PRECONDITION
        assert "Ucupaint" in message

    def test_layer_sync_error_without_ucupaint_maps_to_internal(self):
        """LayerSyncError (その他) → INTERNAL"""
        exc = LayerSyncError("レイヤー同期エラー")
        status, message = map_exception_to_grpc_status(exc)

        assert status == Status.INTERNAL
        assert "レイヤー同期エラー" in message

    def test_bpy_attribute_error_maps_to_internal(self):
        """bpy関連のAttributeError → INTERNAL"""
        exc = AttributeError("bpy.context is None")
        status, message = map_exception_to_grpc_status(exc)

        assert status == Status.INTERNAL
        assert "Blender API" in message
        assert "bpy" in message.lower()

    def test_bpy_runtime_error_maps_to_internal(self):
        """bpy関連のRuntimeError → INTERNAL"""
        exc = RuntimeError("bpy.ops.mesh.primitive_cube_add() failed")
        status, message = map_exception_to_grpc_status(exc)

        assert status == Status.INTERNAL
        assert "Blender" in message

    def test_unknown_exception_maps_to_unknown(self):
        """その他の例外 → UNKNOWN"""
        exc = Exception("unknown error")
        status, message = map_exception_to_grpc_status(exc)

        assert status == Status.UNKNOWN
        assert "予期しない" in message


class TestFormatErrorMessage:
    """format_error_message() のテスト"""

    def test_basic_error_message(self):
        """基本的なエラーメッセージ"""
        exc = ValueError("test error")
        message = format_error_message(exc)

        assert message == "test error"

    def test_error_message_with_filepath(self):
        """ファイルパス情報を含むエラーメッセージ"""
        exc = FileNotFoundError("file not found")
        context = {"filepath": "/path/to/test.png"}
        message = format_error_message(exc, context)

        assert "file not found" in message
        assert "test.png" in message
        assert "/path/to" not in message  # フルパスは含まれない

    def test_error_message_with_bpy_operation(self):
        """bpy操作名を含むエラーメッセージ"""
        exc = RuntimeError("operation failed")
        context = {"bpy_operation": "bpy.ops.mesh.primitive_cube_add"}
        message = format_error_message(exc, context)

        assert "operation failed" in message
        assert "bpy.ops.mesh.primitive_cube_add" in message


class TestFormatErrorDetails:
    """format_error_details() のテスト"""

    def test_basic_error_details(self):
        """基本的なエラー詳細"""
        exc = ValueError("test error")
        details = format_error_details(exc, include_stacktrace=False)

        assert "ValueError" in details
        assert "test error" in details
        assert "Stacktrace" not in details

    def test_error_details_with_stacktrace(self):
        """スタックトレース付きエラー詳細"""
        exc = ValueError("test error")
        details = format_error_details(exc, include_stacktrace=True)

        assert "ValueError" in details
        assert "test error" in details
        assert "Stacktrace" in details


class TestFormatTimeoutMessage:
    """format_timeout_message() のテスト"""

    def test_timeout_message(self):
        """タイムアウトメッセージ"""
        message = format_timeout_message("画像読み込み", 12.5, 10.0)

        assert "画像読み込み" in message
        assert "12.5" in message
        assert "10" in message
        assert "タイムアウト" in message


class TestHandleGrpcErrors:
    """handle_grpc_errors() デコレータのテスト"""

    @pytest.mark.asyncio
    async def test_decorator_catches_exception_and_raises_grpc_error(self):
        """デコレータが例外をキャッチしてGRPCErrorを発生させる"""
        class MockService:
            @handle_grpc_errors
            async def failing_method(self):
                raise FileNotFoundError("test.png not found")

        service = MockService()

        with pytest.raises(GRPCError) as exc_info:
            await service.failing_method()

        assert exc_info.value.status == Status.NOT_FOUND
        assert "test.png" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_decorator_allows_success_response(self):
        """デコレータが正常なレスポンスを通す"""
        class MockService:
            @handle_grpc_errors
            async def success_method(self):
                return "success"

        service = MockService()
        result = await service.success_method()

        assert result == "success"

    @pytest.mark.asyncio
    async def test_decorator_handles_timeout_error(self):
        """デコレータがタイムアウトエラーを処理する"""
        class MockService:
            @handle_grpc_errors
            async def timeout_method(self):
                raise asyncio.TimeoutError()

        service = MockService()

        with pytest.raises(GRPCError) as exc_info:
            await service.timeout_method()

        assert exc_info.value.status == Status.DEADLINE_EXCEEDED
        assert "タイムアウト" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_decorator_handles_layer_sync_error(self):
        """デコレータがLayerSyncErrorを処理する"""
        class MockService:
            @handle_grpc_errors
            async def ucupaint_error_method(self):
                raise LayerSyncError("Ucupaintアドオンが有効化されていません")

        service = MockService()

        with pytest.raises(GRPCError) as exc_info:
            await service.ucupaint_error_method()

        assert exc_info.value.status == Status.FAILED_PRECONDITION
        assert "Ucupaint" in exc_info.value.message


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
