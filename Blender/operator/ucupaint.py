# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTIBILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU
# General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

import bpy
from bpy.types import Operator
from typing import Any

# from .krita_xmlrpc_client import KritaServerError, KritaConnectionError
from ..ucupaint_api import get_ucupaint_importer
from .layer import get_client
from ..properties import ExternalLayerItem
import os
import tempfile
import uuid


class KRITA_OT_import_group_layers(Operator):
    """選択したグループ以下の階層を一括でucupaintにインポート"""

    bl_idname = "krita.import_group_layers"
    bl_label = "Import Group Layers"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        props = context.scene.layer_transfer_props

        # ucupaint_importerを取得してインスタンス変数に設定
        self.ucupaint_importer = get_ucupaint_importer()

        # レイヤーが選択されているか確認
        if props.selected_layer_index < 0 or props.selected_layer_index >= len(
            props.krita_layers
        ):
            self.report({"ERROR"}, "グループレイヤーが選択されていません")
            return {"CANCELLED"}

        selected_layer = props.krita_layers[props.selected_layer_index]

        # グループレイヤーかチェック
        if selected_layer.layer_type != "grouplayer":
            self.report({"ERROR"}, "選択されたレイヤーはグループレイヤーではありません")
            return {"CANCELLED"}

        # 既存レイヤーのクリーンアップ（常に実行）
        self._auto_cleanup_layers(props)

        # グループ以下のレイヤーを収集
        group_layers: list[ExternalLayerItem] = self._collect_group_children(
            props.krita_layers, selected_layer, props.selected_layer_index
        )

        if not group_layers:
            self.report({"WARNING"}, "グループ内にペイントレイヤーが見つかりません")
            return {"CANCELLED"}

        imported_count = self._import_layers(context, group_layers)

        # アクティブグループ情報を保存
        props.active_group_id = selected_layer.layer_id
        props.active_group_name = selected_layer.layer_name

        print(
            f"📌 アクティブグループを更新: '{props.active_group_name}' (ID: {props.active_group_id})"
        )

        self.report(
            {"INFO"},
            f"グループ '{selected_layer.layer_name}' から {imported_count} 個のレイヤーをインポートしました",
        )
        return {"FINISHED"}

    def _auto_cleanup_layers(self, props):
        """ucupaintレイヤーの自動クリーンアップ"""
        # external_addon_utilsに全てのクリーンアップ処理を委譲
        cleanup_result = self.ucupaint_importer.reset_ucupaint_to_clean_state()

        return cleanup_result

    # def _collect_group_children(
    #     self,
    #     all_layers: list[ExternalLayerItem],
    #     group_layer: ExternalLayerItem,
    #     group_index: int,
    # ):
    #     """フラットなリストからdepthを利用してグループの子レイヤーを抽出し、depthを正規化

    #     Args:
    #         all_layers: すべてのレイヤーのリスト
    #         group_layer: グループレイヤー
    #         group_index: グループレイヤーのインデックス

    #     Returns:
    #         list: グループの全子レイヤーのリスト（depthは0ベースに正規化済み）
    #     """
    #     children = []
    #     group_depth = group_layer.depth

    #     # グループレイヤーより後のレイヤーを走査して全ての子レイヤーを収集
    #     for i in range(group_index + 1, len(all_layers)):
    #         layer = all_layers[i]

    #         # 現在のレイヤーの深度がグループより浅い場合、グループの範囲外
    #         if layer.depth <= group_depth:
    #             break

    #         # グループより深いレイヤーは全て子レイヤー
    #         children.append(layer)

    #     # depthを正規化: グループ直下（depth = group_depth + 1）が0になるようにシフト
    #     depth_offset = group_depth + 1
    #     for layer in children:
    #         layer.depth = layer.depth - depth_offset

    #     print(
    #         f"📁 グループ '{group_layer.layer_name}' (depth: {group_depth}) 下の全子レイヤー: {len(children)}個（depth正規化済み）"
    #     )
    #     return children

    def _import_layers(
        self, context: bpy.types.Context, layers: list[ExternalLayerItem]
    ):
        """平坦化されたレイヤー構造から直接ucupaintのレイヤー構造を構築"""
        expected_depth = 0

        for layer in layers:
            layer_index = None

            if layer.layer_type == "grouplayer":
                layer_index = self._create_group_layer(layer.layer_name)
                expected_depth += 1
            elif layer.layer_type == "paintlayer":
                layer_index = self._create_paint_layer(context, layer, layer.layer_name)

            # レイヤーが作成された場合、メタデータを設定
            if layer_index is not None:
                # 作成されたレイヤーは常にインデックス0に追加される
                created_layer_index = 0

                # ノード形式でメタデータを作成
                node = {
                    "layer": layer,
                    "path": layer.layer_name,
                    "name": layer.layer_name,
                }

                # メタデータを埋め込み
                self._embed_layer_metadata(created_layer_index, node)
                print(
                    f"📝 メタデータ設定完了: '{layer.layer_name}' (ID: {layer.layer_id})"
                )

            if layer.depth < expected_depth:
                self.ucupaint_importer.move_layer(direction="UP", inout="OUT")

    # def _embed_layer_metadata(self, layer_index: int, node: dict[str, Any]):
    #     """UCUPaintレイヤーにメタデータを埋め込み

    #     Args:
    #         layer_index: UCUPaintレイヤーのインデックス
    #         node: Kritaレイヤー情報を含むノード

    #     Returns:
    #         str: 生成された参照ID
    #     """
    #     # Kritaレイヤー情報を収集
    #     krita_layer = node.get("layer")
    #     reference_id = str(uuid.uuid4())

    #     # メタデータを設定
    #     if krita_layer:
    #         self.ucupaint_importer.set_layer_metadata(
    #             layer_index, "krita_layer_id", krita_layer.layer_id
    #         )
    #         self.ucupaint_importer.set_layer_metadata(
    #             layer_index, "krita_layer_path", node.get("path", "")
    #         )

    #     self.ucupaint_importer.set_layer_metadata(
    #         layer_index, "direct_reference_id", reference_id
    #     )

    #     print(f"💾 メタデータ埋め込み完了: インデックス {layer_index}")
    #     print(f"   参照ID: {reference_id[:8]}...")
    #     if krita_layer:
    #         print(f"   KritaID: {krita_layer.layer_id[:8]}...")

    #     return reference_id

    # def get_layer_krita_metadata(self, layer_index: int):
    #     """UCUPaintレイヤーからKritaメタデータを取得

    #     Args:
    #         layer_index: UCUPaintレイヤーのインデックス

    #     Returns:
    #         dict: メタデータの辞書
    #     """
    #     metadata = {}
    #     metadata["krita_layer_id"] = self.ucupaint_importer.get_layer_metadata(
    #         layer_index, "krita_layer_id", ""
    #     )
    #     metadata["krita_layer_path"] = self.ucupaint_importer.get_layer_metadata(
    #         layer_index, "krita_layer_path", ""
    #     )
    #     metadata["direct_reference_id"] = self.ucupaint_importer.get_layer_metadata(
    #         layer_index, "direct_reference_id", ""
    #     )
    #     return metadata

    # def find_layer_by_krita_id(self, krita_layer_id: str) -> int:
    #     """KritaレイヤーIDでUCUPaintレイヤーを検索

    #     Args:
    #         krita_layer_id: 検索するKritaレイヤーID

    #     Returns:
    #         int: レイヤーインデックス、見つからない場合は-1
    #     """
    #     return self.ucupaint_importer.find_layer_by_metadata(
    #         "krita_layer_id", krita_layer_id
    #     )

    # def _find_layer_by_reference_id(self, reference_id: str) -> int:
    #     """参照IDでUCUPaintレイヤーのインデックスを検索

    #     Args:
    #         reference_id: 検索する参照ID

    #     Returns:
    #         int: レイヤーインデックス、見つからない場合は-1
    #     """
    #     print(f"      🔍 参照ID検索: {reference_id[:8]}...")
    #     layer_index = self.ucupaint_importer.find_layer_by_metadata(
    #         "direct_reference_id", reference_id
    #     )

    #     if layer_index >= 0:
    #         print(f"         ✅ マッチ: インデックス {layer_index}")
    #     else:
    #         print(f"         ❌ 参照ID {reference_id[:8]}...が見つかりません")

    #     return layer_index

    def _create_group_layer(self, layer_name):
        """Group Layerを作成（UCUPaint自然仕様使用）"""
        return self.ucupaint_importer.add_layer(
            name=layer_name,
            layer_type="GROUP",
        )

    def _create_paint_layer(
        self, context: bpy.types.Context, image: bpy.types.Image, layer_name: str
    ):
        """Paint Layerを作成（UCUPaint自然仕様使用）"""
        # 画像ファイルから直接レイヤー作成
        image_path = self._get_layer_image_path(context, layer_item)
        if not image_path:
            print(f"⚠️ 画像パス取得失敗: '{layer_name}' - 空のレイヤーを作成します")
            # 画像なしでレイヤーを作成（UCUPaintがアクティブレイヤーに基づいて自動配置）
            layer_index = self.ucupaint_importer.add_layer(
                name=layer_name, layer_type="IMAGE", blend_mode="MIX"
            )
        else:
            # ファイルから画像レイヤーを作成
            layer_index = self.ucupaint_importer.add_layer(
                name=layer_name, source="file", source_data=image_path, blend_mode="MIX"
            )

            if layer_index == None:
                raise RuntimeError(f"レイヤー '{layer_name}' の作成に失敗しました")

            # 作成されたレイヤーの画像にKritaレイヤーIDを設定（統一インターフェイス使用）
            image = self.ucupaint_importer.get_layer_image(layer_index)
            if image:
                image["krita_layer_id"] = layer_item.layer_id
                image["krita_layer_path"] = layer_item.layer_name
            else:
                raise RuntimeError(f"レイヤー '{layer_name}' の画像が見つかりません")

        return layer_index

    # def _get_layer_image_path(
    #     self, context: bpy.types.Context, layer_item: ExternalLayerItem
    # ):
    #     """Kritaからレイヤー画像のファイルパスを取得"""
    #     try:
    #         client = get_client(context)
    #         if not client.connect():
    #             print(f"❌ Kritaサーバー接続失敗")
    #             raise RuntimeError("Kritaサーバーに接続できません")

    #         try:
    #             # Kritaにレイヤー画像をエクスポートしてもらい、ファイルパスを取得
    #             image_path = client.get_layer_image(layer_item.layer_id)
    #             return image_path
    #         finally:
    #             client.disconnect()

    #     except Exception as e:
    #         error_msg = str(e)
    #         print(f"❌ レイヤー画像取得エラー: {error_msg}")

    #         # "Layer has no bounds" エラーの場合は特別な処理
    #         if "Layer has no bounds" in error_msg:
    #             print(
    #                 f"⚠️  レイヤー '{layer_item.layer_name}' は空のレイヤーです（描画内容なし）"
    #             )
    #             self.report(
    #                 {"INFO"},
    #                 f"レイヤー '{layer_item.layer_name}' は空のため、スキップしました",
    #             )

    #         return None


