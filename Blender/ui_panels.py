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
        row.prop(props.rpc, "host", text="Host")
        row.prop(props.rpc, "port", text="Port")

        # サーバー状態表示
        from . import rpc_server

        status_row = box.row()
        if rpc_server.is_server_running():
            status_row.label(text="Status: Running", icon="CHECKMARK")
        else:
            status_row.label(text="Status: Stopped", icon="X")

        # サーバー起動・停止ボタン
        server_row = box.row(align=True)
        server_row.scale_y = 1.5

        if not rpc_server.is_server_running():
            server_row.operator("bklt.start_server", text="Start Server", icon="PLAY")
        else:
            server_row.operator("bklt.stop_server", text="Stop Server", icon="PAUSE")

        # 画像保存ディレクトリ設定
        image_box = layout.box()
        image_box.label(text="Image Export Settings:", icon="FILE_FOLDER")

        # ディレクトリパス表示（編集不可）
        dir_row = image_box.row()
        dir_row.label(text="Export Directory:")
        if props.image_directory:
            dir_row.label(text=props.image_directory)
        else:
            dir_row.label(text="(Not Set)")


# UIクラスのリスト（登録用）
ui_classes = [
    VIEW3D_PT_ucupaint_error,
    VIEW3D_PT_krita_transfer,
]
