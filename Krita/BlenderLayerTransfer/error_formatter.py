#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""gRPCエラーのフォーマット処理"""

from typing import Any, Dict
from grpclib.exceptions import GRPCError
from grpclib.const import Status


class GRPCErrorFormatter:
    """gRPCエラーをユーザーメッセージに変換するクラス"""

    @staticmethod
    def format(error: GRPCError, context: Dict[str, Any]) -> str:
        """gRPCエラーをフォーマット

        Args:
            error: gRPCエラーオブジェクト
            context: エラーコンテキスト(host, port, timeout, operation_name等)

        Returns:
            ユーザー向けエラーメッセージ(日本語)
        """
        templates = {
            Status.DEADLINE_EXCEEDED: "処理がタイムアウトしました（{timeout}秒超過）",
            Status.UNAVAILABLE: "Blenderサーバーに接続できません ({host}:{port})",
            Status.FAILED_PRECONDITION: "Ucupaintアドオンが有効化されていません",
            Status.NOT_FOUND: "指定されたファイルが見つかりません",
            Status.INVALID_ARGUMENT: "不正な引数です",
            Status.INTERNAL: "予期しないエラーが発生しました: {message}",
        }

        template = templates.get(error.status, "予期しないエラーが発生しました (Status: {status})")

        # コンテキストにエラーメッセージとステータスを追加
        format_context = dict(context)
        format_context["message"] = error.message or "詳細不明"
        format_context["status"] = error.status

        try:
            return template.format(**format_context)
        except KeyError:
            # フォーマットに必要なキーが不足している場合のフォールバック
            return f"予期しないエラーが発生しました: {error.message}"
