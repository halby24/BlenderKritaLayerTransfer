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
        # シンプルにプロパティベースで接続状態を表示
        if props.is_connected:
            row.operator("krita.disconnect_server", text="Disconnect", icon='UNLINKED')
            row.operator("krita.refresh_layers", text="", icon='FILE_REFRESH')
        else:
            row.operator("krita.connect_server", text="Connect", icon='LINKED')

        # 接続状態表示
        status_row = box.row()
        if props.is_connected:
            status_row.label(text="✓ Connected", icon='CHECKMARK')
        else:
            status_row.label(text="✗ Disconnected", icon='X')

        layout.separator()

        # 操作ボタン
        col = layout.column(align=True)
        col.label(text="Layer Operations:")
        
        # Kritaからレイヤー読み込み
        if props.is_connected:
            col.operator("krita.refresh_layers", text="Load Layers from Krita", icon='IMPORT')
        else:
            load_row = col.row()
            load_row.enabled = False
            load_row.operator("krita.refresh_layers", text="Load Layers from Krita", icon='IMPORT')
        
        col.separator()
        col.label(text="Transfer Operations:")
        col.operator("krita.import_layers", icon='IMPORT')
        col.operator("krita.export_layers", icon='EXPORT')
        col.separator()
        col.operator("krita.sync_layers", icon='FILE_REFRESH')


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

        if not props.is_connected:
            layout.label(text="Kritaサーバーに接続してください", icon='INFO')
            return

        if len(props.krita_layers) == 0:
            layout.label(text="レイヤーがありません", icon='INFO')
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
            
            # 表示/非表示ボタン
            vis_icon = 'HIDE_OFF' if layer.visible else 'HIDE_ON'
            vis_op = row.operator("krita.toggle_layer_visibility", text="", icon=vis_icon)
            vis_op.layer_index = i
            
            
            # レイヤータイプアイコン
            type_icon = 'OUTLINER_OB_GROUP_INSTANCE' if layer.layer_type == 'grouplayer' else 'IMAGE_DATA'
            row.label(text="", icon=type_icon)
            
            # レイヤー名（インデント付き）
            indent = "  " * layer.depth
            row.label(text=f"{indent}{layer.layer_name}")
            
            # 不透明度表示
            row.label(text=f"{layer.opacity}%")
        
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
            
            
            # 不透明度ステータス表示
            opacity_row = info_box.row()
            opacity_row.label(text=f"Opacity: {selected_layer.opacity}%")
            
            # アクションボタン
            action_row = info_box.row(align=True)
            action_row.operator("krita.layer_to_image", text="Convert to Blender Image", icon='IMAGE_DATA')
            action_row.operator("krita.image_to_layer", text="Transfer Image to Krita Layer", icon='EXPORT')


# UIクラスのリスト（登録用）
ui_classes = [
    VIEW3D_PT_krita_transfer,
    VIEW3D_PT_krita_layers,
]