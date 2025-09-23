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
from bpy.types import Panel


class VIEW3D_PT_krita_transfer(Panel):
    """サイドバーパネル"""
    bl_label = "Krita Layer Transfer"
    bl_idname = "VIEW3D_PT_krita_transfer"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Krita Transfer"

    def draw(self, context):
        layout = self.layout
        props = context.scene.krita_transfer_props

        # サーバー接続設定
        box = layout.box()
        box.label(text="Krita Server Connection:", icon='NETWORK_DRIVE')
        
        row = box.row(align=True)
        row.prop(props, "xmlrpc_host", text="Host")
        row.prop(props, "xmlrpc_port", text="Port")
        
        row = box.row(align=True)
        row.operator("krita.test_connection", text="Test Connection", icon='LINKED')
        row.operator("krita.refresh_layers", text="", icon='FILE_REFRESH')

        # 画像保存ディレクトリ設定
        image_box = layout.box()
        image_box.label(text="Image Export Settings:", icon='FILE_FOLDER')
        
        image_box.prop(props, "image_directory", text="Export Directory")

        layout.separator()

        # 操作ボタン
        col = layout.column(align=True)
        col.label(text="Layer Operations:")
        
        # Kritaからレイヤー読み込み
        col.operator("krita.refresh_layers", text="Load Layers from Krita", icon='IMPORT')


class VIEW3D_PT_krita_layers(Panel):
    """Kritaレイヤー一覧パネル"""
    bl_label = "Krita Layers"
    bl_idname = "VIEW3D_PT_krita_layers"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Krita Transfer"
    bl_parent_id = "VIEW3D_PT_krita_transfer"

    def draw(self, context):
        layout = self.layout
        props = context.scene.krita_transfer_props

        if len(props.krita_layers) == 0:
            layout.label(text="レイヤーがありません", icon='INFO')
            layout.label(text="「Load Layers from Krita」で読み込んでください")
            return

        # レイヤー一覧
        box = layout.box()
        box.label(text=f"Layers ({len(props.krita_layers)}):", icon='OUTLINER')

        # Kritaのレイヤー順序に合わせて表示（必要に応じて reversed() を追加/削除）
        for i, layer in enumerate(props.krita_layers):
            row = box.row(align=True)
            
            # 選択状態の背景色
            if props.selected_layer_index == i:
                row.alert = True
            
            # レイヤー選択ボタン
            select_op = row.operator("krita.select_layer", text="", icon='RADIOBUT_ON' if props.selected_layer_index == i else 'RADIOBUT_OFF')
            select_op.layer_index = i
            
            # レイヤータイプアイコン
            type_icon = 'OUTLINER_OB_GROUP_INSTANCE' if layer.layer_type == 'grouplayer' else 'IMAGE_DATA'
            row.label(text="", icon=type_icon)
            
            # レイヤー名のみ表示（階層表示なし）
            layer_display_name = layer.layer_name.split('/')[-1] if '/' in layer.layer_name else layer.layer_name
            row.label(text=layer_display_name)
        
        # 選択されたレイヤーの情報表示
        if props.selected_layer_index >= 0 and props.selected_layer_index < len(props.krita_layers):
            selected_layer = props.krita_layers[props.selected_layer_index]
            
            # 選択されたレイヤーの情報ボックス
            info_box = layout.box()
            info_box.label(text="Selected Layer:", icon='OBJECT_DATA')
            
            info_row = info_box.row()
            info_row.label(text=f"Name: {selected_layer.layer_name}")
            
            id_row = info_box.row()
            id_row.label(text=f"ID: {selected_layer.layer_id}")
            
            detail_row = info_box.row(align=True)
            detail_row.label(text=f"Size: {selected_layer.width}x{selected_layer.height}")
            detail_row.label(text=f"Type: {selected_layer.layer_type}")
            
            # アクションボタン
            action_row = info_box.row(align=True)
            action_row.operator("krita.layer_to_image", text="Krita → Blender", icon='IMPORT')
            action_row.operator("krita.image_to_layer", text="Blender → Krita", icon='EXPORT')
            
            # プレビューボタン
            preview_row = info_box.row(align=True)
            preview_row.operator("krita.preview_image", text="Preview Image", icon='IMAGE_DATA')


# UIクラスのリスト（登録用）
ui_classes = [
    VIEW3D_PT_krita_transfer,
    VIEW3D_PT_krita_layers,
]