"""Krita側の操作処理"""

from dataclasses import dataclass
from typing import List, Tuple, Callable, Dict, TypeVar
from typing_extensions import TypeVarTuple
import asyncio
import os

from view_model import ViewModel
from .rpc_client import BlenderRPCClient
from .gen.layer_transfer import LayerNode, PingRequest, PushStructureRequest
from .layer import LayerManager
from .worker_runner import WorkerRunner
from .error_formatter import GRPCErrorFormatter
from .image_io import ImageIO, DocumentColorInfo

T = TypeVar("T")
Ts = TypeVarTuple("Ts")


@dataclass
class AppSettings:
    timeout_ping: float = 3.0
    timeout_push_structure: float = 10.0

class Action:
    TIMEOUTS: Dict[str, float] = {
        "ping": 3.0,
        "push_structure": 10.0,
        "save_all_images": 10.0,
        "export_images": 30.0,
    }

    def __init__(self, view_model: ViewModel, logger: Callable[[str, str], None]):
        """初期化"""
        self._log = logger
        self._layer_manager = LayerManager(lambda msg: self._log(msg, "INFO"))
        self._worker_runner = WorkerRunner(self._log, GRPCErrorFormatter())
        self._image_transfer = ImageIO(self._layer_manager, self._log)
        self._view_model = view_model

    def action_ping(self):
        """Pingアクション（WorkerRunner使用版）"""
        host = self._view_model.host.getValue()
        port = self._view_model.port.getValue()
        timeout = self.TIMEOUTS["ping"]

        self._log(f"Ping送信中... ({host}:{port}, タイムアウト: {timeout}秒)", "INFO")

        try:
            result = self._worker_runner.run_and_wait(
                self._rpc_ping(timeout=timeout),
                timeout_sec=timeout,
                operation_name="ping",
                context={"host": host, "port": port, "timeout": timeout}
            )
            self._log(f"Ping成功: タイムスタンプ {result}", "SUCCESS")
        except Exception:
            # エラーログはWorkerRunner内で出力済み
            pass

    def action_send_images(self):
        """レイヤー構造送信アクション"""
        directory = self._view_model.directory.getValue()
        if not directory:
            self._log("ディレクトリが指定されていません", "ERROR")
            return

        # 選択中のレイヤーを取得
        layer_manager = self._layer_manager
        selected_layer = layer_manager.get_selected_layer()

        if not selected_layer:
            self._log("レイヤーが選択されていません", "ERROR")
            return

        # グループレイヤーかチェック
        if selected_layer.type() != "grouplayer":
            self._log("選択されたレイヤーはグループレイヤーではありません", "ERROR")
            return

        host = self._view_model.host.getValue()
        port = self._view_model.port.getValue()

        self._log(f"レイヤー構造を収集中...", "INFO")
        self._log(f"送信先: {host}:{port}", "INFO")
        self._log(f"保存先: {directory}", "INFO")

        layers = layer_manager.collect_layers(selected_layer)
        if not layers:
            self._log("レイヤーが見つかりません", "ERROR")
            return

        self._log(f"収集完了: {len(layers)}個のレイヤー", "INFO")

        # 画像レイヤーとマスクを収集
        image_nodes = layer_manager.collect_image_layers_and_masks(selected_layer)
        if not image_nodes:
            self._log("エクスポートする画像レイヤーがありません", "WARNING")
        else:
            self._log(
                f"{len(image_nodes)}個の画像レイヤー/マスクをエクスポート中...", "INFO"
            )

            # ディレクトリが存在しない場合は作成
            if not os.path.exists(directory):
                try:
                    os.makedirs(directory, exist_ok=True)
                    self._log(f"ディレクトリを作成: {directory}", "INFO")
                except Exception as e:
                    self._log(f"ディレクトリ作成失敗: {str(e)}", "ERROR")
                    return

            # ドキュメント情報を取得
            doc = layer_manager.get_active_document()
            if not doc:
                self._log("アクティブなドキュメントが取得できません", "ERROR")
                return

            document_info = DocumentColorInfo(
                width=doc.width(),
                height=doc.height(),
                color_depth=doc.colorDepth(),
                color_model=doc.colorModel(),
                color_profile=doc.colorProfile(),
            )

            # 各レイヤーからpixelData()を同期的に取得し、非同期エクスポートタスクを生成
            preparation = self._image_transfer.prepare_export(
                image_nodes=image_nodes,
                directory=directory,
                document_info=document_info,
            )
            export_tasks = preparation.tasks
            layer_infos = preparation.layer_infos
            skip_count = preparation.skip_count
            last_export: Dict[str, float] = {}

            if export_tasks:
                self._log(
                    f"{len(export_tasks)}個のレイヤーを並列エクスポート中...", "INFO"
                )

                async def export_all():
                    return await asyncio.gather(*export_tasks)

                try:
                    export_timeout = self.TIMEOUTS["export_images"]
                    results = self._worker_runner.run_and_wait(
                        export_all(),
                        timeout_sec=export_timeout,
                        operation_name="export_images",
                        context={"directory": directory, "count": len(export_tasks), "timeout": export_timeout}
                    )
                except Exception as e:
                    self._log(f"画像エクスポート失敗", "ERROR")
                    return

                # 結果を集計
                success_count = sum(1 for r in results if r is True)
                fail_count = sum(1 for r in results if r is False)

                for layer_info, result in zip(layer_infos, results):
                    layer_id = layer_info.layer_id
                    layer_name = layer_info.layer_name
                    if result is True:
                        self._log(f"  エクスポート成功: {layer_name}", "INFO")
                        export_path = layer_info.export_path
                        if os.path.exists(export_path):
                            last_export[layer_id] = os.path.getmtime(export_path)
                    else:
                        self._log(f"  エクスポート失敗: {layer_name}", "ERROR")

                self._log(
                    f"エクスポート完了: 成功 {success_count}/{len(image_nodes)}個, スキップ {skip_count}個, 失敗 {fail_count}個",
                    "SUCCESS",
                )

                # last_exportメタデータを保存
                if success_count > 0:
                    if self.metadata_service.set_last_export(doc, last_export):
                        self._log(f"[DEBUG] last_export保存成功", "INFO")
                    else:
                        self._log(f"[DEBUG] last_export保存失敗", "WARNING")
            else:
                self._log(f"エクスポート対象なし (スキップ: {skip_count}個)", "WARNING")

        # [フェーズ2] ワーカースレッド: RPC呼び出し
        host = self._view_model.host
        port = self._view_model.port
        timeout = self.TIMEOUTS["push_structure"]
        self._log(f"タイムアウト: {timeout}秒", "INFO")

        try:
            success = self._worker_runner.run_and_wait(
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
                self._log("レイヤー構造の送信に成功しました", "SUCCESS")
            else:
                self._log("レイヤー構造の送信に失敗しました", "ERROR")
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
            self._log(f"ファイル収集エラー: {str(e)}", "ERROR")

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
                self._log(str(e), "ERROR")
                return []
        return filtered

    def _import_layers_from_files(
        self,
        doc: Document,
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

        target_color_depth = doc.colorDepth()
        color_profile = doc.colorProfile()

        for layer_id, file_path, file_mtime in layer_files:
            layer = self._layer_manager.get_layer_by_id(layer_id)
            if not layer:
                self._log(f"  スキップ: {layer_id} (レイヤーなし)", "INFO")
                skip += 1
                continue

            layer_name = layer.name()

            import_data = self._image_transfer.read_image(
                file_path=file_path,
                layer_name=layer_name,
                target_color_depth=target_color_depth,
                color_profile=color_profile,
            )
            if not import_data:
                fail += 1
                continue

            try:
                self._layer_manager.apply_pixel_data_to_layer(
                    layer,
                    import_data.pixel_data,
                    import_data.width,
                    import_data.height,
                )
                self._log(f"  読み込み成功: {layer.name()}", "INFO")
                success += 1

                # メタデータ更新
                import_time = time.time()
                self.metadata_service.set_last_import(doc, layer_id, import_time)
                last_export[layer_id] = file_mtime
            except Exception as e:
                self._log(f"  読み込み失敗: {layer.name()} - {str(e)}", "ERROR")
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
            self._log("保存先ディレクトリが指定されていません", "ERROR")
            return

        # [フェーズ1] メインスレッド: メタデータ取得
        doc = self._get_active_document()
        if not doc:
            return

        last_export = self.metadata_service.get_last_export(doc)
        if not last_export:
            self._log("レイヤーがエクスポートされた形跡がありません", "ERROR")
            return

        last_import = self.metadata_service.get_last_import(doc)
        self._log(f"[DEBUG] last_import読み込み: {last_import}", "INFO")

        # [フェーズ2] ワーカースレッド: RPC呼び出し
        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)
        timeout = self.get_timeout("save_all_images")

        self._log(f"Blenderから画像を読み込み中...", "INFO")
        self._log(f"接続先: {host}:{port}", "INFO")
        self._log(f"読み込み元: {directory}", "INFO")

        try:
            response = self._worker_runner.run_and_wait(
                self._rpc_save_all_images(timeout=timeout),
                timeout_sec=timeout,
                operation_name="save_all_images",
                context={"host": host, "port": port, "timeout": timeout, "directory": directory}
            )

            if not response.success:
                self._log(f"画像読み込み失敗: Blender側でエラーが発生しました", "ERROR")
                return
        except Exception:
            # エラーログはWorkerRunner内で出力済み
            return

        # [フェーズ3] メインスレッド: ファイル処理
        exr_files = self._collect_and_filter_exr_files(directory, last_export, last_import)
        if not exr_files:
            self._log("フォルダ内に更新された画像が見つかりませんでした", "WARNING")
            return

        success, skip, fail = self._import_layers_from_files(doc, exr_files, last_export)
        self._log(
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
