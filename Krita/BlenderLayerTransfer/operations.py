"""Krita側の操作処理"""

from typing import List, Optional, Tuple, Callable, Any, Dict, TypeVar, Coroutine
from typing_extensions import TypeVarTuple, Unpack
import asyncio
import os
from datetime import datetime
from krita import Krita
from PyKrita.krita import Document, Node
from .rpc_client import BlenderRPCClient
from .gen.layer_transfer import LayerNode, PingRequest, PushStructureRequest
from .layer import LayerManager
from grpclib.exceptions import GRPCError, StreamTerminatedError
from grpclib.const import Status

T = TypeVar("T")
Ts = TypeVarTuple("Ts")


class Operations:
    """Krita-Blender間の操作を管理"""

    # デフォルトタイムアウト値（秒）
    DEFAULT_TIMEOUTS: Dict[str, float] = {
        "ping": 3.0,
        "push_structure": 10.0,
        "save_all_images": 10.0,
    }

    def __init__(self):
        """初期化"""
        self.ui_values: Dict[str, Any] = {}
        self.ui_setters: Dict[str, Callable[[Any], None]] = {}
        self.log: Callable[[str, str], None] = self._default_log
        self.layer_manager = LayerManager()

    def load_directory_from_metadata(self):
        """メタデータから保存ディレクトリを読み込む"""
        try:
            app = Krita.instance()
            if not app:
                self.log("Kritaインスタンスが取得できません", "WARNING")
                return

            doc = app.activeDocument()
            if not doc:
                self.log("アクティブなドキュメントがありません", "WARNING")
                return

            # メタデータから保存ディレクトリを取得
            saved_dir = self._get_metadata_directory(doc)
            if saved_dir:
                self.set_ui_value("directory", saved_dir)
                self.log(
                    f"ドキュメントからディレクトリを読み込み: {saved_dir}", "SUCCESS"
                )
            elif doc.fileName():
                # メタデータがない場合はファイルパスからデフォルトを生成
                file_dir = os.path.dirname(doc.fileName())
                default_dir = os.path.join(file_dir, "layers")
                self.set_ui_value("directory", default_dir)
                self.log(f"デフォルトディレクトリを設定: {default_dir}", "INFO")
            else:
                self.log(
                    "ドキュメントにファイルパスが保存されていませんでした", "WARNING"
                )

        except Exception as e:
            self.log(f"ディレクトリ読み込み失敗: {str(e)}", "ERROR")

    def _get_metadata_directory(self, doc: Document) -> Optional[str]:
        """ドキュメントのメタデータから保存ディレクトリを取得"""
        try:
            # Kritaのメタデータからディレクトリを取得
            # メタデータキー: "blt_save_directory"
            annotation = doc.annotation("blt_save_directory")
            if annotation:
                import json

                raw_data = annotation.data()
                # bytesの場合はデコードしてからjson.loads
                if isinstance(raw_data, bytes):
                    json_str = raw_data.decode("utf-8")
                else:
                    json_str = str(raw_data)
                data = json.loads(json_str)
                return data.get("directory", None)
        except Exception:
            self.log("メタデータ取得失敗", "WARNING")
        return None

    def _get_metadata_timeouts(self, doc: Document) -> Dict[str, float]:
        """ドキュメントのメタデータからタイムアウト値を取得"""
        try:
            annotation = doc.annotation("blt_timeout_settings")
            if annotation:
                import json

                raw_data = annotation.data()
                if isinstance(raw_data, bytes):
                    json_str = raw_data.decode("utf-8")
                else:
                    json_str = str(raw_data)
                data = json.loads(json_str)
                return data
        except Exception:
            pass
        return {}

    def _set_metadata_timeouts(self, doc: Document, timeouts: Dict[str, float]) -> bool:
        """ドキュメントのメタデータにタイムアウト値を設定"""
        try:
            import json
            from PyQt5.QtCore import QByteArray

            json_str = json.dumps(timeouts)
            doc.setAnnotation(
                "blt_timeout_settings",
                "Blender Layer Transfer Timeout Settings",
                QByteArray(json_str.encode()),
            )
            return True
        except Exception as e:
            self.log(f"タイムアウト設定のメタデータ保存失敗: {str(e)}", "ERROR")
            return False

    def _set_metadata_directory(self, doc: Document, directory: str) -> bool:
        """ドキュメントのメタデータに保存ディレクトリを設定"""
        try:
            import json
            from PyQt5.QtCore import QByteArray

            # メタデータを作成
            data = {"directory": directory}
            json_str = json.dumps(data)

            # アノテーションとして保存
            doc.setAnnotation(
                "blt_save_directory",
                "Blender Layer Transfer Save Directory",
                QByteArray(json_str.encode()),
            )
            return True
        except Exception as e:
            self.log(f"メタデータ保存失敗: {str(e)}", "ERROR")
            return False

    def _get_metadata_last_export(self, doc: Document) -> Dict[str, float]:
        """ドキュメントメタデータからblt_last_exportを読み込む"""
        try:
            annotation = doc.annotation("blt_last_export")
            if annotation:
                import json

                raw_data = annotation.data()
                if isinstance(raw_data, bytes):
                    json_str = raw_data.decode("utf-8")
                else:
                    json_str = str(raw_data)
                data = json.loads(json_str)
                return data
        except Exception:
            pass
        return {}

    def _set_metadata_last_export(self, doc: Document, last_export: Dict[str, float]) -> bool:
        """ドキュメントメタデータにblt_last_exportを保存"""
        try:
            import json
            from PyQt5.QtCore import QByteArray

            json_str = json.dumps(last_export)
            doc.setAnnotation(
                "blt_last_export",
                "Blender Layer Transfer Last Export Times",
                QByteArray(json_str.encode()),
            )
            return True
        except Exception as e:
            self.log(f"エクスポート時刻メタデータ保存失敗: {str(e)}", "ERROR")
            return False

    def _set_metadata_last_import(self, doc: Document, layer_id: str, import_time: float) -> bool:
        """ドキュメントメタデータにblt_last_import[layer_id]を保存"""
        try:
            import json
            from PyQt5.QtCore import QByteArray

            annotation = doc.annotation("blt_last_import")
            if annotation:
                raw_data = annotation.data()
                if isinstance(raw_data, bytes):
                    json_str = raw_data.decode("utf-8")
                else:
                    json_str = str(raw_data)
                last_import = json.loads(json_str)
            else:
                last_import = {}

            last_import[layer_id] = import_time
            json_str = json.dumps(last_import)
            doc.setAnnotation(
                "blt_last_import",
                "Blender Layer Transfer Last Import Times",
                QByteArray(json_str.encode()),
            )
            return True
        except Exception as e:
            self.log(f"読み込み時刻メタデータ保存失敗: {str(e)}", "ERROR")
            return False

    def _save_directory_to_metadata(self, directory: str):
        """現在のディレクトリをメタデータに保存"""
        try:
            app = Krita.instance()
            if app:
                doc = app.activeDocument()
                if doc:
                    success = self._set_metadata_directory(doc, directory)
                    if success:
                        self.log(f"ディレクトリをメタデータに保存: {directory}", "INFO")
        except Exception as e:
            self.log(f"メタデータ保存処理失敗: {str(e)}", "ERROR")

    def save_directory_to_metadata(self):
        self._save_directory_to_metadata(self.get_ui_value("directory", ""))

    def get_timeout(self, request_type: str) -> float:
        """タイムアウト値を取得

        Args:
            request_type: リクエスト種別（"ping", "push_structure"）

        Returns:
            タイムアウト値（秒）
        """
        # ユーザー設定値をチェック
        timeout_key = f"timeout_{request_type}"
        user_timeout = self.get_ui_value(timeout_key)

        if user_timeout is not None:
            return float(user_timeout)

        # デフォルト値を返す
        return self.DEFAULT_TIMEOUTS.get(request_type, 5.0)

    def set_timeout(self, request_type: str, timeout: float) -> bool:
        """タイムアウト値を設定

        Args:
            request_type: リクエスト種別
            timeout: タイムアウト値（秒）

        Returns:
            設定が成功したかどうか
        """
        # 値の検証
        if timeout <= 0 or timeout > 1000:
            self.log(
                f"無効なタイムアウト値: {timeout}秒（1-1000秒の範囲で指定してください）",
                "ERROR",
            )
            return False

        # UI値として保存
        timeout_key = f"timeout_{request_type}"
        success = self.set_ui_value(timeout_key, timeout)

        # メタデータに保存
        if success:
            self._save_timeouts_to_metadata()

        return success

    def _save_timeouts_to_metadata(self):
        """現在のタイムアウト値をメタデータに保存"""
        try:
            app = Krita.instance()
            if app:
                doc = app.activeDocument()
                if doc:
                    # 全てのタイムアウト値を収集
                    timeouts = {}
                    for request_type in self.DEFAULT_TIMEOUTS.keys():
                        timeout_key = f"timeout_{request_type}"
                        timeout_value = self.get_ui_value(timeout_key)
                        if timeout_value is not None:
                            timeouts[request_type] = float(timeout_value)

                    if timeouts:
                        success = self._set_metadata_timeouts(doc, timeouts)
                        if success:
                            self.log(f"タイムアウト設定をメタデータに保存", "INFO")
        except Exception as e:
            self.log(f"タイムアウト設定の保存処理失敗: {str(e)}", "ERROR")

    def load_timeouts_from_metadata(self):
        """メタデータからタイムアウト値を読み込む"""
        try:
            app = Krita.instance()
            if not app:
                self.log("Kritaインスタンスが取得できません", "WARNING")
                return

            doc = app.activeDocument()
            if not doc:
                self.log("アクティブなドキュメントがありません", "WARNING")
                return

            # メタデータからタイムアウト値を取得
            timeouts = self._get_metadata_timeouts(doc)
            if timeouts:
                for request_type, timeout_value in timeouts.items():
                    timeout_key = f"timeout_{request_type}"
                    self.set_ui_value(timeout_key, timeout_value)
                self.log(f"ドキュメントからタイムアウト設定を読み込み", "SUCCESS")

        except Exception as e:
            self.log(f"タイムアウト設定読み込み失敗: {str(e)}", "ERROR")

    def set_ui_setter(self, name: str, setter: Callable[[Any], None]):
        """UI値設定用コールバックを設定"""
        self.ui_setters[name] = setter

    def get_ui_value(self, name: str, default: Any = None) -> Any:
        """UI値を取得"""
        if name in self.ui_values:
            return self.ui_values[name]
        return default

    def set_ui_value(self, name: str, value: Any) -> bool:
        """UI値を設定

        Args:
            name: 設定対象のUI要素名
            value: 設定する値

        Returns:
            設定が成功したかどうか
        """
        self.ui_values[name] = value
        if name in self.ui_setters:
            try:
                self.ui_setters[name](value)
                return True
            except Exception as e:
                self.log(f"UI値設定エラー ({name}): {str(e)}", "ERROR")
                return False
        return True

    def _default_log(self, message: str, level: str = "INFO"):
        """デフォルトのログメッセージ出力

        Args:
            message: ログメッセージ
            level: ログレベル (INFO, ERROR, SUCCESS, WARNING)
        """
        timestamp = datetime.now().strftime("%H:%M:%S")
        formatted_msg = f"[{timestamp}] [{level}] {message}"
        print(formatted_msg)

    def _run_async(
        self,
        async_func: Callable[[Unpack[Ts]], Coroutine[Any, Any, T]],
        *args: Unpack[Ts],
        on_success: Optional[Callable[[T], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
        request_type: Optional[str] = None,
    ) -> None:
        """非同期関数を同期的に実行する共通処理（エラーハンドリング強化版）

        Args:
            async_func: 実行する非同期関数
            args: 関数の引数
            on_success: 成功時のコールバック
            on_error: エラー時のコールバック
            request_type: リクエスト種別（エラーログ用）
        """
        try:
            result = asyncio.run(async_func(*args))
            if on_success:
                on_success(result)
            else:
                self.log(f"完了: {result}", "SUCCESS")
        except GRPCError as e:
            # gRPCエラーの種別に応じて詳細なログ出力
            host = self.get_ui_value("host", "localhost")
            port = self.get_ui_value("port", 50051)

            if e.status == Status.DEADLINE_EXCEEDED:
                # タイムアウトエラー
                timeout = self.get_timeout(request_type) if request_type else "不明"
                error_msg = f"処理がタイムアウトしました（{timeout}秒超過）"
                if request_type:
                    if request_type == "ping":
                        error_msg = f"Ping失敗: {error_msg}"
                    elif request_type == "push_structure":
                        error_msg = f"レイヤー構造送信失敗: {error_msg}"
                self.log(error_msg, "ERROR")
            elif e.status == Status.UNAVAILABLE:
                # 接続エラー
                error_msg = f"Blenderサーバーに接続できません ({host}:{port})"
                if request_type:
                    if request_type == "ping":
                        error_msg = f"Ping失敗: {error_msg}"
                    elif request_type == "push_structure":
                        error_msg = f"レイヤー構造送信失敗: {error_msg}"
                self.log(error_msg, "ERROR")
            elif e.status == Status.FAILED_PRECONDITION:
                # 前提条件エラー（Ucupaint無効など）
                error_msg = "Ucupaintアドオンが有効化されていません"
                if e.message:
                    error_msg = f"{error_msg} - {e.message}"
                self.log(error_msg, "ERROR")
            elif e.status == Status.NOT_FOUND:
                # ファイル未検出エラー
                error_msg = "指定されたファイルが見つかりません"
                if e.message:
                    error_msg = f"{error_msg} - {e.message}"
                self.log(error_msg, "ERROR")
            elif e.status == Status.INVALID_ARGUMENT:
                # 不正な引数エラー
                error_msg = "不正な引数です"
                if e.message:
                    error_msg = f"{error_msg} - {e.message}"
                self.log(error_msg, "ERROR")
            elif e.status == Status.INTERNAL:
                # 内部エラー
                error_msg = "予期しないエラーが発生しました"
                if e.message:
                    error_msg = f"{error_msg}: {e.message}"
                self.log(error_msg, "ERROR")
            else:
                # その他のgRPCエラー
                error_msg = f"予期しないエラーが発生しました"
                if e.message:
                    error_msg = f"{error_msg}: {e.message}"
                error_msg += f" (Status: {e.status})"
                self.log(error_msg, "ERROR")

            # デバッグモード時はスタックトレースを出力
            import traceback

            self.log(f"スタックトレース:\n{traceback.format_exc()}", "ERROR")

            if on_error:
                on_error(e)
        except Exception as e:
            import traceback

            if on_error:
                on_error(e)
            else:
                self.log(f"エラーが発生しました: {str(e)}", "ERROR")
                if hasattr(e, "__traceback__"):
                    self.log(f"スタックトレース:\n{traceback.format_exc()}", "ERROR")

    # UI用のアクション関数
    def action_ping(self):
        """Pingアクション（タイムアウト対応版）"""
        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)
        timeout = self.get_timeout("ping")

        self.log(f"Ping送信中... ({host}:{port}, タイムアウト: {timeout}秒)", "INFO")
        self._run_async(
            self._ping_impl,
            timeout,
            on_success=lambda result: self.log(
                f"Ping成功: タイムスタンプ {result}", "SUCCESS"
            ),
            request_type="ping",
        )

    def action_push_structure(self):
        """レイヤー構造送信アクション"""
        directory = self.get_ui_value("directory", "")
        if not directory:
            self.log("ディレクトリが指定されていません", "ERROR")
            return

        # 選択中のレイヤーを取得
        layer_manager = self.layer_manager
        selected_layer = layer_manager.get_selected_layer()

        if not selected_layer:
            self.log("レイヤーが選択されていません", "ERROR")
            return

        # グループレイヤーかチェック
        if selected_layer.type() != "grouplayer":
            self.log("選択されたレイヤーはグループレイヤーではありません", "ERROR")
            return

        # ディレクトリをメタデータに保存
        self._save_directory_to_metadata(directory)

        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)

        self.log(f"レイヤー構造を収集中...", "INFO")
        self.log(f"送信先: {host}:{port}", "INFO")
        self.log(f"保存先: {directory}", "INFO")

        layer_manager = self.layer_manager
        layers = layer_manager.collect_layers(selected_layer)
        if not layers:
            self.log("レイヤーが見つかりません", "ERROR")
            return

        self.log(f"収集完了: {len(layers)}個のレイヤー", "INFO")

        # 画像レイヤーとマスクを収集
        image_nodes = layer_manager.collect_image_layers_and_masks(selected_layer)
        if not image_nodes:
            self.log("エクスポートする画像レイヤーがありません", "WARNING")
        else:
            self.log(
                f"{len(image_nodes)}個の画像レイヤー/マスクをエクスポート中...", "INFO"
            )

            # ディレクトリが存在しない場合は作成
            if not os.path.exists(directory):
                try:
                    os.makedirs(directory, exist_ok=True)
                    self.log(f"ディレクトリを作成: {directory}", "INFO")
                except Exception as e:
                    self.log(f"ディレクトリ作成失敗: {str(e)}", "ERROR")
                    return

            # ドキュメント情報を取得
            doc = layer_manager.get_active_document()
            if not doc:
                self.log("アクティブなドキュメントが取得できません", "ERROR")
                return

            width = doc.width()
            height = doc.height()
            color_depth = doc.colorDepth()
            color_model = doc.colorModel()
            color_profile = doc.colorProfile()

            # 各レイヤーからpixelData()を同期的に取得し、非同期エクスポートタスクを生成
            export_tasks = []
            skip_count = 0
            layer_info: list[Tuple[str, str]] = []  # (layer_id, layer_name)

            for node in image_nodes:
                layer_id = node.uniqueId().toString()
                layer_name = node.name()
                export_path = os.path.join(directory, f"{layer_id}.exr")

                # 境界チェック
                bounds = node.bounds()
                if bounds.isEmpty():
                    skip_count += 1
                    self.log(f"  スキップ: {layer_name} (画像なし)", "INFO")
                    continue

                # pixelData()でピクセルデータを取得
                pixel_data = node.pixelData(0, 0, width, height)
                if not pixel_data:
                    self.log(
                        f"  エクスポート失敗: {layer_name} (ピクセルデータ取得失敗)",
                        "ERROR",
                    )
                    continue

                # QByteArrayをbytesに変換
                pixel_data_bytes = bytes(pixel_data)

                # 非同期エクスポートタスクを生成
                task = layer_manager.export_layer_to_path_async(
                    layer_id,
                    export_path,
                    pixel_data_bytes,
                    width,
                    height,
                    color_depth,
                    color_model,
                    color_profile,
                )
                export_tasks.append(task)
                layer_info.append((layer_id, layer_name))

            # 全タスクを並列実行
            if export_tasks:
                self.log(
                    f"{len(export_tasks)}個のレイヤーを並列エクスポート中...", "INFO"
                )

                async def export_all():
                    return await asyncio.gather(*export_tasks)

                results = asyncio.run(export_all())

                # 結果を集計
                success_count = sum(1 for r in results if r is True)
                fail_count = sum(1 for r in results if r is False)

                for (layer_id, layer_name), result in zip(layer_info, results):
                    if result is True:
                        self.log(f"  エクスポート成功: {layer_name}", "INFO")
                    else:
                        self.log(f"  エクスポート失敗: {layer_name}", "ERROR")

                self.log(
                    f"エクスポート完了: 成功 {success_count}/{len(image_nodes)}個, スキップ {skip_count}個, 失敗 {fail_count}個",
                    "SUCCESS",
                )
            else:
                self.log(f"エクスポート対象なし (スキップ: {skip_count}個)", "WARNING")

        def handle_success(success: bool):
            # success=Trueの場合のみこのコールバックが呼ばれる
            self.log("レイヤー構造の送信に成功しました", "SUCCESS")

        timeout = self.get_timeout("push_structure")
        self.log(f"タイムアウト: {timeout}秒", "INFO")

        self._run_async(
            self._push_structure_impl,
            directory,
            layers,
            timeout,
            on_success=handle_success,
            request_type="push_structure",
        )

    def _collect_exr_files(self, directory: str) -> List[Tuple[str, str, float]]:
        """指定ディレクトリ内のOpenEXRファイルを収集

        Args:
            directory: 収集対象ディレクトリ

        Returns:
            (layer_id, file_path, file_mtime)のタプルリスト
        """
        import os

        results = []
        try:
            if not os.path.isdir(directory):
                return results

            for filename in os.listdir(directory):
                if not filename.lower().endswith(".exr"):
                    continue

                file_path = os.path.join(directory, filename)
                if not os.path.isfile(file_path):
                    continue

                layer_id = os.path.splitext(filename)[0]
                file_mtime = os.path.getmtime(file_path)
                results.append((layer_id, file_path, file_mtime))

        except Exception as e:
            self.log(f"ファイル収集エラー: {str(e)}", "ERROR")

        return results

    def _determine_update_status(
        self, layer_id: str, file_mtime: float, last_export: Dict[str, float]
    ) -> bool:
        """ファイル更新時刻とメタデータを比較して更新要否を判定

        Args:
            layer_id: レイヤーID
            file_mtime: ファイル更新時刻
            last_export: 最終エクスポート時刻の辞書

        Returns:
            True: 更新あり（読み込み必要）、False: スキップ（変更なし）
        """
        if layer_id not in last_export:
            return True

        export_time = last_export[layer_id]
        if file_mtime > export_time:
            return True

        return False

    async def _save_and_load_images_impl(
        self, directory: str, host: str, port: int, timeout: float
    ):
        """SaveAllImages RPCを呼び出して画像を保存・読み込み

        Args:
            directory: 画像ディレクトリ
            host: Blenderホスト
            port: Blenderポート
            timeout: タイムアウト値
        """
        from grpclib.exceptions import StreamTerminatedError, GRPCError
        from grpclib.const import Status
        import asyncio
        import time

        app = Krita.instance()
        if not app:
            self.log("Kritaインスタンスが取得できません", "ERROR")
            return

        doc = app.activeDocument()
        if not doc:
            self.log("アクティブなドキュメントがありません", "ERROR")
            return

        # メタデータから最終エクスポート時刻を読み込み
        last_export = self._get_metadata_last_export(doc)

        # SaveAllImages RPCを呼び出し
        try:
            client = self._get_client()
            from .gen.layer_transfer import SaveAllImagesRequest

            request = SaveAllImagesRequest()
            response = await asyncio.wait_for(
                client.save_all_images(request), timeout=timeout
            )

            if not response.success:
                self.log(
                    f"画像読み込み失敗: Blender側でエラーが発生しました", "ERROR"
                )
                return

        except StreamTerminatedError:
            self.log(
                f"画像読み込み失敗: Blenderサーバーに接続できません ({host}:{port})",
                "ERROR",
            )
            return
        except asyncio.TimeoutError:
            self.log(
                f"画像読み込み失敗: 処理がタイムアウトしました（{timeout}秒超過）", "ERROR"
            )
            return
        except GRPCError as e:
            if e.status == Status.FAILED_PRECONDITION:
                self.log("画像読み込み失敗: Ucupaintアドオンが有効化されていません", "ERROR")
            elif e.status == Status.NOT_FOUND:
                self.log(
                    f"画像読み込み失敗: ディレクトリが見つかりません ({directory})", "ERROR"
                )
            elif e.status == Status.INTERNAL:
                self.log(
                    f"画像読み込み失敗: Blender内部エラー ({e.message})", "ERROR"
                )
            else:
                self.log(f"画像読み込み失敗: gRPCエラー ({e.status})", "ERROR")
            return
        except Exception as e:
            self.log(f"画像読み込み失敗: {str(e)}", "ERROR")
            return

        # ファイル収集と差分判定
        exr_files = self._collect_exr_files(directory)
        if not exr_files:
            self.log("読み込み可能なファイルが見つかりませんでした", "WARNING")
            return

        # レイヤー読み込み処理
        success_count = 0
        skip_count = 0
        fail_count = 0

        for layer_id, file_path, file_mtime in exr_files:
            # 差分判定
            needs_update = self._determine_update_status(
                layer_id, file_mtime, last_export
            )

            if not needs_update:
                # スキップ（変更なし）
                layer = self.layer_manager.get_layer_by_id(layer_id)
                layer_name = layer.name() if layer else layer_id
                self.log(f"  スキップ: {layer_name} (変更なし)", "INFO")
                skip_count += 1
                continue

            # レイヤー存在確認
            layer = self.layer_manager.get_layer_by_id(layer_id)
            if not layer:
                self.log(f"  スキップ: {layer_id} (レイヤーなし)", "INFO")
                skip_count += 1
                continue

            # レイヤー読み込み
            try:
                self.layer_manager.import_layer_from_path(layer_id, file_path)
                self.log(f"  読み込み成功: {layer.name()}", "INFO")
                success_count += 1

                # 読み込み時刻を記録
                import_time = time.time()
                self._set_metadata_last_import(doc, layer_id, import_time)

            except Exception as e:
                self.log(f"  読み込み失敗: {layer.name()} - {str(e)}", "ERROR")
                fail_count += 1

        # サマリーログ出力
        self.log(
            f"画像読み込み完了: 成功 {success_count}個, スキップ {skip_count}個, 失敗 {fail_count}個",
            "INFO",
        )

    def action_load_images(self):
        """画像読み込みアクション"""
        directory = self.get_ui_value("directory", "")
        if not directory:
            self.log("保存先ディレクトリが指定されていません", "ERROR")
            return

        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)
        timeout = self.get_timeout("save_all_images")

        self.log(f"Blenderから画像を読み込み中...", "INFO")
        self.log(f"接続先: {host}:{port}", "INFO")
        self.log(f"読み込み元: {directory}", "INFO")

        self._run_async(
            self._save_and_load_images_impl,
            directory,
            host,
            port,
            timeout,
            request_type="save_all_images",
        )

    def _get_client(self) -> BlenderRPCClient:
        """RPCクライアントを取得"""
        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)
        return BlenderRPCClient(host, port)

    # RPC実装
    async def _ping_impl(self, timeout: float) -> int:
        """Ping実装（タイムアウト対応版）

        Args:
            timeout: タイムアウト値（秒）

        Returns:
            レスポンスのタイムスタンプ
        """
        client = self._get_client()
        response = await client.ping(PingRequest(), timeout=timeout)
        return response.timestamp

    async def _push_structure_impl(
        self, directory: str, layers: list[LayerNode], timeout: float
    ) -> bool:
        """レイヤー構造送信実装（タイムアウト対応版）

        Args:
            directory: 保存先ディレクトリ
            layers: レイヤー構造
            timeout: タイムアウト値（秒）

        Returns:
            成功フラグ
        """
        self.log("Blenderに送信中...", "INFO")
        client = self._get_client()
        response = await client.push_structure(
            PushStructureRequest(structure=layers, directory=directory), timeout=timeout
        )
        return response.success
