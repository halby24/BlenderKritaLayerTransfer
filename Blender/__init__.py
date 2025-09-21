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
from bpy.props import StringProperty, BoolProperty, EnumProperty
from bpy.types import Operator, Panel, PropertyGroup

bl_info = {
    "name": "Blender Krita Layer Transfer",
    "author": "Your Name",
    "version": (1, 0, 0),
    "blender": (4, 5, 0),
    "location": "View3D > Sidebar > Krita Transfer",
    "description": "Transfer layers between Blender and Krita",
    "warning": "",
    "doc_url": "",
    "category": "Import-Export",
}


class KritaTransferProperties(PropertyGroup):
    """プロパティグループ：アドオンの設定を保持"""

    krita_file_path: StringProperty(
        name="Krita File",
        description="Path to the Krita (.kra) file",
        subtype='FILE_PATH',
        default=""
    )

    export_format: EnumProperty(
        name="Export Format",
        description="Format for exporting layers",
        items=[
            ('PNG', "PNG", "Export as PNG format"),
            ('EXR', "EXR", "Export as OpenEXR format"),
            ('TIFF', "TIFF", "Export as TIFF format"),
        ],
        default='PNG'
    )

    auto_update: BoolProperty(
        name="Auto Update",
        description="Automatically update when file changes",
        default=False
    )


class KRITA_OT_import_layers(Operator):
    """Kritaファイルからレイヤーをインポート"""
    bl_idname = "krita.import_layers"
    bl_label = "Import Layers from Krita"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.krita_transfer_props

        if not props.krita_file_path:
            self.report({'ERROR'}, "Kritaファイルのパスを指定してください")
            return {'CANCELLED'}

        # TODO: Kritaファイルからレイヤーをインポートする処理を実装
        self.report({'INFO'}, f"インポート処理を開始: {props.krita_file_path}")

        return {'FINISHED'}


class KRITA_OT_export_layers(Operator):
    """Blenderからレイヤーをエクスポート"""
    bl_idname = "krita.export_layers"
    bl_label = "Export Layers to Krita"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.krita_transfer_props

        # TODO: Blenderのレイヤーをエクスポートする処理を実装
        self.report({'INFO'}, f"エクスポート処理を開始 (形式: {props.export_format})")

        return {'FINISHED'}


class KRITA_OT_sync_layers(Operator):
    """レイヤーを同期"""
    bl_idname = "krita.sync_layers"
    bl_label = "Sync Layers"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        # TODO: 双方向同期処理を実装
        self.report({'INFO'}, "レイヤーの同期を開始")

        return {'FINISHED'}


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

        # ファイルパス設定
        col = layout.column(align=True)
        col.label(text="Krita File:")
        col.prop(props, "krita_file_path", text="")

        # エクスポート設定
        col = layout.column(align=True)
        col.label(text="Export Settings:")
        col.prop(props, "export_format")
        col.prop(props, "auto_update")

        # 操作ボタン
        col = layout.column(align=True)
        col.label(text="Operations:")
        col.operator("krita.import_layers", icon='IMPORT')
        col.operator("krita.export_layers", icon='EXPORT')
        col.separator()
        col.operator("krita.sync_layers", icon='FILE_REFRESH')


# 登録用のクラスリスト
classes = [
    KritaTransferProperties,
    KRITA_OT_import_layers,
    KRITA_OT_export_layers,
    KRITA_OT_sync_layers,
    VIEW3D_PT_krita_transfer,
]


def register():
    """アドオンを登録"""
    for cls in classes:
        bpy.utils.register_class(cls)

    # プロパティグループをシーンに追加
    bpy.types.Scene.krita_transfer_props = bpy.props.PointerProperty(type=KritaTransferProperties)

    print("Blender Krita Layer Transfer: アドオンが有効化されました")


def unregister():
    """アドオンの登録を解除"""
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

    # プロパティグループを削除
    del bpy.types.Scene.krita_transfer_props

    print("Blender Krita Layer Transfer: アドオンが無効化されました")


if __name__ == "__main__":
    register()
