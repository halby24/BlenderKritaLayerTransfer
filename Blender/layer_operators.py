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
from bpy.props import IntProperty
from bpy.types import Operator
from .krita_xmlrpc_client import KritaServerError, KritaConnectionError
import base64
import numpy as np
import os


def get_client(context):
    """一時的なKritaクライアントを作成"""
    props = context.scene.krita_transfer_props
    from . import create_client
    return create_client(props.xmlrpc_host, props.xmlrpc_port)


def get_debug_mode(context) -> bool:
    """デバッグモードの状態を取得するヘルパー関数"""
    # __init__.pyからヘルパー関数をインポート
    from . import get_debug_mode as _get_debug_mode
    return _get_debug_mode(context)


def _flatten_layer_structure(layers_list, krita_layers_collection, depth=0, parent_path=""):
    """
    階層構造のレイヤーデータをフラットなリストに変換
    
    Args:
        layers_list: Kritaからの階層レイヤーデータ
        krita_layers_collection: Blenderのレイヤーコレクション
        depth: 現在の階層の深さ
        parent_path: 親の階層パス
        
    Returns:
        int: 追加されたレイヤー数
    """
    total_count = 0
    
    for layer_data in layers_list:
        # デバッグ用ログ
        print(f"Processing layer at depth {depth}: {layer_data.get('name', 'Unknown')}")
        print(f"Layer data: {layer_data}")
        
        # データが辞書でない場合はスキップ
        if not isinstance(layer_data, dict):
            print(f"Skipping non-dict layer data: {layer_data}")
            continue
        
        layer_item = krita_layers_collection.add()
        
        # 基本情報の設定
        layer_id = layer_data.get('id', '')
        if not isinstance(layer_id, str):
            layer_id = str(layer_id) if layer_id is not None else ''
        layer_item.layer_id = layer_id
        
        # 階層パスを含むレイヤー名を構築
        layer_name = layer_data.get('name', '')
        if not isinstance(layer_name, str):
            layer_name = str(layer_name) if layer_name is not None else ''
        
        if parent_path:
            full_path = f"{parent_path}/{layer_name}"
        else:
            full_path = layer_name
        layer_item.layer_name = full_path
        
        # その他のプロパティ設定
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
        
        # サイズ情報
        width = layer_data.get('width', 0)
        if not isinstance(width, (int, float)):
            width = 0
        layer_item.width = int(width)
        
        height = layer_data.get('height', 0)
        if not isinstance(height, (int, float)):
            height = 0
        layer_item.height = int(height)
        
        # ブレンドモード
        blend_mode = layer_data.get('blend_mode', 'normal')
        if not isinstance(blend_mode, str):
            blend_mode = str(blend_mode) if blend_mode is not None else 'normal'
        layer_item.blend_mode = blend_mode
        
        # レイヤータイプ
        layer_type = layer_data.get('type', 'paintlayer')
        if not isinstance(layer_type, str):
            layer_type = str(layer_type) if layer_type is not None else 'paintlayer'
        layer_item.layer_type = layer_type
        
        # 深度
        layer_item.depth = depth
        
        # その他のプロパティ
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
        
        # 色ラベルとマスク情報（新しいデータ構造では未定義の場合はデフォルト値）
        layer_item.color_label = 0
        layer_item.has_mask = False
        layer_item.position_in_parent = 0
        
        total_count += 1
        
        # グループレイヤーの場合、子レイヤーを再帰的に処理
        if layer_type == 'grouplayer' and 'children' in layer_data:
            children = layer_data['children']
            if isinstance(children, list):
                child_count = _flatten_layer_structure(
                    children, 
                    krita_layers_collection, 
                    depth + 1, 
                    full_path
                )
                total_count += child_count
                print(f"Added group layer '{full_path}' with {child_count} children")
    
    return total_count


