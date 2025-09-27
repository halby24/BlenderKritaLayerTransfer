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
        
        # モード切り替えタブ
        row = col.row(align=True)
        row.prop(props, "ui_mode", expand=True)
        
        col.separator()
        
        # Load Layers from Kritaボタン（両モード共通）
        col.operator("krita.refresh_layers", text="Load Layers from Krita", icon='IMPORT')
        
        col.separator()
        
        # Simple Modeの内容
        if props.ui_mode == 'SIMPLE':
            # Simple Modeの追加機能をここに配置可能
            pass
        
        # Ucupaint Modeの内容
        elif props.ui_mode == 'UCUPAINT':
            # アクティブグループ状態表示
            if props.active_group_id:
                active_box = col.box()
                active_box.label(text="Active Group:", icon='GROUP')
                
                group_row = active_box.row()
                group_row.label(text=f"Name: {props.active_group_name}")
                
                # アクティブグループの画像数表示
                active_images_count = self._count_active_group_images(props.active_group_id, props.active_group_path)
                count_row = active_box.row()
                count_row.label(text=f"Images: {active_images_count}")
                
                # エクスポートボタン
                if active_images_count > 0:
                    export_row = active_box.row(align=True)
                    export_row.operator("krita.export_active_group", text="Export to Krita", icon='EXPORT')
            
            # Ucupaintモードの機能をここに追加
            ucupaint_box = col.box()
            ucupaint_box.label(text="Ucupaint Features:", icon='BRUSH_DATA')
            
            # ブラシ設定
            brush_row = ucupaint_box.row(align=True)
            brush_row.label(text="Brush Settings:")
            brush_row.operator("krita.refresh_layers", text="Sync Brushes", icon='BRUSH_DATA')
            
            # レイヤー操作
            layer_row = ucupaint_box.row(align=True)
            layer_row.label(text="Layer Tools:")
            layer_row.operator("krita.refresh_layers", text="Auto Layer", icon='AUTO')
            
            # ペイントモード
            paint_row = ucupaint_box.row(align=True)
            paint_row.label(text="Paint Mode:")
            paint_row.operator("krita.refresh_layers", text="Start Painting", icon='BRUSH_DATA')
            
            # ユーティリティ機能
            col.separator()
            utility_box = col.box()
            utility_box.label(text="Utilities:", icon='TOOL_SETTINGS')
            
            # 自動クリーンアップ設定
            auto_cleanup_row = utility_box.row()
            auto_cleanup_row.prop(props, "auto_cleanup_on_group_change", text="Auto Cleanup on Group Change")
            
            # クリーンアップボタン
            cleanup_row = utility_box.row(align=True)
            cleanup_row.operator("krita.cleanup_ucupaint_layers", text="Cleanup All Layers", icon='TRASH')
            
            # デバッグボタン
            debug_row = utility_box.row(align=True)
            debug_row.operator("krita.debug_ucupaint_structure", text="Debug Ucupaint Structure", icon='CONSOLE')
    
    def _count_active_group_images(self, active_group_id, active_group_path):
        """アクティブグループに属する画像数をカウント"""
        count = 0
        for image in bpy.data.images:
            if hasattr(image, 'get') and image.get('krita_layer_id'):
                krita_layer_path = image.get('krita_layer_path', '')
                if active_group_path and krita_layer_path.startswith(active_group_path + '/'):
                    count += 1
        return count


class VIEW3D_PT_krita_group_layers(Panel):
    """Kritaグループレイヤー一覧パネル"""
    bl_label = "Krita Group Layers"
    bl_idname = "VIEW3D_PT_krita_group_layers"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Krita Transfer"
    bl_parent_id = "VIEW3D_PT_krita_transfer"
    
    @classmethod
    def poll(cls, context):
        """Ucupaint Modeのときだけパネルを表示"""
        props = context.scene.krita_transfer_props
        return props.ui_mode == 'UCUPAINT'

    def draw(self, context):
        layout = self.layout
        props = context.scene.krita_transfer_props

        # グループレイヤーのみをフィルタリング
        group_layers = [layer for layer in props.krita_layers if layer.layer_type == 'grouplayer']

        if len(group_layers) == 0:
            layout.label(text="グループレイヤーがありません", icon='INFO')
            layout.label(text="「Load Layers from Krita」で読み込んでください")
            return

        # グループレイヤー一覧
        box = layout.box()
        box.label(text=f"Group Layers ({len(group_layers)}):", icon='GROUP')

        for i, layer in enumerate(props.krita_layers):
            # グループレイヤーのみ表示
            if layer.layer_type != 'grouplayer':
                continue
                
            row = box.row(align=True)
            
            # 選択状態の背景色
            if props.selected_layer_index == i:
                row.alert = True
            
            # レイヤー選択ボタン
            select_op = row.operator("krita.select_layer", text="", icon='RADIOBUT_ON' if props.selected_layer_index == i else 'RADIOBUT_OFF')
            select_op.layer_index = i
            
            # 階層レベルに応じたインデント
            for _ in range(layer.depth):
                row.label(text="", icon='BLANK1')
            
            # グループアイコン
            row.label(text="", icon='OUTLINER_OB_GROUP_INSTANCE')
            
            # グループ名（フルパスから最後の要素のみ）
            layer_display_name = layer.layer_name.split('/')[-1] if '/' in layer.layer_name else layer.layer_name
            row.label(text=layer_display_name)
            
            # 子要素数を表示（オプション）
            child_count = sum(1 for l in props.krita_layers if l.layer_name.startswith(layer.layer_name + '/'))
            if child_count > 0:
                row.label(text=f"({child_count})")
        
        # 選択されたグループレイヤーの情報表示
        if props.selected_layer_index >= 0 and props.selected_layer_index < len(props.krita_layers):
            selected_layer = props.krita_layers[props.selected_layer_index]
            if selected_layer.layer_type == 'grouplayer':
                # 選択されたグループレイヤーの情報ボックス
                info_box = layout.box()
                info_box.label(text="Selected Group:", icon='GROUP')
                
                info_row = info_box.row()
                info_row.label(text=f"Name: {selected_layer.layer_name}")
                
                id_row = info_box.row()
                id_row.label(text=f"ID: {selected_layer.layer_id}")
                
                # グループ操作ボタン
                action_row = info_box.row(align=True)
                action_row.operator("krita.import_group_layers", text="Import Layers", icon='IMPORT')
                action_row.operator("krita.refresh_layers", text="Refresh", icon='FILE_REFRESH')
                
                # エクスポートボタン（アクティブグループがある場合）
                props = context.scene.krita_transfer_props
                if props.active_group_id:
                    export_row = info_box.row(align=True)
                    export_row.operator("krita.export_active_group", text="Export to Krita", icon='EXPORT')


class VIEW3D_PT_krita_layers(Panel):
    """Kritaレイヤー一覧パネル"""
    bl_label = "Krita Simple Layers"
    bl_idname = "VIEW3D_PT_krita_layers"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Krita Transfer"
    bl_parent_id = "VIEW3D_PT_krita_transfer"
    
    @classmethod
    def poll(cls, context):
        """Simple Modeのときだけパネルを表示"""
        props = context.scene.krita_transfer_props
        return props.ui_mode == 'SIMPLE'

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
    VIEW3D_PT_krita_group_layers,
]