# class KritaExportHelper:
#     """Krita送信の共通処理を提供するヘルパークラス"""

#     @staticmethod
#     def export_image_to_krita(client, image, layer_name: str, krita_layer_id: str):
#         """単一画像をKritaに送信"""
#         try:
#             print(
#                 f"📤 Kritaに画像送信中: '{layer_name}' -> レイヤーID {krita_layer_id}"
#             )

#             # 画像を一時ファイルとして保存
#             temp_path = KritaExportHelper.save_image_to_temp(image)
#             if not temp_path:
#                 return False

#             try:
#                 # Krita側のレイヤーに画像を更新
#                 result = client.set_layer_image(krita_layer_id, temp_path)

#                 if result:
#                     print(f"✅ Krita更新成功: '{layer_name}' (ID: {krita_layer_id})")
#                     return True
#                 else:
#                     print(f"❌ Krita更新失敗: '{layer_name}' (ID: {krita_layer_id})")
#                     return False

#             finally:
#                 # 一時ファイルを削除
#                 try:
#                     os.remove(temp_path)
#                 except:
#                     pass

#         except Exception as e:
#             print(f"❌ 画像送信エラー: '{layer_name}' - {str(e)}")
#             return False

#     @staticmethod
#     def save_image_to_temp(image):
#         """画像を一時ファイルとして保存"""
#         try:
#             # 一時ディレクトリに保存
#             temp_dir = tempfile.gettempdir()
#             safe_name = "".join(
#                 c for c in image.name if c.isalnum() or c in (" ", "_", "-")
#             ).rstrip()
#             temp_filename = f"blender_export_{safe_name}_{hash(image.name) % 10000}.png"
#             temp_path = os.path.join(temp_dir, temp_filename)