def update_layer_data(context):
    """
    Kritaからレイヤー情報を取得してプロパティを更新
    
    Args:
        context: Blenderコンテキスト
        
    Returns:
        tuple[bool, str, int]: (成功フラグ, メッセージ, レイヤー数)
    """
    props = context.scene.krita_transfer_props
    
    try:
        client = get_client(context)
        if not client.connect():
            return False, "Kritaサーバーに接続できません", 0
        
        try:
            layer_data = client.get_layers()
        finally:
            client.disconnect()
        
        # 新しいデータ構造の妥当性チェック
        if not isinstance(layer_data, dict):
            return False, f"サーバーから無効なデータ形式を受信: {type(layer_data)}", 0
        
        if 'layers' not in layer_data:
            return False, "レイヤーデータに'layers'フィールドがありません", 0
        
        layers_list = layer_data['layers']
        if not isinstance(layers_list, list):
            return False, f"'layers'フィールドがリストではありません: {type(layers_list)}", 0
        
        # 既存のレイヤー情報をクリア
        props.krita_layers.clear()
        
        # 階層構造をフラットに変換してレイヤー情報を追加
        total_layers = _flatten_layer_structure(layers_list, props.krita_layers)
        
        return True, f"{total_layers}個のレイヤーを取得しました", total_layers
        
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


class KRITA_OT_refresh_layers(Operator):
    """Kritaからレイヤー情報を読み込み・更新"""
    bl_idname = "krita.refresh_layers"
    bl_label = "Load Layers from Krita"
    bl_options = {'REGISTER'}

    def execute(self, context):
        success, message, layer_count = update_layer_data(context)
        
        if success:
            self.report({'INFO'}, message)
            
            # UIを強制的に更新
            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()
            
            # デバッグ情報を表示
            props = context.scene.krita_transfer_props
            debug_mode = get_debug_mode(context)
            
            if debug_mode:
                # レイヤータイプの統計を出力
                layer_types = {}
                group_count = 0
                for layer in props.krita_layers:
                    layer_type = layer.layer_type
                    layer_types[layer_type] = layer_types.get(layer_type, 0) + 1
                    if layer_type == 'grouplayer':
                        group_count += 1
                        self.report({'INFO'}, f"グループレイヤー: {layer.layer_name} (depth: {layer.depth})")
                
                self.report({'INFO'}, f"レイヤータイプ統計: {layer_types}")
                self.report({'INFO'}, f"グループレイヤー数: {group_count}")
            else:
                # デバッグモードでなくても基本情報は表示
                props = context.scene.krita_transfer_props
                group_count = sum(1 for layer in props.krita_layers if layer.layer_type == 'grouplayer')
                if group_count > 0:
                    self.report({'INFO'}, f"グループレイヤー {group_count} 個を検出")
        else:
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
        
        if self.layer_index >= len(props.krita_layers):
            return {'CANCELLED'}
        
        layer_item = props.krita_layers[self.layer_index]
        
        try:
            client = get_client(context)
            if not client.connect():
                self.report({'ERROR'}, "Kritaサーバーに接続できません")
                return {'CANCELLED'}
            
            try:
                new_visibility = not layer_item.visible
                success = client.set_layer_visible(layer_item.layer_id, new_visibility)
                
                if success:
                    layer_item.visible = new_visibility
                    self.report({'INFO'}, f"レイヤー '{layer_item.layer_name}' の表示を{'ON' if new_visibility else 'OFF'}にしました")
                else:
                    self.report({'ERROR'}, "表示状態の変更に失敗しました")
            finally:
                client.disconnect()
                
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
        
        if self.layer_index >= len(props.krita_layers):
            return {'CANCELLED'}
        
        layer_item = props.krita_layers[self.layer_index]
        
        try:
            client = get_client(context)
            if not client.connect():
                self.report({'ERROR'}, "Kritaサーバーに接続できません")
                return {'CANCELLED'}
            
            try:
                success = client.set_layer_opacity(layer_item.layer_id, self.opacity)
                
                if success:
                    layer_item.opacity = self.opacity
                    self.report({'INFO'}, f"レイヤー '{layer_item.layer_name}' の不透明度を{self.opacity}%にしました")
                else:
                    self.report({'ERROR'}, "不透明度の変更に失敗しました")
            finally:
                client.disconnect()
                
        except KritaServerError as e:
            error_msg = f"Kritaサーバーエラー: {str(e)}"
            if hasattr(e, 'error_code') and e.error_code:
                error_msg += f" (コード: {e.error_code})"
            self.report({'ERROR'}, error_msg)
        except Exception as e:
            self.report({'ERROR'}, f"エラー: {str(e)}")
            
        return {'FINISHED'}


