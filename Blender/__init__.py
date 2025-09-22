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

    # Kritaレイヤー一覧
    krita_layers: CollectionProperty(type=KritaLayerItem)
    selected_layer_index: IntProperty(default=-1)

    # 接続状態
    is_connected: BoolProperty(default=False)


class KritaConnectionManager:
    """Krita接続管理クラス"""
    
    def __init__(self):
        self._client = None
        self._connected = False
    
    def connect(self, host: str, port: int) -> tuple[bool, str, list]:
        """
        Kritaサーバーに接続
        
        Returns:
            tuple[bool, str, list]: (成功フラグ, メッセージ, デバッグ情報リスト)
        """
        import time
        start_time = time.time()
        debug_info = []
        
        try:
            debug_info.append(f"[接続開始] {host}:{port}への接続を開始...")
            
            # クライアント作成
            client_start = time.time()
            self._client = KritaXMLRPCClient(host=host, port=port)
            client_end = time.time()
            debug_info.append(f"  - クライアント作成: {client_end - client_start:.3f}秒")
            
            # 接続処理
            connect_start = time.time()
            client_debug = []
            if self._client.connect(client_debug):
                connect_end = time.time()
                debug_info.extend(client_debug)
                debug_info.append(f"  - 接続処理: {connect_end - connect_start:.3f}秒")
                
                self._connected = True
                total_time = time.time() - start_time
                debug_info.append(f"[接続完了] 合計時間: {total_time:.3f}秒")
                return True, f"Kritaサーバーに接続しました ({host}:{port})", debug_info
            else:
                self._connected = False
                debug_info.extend(client_debug)
                total_time = time.time() - start_time
                debug_info.append(f"[接続失敗] 合計時間: {total_time:.3f}秒")
                return False, "Kritaサーバーに接続できませんでした", debug_info
        except KritaConnectionError as e:
            self._connected = False
            total_time = time.time() - start_time
            debug_info.append(f"[接続エラー] 合計時間: {total_time:.3f}秒 - {str(e)}")
            return False, f"接続エラー: {str(e)}", debug_info
        except Exception as e:
            self._connected = False
            total_time = time.time() - start_time
            debug_info.append(f"[予期しないエラー] 合計時間: {total_time:.3f}秒 - {str(e)}")
            return False, f"予期しないエラー: {str(e)}", debug_info
    
    def disconnect(self) -> str:
        """
        Kritaサーバーから切断
        
        Returns:
            str: メッセージ
        """
        if self._client:
            self._client.disconnect()
        self._client = None
        self._connected = False
        return "Kritaサーバーから切断しました"
    
    def is_connected(self) -> bool:
        """接続状態を確認"""
        if not self._connected or not self._client:
            return False
        try:
            return self._client.is_connected()
        except Exception as e:
            # エラーログはloggerに任せる
            self._connected = False
            return False
    
    def get_client(self) -> KritaXMLRPCClient:
        """クライアントインスタンスを取得"""
        if not self.is_connected():
            raise KritaConnectionError("Kritaサーバーに接続されていません")
        return self._client


# グローバル接続マネージャー
_connection_manager = KritaConnectionManager()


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


class KRITA_OT_connect_server(Operator):
    """Kritaサーバーに接続"""
    bl_idname = "krita.connect_server"
    bl_label = "Connect to Krita"
    bl_options = {'REGISTER'}

    def execute(self, context):
        props = context.scene.krita_transfer_props
        preferences = context.preferences.addons[__name__].preferences
        
        success, message, debug_info = _connection_manager.connect(props.xmlrpc_host, props.xmlrpc_port)
        props.is_connected = success
        
        # デバッグモードが有効な場合のみ詳細情報を表示
        if preferences.debug_mode:
            for info in debug_info:
                self.report({'INFO'}, info)
        
        if success:
            self.report({'INFO'}, message)
        else:
            self.report({'ERROR'}, message)
            
        return {'FINISHED'}


class KRITA_OT_disconnect_server(Operator):
    """Kritaサーバーから切断"""
    bl_idname = "krita.disconnect_server"
    bl_label = "Disconnect from Krita"
    bl_options = {'REGISTER'}

    def execute(self, context):
        props = context.scene.krita_transfer_props
        
        message = _connection_manager.disconnect()
        props.is_connected = False
        props.krita_layers.clear()
        
        self.report({'INFO'}, message)
        return {'FINISHED'}




# 登録用のクラスリスト
classes = [
    KritaTransferPreferences,
    KritaLayerItem,
    KritaTransferProperties,
    KRITA_OT_import_layers,
    KRITA_OT_export_layers,
    KRITA_OT_sync_layers,
    KRITA_OT_connect_server,
    KRITA_OT_disconnect_server,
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