#             # Blenderの画像保存
#             image.save_render(temp_path)

#             if os.path.exists(temp_path):
#                 print(f"💾 一時ファイル保存成功: {temp_path}")
#                 return temp_path
#             else:
#                 print(f"❌ 一時ファイル保存失敗: {temp_path}")
#                 return None

#         except Exception as e:
#             print(f"❌ 一時ファイル保存エラー: {str(e)}")
#             return None


# class KRITA_OT_export_active_layer(Operator):
#     """アクティブなucupaintレイヤーの画像をKritaに送信"""

#     bl_idname = "krita.export_active_layer"
#     bl_label = "Export Active Layer to Krita"
#     bl_options = {"REGISTER", "UNDO"}

#     def execute(self, context):
#         print(f"🚀 アクティブレイヤーをKritaに送信開始")

#         try:
#             ucupaint_importer = get_ucupaint_importer()

#             # アクティブレイヤーの画像を取得
#             active_layer_image = ucupaint_importer.get_active_layer_image()

#             if not active_layer_image:
#                 self.report(
#                     {"WARNING"}, "アクティブなレイヤーまたは画像が見つかりません"
#                 )
#                 return {"CANCELLED"}

#             layer_index, layer_name, image = active_layer_image

#             # KritaレイヤーIDが設定されているかチェック
#             krita_layer_id = (
#                 image.get("krita_layer_id") if hasattr(image, "get") else None
#             )

