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
from bpy.types import Operator, Panel, PropertyGroup
from .krita_xmlrpc_client import KritaXMLRPCClient, KritaServerError, KritaConnectionError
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
    
    def connect(self, host: str, port: int) -> tuple[bool, str]:
        """
        Kritaサーバーに接続
        
        Returns:
            tuple[bool, str]: (成功フラグ, メッセージ)
        """
        try:
            self._client = KritaXMLRPCClient(host=host, port=port)
            if self._client.connect():
                self._connected = True
                return True, f"Kritaサーバーに接続しました ({host}:{port})"
            else:
                self._connected = False
                return False, "Kritaサーバーに接続できませんでした"
        except KritaConnectionError as e:
            self._connected = False
            return False, f"接続エラー: {str(e)}"
        except Exception as e:
            self._connected = False
            return False, f"予期しないエラー: {str(e)}"
    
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
            print(f"Connection check failed: {e}")
            self._connected = False
            return False
    
    def get_client(self) -> KritaXMLRPCClient:
        """クライアントインスタンスを取得"""
        if not self.is_connected():
            raise KritaConnectionError("Kritaサーバーに接続されていません")
        return self._client


# グローバル接続マネージャー
_connection_manager = KritaConnectionManager()


def update_layer_data(props) -> tuple[bool, str, int]:
    """
    Kritaからレイヤー情報を取得してプロパティを更新
    
    Args:
        props: KritaTransferPropertiesインスタンス
        
    Returns:
        tuple[bool, str, int]: (成功フラグ, メッセージ, レイヤー数)
    """
    try:
        client = _connection_manager.get_client()
        layers = client.get_layers()
        
        # データの妥当性チェック
        if not isinstance(layers, list):
            return False, f"サーバーから無効なデータ形式を受信: {type(layers)}", 0
        
        # 既存のレイヤー情報をクリア
        props.krita_layers.clear()
        
        # 新しいレイヤー情報を追加
        for layer_data in layers:
            # デバッグ用ログ
            print(f"Layer data type: {type(layer_data)}")
            print(f"Layer data: {layer_data}")
            
            # データが辞書でない場合はスキップ
            if not isinstance(layer_data, dict):
                print(f"Skipping non-dict layer data: {layer_data}")
                continue
            
            layer_item = props.krita_layers.add()
            
            # 安全な値の取得とタイプチェック
            layer_id = layer_data.get('id', '')
            if not isinstance(layer_id, str):
                layer_id = str(layer_id) if layer_id is not None else ''
            layer_item.layer_id = layer_id
            
            layer_name = layer_data.get('name', '')
            if not isinstance(layer_name, str):
                layer_name = str(layer_name) if layer_name is not None else ''
            layer_item.layer_name = layer_name
            
            visible = layer_data.get('visible', True)
            if not isinstance(visible, bool):
                visible = bool(visible) if visible is not None else True
            layer_item.visible = visible
            
            # 不透明度の変換（0-255 → 0-100）
            opacity = layer_data.get('opacity', 255)
            if not isinstance(opacity, (int, float)):
                opacity = 255
            if opacity > 100:  # 255スケールの場合
                opacity = int(opacity * 100 / 255)
            layer_item.opacity = max(0, min(100, int(opacity)))
            
            # サイズ情報の安全な取得
            width = layer_data.get('width', 0)
            if not isinstance(width, (int, float)):
                width = 0
            layer_item.width = int(width)
            
            height = layer_data.get('height', 0)
            if not isinstance(height, (int, float)):
                height = 0
            layer_item.height = int(height)
            
            blend_mode = layer_data.get('blend_mode', 'normal')
            if not isinstance(blend_mode, str):
                blend_mode = str(blend_mode) if blend_mode is not None else 'normal'
            layer_item.blend_mode = blend_mode
            
            # 新しいフィールドの安全な設定
            layer_type = layer_data.get('type', 'paintlayer')
            if not isinstance(layer_type, str):
                layer_type = str(layer_type) if layer_type is not None else 'paintlayer'
            layer_item.layer_type = layer_type
            
            depth = layer_data.get('depth', 0)
            if not isinstance(depth, (int, float)):
                depth = 0
            layer_item.depth = max(0, int(depth))
            
            locked = layer_data.get('locked', False)
            if not isinstance(locked, bool):
                locked = bool(locked) if locked is not None else False
            layer_item.locked = locked
            
            pinned = layer_data.get('pinned', False)
            if not isinstance(pinned, bool):
                pinned = bool(pinned) if pinned is not None else False
            layer_item.pinned = pinned
            
            x = layer_data.get('x', 0)
            if not isinstance(x, (int, float)):
                x = 0
            layer_item.x = int(x)
            
            y = layer_data.get('y', 0)
            if not isinstance(y, (int, float)):
                y = 0
            layer_item.y = int(y)
            
            color_label = layer_data.get('color_label', 0)
            if not isinstance(color_label, (int, float)):
                color_label = 0
            layer_item.color_label = max(0, min(255, int(color_label)))
            
            position_in_parent = layer_data.get('position_in_parent', 0)
            if not isinstance(position_in_parent, (int, float)):
                position_in_parent = 0
            layer_item.position_in_parent = int(position_in_parent)
            
            has_mask = layer_data.get('has_mask', False)
            if not isinstance(has_mask, bool):
                has_mask = bool(has_mask) if has_mask is not None else False
            layer_item.has_mask = has_mask
        
        return True, f"{len(layers)}個のレイヤーを取得しました", len(layers)
        
    except KritaConnectionError:
        return False, "Kritaサーバーに接続されていません", 0
    except KritaServerError as e:
        error_msg = f"Kritaサーバーエラー: {str(e)}"
        if hasattr(e, 'error_code') and e.error_code:
            error_msg += f" (コード: {e.error_code})"
        return False, error_msg, 0
    except Exception as e:
        # デバッグ情報も出力
        import traceback
        print(f"レイヤー取得エラーの詳細:")
        print(f"エラータイプ: {type(e)}")
        print(f"エラーメッセージ: {str(e)}")
        print(f"トレースバック:")
        traceback.print_exc()
        return False, f"レイヤー取得エラー: {str(e)}", 0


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
        
        success, message = _connection_manager.connect(props.xmlrpc_host, props.xmlrpc_port)
        props.is_connected = success
        
        if success:
            self.report({'INFO'}, message)
            # 接続成功時にレイヤー情報を自動取得
            bpy.ops.krita.refresh_layers()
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


