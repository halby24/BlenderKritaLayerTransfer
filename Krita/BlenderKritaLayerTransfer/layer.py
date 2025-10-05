#!/usr/bin/env python
# -*- coding: utf-8 -*-

from krita import *
from PyKrita.krita import *

from typing import List, Optional
import os
import subprocess

from layer_transfer import LayerNode, LayerType, BlendMode, LayerMask

# logger = logging.getLogger(__name__)

# # プラグイン専用の一時ディレクトリ
# _PLUGIN_TEMP_DIR = None

# def _get_plugin_temp_dir():
#     """プラグイン専用の一時ディレクトリを取得（初回時は作成）"""
#     global _PLUGIN_TEMP_DIR
#     if _PLUGIN_TEMP_DIR is None:
#         # プラグイン専用の一時ディレクトリを作成
#         base_temp_dir = tempfile.gettempdir()
#         _PLUGIN_TEMP_DIR = os.path.join(base_temp_dir, "BlenderKritaLayerTransfer").replace('\\', '/')

#         # ディレクトリが存在しない場合は作成
#         if not os.path.exists(_PLUGIN_TEMP_DIR):
#             os.makedirs(_PLUGIN_TEMP_DIR)
#             logger.info(f"Created plugin temp directory: {_PLUGIN_TEMP_DIR}")

#         # プログラム終了時にクリーンアップ関数を登録
#         atexit.register(_cleanup_plugin_temp_dir)

#     return _PLUGIN_TEMP_DIR

# def _cleanup_plugin_temp_dir():
#     """プラグイン専用の一時ディレクトリをクリーンアップ"""
#     global _PLUGIN_TEMP_DIR
#     if _PLUGIN_TEMP_DIR and os.path.exists(_PLUGIN_TEMP_DIR):
#         try:
#             shutil.rmtree(_PLUGIN_TEMP_DIR)
#             logger.info(f"Cleaned up plugin temp directory: {_PLUGIN_TEMP_DIR}")
#         except Exception as e:
#             logger.warning(f"Failed to cleanup plugin temp directory {_PLUGIN_TEMP_DIR}: {e}")
#         finally:
#             _PLUGIN_TEMP_DIR = None


