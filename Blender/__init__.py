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
from bpy.props import StringProperty, BoolProperty, EnumProperty, CollectionProperty, IntProperty
from bpy.types import Operator, PropertyGroup, AddonPreferences
from .krita_xmlrpc_client import KritaXMLRPCClient, KritaServerError, KritaConnectionError
from .ui_panels import ui_classes
from .layer_operators import layer_operator_classes
from . import external_addon_utils
import threading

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


class KritaTransferPreferences(AddonPreferences):
    """アドオンのPreferences設定"""
    bl_idname = __name__
    
    debug_mode: BoolProperty(
        name="Debug Mode",
        description="デバッグ情報を表示（接続時の詳細な時間計測など）",
        default=False
    )
    
    def draw(self, context):
        layout = self.layout
        layout.prop(self, "debug_mode")
        
        if self.debug_mode:
            layout.label(text="デバッグモード有効: 詳細な接続情報が表示されます", icon='INFO')


class KritaLayerItem(PropertyGroup):
    """Kritaレイヤー情報を保持するプロパティ"""
    layer_id: StringProperty(name="Layer ID", default="")
    layer_name: StringProperty(name="Layer Name", default="")
    visible: BoolProperty(name="Visible", default=True)
    opacity: IntProperty(name="Opacity", default=100, min=0, max=100)
    width: IntProperty(name="Width", default=0)
    height: IntProperty(name="Height", default=0)
    blend_mode: StringProperty(name="Blend Mode", default="normal")
    
    # 新しいフィールド
    layer_type: StringProperty(name="Layer Type", default="paintlayer")
    depth: IntProperty(name="Depth", default=0, min=0)
    locked: BoolProperty(name="Locked", default=False)
    pinned: BoolProperty(name="Pinned", default=False)
    x: IntProperty(name="X Position", default=0)
    y: IntProperty(name="Y Position", default=0)
    color_label: IntProperty(name="Color Label", default=0, min=0, max=255)
    position_in_parent: IntProperty(name="Position in Parent", default=0)
    has_mask: BoolProperty(name="Has Mask", default=False)


class KritaTransferProperties(PropertyGroup):
    """プロパティグループ：アドオンの設定を保持"""

    # XMLRPCサーバー設定
    xmlrpc_host: StringProperty(
        name="Host",
        description="Krita XMLRPC server host",
        default="localhost"
    )

    xmlrpc_port: IntProperty(
        name="Port",
        description="Krita XMLRPC server port",
        default=9001,
        min=1024,
        max=65535
    )

    # 画像保存ディレクトリ設定
    image_directory: StringProperty(
        name="Image Directory",
        description="Kritaから画像を書き出すディレクトリパス",
        default="",
        subtype='DIR_PATH'
    )

    # Kritaレイヤー一覧
    krita_layers: CollectionProperty(type=KritaLayerItem)
    selected_layer_index: IntProperty(default=-1)
    
    # UIモード切り替え
    ui_mode: EnumProperty(
        name="UI Mode",
        description="UIモードの選択",
        items=[
            ('SIMPLE', "Simple Mode", "シンプルモード"),
            ('UCUPAINT', "Ucupaint Mode", "Ucupaintモード")
        ],
        default='SIMPLE'
    )
    
    # アクティブグループ管理
    active_group_id: StringProperty(
        name="Active Group ID",
        description="最後にインポートしたアクティブグループのレイヤーID",
        default=""
    )
    
    active_group_name: StringProperty(
        name="Active Group Name",
        description="最後にインポートしたアクティブグループ名",
        default=""
    )
    
    active_group_path: StringProperty(
        name="Active Group Path",
        description="最後にインポートしたアクティブグループの階層パス",
        default=""
    )
    
    # 自動クリーンアップ設定
    auto_cleanup_on_group_change: BoolProperty(
        name="Auto Cleanup on Group Change",
        description="グループ切り替え時に既存のucupaintレイヤーを自動クリーンアップ",
        default=True
    )



def create_client(host: str, port: int) -> KritaXMLRPCClient:
    """一時的なKritaクライアントを作成"""
    return KritaXMLRPCClient(host=host, port=port)


