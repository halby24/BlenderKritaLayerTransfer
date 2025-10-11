#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
エラーハンドリング機能
"""

import asyncio
import logging
import traceback
from typing import Any, Callable, Optional, TypeVar
from functools import wraps
from grpclib.const import Status

try:
    from .layer_sync import LayerSyncError
    from .ucupaint_api import ExternalAddonError
except ImportError:
    # テスト実行時は絶対インポート
    from layer_sync import LayerSyncError

    class ExternalAddonError(Exception):
        """外部アドオン関連のエラー"""
        pass

logger = logging.getLogger(__name__)

T = TypeVar('T')


def handle_grpc_errors(func: Callable[..., Any]) -> Callable[..., Any]:
    """gRPCサービスメソッドのエラーハンドリングデコレータ

    すべての例外をキャッチし、適切なgRPCエラーレスポンスに変換する。
    レスポンスが必ず返却されることを保証する。

    Args:
        func: デコレート対象の非同期関数

    Returns:
        ラップされた非同期関数
    """
    @wraps(func)
    async def wrapper(self, *args, **kwargs):
        method_name = func.__name__
        try:
            # 元の関数を実行
            return await func(self, *args, **kwargs)
        except Exception as exc:
            # 例外をgRPC Status Codeにマッピング
            status, message = map_exception_to_grpc_status(exc)

            # エラーメッセージをフォーマット（map_exception_to_grpc_statusの結果を使用）
            formatted_message = message

            # エラー詳細を取得（デバッグモード判定）
            import os
            debug_mode = os.environ.get("BLENDER_DEBUG", "0") == "1"
            details = format_error_details(exc, include_stacktrace=debug_mode)

            # エラーログを出力
            log_error(method_name, status, formatted_message, details if debug_mode else "")

            # gRPCError例外を発生させる
            from grpclib.exceptions import GRPCError
            raise GRPCError(status, formatted_message)

    return wrapper


def map_exception_to_grpc_status(exc: Exception) -> tuple[Status, str]:
    """Python例外をgRPC Status Codeにマッピング

    Args:
        exc: Python例外

    Returns:
        (gRPC Status Code, エラーメッセージ)
    """
    # FileNotFoundError → NOT_FOUND
    if isinstance(exc, FileNotFoundError):
        return Status.NOT_FOUND, f"ファイルが見つかりません: {exc}"

    # ValueError → INVALID_ARGUMENT
    if isinstance(exc, ValueError):
        return Status.INVALID_ARGUMENT, f"不正な引数: {exc}"

    # asyncio.TimeoutError → DEADLINE_EXCEEDED
    if isinstance(exc, asyncio.TimeoutError):
        return Status.DEADLINE_EXCEEDED, f"処理がタイムアウトしました: {exc}"

    # ExternalAddonError (Ucupaint設定不備) → FAILED_PRECONDITION
    if isinstance(exc, ExternalAddonError):
        return Status.FAILED_PRECONDITION, str(exc)

    # LayerSyncError (Ucupaint関連) → FAILED_PRECONDITION
    if isinstance(exc, LayerSyncError):
        if "Ucupaint" in str(exc):
            return Status.FAILED_PRECONDITION, str(exc)
        # その他のLayerSyncError → INTERNAL
        return Status.INTERNAL, str(exc)

    # bpy例外の検出（AttributeErrorで"bpy"を含む場合）
    if isinstance(exc, AttributeError) and "bpy" in str(exc).lower():
        return Status.INTERNAL, f"Blender API呼び出しエラー: {exc}"

    # RuntimeError（bpy操作失敗時によく使われる）
    if isinstance(exc, RuntimeError) and "bpy" in str(exc).lower():
        return Status.INTERNAL, f"Blender操作エラー: {exc}"

    # その他の例外 → UNKNOWN
    return Status.UNKNOWN, f"予期しないエラー: {exc}"


def format_error_message(
    exc: Exception,
    context: Optional[dict[str, Any]] = None
) -> str:
    """エラーメッセージをフォーマット

    Args:
        exc: Python例外
        context: コンテキスト情報（ファイルパス、bpy操作名等）

    Returns:
        フォーマット済みエラーメッセージ
    """
    message = str(exc)

    if context:
        # ファイルパス情報を追加（相対パス化）
        if "filepath" in context:
            from pathlib import Path
            filepath = context["filepath"]
            try:
                # ファイル名のみを表示（セキュリティ対策）
                filename = Path(filepath).name
                message = f"{message} (ファイル: {filename})"
            except Exception:
                pass

        # bpy操作名を追加
        if "bpy_operation" in context:
            message = f"{message} (操作: {context['bpy_operation']})"

    return message


def format_error_details(
    exc: Exception,
    include_stacktrace: bool = False
) -> str:
    """エラー詳細情報をフォーマット

    Args:
        exc: Python例外
        include_stacktrace: スタックトレースを含めるか

    Returns:
        フォーマット済み詳細情報
    """
    details = f"Exception type: {type(exc).__name__}\n"
    details += f"Exception message: {str(exc)}\n"

    if include_stacktrace:
        tb_str = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        details += f"\nStacktrace:\n{tb_str}"

    return details


def format_timeout_message(
    operation: str,
    elapsed_time: float,
    timeout: float
) -> str:
    """タイムアウトメッセージをフォーマット

    Args:
        operation: 操作名
        elapsed_time: 経過時間（秒）
        timeout: タイムアウト値（秒）

    Returns:
        タイムアウトメッセージ
    """
    return f"{operation}の処理がタイムアウトしました（{elapsed_time:.1f}秒 / 制限: {timeout}秒）"


def log_error(
    method_name: str,
    status: Status,
    message: str,
    details: str = ""
) -> None:
    """エラーログを出力

    Args:
        method_name: gRPCメソッド名
        status: gRPC Status Code
        message: エラーメッセージ
        details: 詳細情報（オプション）
    """
    import datetime
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    log_message = f"[{timestamp}] [ERROR] [{method_name}] [{status.name}] {message}"

    if details:
        log_message += f"\nDetails: {details}"

    logger.error(log_message)
    print(log_message)  # Blenderコンソールへの直接出力