class KRITA_OT_layer_to_image(Operator):
    """選択したKritaレイヤーをBlender Imageに変換"""
    bl_idname = "krita.layer_to_image"
    bl_label = "Convert Layer to Image"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        import time
        start_time = time.time()
        
        props = context.scene.krita_transfer_props
        debug_mode = get_debug_mode(context)
        
        # 画像保存ディレクトリが設定されているか確認
        if not props.image_directory:
            self.report({'ERROR'}, "画像保存ディレクトリを設定してください")
            return {'CANCELLED'}
        
        # レイヤーが選択されているか確認
        if props.selected_layer_index < 0 or props.selected_layer_index >= len(props.krita_layers):
            self.report({'ERROR'}, "レイヤーが選択されていません")
            return {'CANCELLED'}
        
        selected_layer = props.krita_layers[props.selected_layer_index]
        
        try:
            # 出力ファイルパスを生成
            safe_layer_name = selected_layer.layer_name.replace('/', '_').replace('\\', '_').replace(':', '_')
            filename = f"{safe_layer_name}_{selected_layer.layer_id[:8]}.png"
            export_path = os.path.join(props.image_directory, filename).replace('\\', '/')
            
            # Kritaにレイヤーを指定パスにエクスポートするよう依頼
            export_start = time.time()
            client = get_client(context)
            if not client.connect():
                self.report({'ERROR'}, "Kritaサーバーに接続できません")
                return {'CANCELLED'}
            
            try:
                success = client.export_layer_to_path(selected_layer.layer_id, export_path)
                export_time = time.time() - export_start
                if debug_mode:
                    self.report({'INFO'}, f"Kritaエクスポート: {export_time:.3f}秒")
            finally:
                client.disconnect()
            
            if not success:
                self.report({'ERROR'}, f"Kritaからのエクスポートに失敗しました")
                return {'CANCELLED'}
            
            # エクスポートされたファイルが存在するか確認
            if not os.path.exists(export_path):
                self.report({'ERROR'}, f"エクスポートされたファイルが見つかりません: {export_path}")
                return {'CANCELLED'}
            
            # 画像名をレイヤー名から生成（重複回避）
            base_name = selected_layer.layer_name.split('/')[-1] if '/' in selected_layer.layer_name else selected_layer.layer_name
            image_name = base_name
            
            # 重複チェックと番号付け
            counter = 1
            while image_name in bpy.data.images:
                # 既存画像が同じレイヤーIDの場合は更新、そうでなければ新しい名前を生成
                existing_image = bpy.data.images[image_name]
                if hasattr(existing_image, 'get') and existing_image.get('layer_id') == selected_layer.layer_id:
                    break  # 同じレイヤーの画像なので更新する
                else:
                    counter += 1
                    image_name = f"{base_name}.{counter:03d}"
            
            # PNG画像を読み込み
            load_start = time.time()
            
            # 既存の同名画像があるかチェック
            if image_name in bpy.data.images:
                existing_image = bpy.data.images[image_name]
                if debug_mode:
                    self.report({'INFO'}, f"既存画像を更新: {image_name}")
                
                # ファイルパスを更新（参照を維持）
                existing_image.filepath = export_path
                existing_image.source = 'FILE'
                existing_image.reload()
                # レイヤーIDを保存/更新
                existing_image['layer_id'] = selected_layer.layer_id
                
                image = existing_image
                if debug_mode:
                    self.report({'INFO'}, f"既存画像のファイルパスを更新: {export_path}")
            else:
                # 新規画像として読み込み
                image = bpy.data.images.load(export_path, check_existing=False)
                image.name = image_name
                # レイヤーIDをカスタムプロパティとして保存
                image['layer_id'] = selected_layer.layer_id
                if debug_mode:
                    self.report({'INFO'}, f"新規画像を作成: {image_name}")
            
            load_time = time.time() - load_start
            if debug_mode:
                self.report({'INFO'}, f"PNG画像読み込み: {load_time:.3f}秒 ({image.size[0]}x{image.size[1]})") 
            
            # Straight Alphaに設定（Premultipliedではなく）
            image.alpha_mode = 'STRAIGHT'
            
            total_time = time.time() - start_time
            if debug_mode:
                self.report({'INFO'}, f"[完了] 総処理時間: {total_time:.3f}秒")
            
            self.report({'INFO'}, f"レイヤー '{selected_layer.layer_name}' をBlender Imageに変換しました")
            
            # Image Editorで表示（オプション）
            for area in context.screen.areas:
                if area.type == 'IMAGE_EDITOR':
                    area.spaces.active.image = image
                    break
                    
            return {'FINISHED'}
            
        except Exception as e:
            self.report({'ERROR'}, f"画像変換エラー: {str(e)}")
            import traceback
            traceback.print_exc()
            
        return {'CANCELLED'}