def test_connection(host: str, port: int) -> tuple[bool, str, list]:
    """
    Kritaサーバーへの接続テスト
    
    Returns:
        tuple[bool, str, list]: (成功フラグ, メッセージ, デバッグ情報リスト)
    """
    import time
    start_time = time.time()
    debug_info = []
    
    try:
        debug_info.append(f"[接続テスト開始] {host}:{port}への接続を確認...")
        
        # クライアント作成
        client_start = time.time()
        client = create_client(host=host, port=port)
        client_end = time.time()
        debug_info.append(f"  - クライアント作成: {client_end - client_start:.3f}秒")
        
        # 接続テスト
        connect_start = time.time()
        client_debug = []
        if client.connect(client_debug):
            connect_end = time.time()
            debug_info.extend(client_debug)
            debug_info.append(f"  - 接続テスト: {connect_end - connect_start:.3f}秒")
            
            # 接続後すぐに切断
            client.disconnect()
            
            total_time = time.time() - start_time
            debug_info.append(f"[接続テスト完了] 合計時間: {total_time:.3f}秒")
            return True, f"Kritaサーバーに接続できました ({host}:{port})", debug_info
        else:
            debug_info.extend(client_debug)
            total_time = time.time() - start_time
            debug_info.append(f"[接続テスト失敗] 合計時間: {total_time:.3f}秒")
            return False, "Kritaサーバーに接続できませんでした", debug_info
    except KritaConnectionError as e:
        total_time = time.time() - start_time
        debug_info.append(f"[接続エラー] 合計時間: {total_time:.3f}秒 - {str(e)}")
        return False, f"接続エラー: {str(e)}", debug_info
    except Exception as e:
        total_time = time.time() - start_time
        debug_info.append(f"[予期しないエラー] 合計時間: {total_time:.3f}秒 - {str(e)}")
        return False, f"予期しないエラー: {str(e)}", debug_info


def get_debug_mode(context) -> bool:
    """デバッグモードの状態を取得するヘルパー関数"""
    try:
        preferences = context.preferences.addons[__name__].preferences
        return preferences.debug_mode if preferences else False
    except:
        return False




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


class KRITA_OT_test_connection(Operator):
    """Kritaサーバーとの接続を確認"""
    bl_idname = "krita.test_connection"
    bl_label = "Test Connection"
    bl_options = {'REGISTER'}

    def execute(self, context):
        props = context.scene.krita_transfer_props
        preferences = context.preferences.addons[__name__].preferences
        
        success, message, debug_info = test_connection(props.xmlrpc_host, props.xmlrpc_port)
        
        # デバッグモードが有効な場合のみ詳細情報を表示
        if preferences.debug_mode:
            for info in debug_info:
                self.report({'INFO'}, info)
        
        if success:
            self.report({'INFO'}, message)
            
            # 利用可能なメソッドを確認（デバッグモード時）
            if preferences.debug_mode:
                try:
                    client = create_client(props.xmlrpc_host, props.xmlrpc_port)
                    if client.connect():
                        try:
                            methods = client.get_available_methods()
                            self.report({'INFO'}, f"利用可能なメソッド数: {len(methods)}")
                            # export_layer_to_pathがあるかチェック
                            if 'export_layer_to_path' in methods:
                                self.report({'INFO'}, "✓ export_layer_to_pathメソッドが利用可能")
                            else:
                                self.report({'WARNING'}, "✗ export_layer_to_pathメソッドが見つかりません")
                                self.report({'INFO'}, "利用可能なメソッド:")
                                for method in sorted(methods):
                                    if not method.startswith('system.'):
                                        self.report({'INFO'}, f"  - {method}")
                        finally:
                            client.disconnect()
                except Exception as e:
                    self.report({'WARNING'}, f"メソッド確認エラー: {str(e)}")
        else:
            self.report({'ERROR'}, message)
            
        return {'FINISHED'}




# 登録用のクラスリスト
classes = [
    KritaTransferPreferences,
    KritaLayerItem,
    KritaTransferProperties,
    KRITA_OT_import_layers,
    KRITA_OT_export_layers,
    KRITA_OT_sync_layers,
    KRITA_OT_test_connection,
] + layer_operator_classes + ui_classes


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
