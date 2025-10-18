"""Krita側の操作処理"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Coroutine, List, Tuple, Callable, Dict, TypeVar
from typing_extensions import TypeVarTuple
import asyncio
from .doc import Doc
from ..integration_services.fs import create_dir, get_modified_time
from .model import Model
from .view_model import ViewModel
from ..integration_services.rpc_client import BlenderRPCClient
from ..gen.layer_transfer import LayerNode, PingRequest, PushStructureRequest, SaveAllImagesRequest
from .layer import LayerManager
from ..integration_services.worker_runner import WorkerRunner
from ..integration_services.error_formatter import GRPCErrorFormatter
from ..integration_services.image_io import ImageIO
from grpclib import GRPCError
from krita import Document
from returns.result import Failure


T = TypeVar("T")
Ts = TypeVarTuple("Ts")


@dataclass
class AppSettings:
    timeout_ping: float = 3.0
    timeout_push_structure: float = 10.0


class Action:
    """UIから直接実行されるアクションを管理するクラス"""

    TIMEOUTS: Dict[str, float] = {
        "ping": 3.0,
        "push_structure": 10.0,
        "save_all_images": 10.0,
    }

    def __init__(self, view_model: ViewModel, logger: Callable[[str, str], None]):
        self._log = logger
        self._layer_manager = LayerManager(lambda msg: self._log(msg, "INFO"))
        self._worker_runner = WorkerRunner()
        self._image_transfer = ImageIO()
        self._view_model = view_model
        self._model = Model()

    def action_ping(self):
        """Pingアクション（WorkerRunner使用版）"""
        host = self._view_model.host.getValue()
        port = self._view_model.port.getValue()
        timeout = self.TIMEOUTS["ping"]

        self._log(f"Ping送信中... ({host}:{port}, タイムアウト: {timeout}秒)", "INFO")

        result = self._run_rpc(self._rpc_ping(timeout=timeout), "Ping", host, port, timeout)
        self._log(f"Ping成功: タイムスタンプ {result}", "SUCCESS")

    def action_send_images(self):
        """レイヤー構造送信アクション"""
        doc = Doc.doc()
        color_info = Doc.getColorInfo()
        host = self._view_model.host.getValue()
        port = self._view_model.port.getValue()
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

        self._log(f"レイヤー構造を収集中...", "INFO")
        self._log(f"送信先: {host}:{port}", "INFO")
        self._log(f"保存先: {directory}", "INFO")

        rpc_layers = layer_manager.collect_layers(selected_layer)
        if not rpc_layers:
            self._log("レイヤーが見つかりません", "ERROR")
            return

        self._log(f"収集完了: {len(rpc_layers)}個のレイヤー", "INFO")

        # 画像レイヤーとマスクを収集
        layers = layer_manager.collect_image_layers_and_masks(selected_layer)
        if not layers:
            self._log("エクスポートする画像レイヤーがありません", "WARNING")
            return

        self._log(f"{len(layers)}個の画像レイヤー/マスクをエクスポート中...", "INFO")

        # ディレクトリが存在しない場合は作成
        if isinstance(result := create_dir(directory), Failure):
            self._log(f"ディレクトリ作成失敗: {result}", "ERROR")
            return

        last_exports: dict[str, datetime] = {}
        for layer in layers:
            uuid = layer.uniqueId().toString()
            export_path = Path(directory) / f"{uuid}.exr"
            pixel_bytes = self._layer_manager.get_pixel_data(layer)
            if not pixel_bytes:
                continue

            ImageIO.write_exr(
                file_path=str(export_path),
                pixel_bytes=pixel_bytes,
                width=doc.width(),
                height=doc.height(),
                color_depth=color_info.color_depth,
                color_profile=color_info.color_profile,
            )
            if (mt := get_modified_time(str(export_path))) is not None:
                last_exports[uuid] = mt
            self._log(f"エクスポート完了: {layer.name()}", "INFO")

        self._model.last_updated = last_exports

        # [フェーズ2] ワーカースレッド: RPC呼び出し
        timeout = self.TIMEOUTS["push_structure"]

        self._run_rpc(self._rpc_push_structure(
            layers=rpc_layers,
            directory=directory,
            timeout=timeout),
            "レイヤー構造送信", host, port, timeout)
        self._log("レイヤー構造送信完了", "SUCCESS")


    def action_load_images(self):
        directory = self._view_model.directory.getValue()
        if not directory:
            self._log("保存先ディレクトリが指定されていません", "ERROR")
            return

        # [フェーズ1] メインスレッド: メタデータ取得
        doc = Doc.doc()

        last_export = self._model.last_updated
        if not last_export:
            self._log("レイヤーがエクスポートされた形跡がありません", "ERROR")
            return

        # [フェーズ2] ワーカースレッド: RPC呼び出し
        host = self._view_model.host.getValue()
        port = self._view_model.port.getValue()
        timeout = self.TIMEOUTS["save_all_images"]

        self._log(f"Blenderから画像を読み込み中...", "INFO")
        self._log(f"接続先: {host}:{port}", "INFO")
        self._log(f"読み込み元: {directory}", "INFO")

        response = self._run_rpc(self._rpc_save_all_images(timeout=timeout),
            "画像読み込み", host, port, timeout)
        if not response:
            self._log("画像読み込み失敗", "ERROR")
            return

        # [フェーズ3] メインスレッド: ファイル処理
        exr_files = self._collect_and_filter_exr_files(directory, last_export)
        if not exr_files:
            self._log("フォルダ内に更新された画像が見つかりませんでした", "WARNING")
            return

        self._import_layers_from_files(doc, exr_files)
        doc.refreshProjection()

    def _run_rpc(self, coro: Coroutine[Any, Any, T], name: str, host: str, port: int, timeout: float):
        try:
            return self._worker_runner.run_and_wait(coro)
        except GRPCError as e:
            self._log(GRPCErrorFormatter.format(e, {"host": host, "port": port, "timeout": timeout}), "ERROR")
            return
        except TimeoutError as e:
            self._log(f"{name}失敗: タイムアウト", "ERROR")
            return
        except Exception as e:
            self._log(f"{name}失敗: {str(e)}", "ERROR")
            return


    def _collect_and_filter_exr_files(
        self,
        directory: str,
        last_updated: Dict[str, datetime],
    ) -> List[Tuple[str, str, datetime]]:
        exr_files = self._collect_exr_files(directory)
        filtered: list[tuple[str, str, datetime]] = []
        for layer_id, file_path, file_mtime in exr_files:
            needs_update = last_updated[layer_id] < file_mtime
            if needs_update:
                filtered.append((layer_id, file_path, file_mtime))
        return filtered

    def _collect_exr_files(self, directory: str) -> List[Tuple[str, str, datetime]]:
        import os

        results: List[Tuple[str, str, datetime]] = []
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
                timestamp = os.path.getmtime(file_path)
                file_mtime = datetime.fromtimestamp(timestamp)
                results.append((layer_id, file_path, file_mtime))

        except Exception as e:
            self._log(f"ファイル収集エラー: {str(e)}", "ERROR")

        return results

    def _import_layers_from_files(
        self,
        doc: Document,
        layer_files: List[Tuple[str, str, datetime]],
    ) -> None:
        target_color_depth = doc.colorDepth()
        color_profile = doc.colorProfile()

        for layer_id, file_path, file_mtime in layer_files:
            layer = self._layer_manager.get_layer_by_id(layer_id)
            if not layer:
                self._log(f"  スキップ: {layer_id} (レイヤーなし)", "INFO")
                continue

            import_data = self._image_transfer.read_exr(
                file_path=file_path,
                target_color_depth=target_color_depth,
                color_profile=color_profile,
            )
            if not import_data:
                self._log(f"  スキップ: {layer_id} (画像読み込み失敗)", "WARNING")
                continue

            self._layer_manager.set_pixel_data(
                layer,
                import_data
            )
            self._model.update_last_updated(layer_id, file_mtime)

            self._log(f"  レイヤー読み込み完了: {layer_id}", "INFO")

    # RPC実装
    # --- 純粋なRPC通信関数(Krita API非依存) ---

    async def _rpc_ping(self, timeout: float) -> int:
        client = self._get_client()
        response = await client.ping(PingRequest(), timeout=timeout)
        return response.timestamp

    async def _rpc_push_structure(
        self, layers: list[LayerNode], directory: str, timeout: float
    ) -> bool:
        client = self._get_client()
        response = await client.push_structure(
            PushStructureRequest(structure=layers, directory=directory), timeout=timeout
        )
        return response.success

    async def _rpc_save_all_images(self, timeout: float):
        client = self._get_client()
        response = await asyncio.wait_for(
            client.save_all_images(SaveAllImagesRequest()), timeout=timeout
        )
        return response

    def _get_client(self) -> BlenderRPCClient:
        host = self._view_model.host.getValue()
        port = self._view_model.port.getValue()
        return BlenderRPCClient(host, port)