class KRITA_OT_refresh_layers(Operator):
    """Kritaからレイヤー情報を読み込み・更新"""
    bl_idname = "krita.refresh_layers"
    bl_label = "Load Layers from Krita"
    bl_options = {'REGISTER'}

    def execute(self, context):
        props = context.scene.krita_transfer_props
        
        if not props.is_connected:
            self.report({'ERROR'}, "Kritaサーバーに接続されていません")
            return {'CANCELLED'}
        
        success, message, layer_count = update_layer_data(props)
        
        if success:
            self.report({'INFO'}, message)
        else:
            props.is_connected = False
            self.report({'ERROR'}, message)
            
        return {'FINISHED'}


class KRITA_OT_toggle_layer_visibility(Operator):
    """レイヤーの表示/非表示を切り替え"""
    bl_idname = "krita.toggle_layer_visibility"
    bl_label = "Toggle Layer Visibility"
    bl_options = {'REGISTER'}

    layer_index: IntProperty()

    def execute(self, context):
        props = context.scene.krita_transfer_props
        
        if not props.is_connected or self.layer_index >= len(props.krita_layers):
            return {'CANCELLED'}
        
        layer_item = props.krita_layers[self.layer_index]
        
        
        try:
            client = _connection_manager.get_client()
            new_visibility = not layer_item.visible
            success = client.set_layer_visible(layer_item.layer_id, new_visibility)
            
            if success:
                layer_item.visible = new_visibility
                self.report({'INFO'}, f"レイヤー '{layer_item.layer_name}' の表示を{'ON' if new_visibility else 'OFF'}にしました")
            else:
                self.report({'ERROR'}, "表示状態の変更に失敗しました")
                
        except KritaServerError as e:
            error_msg = f"Kritaサーバーエラー: {str(e)}"
            if hasattr(e, 'error_code') and e.error_code:
                error_msg += f" (コード: {e.error_code})"
            self.report({'ERROR'}, error_msg)
        except Exception as e:
            self.report({'ERROR'}, f"エラー: {str(e)}")
            
        return {'FINISHED'}


class KRITA_OT_set_layer_opacity(Operator):
    """レイヤーの不透明度を設定"""
    bl_idname = "krita.set_layer_opacity"
    bl_label = "Set Layer Opacity"
    bl_options = {'REGISTER'}

    layer_index: IntProperty()
    opacity: IntProperty(min=0, max=100)

    def execute(self, context):
        props = context.scene.krita_transfer_props
        
        if not props.is_connected or self.layer_index >= len(props.krita_layers):
            return {'CANCELLED'}
        
        layer_item = props.krita_layers[self.layer_index]
        
        
        try:
            client = _connection_manager.get_client()
            success = client.set_layer_opacity(layer_item.layer_id, self.opacity)
            
            if success:
                layer_item.opacity = self.opacity
                self.report({'INFO'}, f"レイヤー '{layer_item.layer_name}' の不透明度を{self.opacity}%にしました")
            else:
                self.report({'ERROR'}, "不透明度の変更に失敗しました")
                
        except KritaServerError as e:
            error_msg = f"Kritaサーバーエラー: {str(e)}"
            if hasattr(e, 'error_code') and e.error_code:
                error_msg += f" (コード: {e.error_code})"
            self.report({'ERROR'}, error_msg)
        except Exception as e:
            self.report({'ERROR'}, f"エラー: {str(e)}")
            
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
            
            
            # アクションボタン
            action_row = info_box.row(align=True)
            action_row.operator("krita.layer_to_image", text="Convert to Blender Image", icon='IMAGE_DATA')
            
            # 不透明度コントロール
            opacity_row = info_box.row(align=True)
            opacity_row.label(text="Opacity:")
            opacity_row.prop(selected_layer, "opacity", text="", slider=True)
            opacity_op = opacity_row.operator("krita.set_layer_opacity", text="Apply")
            opacity_op.layer_index = props.selected_layer_index
            opacity_op.opacity = selected_layer.opacity


