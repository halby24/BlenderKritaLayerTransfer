# -*- coding: utf-8 -*-

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Any, Callable, Coroutine, List, Optional
import OpenEXR
from PyQt5.QtCore import QByteArray
from PyKrita.krita import Node
from .layer import LayerManager


@dataclass
class DocumentColorInfo:
    width: int
    height: int
    color_depth: str
    color_model: str
    color_profile: str


@dataclass
class ExportLayerInfo:
    layer_id: str
    layer_name: str
    export_path: str


@dataclass
class ExportPreparationResult:
    tasks: List[Coroutine[Any, Any, Optional[bool]]]
    layer_infos: List[ExportLayerInfo]
    skip_count: int


@dataclass
class ImportLayerData:
    pixel_data: QByteArray
    width: int
    height: int


class ImageIO:
    """画像入出力処理を担当するクラス"""

    def __init__(
        self,
        layer_manager: LayerManager,
        logger: Callable[[str, str], None],
    ):
        self._layer_manager = layer_manager
        self._log = logger

    def set_logger(self, logger: Callable[[str, str], None]) -> None:
        self._log = logger

    def prepare_export(
        self,
        image_nodes: List[Node],
        directory: str,
        document_info: DocumentColorInfo,
    ) -> ExportPreparationResult:
        """pixelData取得からファイル書き出しタスク作成までを実行"""
        tasks: List[Coroutine[Any, Any, Optional[bool]]] = []
        layer_infos: List[ExportLayerInfo] = []
        skip_count = 0

        for node in image_nodes:
            layer_id = node.uniqueId().toString()
            layer_name = node.name()
            export_path = os.path.join(directory, f"{layer_id}.exr")

            bounds = node.bounds()
            if bounds.isEmpty():
                skip_count += 1
                self._log(f"  スキップ: {layer_name} (画像なし)", "INFO")
                continue

            pixel_data = node.pixelData(
                0,
                0,
                document_info.width,
                document_info.height,
            )
            if not pixel_data:
                self._log(
                    f"  エクスポート失敗: {layer_name} (pixelData取得失敗)",
                    "ERROR",
                )
                continue

            pixel_data_bytes = bytes(pixel_data)

            task = asyncio.to_thread(
                self._layer_manager.export_layer_to_path,
                layer_id,
                export_path,
                pixel_data_bytes,
                document_info.width,
                document_info.height,
                document_info.color_depth,
                document_info.color_model,
                document_info.color_profile,
            )
            tasks.append(task)
            layer_infos.append(
                ExportLayerInfo(
                    layer_id=layer_id,
                    layer_name=layer_name,
                    export_path=export_path,
                )
            )

        return ExportPreparationResult(
            tasks=tasks,
            layer_infos=layer_infos,
            skip_count=skip_count,
        )


    def export_image(self, layer_id: str, export_path: str) -> Optional[bool]:
        """レイヤーをOpenEXRファイルとしてエクスポート（pixelData使用）"""
        self._log(
            f"export_layer_to_path called with layer_id: {layer_id}, export_path: {export_path}"
            , "INFO"
        )

        layer = self.get_layer_by_id(layer_id)
        if not layer:
            self._log(f"ERROR: Layer not found for ID: {layer_id}")
            return False

        # レイヤーの境界を取得
        bounds = layer.bounds()
        self._log(
            f"Layer bounds for {layer_id}: x={bounds.x()}, y={bounds.y()}, w={bounds.width()}, h={bounds.height()}"
            , "INFO"
        )

        # 境界が空の場合はスキップ
        if bounds.isEmpty():
            self._log(f"SKIP: Layer has no content (empty bounds): {layer_id}", "INFO")
            return None

        # ドキュメント情報を取得
        doc = self.get_active_document()
        if not doc:
            self._log(f"ERROR: No active document", "ERROR")
            return False

        # ドキュメントサイズ全体でpixelData()を取得
        width = doc.width()
        height = doc.height()
        color_depth = doc.colorDepth()
        color_model = doc.colorModel()
        color_profile = doc.colorProfile()

        self._log(
            f"Getting pixel data: {width}x{height}, depth={color_depth}, model={color_model}, profile={color_profile}"
            , "INFO"
        )

        # pixelData()でピクセルデータを取得
        pixel_data = layer.pixelData(0, 0, width, height)
        if not pixel_data:
            self._log(f"ERROR: Failed to get pixel data for layer {layer_id}")
            return False

        # QByteArrayをbytesに変換
        pixel_data_bytes = bytes(pixel_data)

        # 同期エクスポート処理
        try:
            result = self.export_image(
                layer_id,
                export_path,
                pixel_data_bytes,
                width,
                height,
                color_depth,
                color_model,
                color_profile,
            )
            return result
        except Exception as e:
            self._log(f"ERROR: Failed to export layer to path for {layer_id}: {e}")
            return False

    def read_image(
        self,
        file_path: str,
        layer_name: str,
        target_color_depth: str,
        color_profile: str,
    ) -> Optional[ImportLayerData]:
        """ファイル読み込みからQByteArray生成までを実行"""
        if not os.path.exists(file_path):
            self._log(
                f"  読み込み失敗: {layer_name} (ファイルが見つかりません)",
                "ERROR",
            )
            return None

        file_size = os.path.getsize(file_path)
        self._log(
            f"  ファイル読込中: {layer_name} (Path: {file_path}, Size: {file_size} bytes)",
            "INFO",
        )

        pixel_data_bytes = self._layer_manager.load_exr_to_qbytearray(
            file_path, target_color_depth, color_profile
        )
        if not pixel_data_bytes:
            self._log(
                f"  読み込み失敗: {layer_name} (OpenEXR読み込みエラー)",
                "ERROR",
            )
            return None

        try:
            exr_file = OpenEXR.InputFile(file_path)
            header = exr_file.header()
            data_window = header["dataWindow"]
            width = data_window.max.x - data_window.min.x + 1
            height = data_window.max.y - data_window.min.y + 1
            self._log(f"  読み込み完了: {layer_name} ({width}x{height})", "INFO")
        except Exception as exc:
            self._log(
                f"  読み込み失敗: {layer_name} (ヘッダー解析エラー: {exc})",
                "ERROR",
            )
            return None
        finally:
            try:
                exr_file.close()
            except Exception:
                pass

        pixel_data = QByteArray(pixel_data_bytes)
        return ImportLayerData(pixel_data=pixel_data, width=width, height=height)
