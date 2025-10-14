#!/usr/bin/env python
# -*- coding: utf-8 -*-

import asyncio
from typing import Callable, Optional, Any, Coroutine, TypeVar
from grpclib.exceptions import GRPCError
from grpclib.const import Status

T = TypeVar("T")


class AsyncRunner:
    """非同期処理を実行するクラス"""

    def __init__(self, logger: Callable[[str, str], None], get_ui_value: Callable[[str, Any], Any], get_timeout: Callable[[Optional[str]], float]):
        """AsyncRunnerのコンストラクタ

        Args:
            logger: ログ出力用のコールバック関数
            get_ui_value: UI値取得用のコールバック関数
            get_timeout: タイムアウト取得用のコールバック関数
        """
        self._log = logger
        self._get_ui_value = get_ui_value
        self._get_timeout = get_timeout

    def run_async(
        self,
        async_func: Callable[..., Coroutine[Any, Any, T]],
        *args,
        on_success: Optional[Callable[[T], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
        request_type: Optional[str] = None,
    ) -> None:
        """非同期関数を実行する共通処理

        Args:
            async_func: 実行する非同期関数
            args: 関数の引数
            on_success: 成功時のコールバック
            on_error: エラー時のコールバック
            request_type: リクエスト種別（エラーログ用）
        """
        try:
            # 既存のイベントループがある場合はそれを使用
            try:
                loop = asyncio.get_running_loop()
                # イベントループが既に実行中の場合はタスクをスケジュール
                task = loop.create_task(async_func(*args))
                # タスク完了を待たずにコールバックを設定
                def task_done_callback(t):
                    try:
                        result = t.result()
                        if on_success:
                            on_success(result)
                        else:
                            self._log(f"完了: {result}", "SUCCESS")
                    except Exception as e:
                        self._handle_error(e, on_error, request_type)
                task.add_done_callback(task_done_callback)
                return
            except RuntimeError:
                # 実行中のループがない場合は新しいループで実行
                result = asyncio.run(async_func(*args))
            if on_success:
                on_success(result)
            else:
                self._log(f"完了: {result}", "SUCCESS")
        except Exception as e:
            self._handle_error(e, on_error, request_type)

    def _handle_error(
        self,
        e: Exception,
        on_error: Optional[Callable[[Exception], None]],
        request_type: Optional[str],
    ) -> None:
        """非同期処理のエラーハンドリング

        Args:
            e: 発生した例外
            on_error: エラー時のコールバック
            request_type: リクエスト種別（エラーログ用）
        """
        if isinstance(e, GRPCError):
            # gRPCエラーの種別に応じて詳細なログ出力
            host = self._get_ui_value("host", "localhost")
            port = self._get_ui_value("port", 50051)

            if e.status == Status.DEADLINE_EXCEEDED:
                # タイムアウトエラー
                timeout = self._get_timeout(request_type) if request_type else "不明"
                error_msg = f"処理がタイムアウトしました（{timeout}秒超過）"
                if request_type:
                    if request_type == "ping":
                        error_msg = f"Ping失敗: {error_msg}"
                    elif request_type == "push_structure":
                        error_msg = f"レイヤー構造送信失敗: {error_msg}"
                self._log(error_msg, "ERROR")
            elif e.status == Status.UNAVAILABLE:
                # 接続エラー
                error_msg = f"Blenderサーバーに接続できません ({host}:{port})"
                if request_type:
                    if request_type == "ping":
                        error_msg = f"Ping失敗: {error_msg}"
                    elif request_type == "push_structure":
                        error_msg = f"レイヤー構造送信失敗: {error_msg}"
                self._log(error_msg, "ERROR")
            elif e.status == Status.FAILED_PRECONDITION:
                # 前提条件エラー（Ucupaint無効など）
                error_msg = "Ucupaintアドオンが有効化されていません"
                if e.message:
                    error_msg = f"{error_msg} - {e.message}"
                self._log(error_msg, "ERROR")
            elif e.status == Status.NOT_FOUND:
                # ファイル未検出エラー
                error_msg = "指定されたファイルが見つかりません"
                if e.message:
                    error_msg = f"{error_msg} - {e.message}"
                self._log(error_msg, "ERROR")
            elif e.status == Status.INVALID_ARGUMENT:
                # 不正な引数エラー
                error_msg = "不正な引数です"
                if e.message:
                    error_msg = f"{error_msg} - {e.message}"
                self._log(error_msg, "ERROR")
            elif e.status == Status.INTERNAL:
                # 内部エラー
                error_msg = "予期しないエラーが発生しました"
                if e.message:
                    error_msg = f"{error_msg}: {e.message}"
                self._log(error_msg, "ERROR")
            else:
                # その他のgRPCエラー
                error_msg = f"予期しないエラーが発生しました"
                if e.message:
                    error_msg = f"{error_msg}: {e.message}"
                error_msg += f" (Status: {e.status})"
                self._log(error_msg, "ERROR")

            # デバッグモード時はスタックトレースを出力
            import traceback
            self._log(f"スタックトレース:\n{traceback.format_exc()}", "ERROR")

            if on_error:
                on_error(e)
        else:
            # GRPCError以外の例外
            import traceback
            if on_error:
                on_error(e)
            else:
                self._log(f"エラーが発生しました: {str(e)}", "ERROR")
                if hasattr(e, "__traceback__"):
                    self._log(f"スタックトレース:\n{traceback.format_exc()}", "ERROR")