class LayerManager:
    """Kritaのレイヤー操作を管理するクラス"""

    def __init__(self, log_callback=None, imagemagick_path: str):
        self.krita_instance = Krita.instance()
        self.log_callback = log_callback
        self.imagemagick_path = imagemagick_path

    def _log(self, message: str):
        """ログメッセージを出力"""
        if self.log_callback:
            self.log_callback(message)
        # logger.info(message)

    def get_active_document(self):
        """アクティブなドキュメントを取得"""
        return self.krita_instance.activeDocument()

    # def get_layers(self) -> Dict[str, Any]:
    #     """平坦化されたレイヤー情報を取得"""
    #     self._log("get_layers called")
    #     doc = self.get_active_document()
    #     if not doc:
    #         self._log("No active document found")
    #         return {'layers': [], 'total_count': 0}

    #     root_node = doc.rootNode()
    #     self._log(f"Root node found: {root_node.name() if root_node else 'None'}")

    #     # 平坦化されたレイヤーリストを収集
    #     layers = []
    #     self._collect_layers(root_node, layers)
    #     total_count = len(layers)

    #     result = {
    #         'layers': layers,
    #         'total_count': total_count,
    #         'document_info': {
    #             'name': doc.name(),
    #             'width': doc.width(),
    #             'height': doc.height()
    #         }
    #     }

    #     self._log(f"Collected flattened layer list with {total_count} total layers")
    #     return result

    # def _count_total_layers(self, layers) -> int:
    #     """階層構造内の全レイヤー数をカウント"""
    #     count = 0
    #     for layer in layers:
    #         count += 1
    #         if layer.get('type') == 'grouplayer' and 'children' in layer:
    #             count += self._count_total_layers(layer['children'])
    #     return count

    # def get_layers_flat(self) -> List[Dict[str, Any]]:
    #     """互換性のためのフラットなレイヤーリストを取得（旧形式）"""
    #     self._log("get_layers_flat called for backward compatibility")
    #     doc = self.get_active_document()
    #     if not doc:
    #         self._log("No active document found")
    #         return []

    #     layers = []
    #     root_node = doc.rootNode()
    #     self._log(f"Root node found: {root_node.name() if root_node else 'None'}")
    #     self._collect_layers(root_node, layers)
    #     self._log(f"Collected {len(layers)} paint layers")
    #     for layer in layers:
    #         self._log(f"  - {layer['name']} (ID: {layer['id']})")
    #     return layers

    # def _flatten_hierarchy(self, layers, flat_list=None, parent_path="") -> List[Dict[str, Any]]:
    #     """階層構造をフラットなリストに変換"""
    #     if flat_list is None:
    #         flat_list = []

    #     for layer in layers:
    #         if layer['type'] == 'paintlayer':
    #             # ペイントレイヤーの場合はフラットリストに追加
    #             layer_copy = layer.copy()
    #             layer_copy['name'] = parent_path + ("/" if parent_path else "") + layer['name']
    #             flat_list.append(layer_copy)
    #         elif layer['type'] == 'grouplayer':
    #             # グループレイヤーの場合は子を再帰的に処理
    #             group_path = parent_path + ("/" if parent_path else "") + layer['name']
    #             if 'children' in layer:
    #                 self._flatten_hierarchy(layer['children'], flat_list, group_path)

    #     return flat_list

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

    # def get_layer_info(self, layer_id: str) -> Dict[str, Any]:
    #     """特定レイヤーの詳細情報を取得"""
    #     layer = self.get_layer_by_id(layer_id)
    #     if not layer:
    #         return {}

    #     bounds = layer.bounds()
    #     return {
    #         "id": layer.uniqueId().toString(),
    #         "name": layer.name(),
    #         "visible": layer.visible(),
    #         "opacity": layer.opacity(),
    #         "type": layer.type(),
    #         "blend_mode": layer.blendingMode(),
    #         "x": bounds.x(),
    #         "y": bounds.y(),
    #         "width": bounds.width(),
    #         "height": bounds.height(),
    #         "locked": layer.locked(),
    #         "has_mask": (
    #             layer.hasKeyframeAtTime(0)
    #             if hasattr(layer, "hasKeyframeAtTime")
    #             else False
    #         ),
    #         "color_label": layer.colorLabel() if hasattr(layer, "colorLabel") else 0,
    #         "position_in_parent": layer.index() if hasattr(layer, "index") else 0,
    #     }

    # def set_layer_visible(self, layer_id: str, visible: bool) -> bool:
    #     """レイヤーの表示/非表示を設定"""
    #     layer = self.get_layer_by_id(layer_id)
    #     if not layer:
    #         return False

    #     layer.setVisible(visible)
    #     return True

    # def set_layer_opacity(self, layer_id: str, opacity: int) -> bool:
    #     """レイヤーの不透明度を設定（0-255）"""
    #     layer = self.get_layer_by_id(layer_id)
    #     if not layer:
    #         return False

    #     # 0-100の値を0-255に変換
    #     if opacity <= 100:
    #         opacity = int(opacity * 255 / 100)

    #     layer.setOpacity(opacity)
    #     return True

    # def create_layer(self, name: str, layer_type: str = "paintlayer") -> str:
    #     """新しいレイヤーを作成"""
    #     doc = self.get_active_document()
    #     if not doc:
    #         return ""

    #     # レイヤーを作成
    #     layer = doc.createNode(name, layer_type)
    #     if not layer:
    #         return ""

    #     # ルートノードに追加
    #     root_node = doc.rootNode()
    #     root_node.addChildNode(layer, None)

    #     return layer.uniqueId().toString()

    # def delete_layer(self, layer_id: str) -> bool:
    #     """レイヤーを削除"""
    #     layer = self.get_layer_by_id(layer_id)
    #     if not layer:
    #         return False

    #     parent = layer.parentNode()
    #     if not parent:
    #         return False

    #     return parent.removeChildNode(layer)

    # def rename_layer(self, layer_id: str, new_name: str) -> bool:
    #     """レイヤーの名前を変更"""
    #     layer = self.get_layer_by_id(layer_id)
    #     if not layer:
    #         return False

    #     layer.setName(new_name)
    #     return True

    # def move_layer(self, layer_id: str, target_index: int) -> bool:
    #     """レイヤーの順序を変更"""
    #     layer = self.get_layer_by_id(layer_id)
    #     if not layer:
    #         return False

    #     parent = layer.parentNode()
    #     if not parent:
    #         return False

    #     # レイヤーを一度削除して指定位置に挿入
    #     parent.removeChildNode(layer)

    #     # インデックス調整（Kritaは下から上へのインデックス）
    #     children = parent.childNodes()
    #     if target_index >= len(children):
    #         parent.addChildNode(layer, None)  # 最上位に追加
    #     else:
    #         above_layer = children[target_index] if target_index < len(children) else None
    #         parent.addChildNode(layer, above_layer)

    #     return True

    # def get_layer_image(self, layer_id: str) -> str:
    #     """レイヤーをPNGファイルにエクスポートし、ファイルパスを返す（一時ディレクトリ使用）"""
    #     self._log(f"get_layer_image called with layer_id: {layer_id}")

    #     layer = self.get_layer_by_id(layer_id)
    #     if not layer:
    #         error_msg = f"Layer not found for ID: {layer_id}"
    #         self._log(f"ERROR: {error_msg}")
    #         raise ValueError(f"Layer not found: {layer_id}")

    #     try:
    #         # プラグイン専用の一時ディレクトリを使用
    #         temp_dir = _get_plugin_temp_dir()
    #         # ファイル名に使用できない文字を置換
    #         safe_layer_id = layer_id.replace("{", "").replace("}", "").replace("-", "_")
    #         safe_layer_name = (
    #             layer.name()
    #             .replace("\\", "_")
    #             .replace(":", "_")
    #             .replace("*", "_")
    #             .replace("?", "_")
    #             .replace('"', "_")
    #             .replace("<", "_")
    #             .replace(">", "_")
    #             .replace("|", "_")
    #         )
    #         temp_filename = f"krita_layer_{safe_layer_id}_{hash(safe_layer_name)}.png"
    #         temp_path = os.path.join(temp_dir, temp_filename).replace("\\", "/")

    #         self._log(f"Exporting layer {layer_id} to: {temp_path}")

    #         # 既存ファイルがあれば削除
    #         if os.path.exists(temp_path):
    #             try:
    #                 os.remove(temp_path)
    #                 self._log(f"Removed existing file: {temp_path}")
    #             except Exception as e:
    #                 self._log(
    #                     f"WARNING: Failed to remove existing file {temp_path}: {e}"
    #                 )

    #         # レイヤーをPNGファイルにエクスポート
    #         # まずレイヤーの境界を取得
    #         bounds = layer.bounds()
    #         self._log(
    #             f"Layer bounds for {layer_id}: x={bounds.x()}, y={bounds.y()}, w={bounds.width()}, h={bounds.height()}"
    #         )

    #         if bounds.isEmpty():
    #             error_msg = f"Layer has empty bounds: {layer_id}"
    #             self._log(f"ERROR: {error_msg}")
    #             raise ValueError(f"Layer has no bounds: {layer_id}")

    #         # 現在のドキュメントを取得して解像度を取得
    #         doc = self.get_active_document()
    #         if not doc:
    #             error_msg = f"No active document"
    #             self._log(f"ERROR: {error_msg}")
    #             raise ValueError(error_msg)

    #         # バッチモードを有効にしてUIの更新を抑制
    #         Krita.instance().setBatchmode(True)

    #         try:
    #             # doc.xRes(), yRes()は既にpixels per pt単位なので直接使用可能
    #             xRes = doc.xRes()
    #             yRes = doc.yRes()

    #             # boundsはexportlayersプラグイン同様にレイヤーの境界を使用
    #             # ただし、クロップしない場合はQRect()を渡す
    #             from PyQt5.QtCore import QRect

    #             bounds = QRect(
    #                 0, 0, doc.width(), doc.height()
    #             )  # document size全体を指定

    #             # InfoObjectを新規作成（exportlayers方式）
    #             info_object = InfoObject()
    #             info_object.setProperty("compression", 3)  # PNG圧縮レベル
    #             info_object.setProperty("alpha", True)  # アルファチャンネルを含む

    #             self._log(
    #                 f"Calling layer.save with: path={temp_path}, xRes={xRes}, yRes={yRes}"
    #             )
    #             # layer.saveの戻り値は無視し、ファイルの存在確認で成功判定
    #             layer.save(temp_path, xRes, yRes, info_object, bounds)
    #         finally:
    #             # バッチモードを無効化
    #             Krita.instance().setBatchmode(False)

    #         # ファイルが実際に作成されたかで成功判定
    #         if not os.path.exists(temp_path):
    #             error_msg = (
    #                 f"Failed to export layer {layer_id} - file not created: {temp_path}"
    #             )
    #             self._log(f"ERROR: {error_msg}")
    #             raise ValueError(error_msg)

    #         file_size = os.path.getsize(temp_path)
    #         self._log(
    #             f"Successfully exported layer {layer_id} to {temp_path}, size: {file_size} bytes"
    #         )
    #         return temp_path

    #     except Exception as e:
    #         self._log(f"ERROR: Failed to export layer image for {layer_id}: {e}")
    #         raise

    def export_layer_to_path(self, layer_id: str, export_path: str) -> bool:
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

            if bounds.isEmpty():
                self._log(f"ERROR: Layer has empty bounds: {layer_id}")
                return False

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
                # ただし、クロップしない場合はQRect()を渡す
                from PyQt5.QtCore import QRect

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

            # ImageMagickが設定されている場合、レイヤーサイズをキャンバスサイズに拡張
            doc = self.get_active_document()
            if doc:
                layer_bounds = layer.bounds()  # QRect型として取得
                canvas_width = doc.width()
                canvas_height = doc.height()

                # 一時ファイルを作成して拡張処理
                temp_extended_path = export_path.replace('.png', '_extended.png')
                if self.extend_layer_to_canvas_size(
                    export_path, temp_extended_path,
                    layer_bounds, canvas_width, canvas_height
                ):
                    # 成功した場合は元ファイルを置き換え
                    os.replace(temp_extended_path, export_path)
                    self._log(f"Extended layer to canvas size: {export_path}")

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

    def _run_imagemagick_command(self, cmd: List[str], operation_name: str) -> bool:
        """ImageMagickコマンドを実行する共通処理"""

        try:
            self._log(f"Running ImageMagick command: {' '.join(cmd)}")

            # コマンドを実行
            _ = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True
            )

            # 出力ファイルが作成されたかチェック
            output_path = cmd[-1]  # 最後の引数が出力パス
            if os.path.exists(output_path):
                file_size = os.path.getsize(output_path)
                self._log(f"Successfully {operation_name}: {output_path}, size: {file_size} bytes")
                return True
            else:
                self._log("ERROR: Output file was not created")
                return False

        except subprocess.CalledProcessError as e:
            self._log(f"ERROR: ImageMagick command failed: {e}")
            self._log(f"STDERR: {e.stderr}")
            return False
        except Exception as e:
            self._log(f"ERROR: Failed to {operation_name}: {e}")
            return False

    def extend_layer_to_canvas_size(self, input_image_path: str, output_image_path: str,
                                   layer_bounds: QRect, canvas_width: int, canvas_height: int) -> bool:
        """ImageMagickを使ってレイヤーサイズとboundからキャンバスサイズとの差分を透明ピクセルで埋める"""
        # ImageMagickのconvertコマンドを構築
        magick_convert = os.path.join(self.imagemagick_path, "magick.exe")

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

        return self._run_imagemagick_command(cmd, "extended layer to canvas size")

    def crop_canvas_to_layer_bounds(self, input_image_path: str, output_image_path: str,
                                   layer_bounds: QRect) -> bool:
        """ImageMagickを使ってキャンバスサイズからレイヤーのboundsに基づいてクロップする"""
        # ImageMagickのconvertコマンドを構築
        magick_convert = os.path.join(self.imagemagick_path, "magick.exe")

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

        return self._run_imagemagick_command(cmd, "cropped canvas to layer bounds")


    # def get_group_layer_info(self, layer_id: str) -> Dict[str, Any]:
    #     """グループレイヤーの詳細情報を取得"""
    #     layer = self.get_layer_by_id(layer_id)
    #     if not layer or layer.type() != "grouplayer":
    #         return {}

    #     bounds = layer.bounds()
    #     child_count = len(layer.childNodes())

    #     return {
    #         "id": layer.uniqueId().toString(),
    #         "name": layer.name(),
    #         "visible": layer.visible(),
    #         "opacity": layer.opacity(),
    #         "type": layer.type(),
    #         "blend_mode": layer.blendingMode(),
    #         "x": bounds.x(),
    #         "y": bounds.y(),
    #         "width": bounds.width(),
    #         "height": bounds.height(),
    #         "locked": layer.locked(),
    #         "child_count": child_count,
    #         "expanded": True,  # Kritaでは展開状態を直接取得できないためデフォルト値
    #         "color_label": layer.colorLabel() if hasattr(layer, "colorLabel") else 0,
    #         "position_in_parent": layer.index() if hasattr(layer, "index") else 0,
    #     }

    # def create_group_layer(self, name: str, parent_id: str = None) -> str:
    #     """新しいグループレイヤーを作成"""
    #     doc = self.get_active_document()
    #     if not doc:
    #         return ""

    #     # グループレイヤーを作成
    #     group_layer = doc.createGroupLayer(name)
    #     if not group_layer:
    #         return ""

    #     # 親レイヤーまたはルートノードに追加
    #     if parent_id:
    #         parent = self.get_layer_by_id(parent_id)
    #         if parent and parent.type() == 'grouplayer':
    #             parent.addChildNode(group_layer, None)
    #         else:
    #             return ""  # 親が見つからないかグループレイヤーでない
    #     else:
    #         # ルートノードに追加
    #         root_node = doc.rootNode()
    #         root_node.addChildNode(group_layer, None)

    #     return group_layer.uniqueId().toString()

    # def move_layer_to_group(self, layer_id: str, target_group_id: str) -> bool:
    #     """レイヤーをグループに移動"""
    #     layer = self.get_layer_by_id(layer_id)
    #     target_group = self.get_layer_by_id(target_group_id)

    #     if not layer or not target_group:
    #         return False

    #     if target_group.type() != 'grouplayer':
    #         return False

    #     # 現在の親から削除
    #     current_parent = layer.parentNode()
    #     if current_parent:
    #         current_parent.removeChildNode(layer)

    #     # ターゲットグループに追加
    #     target_group.addChildNode(layer, None)
    #     return True

    # def get_document_info(self) -> Dict[str, Any]:
    #     """現在のドキュメント情報を取得"""
    #     doc = self.get_active_document()
    #     if not doc:
    #         return {}

    #     return {
    #         'name': doc.name(),
    #         'file_name': doc.fileName(),
    #         'width': doc.width(),
    #         'height': doc.height(),
    #         'resolution': doc.resolution(),
    #         'color_model': doc.colorModel(),
    #         'color_depth': doc.colorDepth(),
    #         'color_profile': doc.colorProfile(),
    #         'layer_count': len(self.get_layers()),
    #         'modified': doc.modified()
    #     }

    # def save_document(self, file_path: Optional[str] = None) -> bool:
    #     """ドキュメントを保存"""
    #     doc = self.get_active_document()
    #     if not doc:
    #         return False

    #     try:
    #         if file_path:
    #             return doc.saveAs(file_path)
    #         else:
    #             return doc.save()
    #     except Exception as e:
    #         logger.error(f"Failed to save document: {e}")
    #         return False

    # def export_document(self, file_path: str, format_type: str = "png") -> bool:
    #     """ドキュメントをエクスポート"""
    #     doc = self.get_active_document()
    #     if not doc:
    #         return False

    #     try:
    #         # エクスポート情報を設定
    #         info_object = InfoObject()
    #         info_object.setProperty("compressionLevel", 9)  # PNG圧縮レベル
    #         info_object.setProperty("forceSRGB", False)

    #         return doc.exportImage(file_path, info_object)
    #     except Exception as e:
    #         logger.error(f"Failed to export document: {e}")
    #         return False
