"""Krita側の操作処理"""

from typing import List, Optional, Tuple, Callable, Any, Dict, TypeVar, Coroutine
from typing_extensions import TypeVarTuple, Unpack
import asyncio
import os
from datetime import datetime
from krita import Krita
from .rpc_client import BlenderRPCClient
from .gen.layer_transfer import LayerNode, PingRequest, PushStructureRequest
from .layer import LayerManager
from .metadata_service import DocumentMetadataService
from .worker_runner import WorkerRunner
from .error_formatter import GRPCErrorFormatter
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
        "export_images": 30.0,
    }

    def __init__(self):
        """初期化"""
        self.ui_values: Dict[str, Any] = {}
        self.ui_setters: Dict[str, Callable[[Any], None]] = {}
        self._log: Callable[[str, str], None] = self._default_log
        self.metadata_service = DocumentMetadataService(self._log)
        self.layer_manager = LayerManager(lambda msg: self._log(msg, "INFO"))
        self.worker_runner = WorkerRunner(self._log, GRPCErrorFormatter())

    def _get_active_document(self):
        """アクティブなドキュメントを取得

        Returns:
            Document or None: アクティブなドキュメント
        """
        app = Krita.instance()
        if not app:
            self.log("Kritaインスタンスが取得できません", "WARNING")
            return None

        doc = app.activeDocument()
        if not doc:
            self.log("アクティブなドキュメントがありません", "WARNING")
            return None

        return doc

    def load_directory_from_metadata(self):
        """メタデータから保存ディレクトリを読み込む"""
        try:
            doc = self._get_active_document()
            if not doc:
                return

            # メタデータから保存ディレクトリを取得
            saved_dir = self.metadata_service.get_save_directory(doc)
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


    def _save_directory_to_metadata(self, directory: str):
        """現在のディレクトリをメタデータに保存"""
        try:
            doc = self._get_active_document()
            if doc:
                success = self.metadata_service.set_save_directory(doc, directory)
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
            doc = self._get_active_document()
            if doc:
                # 全てのタイムアウト値を収集
                timeouts = {}
                for request_type in self.DEFAULT_TIMEOUTS.keys():
                    timeout_key = f"timeout_{request_type}"
                    timeout_value = self.get_ui_value(timeout_key)
                    if timeout_value is not None:
                        timeouts[request_type] = float(timeout_value)

                if timeouts:
                    success = self.metadata_service.set_timeouts(doc, timeouts)
                    if success:
                        self.log(f"タイムアウト設定をメタデータに保存", "INFO")
        except Exception as e:
            self.log(f"タイムアウト設定の保存処理失敗: {str(e)}", "ERROR")

    def load_timeouts_from_metadata(self):
        """メタデータからタイムアウト値を読み込む"""
        try:
            doc = self._get_active_document()
            if not doc:
                return

            # メタデータからタイムアウト値を取得
            timeouts = self.metadata_service.get_timeouts(doc)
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

    @property
    def log(self) -> Callable[[str, str], None]:
        return self._log

    @log.setter
    def log(self, logger: Callable[[str, str], None]) -> None:
        self._log = logger
        if hasattr(self, "metadata_service"):
            self.metadata_service.set_logger(logger)


    # UI用のアクション関数
    def action_ping(self):
        """Pingアクション（WorkerRunner使用版）"""
        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)
        timeout = self.get_timeout("ping")

        self.log(f"Ping送信中... ({host}:{port}, タイムアウト: {timeout}秒)", "INFO")

        try:
            result = self.worker_runner.run_and_wait(
                self._rpc_ping(timeout=timeout),
                timeout_sec=timeout,
                operation_name="ping",
                context={"host": host, "port": port, "timeout": timeout}
            )
            self.log(f"Ping成功: タイムスタンプ {result}", "SUCCESS")
        except Exception:
            # エラーログはWorkerRunner内で出力済み
            pass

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
            last_export: Dict[str, float] = {}  # {layer_id: file_mtime}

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

                # 非同期エクスポートタスクを生成（to_threadでラップ）
                task = asyncio.to_thread(
                    layer_manager.export_layer_to_path,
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

                try:
                    export_timeout = self.get_timeout("export_images")
                    results = self.worker_runner.run_and_wait(
                        export_all(),
                        timeout_sec=export_timeout,
                        operation_name="export_images",
                        context={"directory": directory, "count": len(export_tasks), "timeout": export_timeout}
                    )
                except Exception as e:
                    self.log(f"画像エクスポート失敗", "ERROR")
                    return

                # 結果を集計
                success_count = sum(1 for r in results if r is True)
                fail_count = sum(1 for r in results if r is False)

                for (layer_id, layer_name), result in zip(layer_info, results):
                    if result is True:
                        self.log(f"  エクスポート成功: {layer_name}", "INFO")
                        # エクスポート成功時にファイルのmtimeを記録
                        export_path = os.path.join(directory, f"{layer_id}.exr")
                        if os.path.exists(export_path):
                            last_export[layer_id] = os.path.getmtime(export_path)
                    else:
                        self.log(f"  エクスポート失敗: {layer_name}", "ERROR")

                self.log(
                    f"エクスポート完了: 成功 {success_count}/{len(image_nodes)}個, スキップ {skip_count}個, 失敗 {fail_count}個",
                    "SUCCESS",
                )

                # last_exportメタデータを保存
                if success_count > 0:
                    if self.metadata_service.set_last_export(doc, last_export):
                        self.log(f"[DEBUG] last_export保存成功", "INFO")
                    else:
                        self.log(f"[DEBUG] last_export保存失敗", "WARNING")
            else:
                self.log(f"エクスポート対象なし (スキップ: {skip_count}個)", "WARNING")

        # [フェーズ2] ワーカースレッド: RPC呼び出し
        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)
        timeout = self.get_timeout("push_structure")
        self.log(f"タイムアウト: {timeout}秒", "INFO")

        try:
            success = self.worker_runner.run_and_wait(
                self._rpc_push_structure(
                    layers=layers,
                    directory=directory,
                    timeout=timeout
                ),
                timeout_sec=timeout,
                operation_name="push_structure",
                context={"host": host, "port": port, "timeout": timeout, "directory": directory}
            )
            if success:
                self.log("レイヤー構造の送信に成功しました", "SUCCESS")
            else:
                self.log("レイヤー構造の送信に失敗しました", "ERROR")
        except Exception:
            # エラーログはWorkerRunner内で出力済み
            pass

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

    def _collect_and_filter_exr_files(
        self,
        directory: str,
        last_export: Dict[str, float],
        last_import: Dict[str, float]
    ) -> List[Tuple[str, str, float]]:
        """EXRファイル収集と差分判定

        Args:
            directory: ファイル収集ディレクトリ
            last_export: レイヤー別最終エクスポート時刻
            last_import: レイヤー別最終インポート時刻

        Returns:
            list of (layer_id, file_path, file_mtime)
        """
        exr_files = self._collect_exr_files(directory)
        filtered = []
        for layer_id, file_path, file_mtime in exr_files:
            try:
                needs_update = self._determine_update_status(
                    layer_id, file_mtime, last_export, last_import
                )
                if needs_update:
                    filtered.append((layer_id, file_path, file_mtime))
            except ValueError as e:
                self.log(str(e), "ERROR")
                return []
        return filtered

    def _import_layers_from_files(
        self,
        doc,
        layer_files: List[Tuple[str, str, float]],
        last_export: Dict[str, float]
    ) -> Tuple[int, int, int]:
        """レイヤー読み込みとメタデータ更新

        Args:
            doc: アクティブドキュメント
            layer_files: list of (layer_id, file_path, file_mtime)
            last_export: レイヤー別最終エクスポート時刻(更新される)

        Returns:
            (success_count, skip_count, fail_count)
        """
        import time

        success, skip, fail = 0, 0, 0

        for layer_id, file_path, file_mtime in layer_files:
            layer = self.layer_manager.get_layer_by_id(layer_id)
            if not layer:
                self.log(f"  スキップ: {layer_id} (レイヤーなし)", "INFO")
                skip += 1
                continue

            try:
                self.layer_manager.import_layer_from_path(layer_id, file_path)
                self.log(f"  読み込み成功: {layer.name()}", "INFO")
                success += 1

                # メタデータ更新
                import_time = time.time()
                self.metadata_service.set_last_import(doc, layer_id, import_time)
                last_export[layer_id] = file_mtime
            except Exception as e:
                self.log(f"  読み込み失敗: {layer.name()} - {str(e)}", "ERROR")
                fail += 1

        return success, skip, fail

    def _determine_update_status(
        self, layer_id: str, file_mtime: float, last_export: Dict[str, float], last_import: Dict[str, float]
    ) -> bool:
        """ファイル更新時刻とメタデータを比較して更新要否を判定

        Args:
            layer_id: レイヤーID
            file_mtime: ファイル更新時刻
            last_export: 最終エクスポート時刻の辞書
            last_import: 最終読み込み時刻の辞書

        Returns:
            True: 更新あり（読み込み必要）、False: スキップ（変更なし）
        """
        if layer_id not in last_export:
            return True

        export_time = last_export[layer_id]
        import_time = last_import.get(layer_id, 0)

        # exportとimportのうち新しい方を基準にする
        last_time = max(export_time, import_time)

        if file_mtime > last_time:
            return True

        return False

    def action_load_images(self):
        """画像読み込みアクション(3フェーズ分離版)"""
        directory = self.get_ui_value("directory", "")
        if not directory:
            self.log("保存先ディレクトリが指定されていません", "ERROR")
            return

        # [フェーズ1] メインスレッド: メタデータ取得
        doc = self._get_active_document()
        if not doc:
            return

        last_export = self.metadata_service.get_last_export(doc)
        if not last_export:
            self.log("レイヤーがエクスポートされた形跡がありません", "ERROR")
            return

        last_import = self.metadata_service.get_last_import(doc)
        self.log(f"[DEBUG] last_import読み込み: {last_import}", "INFO")

        # [フェーズ2] ワーカースレッド: RPC呼び出し
        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)
        timeout = self.get_timeout("save_all_images")

        self.log(f"Blenderから画像を読み込み中...", "INFO")
        self.log(f"接続先: {host}:{port}", "INFO")
        self.log(f"読み込み元: {directory}", "INFO")

        try:
            response = self.worker_runner.run_and_wait(
                self._rpc_save_all_images(timeout=timeout),
                timeout_sec=timeout,
                operation_name="save_all_images",
                context={"host": host, "port": port, "timeout": timeout, "directory": directory}
            )

            if not response.success:
                self.log(f"画像読み込み失敗: Blender側でエラーが発生しました", "ERROR")
                return
        except Exception:
            # エラーログはWorkerRunner内で出力済み
            return

        # [フェーズ3] メインスレッド: ファイル処理
        exr_files = self._collect_and_filter_exr_files(directory, last_export, last_import)
        if not exr_files:
            self.log("読み込み可能なファイルが見つかりませんでした", "WARNING")
            return

        success, skip, fail = self._import_layers_from_files(doc, exr_files, last_export)
        self.log(
            f"画像読み込み完了: 成功 {success}個, スキップ {skip}個, 失敗 {fail}個",
            "INFO"
        )

    def _get_client(self) -> BlenderRPCClient:
        """RPCクライアントを取得"""
        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)
        return BlenderRPCClient(host, port)

    # RPC実装
    # --- 純粋なRPC通信関数(Krita API非依存) ---

    async def _rpc_ping(self, timeout: float) -> int:
        """Ping RPC呼び出し(Krita API非依存)

        Args:
            timeout: タイムアウト値(秒)

        Returns:
            レスポンスのタイムスタンプ
        """
        client = self._get_client()
        response = await client.ping(PingRequest(), timeout=timeout)
        return response.timestamp

    async def _rpc_push_structure(
        self, layers: list[LayerNode], directory: str, timeout: float
    ) -> bool:
        """PushStructure RPC呼び出し(Krita API非依存)

        Args:
            layers: レイヤー階層構造
            directory: 保存先ディレクトリ
            timeout: タイムアウト値(秒)

        Returns:
            成功フラグ
        """
        client = self._get_client()
        response = await client.push_structure(
            PushStructureRequest(structure=layers, directory=directory), timeout=timeout
        )
        return response.success

    async def _rpc_save_all_images(self, timeout: float):
        """SaveAllImages RPC呼び出し(Krita API非依存)

        Args:
            timeout: タイムアウト値(秒)

        Returns:
            SaveAllImagesResponse
        """
        from .gen.layer_transfer import SaveAllImagesRequest
        client = self._get_client()
        response = await asyncio.wait_for(
            client.save_all_images(SaveAllImagesRequest()), timeout=timeout
        )
        return response