class KRITA_OT_layer_to_image(Operator):
    """選択したKritaレイヤーをBlender Imageに変換"""
    bl_idname = "krita.layer_to_image"
    bl_label = "Convert Layer to Image"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.krita_transfer_props
        
        # レイヤーが選択されているか確認
        if props.selected_layer_index < 0 or props.selected_layer_index >= len(props.krita_layers):
            self.report({'ERROR'}, "レイヤーが選択されていません")
            return {'CANCELLED'}
        
        selected_layer = props.krita_layers[props.selected_layer_index]
        
        try:
            # Kritaからレイヤー画像を取得（既にデコード済みのバイトデータ）
            client = _connection_manager.get_client()
            image_data = client.get_layer_image(selected_layer.layer_id)
            
            if not image_data:
                self.report({'ERROR'}, "レイヤー画像の取得に失敗しました")
                return {'CANCELLED'}
            
            # 画像名はレイヤーIDを使用
            image_name = selected_layer.layer_id
            
            # 既存の同名画像があれば削除（上書き）
            if image_name in bpy.data.images:
                old_image = bpy.data.images[image_name]
                bpy.data.images.remove(old_image)
            
            # 新しい画像を作成
            # サイズは実際のレイヤーサイズを使用
            width = max(selected_layer.width, 1)
            height = max(selected_layer.height, 1)
            
            # 新しい画像を作成
            image = bpy.data.images.new(
                name=image_name,
                width=width,
                height=height,
                alpha=True,
                float_buffer=False
            )
            
            # ピクセルデータを設定
            # KritaのRGBAデータをBlenderの形式に変換
            # 注意: この部分は実際のデータ形式に応じて調整が必要
            pixels = list(image_data)
            
            # Blenderは0.0-1.0の範囲で期待するため、正規化が必要な場合
            # pixels = [p / 255.0 for p in pixels]
            
            # データサイズの確認
            expected_size = width * height * 4  # RGBA
            if len(pixels) < expected_size:
                # データが不足している場合はパディング
                pixels.extend([0] * (expected_size - len(pixels)))
            elif len(pixels) > expected_size:
                # データが多すぎる場合はトリミング
                pixels = pixels[:expected_size]
            
            # 正規化（バイトデータの場合）
            pixels = [p / 255.0 for p in pixels]
            
            # Blenderの画像にピクセルデータを設定
            image.pixels = pixels
            image.pack()  # 画像をBlendファイルに埋め込み
            
            self.report({'INFO'}, f"レイヤー '{selected_layer.layer_name}' をBlender Imageに変換しました (ID: {image_name})")
            
            # Image Editorで表示（オプション）
            for area in context.screen.areas:
                if area.type == 'IMAGE_EDITOR':
                    area.spaces.active.image = image
                    break
                    
            return {'FINISHED'}
            
        except KritaServerError as e:
            error_msg = f"Kritaサーバーエラー: {str(e)}"
            if hasattr(e, 'error_code') and e.error_code:
                error_msg += f" (コード: {e.error_code})"
            self.report({'ERROR'}, error_msg)
        except Exception as e:
            self.report({'ERROR'}, f"画像変換エラー: {str(e)}")
            import traceback
            traceback.print_exc()
            
        return {'CANCELLED'}


class KRITA_OT_select_layer(Operator):
    """レイヤーを選択"""
    bl_idname = "krita.select_layer"
    bl_label = "Select Layer"
    bl_options = {'REGISTER'}

    layer_index: IntProperty()

    def execute(self, context):
        props = context.scene.krita_transfer_props
        
        if props.selected_layer_index == self.layer_index:
            props.selected_layer_index = -1  # 既に選択されている場合は選択解除
        else:
            props.selected_layer_index = self.layer_index
            
        # 選択されたレイヤー情報をログ出力
        if props.selected_layer_index >= 0 and props.selected_layer_index < len(props.krita_layers):
            selected_layer = props.krita_layers[props.selected_layer_index]
            self.report({'INFO'}, f"レイヤー '{selected_layer.layer_name}' を選択しました")
        else:
            self.report({'INFO'}, "レイヤーの選択を解除しました")
            
        return {'FINISHED'}


# 登録用のクラスリスト
classes = [
    KritaLayerItem,
    KritaTransferProperties,
    KRITA_OT_import_layers,
    KRITA_OT_export_layers,
    KRITA_OT_sync_layers,
    KRITA_OT_connect_server,
    KRITA_OT_disconnect_server,
    KRITA_OT_refresh_layers,
    KRITA_OT_toggle_layer_visibility,
    KRITA_OT_set_layer_opacity,
    KRITA_OT_layer_to_image,
    KRITA_OT_select_layer,
    VIEW3D_PT_krita_transfer,
    VIEW3D_PT_krita_layers,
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