#             if not krita_layer_id:
#                 self.report(
#                     {"WARNING"},
#                     f"レイヤー '{layer_name}' にKritaレイヤーIDが設定されていません",
#                 )
#                 return {"CANCELLED"}

#             # Kritaサーバーに接続
#             client = get_client(context)
#             if not client.connect():
#                 self.report({"ERROR"}, "Kritaサーバーに接続できませんでした")
#                 return {"CANCELLED"}

#             try:
#                 if KritaExportHelper.export_image_to_krita(
#                     client, image, layer_name, krita_layer_id
#                 ):
#                     self.report(
#                         {"INFO"}, f"レイヤー '{layer_name}' をKritaに送信しました"
#                     )
#                     return {"FINISHED"}
#                 else:
#                     self.report(
#                         {"ERROR"}, f"レイヤー '{layer_name}' の送信に失敗しました"
#                     )
#                     return {"CANCELLED"}

#             finally:
#                 client.disconnect()

#         except Exception as e:
#             print(f"❌ アクティブレイヤー送信エラー: {str(e)}")
#             self.report({"ERROR"}, f"送信処理エラー: {str(e)}")
#             return {"CANCELLED"}


# class KRITA_OT_export_active_group(Operator):
#     """ucupaintのimage layerの画像をKritaに送信"""

#     bl_idname = "krita.export_active_group"
#     bl_label = "Export UCUPaint Images to Krita"
#     bl_options = {"REGISTER", "UNDO"}

#     def execute(self, context):
#         props = context.scene.layer_transfer_props

#         print(f"🚀 UCUPaintの画像をKritaに送信開始")

#         try:
#             # ucupaint_importerを取得
#             ucupaint_importer = get_ucupaint_importer()

#             # UCUPaintの全image layerから画像を収集
#             ucupaint_images = ucupaint_importer.collect_all_layer_images()

#             if not ucupaint_images:
#                 self.report({"WARNING"}, "UCUPaintに画像レイヤーが見つかりません")
#                 return {"CANCELLED"}

#             print(f"📋 送信対象画像数: {len(ucupaint_images)}")

#             # Kritaサーバーに接続
#             client = get_client(context)
#             if not client.connect():
#                 self.report({"ERROR"}, "Kritaサーバーに接続できませんでした")
#                 return {"CANCELLED"}

#             try:
#                 success_count = 0
#                 fail_count = 0
#                 skip_count = 0

#                 for layer_index, layer_name, image in ucupaint_images:
#                     # KritaレイヤーIDが設定されているかチェック
#                     krita_layer_id = (
#                         image.get("krita_layer_id") if hasattr(image, "get") else None
#                     )

#                     if not krita_layer_id:
#                         skip_count += 1
#                         print(f"⏭️ スキップ: '{layer_name}' - KritaレイヤーIDが未設定")
#                         continue

#                     try:
#                         if KritaExportHelper.export_image_to_krita(
#                             client, image, layer_name, krita_layer_id
#                         ):
#                             success_count += 1
#                             print(f"✅ 送信成功: '{layer_name}'")
#                         else:
#                             fail_count += 1
#                             print(f"❌ 送信失敗: '{layer_name}'")
#                     except Exception as e:
#                         fail_count += 1
#                         print(f"❌ 送信エラー: '{layer_name}' - {str(e)}")

#                 # 結果レポート
#                 if success_count > 0:
#                     self.report(
#                         {"INFO"},
#                         f"画像送信完了: 成功 {success_count}件, 失敗 {fail_count}件, スキップ {skip_count}件",
#                     )
#                 elif skip_count > 0:
#                     self.report(
#                         {"WARNING"},
#                         f"Krita連携画像が見つかりません (スキップ {skip_count}件)",
#                     )
#                 else:
#                     self.report(
#                         {"WARNING"},
#                         f"すべての画像送信に失敗しました (失敗 {fail_count}件)",
#                     )

#                 return {"FINISHED"}

#             finally:
#                 client.disconnect()

#         except Exception as e:
#             print(f"❌ 画像送信エラー: {str(e)}")
#             self.report({"ERROR"}, f"送信処理エラー: {str(e)}")
#             return {"CANCELLED"}


# エクスポート用のクラスリスト
ucupaint_operation_classes = [
    KRITA_OT_import_group_layers,
    # KRITA_OT_export_active_layer,
    # KRITA_OT_export_active_group,
]