class KRITA_OT_image_to_layer(Operator):
    """Blender ImageをKritaレイヤーに転送"""
    bl_idname = "krita.image_to_layer"
    bl_label = "Transfer Image to Layer"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        import time
        start_time = time.time()
        
        props = context.scene.krita_transfer_props
        debug_mode = get_debug_mode(context)
        
        # レイヤーが選択されているか確認
        if props.selected_layer_index < 0 or props.selected_layer_index >= len(props.krita_layers):
            self.report({'ERROR'}, "レイヤーが選択されていません")
            return {'CANCELLED'}
        
        selected_layer = props.krita_layers[props.selected_layer_index]
        
        # 画像保存ディレクトリが設定されているか確認
        if not props.image_directory:
            self.report({'ERROR'}, "画像保存ディレクトリを設定してください")
            return {'CANCELLED'}
        
        # 選択されたレイヤーIDに対応するBlender画像を検索
        target_image = None
        for image in bpy.data.images.values():
            if hasattr(image, 'get') and image.get('layer_id') == selected_layer.layer_id:
                target_image = image
                break
        
        if not target_image:
            self.report({'ERROR'}, f"レイヤー '{selected_layer.layer_name}' に対応する画像が見つかりません。先にKrita → Blenderを実行してください")
            return {'CANCELLED'}
        
        try:
            # 出力ファイルパスを生成
            safe_layer_name = selected_layer.layer_name.split('/')[-1] if '/' in selected_layer.layer_name else selected_layer.layer_name
            safe_layer_name = safe_layer_name.replace('/', '_').replace('\\', '_').replace(':', '_')
            filename = f"{safe_layer_name}_{selected_layer.layer_id[:8]}.png"
            save_path = os.path.join(props.image_directory, filename).replace('\\', '/')
            
            # 画像をファイルに保存
            save_start = time.time()
            
            # 出力ディレクトリを作成
            os.makedirs(os.path.dirname(save_path), exist_ok=True)
            
            # 画像を保存
            target_image.save_render(save_path, scene=context.scene)
            save_time = time.time() - save_start
            
            if debug_mode:
                self.report({'INFO'}, f"画像を保存: {save_time:.3f}秒 → {save_path}")
            
            # 保存されたファイルが存在するか確認
            if not os.path.exists(save_path):
                self.report({'ERROR'}, f"画像の保存に失敗しました: {save_path}")
                return {'CANCELLED'}
            
            # Kritaにレイヤー画像を送信（ファイルパス）
            client = get_client(context)
            if not client.connect():
                self.report({'ERROR'}, "Kritaサーバーに接続できません")
                return {'CANCELLED'}
            
            try:
                send_start = time.time()
                success = client.set_layer_image(selected_layer.layer_id, save_path)
                send_time = time.time() - send_start
                
                if debug_mode:
                    self.report({'INFO'}, f"Kritaへの送信: {send_time:.3f}秒")
            finally:
                client.disconnect()
            
            if success:
                total_time = time.time() - start_time
                if debug_mode:
                    self.report({'INFO'}, f"[完了] 総処理時間: {total_time:.3f}秒")
                self.report({'INFO'}, f"画像をKritaレイヤー '{selected_layer.layer_name}' に転送しました")
                return {'FINISHED'}
            else:
                self.report({'ERROR'}, "画像の転送に失敗しました")
                return {'CANCELLED'}
                
        except KritaServerError as e:
            error_msg = f"Kritaサーバーエラー: {str(e)}"
            if hasattr(e, 'error_code') and e.error_code:
                error_msg += f" (コード: {e.error_code})"
            self.report({'ERROR'}, error_msg)
        except Exception as e:
            self.report({'ERROR'}, f"画像転送エラー: {str(e)}")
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


