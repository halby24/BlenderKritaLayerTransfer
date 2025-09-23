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
import tempfile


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
            layers = client.get_layers()
        finally:
            client.disconnect()
        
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


class KRITA_OT_refresh_layers(Operator):
    """Kritaからレイヤー情報を読み込み・更新"""
    bl_idname = "krita.refresh_layers"
    bl_label = "Load Layers from Krita"
    bl_options = {'REGISTER'}

    def execute(self, context):
        success, message, layer_count = update_layer_data(context)
        
        if success:
            self.report({'INFO'}, message)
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


class KRITA_OT_layer_to_image_filepath(Operator):
    """選択したKritaレイヤーをファイルパス参照でBlender Imageに変換"""
    bl_idname = "krita.layer_to_image_filepath"
    bl_label = "Convert Layer to Image (File Path)"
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
                # 新しいメソッドを試行
                try:
                    success = client.export_layer_to_path(selected_layer.layer_id, export_path)
                    export_time = time.time() - export_start
                    if debug_mode:
                        self.report({'INFO'}, f"Kritaエクスポート（直接）: {export_time:.3f}秒")
                except Exception as e:
                    if debug_mode:
                        self.report({'WARNING'}, f"直接エクスポート失敗、従来方式を試行: {str(e)}")
                    
                    # フォールバック：従来の一時ファイル方式を使用してコピー
                    temp_path = client.get_layer_image(selected_layer.layer_id)
                    if temp_path and os.path.exists(temp_path):
                        import shutil
                        # 出力ディレクトリを作成
                        os.makedirs(os.path.dirname(export_path), exist_ok=True)
                        shutil.copy2(temp_path, export_path)
                        success = True
                        if debug_mode:
                            self.report({'INFO'}, f"従来方式でコピー完了: {temp_path} -> {export_path}")
                    else:
                        success = False
            finally:
                client.disconnect()
            
            if not success:
                self.report({'ERROR'}, f"Kritaからのエクスポートに失敗しました")
                return {'CANCELLED'}
            
            # エクスポートされたファイルが存在するか確認
            if not os.path.exists(export_path):
                self.report({'ERROR'}, f"エクスポートされたファイルが見つかりません: {export_path}")
                return {'CANCELLED'}
            
            # 画像名はレイヤーIDを使用
            image_name = selected_layer.layer_id
            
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
                
                image = existing_image
                if debug_mode:
                    self.report({'INFO'}, f"既存画像のファイルパスを更新: {export_path}")
            else:
                # 新規画像として読み込み
                image = bpy.data.images.load(export_path, check_existing=False)
                image.name = image_name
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
            
            self.report({'INFO'}, f"レイヤー '{selected_layer.layer_name}' をBlender Imageに変換しました (ファイルパス: {export_path})")
            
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


