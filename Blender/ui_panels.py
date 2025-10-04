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

from bpy.types import Panel, Context
import importlib.util


class VIEW3D_PT_ucupaint_error(Panel):
    """ucupaintがない場合のエラーパネル"""

    bl_label = "Krita Layer Transfer"
    bl_idname = "VIEW3D_PT_ucupaint_error"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Krita Transfer"

    @classmethod
    def poll(cls, context: Context):
        """ucupaintが利用できない場合のみ表示"""
        exist_ucupaint = importlib.util.find_spec("bl_ext.blender_org.ucupaint")
        return exist_ucupaint is None

    def draw(self, context: Context):
        layout = self.layout

        # エラーメッセージ
        box = layout.box()
        box.alert = True
        box.label(text="⚠ UCUPaint is Required", icon="ERROR")

        col = box.column(align=True)
        col.label(text="This addon requires UCUPaint to function.")
        col.label(text="Please install UCUPaint from:")
        col.label(text="Extensions > Get Extensions > UCUPaint")

        # インストール手順
        help_box = layout.box()
        help_box.label(text="Installation Steps:", icon="INFO")
        col = help_box.column(align=True)
        col.label(text="1. Go to Edit > Preferences > Get Extensions")
        col.label(text="2. Search for 'UCUPaint'")
        col.label(text="3. Install UCUPaint")
        col.label(text="4. Restart Blender")


class VIEW3D_PT_krita_transfer(Panel):
    """サイドバーパネル"""

    bl_label = "Krita Layer Transfer"
    bl_idname = "VIEW3D_PT_krita_transfer"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Krita Transfer"

    @classmethod
    def poll(cls, contex: Context):
        """ucupaintが利用可能な場合のみ表示"""
        exist_ucupaint = importlib.util.find_spec("bl_ext.blender_org.ucupaint")
        return exist_ucupaint is not None

    def draw(self, context: Context):
        layout = self.layout
        props = context.scene.layer_transfer_props

        # サーバー接続設定
        box = layout.box()
        box.label(text="Krita Server Connection:", icon="NETWORK_DRIVE")

        row = box.row(align=True)
        row.prop(props, "rpc.host", text="Host")
        row.prop(props, "rpc.port", text="Port")

        # サーバー起動・停止ボタン
        server_row = box.row(align=True)
        server_row.scale_y = 1.5
        server_row.operator("bklt.start_server", text="Start Server", icon="PLAY")
        server_row.operator("bklt.stop_server", text="Stop Server", icon="PAUSE")

        # 画像保存ディレクトリ設定
        image_box = layout.box()
        image_box.label(text="Image Export Settings:", icon="FILE_FOLDER")

        image_box.prop(props, "image_directory", text="Export Directory")




# class VIEW3D_PT_krita_group_layers(Panel):
#     """Kritaグループレイヤー一覧パネル"""

#     bl_label = "Krita Group Layers"
#     bl_idname = "VIEW3D_PT_krita_group_layers"
#     bl_space_type = "VIEW_3D"
#     bl_region_type = "UI"
#     bl_category = "Krita Transfer"
#     bl_parent_id = "VIEW3D_PT_krita_transfer"

#     @classmethod
#     def poll(cls, context):
#         """Ucupaint Modeのときだけパネルを表示"""
#         props = context.scene.layer_transfer_props
#         return props.ui_mode == "UCUPAINT"

#     def draw(self, context):
#         layout = self.layout
#         props = context.scene.layer_transfer_props

#         # グループレイヤーのみをフィルタリング
#         group_layers = [
#             layer for layer in props.krita_layers if layer.layer_type == "grouplayer"
#         ]

#         if len(group_layers) == 0:
#             layout.label(text="グループレイヤーがありません", icon="INFO")
#             layout.label(text="「Load Layers from Krita」で読み込んでください")
#             return

#         # グループレイヤー一覧
#         box = layout.box()
#         box.label(text=f"Group Layers ({len(group_layers)}):", icon="GROUP")

#         for i, layer in enumerate(props.krita_layers):
#             # グループレイヤーのみ表示
#             if layer.layer_type != "grouplayer":
#                 continue

#             row = box.row(align=True)

#             # 選択状態の背景色
#             if props.selected_layer_index == i:
#                 row.alert = True

#             # レイヤー選択ボタン
#             select_op = row.operator(
#                 "krita.select_layer",
#                 text="",
#                 icon=(
#                     "RADIOBUT_ON" if props.selected_layer_index == i else "RADIOBUT_OFF"
#                 ),
#             )
#             select_op.layer_index = i

#             # 階層レベルに応じたインデント
#             for _ in range(layer.depth):
#                 row.label(text="", icon="BLANK1")

#             # グループアイコン
#             row.label(text="", icon="OUTLINER_OB_GROUP_INSTANCE")

#             # グループ名（フルパスから最後の要素のみ）
#             layer_display_name = layer.layer_name
#             row.label(text=layer_display_name)

#             # 子要素数を表示（オプション）
#             child_count = sum(
#                 1
#                 for l in props.krita_layers
#                 if l.layer_name.startswith(layer.layer_name + "/")
#             )
#             if child_count > 0:
#                 row.label(text=f"({child_count})")