class KRITA_OT_preview_image(Operator):
    """選択したレイヤーに対応する画像をプレビュー"""
    bl_idname = "krita.preview_image"
    bl_label = "Preview Image"
    bl_options = {'REGISTER'}

    def execute(self, context):
        props = context.scene.krita_transfer_props
        
        # レイヤーが選択されているか確認
        if props.selected_layer_index < 0 or props.selected_layer_index >= len(props.krita_layers):
            self.report({'ERROR'}, "レイヤーが選択されていません")
            return {'CANCELLED'}
        
        selected_layer = props.krita_layers[props.selected_layer_index]
        
        # 選択されたレイヤーIDに対応するBlender画像を検索
        target_image = None
        for image in bpy.data.images.values():
            if hasattr(image, 'get') and image.get('layer_id') == selected_layer.layer_id:
                target_image = image
                break
        
        if not target_image:
            self.report({'ERROR'}, f"レイヤー '{selected_layer.layer_name}' に対応する画像が見つかりません。先にKrita → Blenderを実行してください")
            return {'CANCELLED'}
        
        # Texture Paintワークスペースが存在するか確認
        texture_paint_workspace = None
        for workspace in bpy.data.workspaces:
            if workspace.name == "Texture Paint":
                texture_paint_workspace = workspace
                break
        
        if texture_paint_workspace:
            # Texture Paintワークスペースに切り替え
            context.window.workspace = texture_paint_workspace
            self.report({'INFO'}, f"Texture Paintワークスペースに切り替えました")
        
        # すべてのエリアをチェックして画像を設定
        view3d_found = False
        image_editor_found = False
        
        for area in context.screen.areas:
            # 3D ViewportでTexture Paintモードの場合
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        # Tool SettingsのキャンバスImageを設定（Single Imageモード用）
                        tool_settings = context.tool_settings
                        if hasattr(tool_settings.image_paint, 'canvas'):
                            tool_settings.image_paint.canvas = target_image
                            view3d_found = True
                        break
            # Image Editorエリア
            elif area.type == 'IMAGE_EDITOR':
                for space in area.spaces:
                    if space.type == 'IMAGE_EDITOR':
                        space.image = target_image
                        image_editor_found = True
                        break
        
        # 報告メッセージ
        if view3d_found:
            self.report({'INFO'}, f"画像 '{target_image.name}' をTexture Paintのキャンバスに設定しました")
        elif image_editor_found:
            self.report({'INFO'}, f"画像 '{target_image.name}' をImage Editorで表示しました")
        else:
            self.report({'INFO'}, f"画像 '{target_image.name}' を選択しました")
            
        return {'FINISHED'}


