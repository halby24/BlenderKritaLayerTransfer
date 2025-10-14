#!/usr/bin/env python
# -*- coding: utf-8 -*-

from krita import *
from PyKrita.krita import *

from typing import List, Optional, Callable
import os
import numpy as np
import OpenEXR
import Imath

from .gen.layer_transfer import LayerNode, LayerType, BlendMode, LayerMask


class LayerManager:
    """Kritaのレイヤー操作を管理するクラス"""

    def __init__(self, logger: Optional[Callable[[str], None]] = None):
        """LayerManagerのコンストラクタ

        Args:
            logger: ログ出力用のコールバック関数。Noneの場合はprintを使用
        """
        self.krita_instance = Krita.instance()
        self._logger: Callable[[str], None] = logger or print

    def _log(self, message: str):
        """ログメッセージを出力"""
        self._logger(message)

    def _srgb_to_linear(self, channel: np.ndarray) -> np.ndarray:
        """sRGBからリニアに変換"""
        return np.where(
            channel <= 0.04045,
            channel / 12.92,
            np.power((channel + 0.055) / 1.055, 2.4)
        )

    def get_active_document(self):
        """アクティブなドキュメントを取得"""
        return self.krita_instance.activeDocument()

    def get_selected_layer(self) -> Optional[Node]:
        """現在選択されているレイヤーを取得"""
        doc = self.get_active_document()
        if not doc:
            return None
        return doc.activeNode()

    def collect_layers(self, node: Node):
        """ノードを再帰的に収集してLayerTree構造を作成"""
        children = node.childNodes()
        self._log(f"  Checking node: {node.name()}, has {len(children)} children")

        layer_nodes: list[LayerNode] = []
        for child in children:
            child_type = child.type()
            if self._is_mask(child):
                continue

            self._log(f"    Found child: {child.name()} (type: {child_type})")

            # 子レイヤーを再帰的に収集
            child_layers: list[LayerNode] = []
            if child_type == "grouplayer":
                self._log(f"    Entering group: {child.name()}")
                child_layers = self.collect_layers(child)

            layer_node = LayerNode(
                id=child.uniqueId().toString(),
                name=child.name(),
                layer_type=self._map_layer_type(child_type),
                visible=child.visible(),
                opacity=child.opacity() / 255.0,  # 0.0-1.0の範囲に正規化
                blend_mode=self._map_blend_mode(child.blendingMode()),
                children=child_layers,
                mask=self._get_layer_mask(child),
            )
            layer_nodes.append(layer_node)
            self._log(
                f"    Added {child_type}: {child.name()} (ID: {child.uniqueId().toString()})"
            )

        return layer_nodes

    def _map_layer_type(self, krita_type: str) -> LayerType:
        """KritaのレイヤータイプをProtobufのLayerTypeに変換"""
        mapping = {
            "paintlayer": LayerType.PAINT,
            "grouplayer": LayerType.GROUP,
            "filllayer": LayerType.FILL,
        }
        return mapping.get(krita_type, LayerType.UNSPECIFIED)

    def _map_blend_mode(self, krita_blend_mode: str) -> BlendMode:
        """Kritaのブレンドモードをprotobufの値にマッピング"""
        mapping = {
            "normal": BlendMode.NORMAL,
            "multiply": BlendMode.MULTIPLY,
            "screen": BlendMode.SCREEN,
            "overlay": BlendMode.OVERLAY,
            "soft_light": BlendMode.SOFT_LIGHT,
            "hard_light": BlendMode.HARD_LIGHT,
            "color_dodge": BlendMode.COLOR_DODGE,
            "color_burn": BlendMode.COLOR_BURN,
            "darken": BlendMode.DARKEN,
            "lighten": BlendMode.LIGHTEN,
            "add": BlendMode.ADD,
            "subtract": BlendMode.SUBTRACT,
            "difference": BlendMode.DIFFERENCE,
            "exclusion": BlendMode.EXCLUSION,
            "hue": BlendMode.HUE,
            "saturation": BlendMode.SATURATION,
            "color": BlendMode.COLOR,
            "luminosity": BlendMode.LUMINOSITY,
        }
        return mapping.get(krita_blend_mode.lower(), BlendMode.NORMAL)

    def _is_mask(self, layer: Node) -> bool:
        """レイヤーがマスクかどうかを判定"""
        mask_types = {
            "filtermask",
            "selectionmask",
            "transparencymask",
            "transformmask",
            "colorizemask",
        }
        return layer.type().lower() in mask_types

    def _get_layer_mask(self, layer: Node) -> Optional[LayerMask]:
        """レイヤーマスク情報を取得"""
        try:
            # レイヤーの子を走査してTransparencyMaskがあるかチェック
            children = layer.childNodes()
            for child in children:
                if child.type().lower() == "transparencymask":
                    return LayerMask(
                        id=child.uniqueId().toString(),
                        enabled=child.visible(),
                        linked=True,  # Kritaではデフォルトでリンク
                    )
        except AttributeError:
            pass
        return None

    def get_layer_by_id(self, layer_id: str):
        """IDでレイヤーを取得"""
        doc = self.get_active_document()
        if not doc:
            return None

        root_node = doc.rootNode()
        return self._find_layer_by_id(root_node, layer_id)

    def _find_layer_by_id(self, node: Node, layer_id: str) -> Node | None:
        """ノードを再帰的に検索してIDに一致するレイヤーを見つける"""
        children = node.childNodes()
        for child in children:
            if child.uniqueId().toString() == layer_id:
                return child
            # 子ノードも検索
            found = self._find_layer_by_id(child, layer_id)
            if found:
                return found
        return None

    def collect_image_layers_and_masks(self, node: Node) -> List[Node]:
        """ノードを再帰的に探索してpaintlayerとtransparencymaskだけをピックアップ

        Args:
            node: 探索を開始するノード

        Returns:
            paintlayerとtransparencymaskのノードのリスト
        """
        result: List[Node] = []
        children = node.childNodes()

        for child in children:
            child_type = child.type().lower()

            # paintlayerまたはtransparencymaskの場合は追加
            if child_type == "paintlayer" or child_type == "transparencymask":
                result.append(child)

            # グループレイヤーの場合は再帰的に探索
            if child_type == "grouplayer":
                result.extend(self.collect_image_layers_and_masks(child))

        return result

    def export_layer_to_path(self, layer_id: str, export_path: str) -> Optional[bool]:
        """レイヤーをOpenEXRファイルとしてエクスポート（pixelData使用）"""
        self._log(
            f"export_layer_to_path called with layer_id: {layer_id}, export_path: {export_path}"
        )

        layer = self.get_layer_by_id(layer_id)
        if not layer:
            self._log(f"ERROR: Layer not found for ID: {layer_id}")
            return False

        # レイヤーの境界を取得
        bounds = layer.bounds()
        self._log(
            f"Layer bounds for {layer_id}: x={bounds.x()}, y={bounds.y()}, w={bounds.width()}, h={bounds.height()}"
        )

        # 境界が空の場合はスキップ
        if bounds.isEmpty():
            self._log(f"SKIP: Layer has no content (empty bounds): {layer_id}")
            return None

        # ドキュメント情報を取得
        doc = self.get_active_document()
        if not doc:
            self._log(f"ERROR: No active document")
            return False

        # ドキュメントサイズ全体でpixelData()を取得
        width = doc.width()
        height = doc.height()
        color_depth = doc.colorDepth()
        color_model = doc.colorModel()
        color_profile = doc.colorProfile()

        self._log(
            f"Getting pixel data: {width}x{height}, depth={color_depth}, model={color_model}, profile={color_profile}"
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
            result = self.export_layer_to_path(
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

    def import_layer_from_path(self, layer_id: str, image_path: str) -> bool:
        """OpenEXRファイルからレイヤーに画像データを設定"""
        self._log(
            f"import_layer_from_path called with layer_id: {layer_id}, image_path: {image_path}"
        )

        layer = self.get_layer_by_id(layer_id)
        if not layer:
            self._log(f"ERROR: Layer not found for ID: {layer_id}")
            return False

        # ファイルの存在確認
        if not os.path.exists(image_path):
            error_msg = f"Image file not found: {image_path}"
            self._log(f"ERROR: {error_msg}")
            return False

        file_size = os.path.getsize(image_path)
        self._log(f"Loading image from: {image_path}, size: {file_size} bytes")

        # ドキュメント情報を取得
        doc = self.get_active_document()
        if not doc:
            self._log(f"ERROR: No active document")
            return False

        target_color_depth = doc.colorDepth()
        color_profile = doc.colorProfile()

        # 同期読み込み処理
        try:
            pixel_data_bytes = self.load_exr_to_qbytearray(
                image_path, target_color_depth, color_profile
            )

            if not pixel_data_bytes:
                self._log(f"ERROR: Failed to load OpenEXR file: {image_path}")
                return False

            # bytesをQByteArrayに変換
            pixel_data = QByteArray(pixel_data_bytes)

            # OpenEXRファイルからサイズ情報を取得
            exr_file = OpenEXR.InputFile(image_path)
            header = exr_file.header()
            dw = header["dataWindow"]
            width = dw.max.x - dw.min.x + 1
            height = dw.max.y - dw.min.y + 1

            self._log(f"Loaded image size: {width}x{height}")

            self.apply_pixel_data_to_layer(
                layer=layer,
                pixel_data=pixel_data,
                width=width,
                height=height,
                doc=doc,
            )
            self._log(f"Successfully set layer image for {layer_id} from {image_path}")
            return True

        except Exception as e:
            self._log(f"ERROR: Failed to import layer from path for {layer_id}: {e}")
            return False

    def apply_pixel_data_to_layer(
        self,
        layer: Node,
        pixel_data: QByteArray,
        width: int,
        height: int,
        doc: Document | None=None,
    ) -> bool:
        """Set pixel data on the layer and refresh document/view."""
        try:
            layer_id = layer.uniqueId().toString()
        except Exception:
            layer_id = layer.name() if hasattr(layer, "name") else "<unknown>"

        try:
            layer.setPixelData(pixel_data, 0, 0, width, height)
        except Exception as exc:
            self._log(f"ERROR: Failed to set pixel data for layer {layer_id}: {exc}")
            raise

        self._log(
            f"Set pixel data to layer {layer_id} at (0,0) with size {width}x{height}"
        )

        target_doc = doc or self.get_active_document()
        if target_doc:
            try:
                target_doc.refreshProjection()
                self._log("Refreshed document projection after setting layer image")
            except Exception as exc:
                self._log(f"WARNING: Failed to refresh document projection: {exc}")
        else:
            self._log("WARNING: No active document for projection refresh")

        try:
            view_refresh_action = self.krita_instance.action("view_refresh")
            if view_refresh_action:
                view_refresh_action.trigger()
                self._log("Triggered view refresh")
        except Exception as exc:
            self._log(f"WARNING: Failed to trigger view refresh: {exc}")

        return True

    def export_layer_to_path(
        self,
        layer_id: str,
        export_path: str,
        pixel_data_bytes: bytes,
        width: int,
        height: int,
        color_depth: str,
        color_model: str,
        color_profile: str,
    ) -> Optional[bool]:
        """ピクセルデータからOpenEXRファイルに同期エクスポート（Krita API非依存）

        Args:
            layer_id: レイヤーID
            export_path: 出力ファイルパス（.exr）
            pixel_data_bytes: QByteArrayから変換されたbytes
            width: 画像の幅
            height: 画像の高さ
            color_depth: ドキュメントのビット深度
            color_model: カラーモデル
            color_profile: カラープロファイル

        Returns:
            True: 成功, False: 失敗, None: スキップ
        """
        try:
            # ビット深度に応じてNumPy dtypeを決定
            if color_depth == "U8":
                dtype = np.uint8
                pixel_type = Imath.PixelType(Imath.PixelType.HALF)
            elif color_depth == "U16":
                dtype = np.uint16
                pixel_type = Imath.PixelType(Imath.PixelType.HALF)
            elif color_depth == "F32":
                dtype = np.float32
                pixel_type = Imath.PixelType(Imath.PixelType.FLOAT)
            else:  # F16
                dtype = np.float32
                pixel_type = Imath.PixelType(Imath.PixelType.HALF)

            # QByteArrayからNumPy配列に変換
            pixel_array = np.frombuffer(pixel_data_bytes, dtype=dtype)

            # (height, width, channels)形状にリシェイプ
            channels = 4  # BGRA
            pixel_array = pixel_array.reshape((height, width, channels))

            # BGRAチャンネルを分離してRGBAに変換
            b = pixel_array[:, :, 0].astype(np.float32)
            g = pixel_array[:, :, 1].astype(np.float32)
            r = pixel_array[:, :, 2].astype(np.float32)
            a = pixel_array[:, :, 3].astype(np.float32)

            # uint8/uint16の場合は0-1範囲に正規化
            if dtype == np.uint8:
                r /= 255.0
                g /= 255.0
                b /= 255.0
                a /= 255.0
            elif dtype == np.uint16:
                r /= 65535.0
                g /= 65535.0
                b /= 65535.0
                a /= 65535.0

            # sRGBからリニアに変換
            if "srgb" in color_profile.lower():
                r = self._srgb_to_linear(r)
                g = self._srgb_to_linear(g)
                b = self._srgb_to_linear(b)

            # EXRピクセルタイプに応じて変換
            if pixel_type.v == Imath.PixelType.HALF:
                r = r.astype(np.float16)
                g = g.astype(np.float16)
                b = b.astype(np.float16)
                a = a.astype(np.float16)

            # OpenEXRヘッダーを構築
            header = OpenEXR.Header(width, height)
            header["compression"] = Imath.Compression(Imath.Compression.NO_COMPRESSION)
            header["channels"] = {
                "R": Imath.Channel(pixel_type),
                "G": Imath.Channel(pixel_type),
                "B": Imath.Channel(pixel_type),
                "A": Imath.Channel(pixel_type),
            }

            # 色空間情報をメタデータに保存
            header["colorModel"] = color_model
            header["colorDepth"] = color_depth
            header["colorSpace"] = "Linear sRGB" if "srgb" in color_profile.lower() else color_profile

            # ディレクトリが存在しない場合は作成
            export_dir = os.path.dirname(export_path)
            if export_dir and not os.path.exists(export_dir):
                os.makedirs(export_dir, exist_ok=True)
                self._log(f"Created directory: {export_dir}")

            # 既存ファイルがあれば削除
            if os.path.exists(export_path):
                os.remove(export_path)
                self._log(f"Removed existing file: {export_path}")

            # OpenEXRファイルに書き込み
            exr_file = OpenEXR.OutputFile(export_path, header)
            exr_file.writePixels(
                {"R": r.tobytes(), "G": g.tobytes(), "B": b.tobytes(), "A": a.tobytes()}
            )
            exr_file.close()

            file_size = os.path.getsize(export_path)
            self._log(
                f"Successfully exported layer {layer_id} to {export_path}, size: {file_size} bytes"
            )

            return True

        except Exception as e:
            self._log(f"ERROR: Failed to export layer {layer_id} to OpenEXR: {e}")
            return False

    def _linear_to_srgb(self, channel: np.ndarray) -> np.ndarray:
        """リニアからsRGBに変換"""
        return np.where(
            channel <= 0.0031308,
            channel * 12.92,
            1.055 * np.power(channel, 1.0 / 2.4) - 0.055
        )

    def load_exr_to_qbytearray(
        self, file_path: str, target_color_depth: str, color_profile: str
    ) -> Optional[bytes]:
        """OpenEXRファイルを読み込んでQByteArray互換形式に変換（Krita API非依存）

        Args:
            file_path: OpenEXRファイルパス
            target_color_depth: ターゲットドキュメントのビット深度
            color_profile: カラープロファイル

        Returns:
            bytes: QByteArray互換形式のバイト列、失敗時はNone
        """
        try:
            # OpenEXRファイルを開く
            exr_file = OpenEXR.InputFile(file_path)
            header = exr_file.header()

            # 画像サイズを取得
            dw = header["dataWindow"]
            width = dw.max.x - dw.min.x + 1
            height = dw.max.y - dw.min.y + 1

            # チャンネル情報を取得
            channels = header["channels"]
            pixel_type = Imath.PixelType(Imath.PixelType.FLOAT)

            # RGBAチャンネルを読み込み
            channel_data = exr_file.channels(["R", "G", "B", "A"], pixel_type)
            r = np.frombuffer(channel_data[0], dtype=np.float32).reshape(
                (height, width)
            )
            g = np.frombuffer(channel_data[1], dtype=np.float32).reshape(
                (height, width)
            )
            b = np.frombuffer(channel_data[2], dtype=np.float32).reshape(
                (height, width)
            )
            a = np.frombuffer(channel_data[3], dtype=np.float32).reshape(
                (height, width)
            )

            # リニアからsRGBに変換
            if "srgb" in color_profile.lower():
                r = self._linear_to_srgb(r)
                g = self._linear_to_srgb(g)
                b = self._linear_to_srgb(b)

            # ターゲットビット深度に応じて変換
            if target_color_depth == "U8":
                r = (r * 255.0).clip(0, 255).astype(np.uint8)
                g = (g * 255.0).clip(0, 255).astype(np.uint8)
                b = (b * 255.0).clip(0, 255).astype(np.uint8)
                a = (a * 255.0).clip(0, 255).astype(np.uint8)
            elif target_color_depth == "U16":
                r = (r * 65535.0).clip(0, 65535).astype(np.uint16)
                g = (g * 65535.0).clip(0, 65535).astype(np.uint16)
                b = (b * 65535.0).clip(0, 65535).astype(np.uint16)
                a = (a * 65535.0).clip(0, 65535).astype(np.uint16)
            else:  # F16, F32
                pass  # すでにfloat32形式

            # BGRAチャンネルをインターリーブ（Krita形式）
            bgra = np.stack([b, g, r, a], axis=-1)

            # bytesに変換
            return bgra.tobytes()

        except Exception as e:
            self._log(f"ERROR: Failed to load OpenEXR file {file_path}: {e}")
            return None