class KRITA_OT_layer_to_image(Operator):
    """選択したKritaレイヤーをBlender Imageに変換（従来の一時ファイル方式）"""
    bl_idname = "krita.layer_to_image"
    bl_label = "Convert Layer to Image (Temp File)"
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
        
        try:
            # Kritaからレイヤー画像のパスを取得
            fetch_start = time.time()
            client = get_client(context)
            if not client.connect():
                self.report({'ERROR'}, "Kritaサーバーに接続できません")
                return {'CANCELLED'}
            
            try:
                image_path = client.get_layer_image(selected_layer.layer_id)
                fetch_time = time.time() - fetch_start
                if debug_mode:
                    self.report({'INFO'}, f"画像パス取得: {fetch_time:.3f}秒")
            finally:
                client.disconnect()
            
            if not image_path or not os.path.exists(image_path):
                self.report({'ERROR'}, f"レイヤー画像の取得に失敗しました: {image_path}")
                return {'CANCELLED'}
            
            # 画像名はレイヤーIDを使用
            image_name = selected_layer.layer_id
            
            # PNG画像を読み込み
            load_start = time.time()
            
            # 既存の同名画像があるかチェック
            if image_name in bpy.data.images:
                existing_image = bpy.data.images[image_name]
                if debug_mode:
                    self.report({'INFO'}, f"既存画像を更新: {image_name}")
                
                # 既存画像のデータを新しい画像で置き換え
                # 一時的に新しい画像を読み込み
                temp_image = bpy.data.images.load(image_path, check_existing=False)
                
                try:
                    # 既存画像のサイズを新しい画像に合わせて変更
                    existing_image.scale(temp_image.size[0], temp_image.size[1])
                    
                    # ピクセルデータをコピー
                    existing_image.pixels[:] = temp_image.pixels[:]
                    
                    # 画像の更新をBlenderに通知
                    existing_image.update()
                    
                    image = existing_image
                    if debug_mode:
                        self.report({'INFO'}, f"既存画像データを更新完了")
                finally:
                    # 一時画像を削除
                    bpy.data.images.remove(temp_image)
            else:
                # 新規画像として読み込み
                image = bpy.data.images.load(image_path, check_existing=False)
                image.name = image_name
                if debug_mode:
                    self.report({'INFO'}, f"新規画像を作成: {image_name}")
            
            load_time = time.time() - load_start
            if debug_mode:
                self.report({'INFO'}, f"PNG画像読み込み: {load_time:.3f}秒 ({image.size[0]}x{image.size[1]})")
            
            # Straight Alphaに設定（Premultipliedではなく）
            image.alpha_mode = 'STRAIGHT'
            
            # 画像をBlendファイルに埋め込み
            pack_start = time.time()
            image.pack()
            pack_time = time.time() - pack_start
            if debug_mode:
                self.report({'INFO'}, f"画像パック: {pack_time:.3f}秒")
            
            # 一時ファイルを削除（オプション）
            try:
                os.remove(image_path)
                if debug_mode:
                    self.report({'INFO'}, f"一時ファイル削除: {image_path}")
            except:
                pass  # 削除に失敗しても処理を継続
            
            total_time = time.time() - start_time
            if debug_mode:
                self.report({'INFO'}, f"[完了] 総処理時間: {total_time:.3f}秒")
            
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
        
        # レイヤーIDを画像名として使用しているので、該当画像を探す
        image_name = selected_layer.layer_id
        
        if image_name not in bpy.data.images:
            self.report({'ERROR'}, f"画像 '{image_name}' が見つかりません。先にConvert to Blender Imageを実行してください")
            return {'CANCELLED'}
        
        image = bpy.data.images[image_name]
        
        try:
            # Blender画像を一時PNGファイルとして保存
            temp_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
            temp_path = temp_file.name
            temp_file.close()
            
            # 画像を一時ファイルとして保存
            save_start = time.time()
            image.save_render(temp_path, scene=context.scene)
            save_time = time.time() - save_start
            
            if debug_mode:
                self.report({'INFO'}, f"画像をPNGとして保存: {save_time:.3f}秒 → {temp_path}")
            
            # Kritaにレイヤー画像を送信（ファイルパス）
            client = get_client(context)
            if not client.connect():
                self.report({'ERROR'}, "Kritaサーバーに接続できません")
                return {'CANCELLED'}
            
            try:
                send_start = time.time()
                success = client.set_layer_image(selected_layer.layer_id, temp_path)
                send_time = time.time() - send_start
                
                if debug_mode:
                    self.report({'INFO'}, f"Kritaへの送信: {send_time:.3f}秒")
            finally:
                client.disconnect()
            
            # 一時ファイルを削除
            try:
                os.remove(temp_path)
                if debug_mode:
                    self.report({'INFO'}, f"一時ファイル削除: {temp_path}")
            except:
                pass  # 削除に失敗しても処理を継続
            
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


# レイヤー操作関連のクラスリスト（登録用）
layer_operator_classes = [
    KRITA_OT_refresh_layers,
    KRITA_OT_toggle_layer_visibility,
    KRITA_OT_set_layer_opacity,
    KRITA_OT_layer_to_image_filepath,
    KRITA_OT_layer_to_image,
    KRITA_OT_image_to_layer,
    KRITA_OT_select_layer,
]