class KRITA_OT_import_group_layers(Operator):
    """選択したグループ以下の階層を一括でucupaintにインポート"""
    bl_idname = "krita.import_group_layers"
    bl_label = "Import Group Layers"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.krita_transfer_props
        
        # レイヤーが選択されているか確認
        if props.selected_layer_index < 0 or props.selected_layer_index >= len(props.krita_layers):
            self.report({'ERROR'}, "グループレイヤーが選択されていません")
            return {'CANCELLED'}
        
        selected_layer = props.krita_layers[props.selected_layer_index]
        
        # グループレイヤーかチェック
        if selected_layer.layer_type != 'grouplayer':
            self.report({'ERROR'}, "選択されたレイヤーはグループレイヤーではありません")
            return {'CANCELLED'}
        
        # ucupaintのアクティブノードを取得
        try:
            # ucupaintのヘルパー関数を利用してアクティブノードを取得
            active_mat = context.object.active_material if context.object else None
            if not active_mat:
                self.report({'ERROR'}, "アクティブマテリアルが見つかりません")
                return {'CANCELLED'}
            
            # ucupaintのY Paint nodeを検索
            yp_node = None
            if active_mat.node_tree:
                for node in active_mat.node_tree.nodes:
                    if node.type == 'GROUP' and hasattr(node.node_tree, 'yp'):
                        yp_node = node
                        break
            
            if not yp_node:
                self.report({'ERROR'}, "ucupaintのY Paintノードが見つかりません")
                return {'CANCELLED'}
            
            yp = yp_node.node_tree.yp
            
        except Exception as e:
            self.report({'ERROR'}, f"ucupaintの初期化エラー: {str(e)}")
            return {'CANCELLED'}
        
        # グループ以下のレイヤーを収集
        group_layers = self._collect_group_children(props.krita_layers, selected_layer)
        
        if not group_layers:
            self.report({'WARNING'}, "グループ内にペイントレイヤーが見つかりません")
            return {'CANCELLED'}
        
        # 一括インポート処理
        imported_count = 0
        
        # ucupaintの更新を一時停止してパフォーマンス向上
        yp.halt_update = True
        yp.halt_reconnect = True
        
        try:
            for layer_item in group_layers:
                if layer_item.layer_type == 'paintlayer':
                    success = self._import_layer_to_ucupaint(context, layer_item, yp_node.node_tree)
                    if success:
                        imported_count += 1
        finally:
            # 更新を再開して一括でノードツリーを更新
            yp.halt_update = False
            yp.halt_reconnect = False
            
            # ucupaintのノードツリーを再接続・再配置
            try:
                # ucupaintの内部関数を呼び出してノードツリーを更新
                from ucupaint.common import reconnect_yp_nodes, rearrange_yp_nodes
                reconnect_yp_nodes(yp_node.node_tree)
                rearrange_yp_nodes(yp_node.node_tree)
            except ImportError:
                # ucupaintが利用できない場合はスキップ
                pass
        
        self.report({'INFO'}, f"グループ '{selected_layer.layer_name}' から {imported_count} 個のレイヤーをインポートしました")
        return {'FINISHED'}
    
    def _collect_group_children(self, all_layers, group_layer):
        """グループ以下の子レイヤーを再帰的に収集"""
        children = []
        group_path = group_layer.layer_name
        
        for layer in all_layers:
            # グループのパス以下にあるレイヤーを収集
            if layer.layer_name.startswith(group_path + '/'):
                children.append(layer)
        
        return children
    
    def _import_layer_to_ucupaint(self, context, layer_item, group_tree):
        """単一レイヤーをucupaintにインポート"""
        try:
            # ucupaintのLayer.pyからadd_new_layer関数をインポート
            from ucupaint.Layer import add_new_layer
            
            # Kritaからレイヤー画像を取得
            image_path = self._get_layer_image_path(context, layer_item)
            if not image_path:
                return False
            
            # 外部画像として読み込み
            image = bpy.data.images.load(image_path, check_existing=False)
            
            # 相対パスに変換（ucupaintの標準）
            if bpy.data.filepath != '':
                try:
                    image.filepath = bpy.path.relpath(image.filepath)
                except:
                    pass
            
            # レイヤー名から階層を除いた名前を取得
            layer_name = layer_item.layer_name.split('/')[-1]
            
            # ucupaintレイヤーを作成
            layer = add_new_layer(
                group_tree=group_tree,
                layer_name=layer_name,
                layer_type='IMAGE',  # ucupaintのレイヤータイプ
                channel_idx=0,      # メインチャンネル
                blend_type='MIX',   # デフォルトブレンド
                normal_blend_type='MIX',
                normal_map_type='NORMAL_MAP',
                texcoord_type='UV',
                image=image         # 読み込んだ画像を設定
            )
            
            return layer is not None
            
        except ImportError:
            self.report({'ERROR'}, "ucupaintアドオンが見つかりません")
            return False
        except Exception as e:
            self.report({'WARNING'}, f"レイヤー '{layer_item.layer_name}' のインポートに失敗: {str(e)}")
            return False
    
    def _get_layer_image_path(self, context, layer_item):
        """Kritaからレイヤー画像のファイルパスを取得"""
        try:
            client = get_client(context)
            if not client.connect():
                return None
            
            try:
                # Kritaにレイヤー画像をエクスポートしてもらい、ファイルパスを取得
                image_path = client.get_layer_image(layer_item.layer_id)
                return image_path
            finally:
                client.disconnect()
                
        except Exception as e:
            print(f"レイヤー画像取得エラー: {e}")
            return None


# レイヤー操作関連のクラスリスト（登録用）
layer_operator_classes = [
    KRITA_OT_refresh_layers,
    KRITA_OT_toggle_layer_visibility,
    KRITA_OT_set_layer_opacity,
    KRITA_OT_layer_to_image,
    KRITA_OT_image_to_layer,
    KRITA_OT_select_layer,
    KRITA_OT_preview_image,
    KRITA_OT_import_group_layers,
]