#         # 選択されたグループレイヤーの情報表示
#         if props.selected_layer_index >= 0 and props.selected_layer_index < len(
#             props.krita_layers
#         ):
#             selected_layer = props.krita_layers[props.selected_layer_index]
#             if selected_layer.layer_type == "grouplayer":
#                 # 選択されたグループレイヤーの情報ボックス
#                 info_box = layout.box()
#                 info_box.label(text="Selected Group:", icon="GROUP")

#                 info_row = info_box.row()
#                 info_row.label(text=f"Name: {selected_layer.layer_name}")

#                 id_row = info_box.row()
#                 id_row.label(text=f"ID: {selected_layer.layer_id}")

#                 # グループ操作ボタン
#                 action_row = info_box.row(align=True)
#                 action_row.operator(
#                     "krita.import_group_layers", text="Import Layers", icon="IMPORT"
#                 )
#                 action_row.operator(
#                     "krita.refresh_layers", text="Refresh", icon="FILE_REFRESH"
#                 )

#                 # エクスポートボタン（アクティブグループがある場合）
#                 props = context.scene.layer_transfer_props
#                 if props.active_group_id:
#                     export_row = info_box.row(align=True)
#                     export_row.operator(
#                         "krita.export_active_group",
#                         text="Transfer all layers to Krita",
#                         icon="EXPORT",
#                     )

#                     # アクティブレイヤー単独送信ボタン
#                     active_layer_row = info_box.row(align=True)
#                     active_layer_row.operator(
#                         "krita.export_active_layer",
#                         text="Transfer layer to Krita",
#                         icon="MATERIAL",
#                     )


# class VIEW3D_PT_krita_layers(Panel):
#     """Kritaレイヤー一覧パネル"""

#     bl_label = "Krita Simple Layers"
#     bl_idname = "VIEW3D_PT_krita_layers"
#     bl_space_type = "VIEW_3D"
#     bl_region_type = "UI"
#     bl_category = "Krita Transfer"
#     bl_parent_id = "VIEW3D_PT_krita_transfer"

#     @classmethod
#     def poll(cls, context):
#         """Simple Modeのときだけパネルを表示"""
#         props = context.scene.layer_transfer_props
#         return props.ui_mode == "SIMPLE"

#     def draw(self, context):
#         layout = self.layout
#         props = context.scene.layer_transfer_props

#         if len(props.krita_layers) == 0:
#             layout.label(text="レイヤーがありません", icon="INFO")
#             layout.label(text="「Load Layers from Krita」で読み込んでください")
#             return

#         # レイヤー一覧
#         box = layout.box()
#         box.label(text=f"Layers ({len(props.krita_layers)}):", icon="OUTLINER")

#         # Kritaのレイヤー順序に合わせて表示（必要に応じて reversed() を追加/削除）
#         for i, layer in enumerate(props.krita_layers):
#             row = box.row(align=True)

#             # 選択状態の背景色
#             if props.selected_layer_index == i:
#                 row.alert = True

#             # レイヤー選択ボタン
#             select_op = row.operator(
#                 "krita.select_layer",
#                 text="",
#                 icon=(
#                     "RADIOBUT_ON" if props.selected_layer_index == i else "RADIOBUT_OFF"
#                 ),
#             )
#             select_op.layer_index = i

#             # レイヤータイプアイコン
#             type_icon = (
#                 "OUTLINER_OB_GROUP_INSTANCE"
#                 if layer.layer_type == "grouplayer"
#                 else "IMAGE_DATA"
#             )
#             row.label(text="", icon=type_icon)

#             # レイヤー名のみ表示（階層表示なし）
#             layer_display_name = (
#                 layer.layer_name.split("/")[-1]
#                 if "/" in layer.layer_name
#                 else layer.layer_name
#             )
#             row.label(text=layer_display_name)

#         # 選択されたレイヤーの情報表示
#         if props.selected_layer_index >= 0 and props.selected_layer_index < len(
#             props.krita_layers
#         ):
#             selected_layer = props.krita_layers[props.selected_layer_index]

#             # 選択されたレイヤーの情報ボックス
#             info_box = layout.box()
#             info_box.label(text="Selected Layer:", icon="OBJECT_DATA")

#             info_row = info_box.row()
#             info_row.label(text=f"Name: {selected_layer.layer_name}")

#             id_row = info_box.row()
#             id_row.label(text=f"ID: {selected_layer.layer_id}")

#             detail_row = info_box.row(align=True)
#             detail_row.label(
#                 text=f"Size: {selected_layer.width}x{selected_layer.height}"
#             )
#             detail_row.label(text=f"Type: {selected_layer.layer_type}")

#             # アクションボタン
#             action_row = info_box.row(align=True)
#             action_row.operator(
#                 "krita.layer_to_image", text="Krita → Blender", icon="IMPORT"
#             )
#             action_row.operator(
#                 "krita.image_to_layer", text="Blender → Krita", icon="EXPORT"
#             )

#             # プレビューボタン
#             preview_row = info_box.row(align=True)
#             preview_row.operator(
#                 "krita.preview_image", text="Preview Image", icon="IMAGE_DATA"
#             )


# UIクラスのリスト（登録用）
ui_classes = [
    VIEW3D_PT_ucupaint_error,
    VIEW3D_PT_krita_transfer,
]
