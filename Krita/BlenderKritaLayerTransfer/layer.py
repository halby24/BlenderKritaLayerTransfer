#!/usr/bin/env python
# -*- coding: utf-8 -*-

from krita import *
from PyKrita.krita import *

from typing import List, Optional
import os
import subprocess
import asyncio

from layer_transfer import LayerNode, LayerType, BlendMode, LayerMask
from .context import ctx

class LayerManager:
    """Kritaのレイヤー操作を管理するクラス"""

    def __init__(self):
        self.krita_instance = Krita.instance()

    def _log(self, message: str):
        """ログメッセージを出力"""
        print(message)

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
                mask=self._get_layer_mask(child)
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
            "colorizemask"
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

    async def extend_exported_layer_to_canvas_async(self, layer: Node, export_path: str) -> bool:
        """エクスポートされたレイヤー画像をキャンバスサイズに拡張(非同期版)

        Args:
            layer: レイヤーノード
            export_path: エクスポートされた画像のパス

        Returns:
            bool: 拡張成功時True
        """
        doc = self.get_active_document()
        if not doc:
            return False

        layer_bounds = layer.bounds()
        canvas_width = doc.width()
        canvas_height = doc.height()

        # 一時ファイルを作成して拡張処理
        temp_extended_path = export_path.replace('.png', '_extended.png')
        if await self.extend_layer_to_canvas_size_async(
            export_path, temp_extended_path,
            layer_bounds, canvas_width, canvas_height
        ):
            # 成功した場合は元ファイルを置き換え
            os.replace(temp_extended_path, export_path)
            self._log(f"Extended layer to canvas size: {export_path}")
            return True
        return False

    def export_layer_to_path(self, layer_id: str, export_path: str) -> Optional[bool]:
        """レイヤーを指定されたパスにPNGファイルとしてエクスポート"""
        self._log(
            f"export_layer_to_path called with layer_id: {layer_id}, export_path: {export_path}"
        )

        layer = self.get_layer_by_id(layer_id)
        if not layer:
            self._log(f"ERROR: Layer not found for ID: {layer_id}")
            return False

        try:
            # 出力ディレクトリが存在するか確認し、存在しない場合は作成
            export_dir = os.path.dirname(export_path)
            if export_dir and not os.path.exists(export_dir):
                try:
                    os.makedirs(export_dir, exist_ok=True)
                    self._log(f"Created directory: {export_dir}")
                except Exception as e:
                    self._log(f"ERROR: Failed to create directory {export_dir}: {e}")
                    return False

            self._log(f"Exporting layer {layer_id} to: {export_path}")

            # 既存ファイルがあれば削除
            if os.path.exists(export_path):
                try:
                    os.remove(export_path)
                    self._log(f"Removed existing file: {export_path}")
                except Exception as e:
                    self._log(
                        f"WARNING: Failed to remove existing file {export_path}: {e}"
                    )

            # レイヤーの境界を取得
            bounds = layer.bounds()
            self._log(
                f"Layer bounds for {layer_id}: x={bounds.x()}, y={bounds.y()}, w={bounds.width()}, h={bounds.height()}"
            )

            # 境界が空(画像がない)の場合はスキップ
            if bounds.isEmpty():
                self._log(f"SKIP: Layer has no content (empty bounds): {layer_id}")
                return None  # Noneを返してスキップを明示

            # 現在のドキュメントを取得して解像度を取得
            doc = self.get_active_document()
            if not doc:
                self._log(f"ERROR: No active document")
                return False

            # バッチモードを有効にしてUIの更新を抑制
            Krita.instance().setBatchmode(True)

            try:
                # doc.xRes(), yRes()は既にpixels per pt単位なので直接使用可能
                xRes = doc.xRes()
                yRes = doc.yRes()

                # boundsはexportlayersプラグイン同様にレイヤーの境界を使用

                bounds = QRect(
                    0, 0, doc.width(), doc.height()
                )  # document size全体を指定

                # InfoObjectを新規作成（exportlayers方式）
                info_object = InfoObject()
                info_object.setProperty("compression", 3)  # PNG圧縮レベル
                info_object.setProperty("alpha", True)  # アルファチャンネルを含む

                self._log(
                    f"Calling layer.save with: path={export_path}, xRes={xRes}, yRes={yRes}"
                )
                # layer.saveの戻り値は無視し、ファイルの存在確認で成功判定
                layer.save(export_path, xRes, yRes, info_object, bounds)
            finally:
                # バッチモードを無効化
                Krita.instance().setBatchmode(False)

            # ファイルが実際に作成されたかで成功判定
            if not os.path.exists(export_path):
                self._log(
                    f"ERROR: Failed to export layer {layer_id} - file not created: {export_path}"
                )
                return False

            file_size = os.path.getsize(export_path)
            self._log(
                f"Successfully exported layer {layer_id} to {export_path}, size: {file_size} bytes"
            )

            return True

        except Exception as e:
            self._log(f"ERROR: Failed to export layer to path for {layer_id}: {e}")
            return False

    def import_layer_from_path(self, layer_id: str, image_path: str) -> bool:
        """PNGファイルからレイヤーに画像データを設定"""
        self._log(
            f"set_layer_image called with layer_id: {layer_id}, image_path: {image_path}"
        )

        layer = self.get_layer_by_id(layer_id)
        if not layer:
            self._log(f"ERROR: Layer not found for ID: {layer_id}")
            return False

        try:
            # ファイルの存在確認
            if not os.path.exists(image_path):
                error_msg = f"Image file not found: {image_path}"
                self._log(f"ERROR: {error_msg}")
                return False

            file_size = os.path.getsize(image_path)
            self._log(f"Loading image from: {image_path}, size: {file_size} bytes")

            # ImageMagickでキャンバスサイズからレイヤーサイズにクロップ（インポート前処理）
            doc = self.get_active_document()
            processed_image_path = image_path
            if doc and layer:
                layer_bounds = layer.bounds()  # QRect型として取得

                # 一時ファイルを作成してクロップ処理
                temp_cropped_path = image_path.replace('.png', '_cropped.png')
                if self.crop_canvas_to_layer_bounds(
                    image_path, temp_cropped_path, layer_bounds
                ):
                    processed_image_path = temp_cropped_path
                    self._log(f"Cropped canvas to layer bounds: {processed_image_path}")
                else:
                    self._log("WARNING: Failed to crop image, using original")

            # 処理済み画像を使用してインポート

            # 現在のドキュメントを取得
            doc = self.get_active_document()
            if not doc:
                self._log(f"ERROR: No active document")
                return False

            # 処理済み画像を新しいドキュメントとして開く
            temp_doc = self.krita_instance.openDocument(processed_image_path)
            if not temp_doc:
                self._log(f"ERROR: Failed to open image as document: {processed_image_path}")
                return False

            try:
                # 開いたドキュメントからピクセルデータを取得
                source_root = temp_doc.rootNode()
                source_children = source_root.childNodes()

                if not source_children:
                    self._log(f"ERROR: No layers found in imported image")
                    return False

                # 最初のレイヤーからピクセルデータを取得
                source_layer = source_children[0]

                # インポート画像のサイズを取得
                temp_doc_width = temp_doc.width()
                temp_doc_height = temp_doc.height()
                self._log(f"Import image size: {temp_doc_width}x{temp_doc_height}")

                # インポート画像全体からピクセルデータを取得
                pixel_data = source_layer.pixelData(
                    0, 0, temp_doc_width, temp_doc_height
                )

                if not pixel_data:
                    self._log(f"ERROR: Failed to get pixel data from source image")
                    return False

                # ターゲットレイヤーの境界を取得
                target_bounds = layer.bounds()
                self._log(
                    f"Target layer bounds: x={target_bounds.x()}, y={target_bounds.y()}, w={target_bounds.width()}, h={target_bounds.height()}"
                )

                # レイヤーにピクセルデータを設定
                # ターゲットレイヤーの位置とサイズに合わせて設定
                layer.setPixelData(
                    pixel_data,
                    target_bounds.x(),  # ターゲットレイヤーのX座標
                    target_bounds.y(),  # ターゲットレイヤーのY座標
                    temp_doc_width,     # インポート画像の幅
                    temp_doc_height,    # インポート画像の高さ
                )

                self._log(
                    f"Set pixel data to layer {layer_id} at ({target_bounds.x()},{target_bounds.y()}) with size {temp_doc_width}x{temp_doc_height}"
                )

            finally:
                # 一時的に開いたドキュメントを閉じる
                temp_doc.close()

                # 一時ファイルのクリーンアップ
                if processed_image_path != image_path and os.path.exists(processed_image_path):
                    try:
                        os.remove(processed_image_path)
                        self._log(f"Cleaned up temporary file: {processed_image_path}")
                    except Exception as e:
                        self._log(f"WARNING: Failed to clean up temporary file: {e}")

            # ビューポート表示を更新
            if doc:
                doc.refreshProjection()
                self._log(f"Refreshed document projection after setting layer image")

                # Kritaアプリケーション全体の表示を更新
                view_refresh_action = self.krita_instance.action("view_refresh")
                if view_refresh_action:
                    view_refresh_action.trigger()
                    self._log(f"Triggered view refresh")
                else:
                    self._log(f"Warning: view_refresh action not found")

            self._log(f"Successfully set layer image for {layer_id} from {image_path}")
            return True

        except Exception as e:
            self._log(f"ERROR: Failed to set layer image for {layer_id}: {e}")
            # logger.error(f"Failed to set layer image: {e}")
            return False

    async def _run_imagemagick_command_async(self, cmd: List[str], operation_name: str) -> bool:
        """ImageMagickコマンドを非同期で実行する共通処理"""

        try:
            self._log(f"Running ImageMagick command: {' '.join(cmd)}")

            # コマンドを非同期で実行
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                self._log(f"ERROR: ImageMagick command failed with code {process.returncode}")
                if stderr:
                    self._log(f"STDERR: {stderr.decode()}")
                return False

            # 出力ファイルが作成されたかチェック
            output_path = cmd[-1]  # 最後の引数が出力パス
            if os.path.exists(output_path):
                file_size = os.path.getsize(output_path)
                self._log(f"Successfully {operation_name}: {output_path}, size: {file_size} bytes")
                return True
            else:
                self._log("ERROR: Output file was not created")
                return False

        except Exception as e:
            self._log(f"ERROR: Failed to {operation_name}: {e}")
            return False

    async def extend_layer_to_canvas_size_async(self, input_image_path: str, output_image_path: str,
                                                layer_bounds: QRect, canvas_width: int, canvas_height: int) -> bool:
        """ImageMagickを使ってレイヤーサイズとboundからキャンバスサイズとの差分を透明ピクセルで埋める(非同期版)"""
        # ImageMagickのconvertコマンドを構築
        magick_convert = os.path.join(ctx.get('image_magic_path', ''), "magick.exe")

        # レイヤーの境界情報を取得
        x, y = layer_bounds.x(), layer_bounds.y()

        # キャンバスサイズの画像を作成し、レイヤー画像を適切な位置に配置
        cmd = [
            magick_convert,
            "-size", f"{canvas_width}x{canvas_height}",
            "xc:transparent",  # 透明な背景を作成
            input_image_path,
            "-geometry", f"+{x}+{y}",  # レイヤーの位置を指定
            "-composite",  # 合成
            output_image_path
        ]

        return await self._run_imagemagick_command_async(cmd, "extended layer to canvas size")

    async def crop_canvas_to_layer_bounds_async(self, input_image_path: str, output_image_path: str,
                                                layer_bounds: QRect) -> bool:
        """ImageMagickを使ってキャンバスサイズからレイヤーのboundsに基づいてクロップする(非同期版)"""
        # ImageMagickのconvertコマンドを構築
        magick_convert = os.path.join(ctx.get('image_magic_path', ''), "magick.exe")

        # レイヤーの境界情報を取得
        x, y, width, height = layer_bounds.x(), layer_bounds.y(), layer_bounds.width(), layer_bounds.height()

        # 指定された領域でクロップ
        cmd = [
            magick_convert,
            input_image_path,
            "-crop", f"{width}x{height}+{x}+{y}",  # クロップ領域を指定
            "+repage",  # クロップ後の仮想キャンバス情報を削除
            output_image_path
        ]

        return await self._run_imagemagick_command_async(cmd, "cropped canvas to layer bounds")
