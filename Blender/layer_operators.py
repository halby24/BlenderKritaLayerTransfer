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
from .external_addon_utils import get_ucupaint_importer, find_active_yp_node, ExternalAddonError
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
        # データが辞書でない場合はスキップ
        if not isinstance(layer_data, dict):
            print(f"Skipping non-dict layer data: {layer_data}")
            continue
        
        # 階層構造をデバッグ出力
        layer_name = layer_data.get('name', 'Unknown')
        layer_type = layer_data.get('type', 'unknown')
        indent = "  " * depth
        print(f"{indent}├─ [{layer_type}] {layer_name}")
        
        if layer_type == 'grouplayer' and 'children' in layer_data:
            children = layer_data.get('children', [])
            if children:
                print(f"{indent}│  └─ 子レイヤー数: {len(children)}")
        
        # デバッグ用詳細ログ
        if depth == 0:  # ルートレベルのみ詳細表示
            print(f"Layer data keys: {list(layer_data.keys())}")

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
                print(f"{indent}│  ↓ 子レイヤーを再帰処理中...")
                # 子レイヤーも逆順に処理
                reversed_children = list(reversed(children))
                child_count = _flatten_layer_structure(
                    reversed_children,
                    krita_layers_collection,
                    depth + 1,
                    full_path
                )
                total_count += child_count
                print(f"{indent}│  ✓ グループ '{full_path}' に {child_count} 個の子レイヤーを追加")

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

        # 階層構造デバッグ出力開始
        print("=" * 50)
        print("Krita階層構造デバッグ:")
        print(f"受信したレイヤー数: {len(layers_list)}")
        print("-" * 30)

        # Kritaのレイヤー順序をBlender表示順序に合わせるため逆順に処理
        reversed_layers_list = list(reversed(layers_list))
        
        # 階層構造をフラットに変換してレイヤー情報を追加
        total_layers = _flatten_layer_structure(reversed_layers_list, props.krita_layers)
        
        print("-" * 30)
        print(f"フラット化後のレイヤー総数: {total_layers}")
        print("=" * 50)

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

        # ucupaintの利用可能性チェック
        ucupaint = get_ucupaint_importer()
        if not ucupaint.is_available():
            # デバッグ情報を表示
            debug_info = ucupaint.debug_availability()
            self.report({'ERROR'}, "ucupaintアドオンが利用できません")
            self.report({'INFO'}, f"デバッグ情報: 読み込み済みモジュール {len(debug_info['loaded_modules'])} 個")
            return {'CANCELLED'}

        # アクティブなY Paintノードを取得
        yp_result = find_active_yp_node(context)
        if not yp_result:
            self.report({'ERROR'}, "ucupaintのY Paintノードが見つかりません")
            return {'CANCELLED'}

        yp_node, yp = yp_result

        # グループ切り替え検出とクリーンアップ
        current_group_id = selected_layer.layer_id
        is_group_change = self._detect_group_change(props, current_group_id)
        
        if is_group_change and props.auto_cleanup_on_group_change:
            cleanup_result = self._auto_cleanup_layers(yp, ucupaint, props)
            if cleanup_result['cleaned_count'] > 0:
                print(f"🧹 グループ切り替え検出 - {cleanup_result['cleaned_count']}個のレイヤーを自動クリーンアップ")
                self.report({'INFO'}, f"グループ切り替え: 既存の{cleanup_result['cleaned_count']}個のレイヤーをクリーンアップしました")
        elif is_group_change and not props.auto_cleanup_on_group_change:
            print(f"ℹ️ グループ切り替え検出（自動クリーンアップ無効）: '{props.active_group_name}' → '{selected_layer.layer_name}'")
            self.report({'INFO'}, f"グループ切り替え検出（既存レイヤーは保持されます）")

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
            # 階層構造を考慮したインポート
            imported_count = self._import_hierarchy_to_ucupaint(context, group_layers, yp_node.node_tree, ucupaint)
        finally:
            # 更新を再開して一括でノードツリーを更新
            yp.halt_update = False
            yp.halt_reconnect = False

            # ucupaintのノードツリーを再接続・再配置
            ucupaint.reconnect_and_rearrange_nodes(yp_node.node_tree)

        # アクティブグループ情報を保存
        props.active_group_id = selected_layer.layer_id
        props.active_group_name = selected_layer.layer_name.split('/')[-1]
        props.active_group_path = selected_layer.layer_name
        
        print(f"📌 アクティブグループを更新: '{props.active_group_path}' (ID: {props.active_group_id})")

        self.report({'INFO'}, f"グループ '{selected_layer.layer_name}' から {imported_count} 個のレイヤーをインポートしました")
        return {'FINISHED'}
    
    def _detect_group_change(self, props, current_group_id):
        """グループの切り替えを検出"""
        # 初回インポートの場合
        if not props.active_group_id:
            return False
        
        # 同じグループの場合（更新モード）
        if props.active_group_id == current_group_id:
            return False
        
        # 異なるグループの場合（切り替え）
        return True
    
    def _auto_cleanup_layers(self, yp, ucupaint_importer, props):
        """ucupaintレイヤーの自動クリーンアップ"""
        cleanup_result = {
            'cleaned_count': 0,
            'cleaned_images': [],
            'errors': []
        }
        
        try:
            layer_count = len(yp.layers)
            
            # レイヤーが存在しない場合は何もしない
            if layer_count == 0:
                return cleanup_result
            
            print(f"🧹 自動クリーンアップ開始: {layer_count}個のレイヤーを削除")
            
            # ucupaintのLayer moduleをインポート
            layer_module = ucupaint_importer._import_layer_module()
            if not hasattr(layer_module, 'remove_layer'):
                cleanup_result['errors'].append("ucupaintのremove_layer関数が見つかりません")
                return cleanup_result
            
            # 削除前に画像情報を記録
            removed_images = []
            
            # 全レイヤーを後ろから削除
            for i in range(layer_count - 1, -1, -1):
                try:
                    layer = yp.layers[i]
                    layer_name = layer.name if hasattr(layer, 'name') else f"Layer {i}"
                    
                    # レイヤーに関連する画像を記録
                    if hasattr(layer, 'image_name') and layer.image_name:
                        image = bpy.data.images.get(layer.image_name)
                        if image:
                            removed_images.append(image.name)
                    
                    # ucupaintの標準関数でレイヤーを削除
                    remove_layer_func = layer_module.remove_layer
                    remove_layer_func(yp, i, remove_on_disk=False)
                    cleanup_result['cleaned_count'] += 1
                    
                except Exception as e:
                    cleanup_result['errors'].append(f"レイヤー {i}: {str(e)}")
                    continue
            
            # Krita関連画像をクリーンアップ
            cleanup_result['cleaned_images'] = self._cleanup_krita_images_silent(removed_images)
            
            # ucupaintの状態をリセット
            self._reset_ucupaint_state(yp)
            
            # アクティブグループ情報をクリア（新しいグループで上書きされる）
            props.active_group_id = ""
            props.active_group_name = ""
            props.active_group_path = ""
            
        except Exception as e:
            cleanup_result['errors'].append(f"クリーンアップエラー: {str(e)}")
        
        return cleanup_result
    
    
    def _cleanup_krita_images_silent(self, removed_image_names):
        """Krita関連画像を静かにクリーンアップ"""
        cleaned_count = 0
        
        for image_name in removed_image_names:
            try:
                image = bpy.data.images.get(image_name)
                if image and hasattr(image, 'get'):
                    # Krita関連のカスタムプロパティがある画像
                    if image.get('krita_layer_id') or image.get('krita_layer_path'):
                        # 画像が他で使用されていないかチェック
                        if image.users == 0:
                            bpy.data.images.remove(image)
                            cleaned_count += 1
                        else:
                            # カスタムプロパティのみクリア
                            if 'krita_layer_id' in image:
                                del image['krita_layer_id']
                            if 'krita_layer_path' in image:
                                del image['krita_layer_path']
            except Exception:
                continue
        
        return cleaned_count
    
    def _reset_ucupaint_state(self, yp):
        """ucupaintの内部状態をリセット"""
        try:
            # アクティブレイヤーインデックスをリセット
            if hasattr(yp, 'active_layer_index'):
                yp.active_layer_index = -1
            
            # アクティブチャンネルインデックスをリセット
            if hasattr(yp, 'active_channel_index'):
                yp.active_channel_index = -1
            
            # その他の状態をリセット
            if hasattr(yp, 'active_mask_index'):
                yp.active_mask_index = -1
                
            if hasattr(yp, 'active_modifier_index'):
                yp.active_modifier_index = -1
                
            print("🔄 ucupaint状態リセット完了")
            
        except Exception as e:
            print(f"⚠️ ucupaint状態リセット中にエラー: {str(e)}")

    def _collect_group_children(self, all_layers, group_layer):
        """グループ以下の子レイヤーを再帰的に収集"""
        children = []
        group_path = group_layer.layer_name
        
        print(f"=== グループ子レイヤー収集デバッグ ===")
        print(f"対象グループパス: '{group_path}'")
        print(f"全レイヤー数: {len(all_layers)}")
        print("レイヤー一覧:")

        for i, layer in enumerate(all_layers):
            print(f"  [{i}] '{layer.layer_name}' ({layer.layer_type})")
            # グループのパス以下にあるレイヤーを収集
            if layer.layer_name.startswith(group_path + '/'):
                children.append(layer)
                print(f"      ✓ 収集対象")
            else:
                print(f"      - スキップ")
        
        print(f"収集されたレイヤー数: {len(children)}")
        for child in children:
            print(f"  → '{child.layer_name}' ({child.layer_type})")
        print("=" * 40)

        return children
    
    def _import_hierarchy_to_ucupaint(self, context, group_layers, node_tree, ucupaint_importer):
        """階層構造を保持してucupaintにインポート"""
        imported_count = 0
        layer_map = {}  # Krita layer_path → ucupaint layer name (not index)
        created_layers = []  # (layer_object, krita_path, parent_path) のリスト
        
        # 階層構造を解析してフラット化
        hierarchy = self._build_hierarchy_structure(group_layers)
        
        # フラット化結果を表示
        print(f"🏗️ 階層構造インポート開始")
        print(f"階層レイヤー数: {len(hierarchy)}")
        print("=" * 50)
        
        # ucupaintは新しいレイヤーを先頭に挿入するため、逆順で作成
        reversed_hierarchy = list(reversed(hierarchy))
        print(f"📋 ucupaint用逆順作成順序:")
        for i, layer_info in enumerate(reversed_hierarchy):
            layer_type = "🗂️" if layer_info['is_group'] else "🎨"
            layer_name = layer_info['layer'].layer_name.split('/')[-1]
            parent_info = f" (parent: {layer_info['parent_path']})" if layer_info['parent_path'] else " (root)"
            print(f"  [{i:2d}] {layer_type} {layer_name}{parent_info}")
        print("=" * 50)
        
        # 第1フェーズ: 全レイヤーを逆順で作成（親子関係なし）
        for layer_info in reversed_hierarchy:
            try:
                layer_obj = self._create_layer_without_hierarchy(
                    context, layer_info, node_tree, ucupaint_importer
                )
                if layer_obj:
                    krita_path = layer_info['layer'].layer_name
                    parent_path = layer_info.get('parent_path')
                    created_layers.append((layer_obj, krita_path, parent_path))
                    layer_map[krita_path] = layer_obj.name  # 名前で管理
                    imported_count += 1
            except Exception as e:
                print(f"❌ レイヤー作成エラー: {layer_info['layer'].layer_name} - {str(e)}")
                continue
        
        print(f"✅ 第1フェーズ完了: {imported_count}個のレイヤー作成")
        
        # レイヤー作成直後のparent_idx状態を確認
        yp = node_tree.yp
        print(f"🔍 第1フェーズ後のparent_idx状態:")
        for i, layer in enumerate(yp.layers):
            print(f"  [{i}] {layer.name}: parent_idx = {layer.parent_idx}")
        
        # 第2フェーズ: デバッグ出力
        print(f"📊 第2フェーズ: デバッグ出力")
        
        # 期待されるレイヤー順序をデバッグ出力
        yp = node_tree.yp
        print(f"📋 現在のucupaintレイヤー順序:")
        for i, layer in enumerate(yp.layers):
            print(f"  [{i:2d}] {layer.name}")
        print("=" * 50)
        
        # 第3フェーズ: レイヤー順序を調整（親が上位になるように）
        print(f"🔄 第3フェーズ: レイヤー順序調整開始")
        self._reorder_layers_for_hierarchy(node_tree, hierarchy)
        
        # 第4フェーズ: 親子関係を設定
        print(f"🔗 第4フェーズ: 親子関係設定開始")
        # レイヤー順序調整後、正しいレイヤーオブジェクトで親子関係を設定
        self._set_hierarchy_relationships_after_reorder(node_tree, hierarchy, layer_map)
        
        print(f"✅ 階層構造インポート完了: {imported_count}個のレイヤー")
        
        # ucupaintレイヤー構造をデバッグ出力
        debug_ucupaint_structure(context)
        
        return imported_count
    
    def _create_layer_without_hierarchy(self, context, layer_info, node_tree, ucupaint_importer):
        """階層なしでレイヤーを作成（第1フェーズ用）"""
        layer_item = layer_info['layer']
        layer_name = layer_item.layer_name.split('/')[-1]  # 最後の部分のみを名前として使用
        
        print(f"🏗️ レイヤー作成: '{layer_name}' (type: {layer_item.layer_type})")
        
        if layer_info['is_group']:
            # Group Layerを作成
            return self._create_group_layer_simple(layer_name, node_tree, ucupaint_importer)
        else:
            # 通常のレイヤーを作成
            return self._create_paint_layer_simple(context, layer_item, layer_name, node_tree, ucupaint_importer)
    
    def _set_hierarchy_relationships_after_reorder(self, node_tree, hierarchy, layer_map):
        """レイヤー順序調整後に親子関係を設定"""
        yp = node_tree.yp
        
        # まず全レイヤーのparent_idxを-1にリセット
        print(f"🔄 親子関係リセット中...")
        for layer in yp.layers:
            if layer.type != 'GROUP':  # グループ以外のレイヤーのみリセット
                old_parent_idx = layer.parent_idx
                layer.parent_idx = -1
                if old_parent_idx != -1:
                    print(f"   リセット: '{layer.name}' parent_idx: {old_parent_idx} → -1")
        
        print(f"📋 階層に基づく親子関係設定:")
        for layer_info in hierarchy:
            layer_name = layer_info['layer'].layer_name.split('/')[-1]
            parent_path = layer_info.get('parent_path')
            
            print(f"   処理中: '{layer_name}' (parent_path: {parent_path})")
            
            if parent_path:
                # 現在のレイヤーオブジェクトを名前で検索
                layer_obj = None
                for layer in yp.layers:
                    if layer.name == layer_name:
                        layer_obj = layer
                        break
                
                if layer_obj:
                    # 親レイヤーを名前で検索
                    parent_layer_name = layer_map.get(parent_path)
                    if parent_layer_name:
                        parent_idx = self._find_layer_index_by_name(yp, parent_layer_name)
                        if parent_idx >= 0:
                            layer_obj.parent_idx = parent_idx
                            print(f"   🔗 親子関係設定: '{layer_name}' -> 親[{parent_idx}] '{parent_layer_name}'")
                        else:
                            print(f"   ❌ 親レイヤーが見つかりません: '{parent_layer_name}'")
                    else:
                        print(f"   ❌ 親パスが見つかりません: '{parent_path}'")
                else:
                    print(f"   ❌ レイヤーが見つかりません: '{layer_name}'")
    
    def _set_hierarchy_relationships(self, node_tree, created_layers, layer_map):
        """全レイヤー作成後に親子関係を設定（第2フェーズ用）"""
        yp = node_tree.yp
        
        # デバッグ: created_layersの内容を表示
        print(f"📋 created_layers内容 ({len(created_layers)}個):")
        for i, (layer_obj, krita_path, parent_path) in enumerate(created_layers):
            print(f"  [{i}] {layer_obj.name}: krita_path='{krita_path}', parent_path='{parent_path}'")
        
        for layer_obj, krita_path, parent_path in created_layers:
            if parent_path:
                # 親レイヤーを名前で検索
                parent_layer_name = layer_map.get(parent_path)
                if parent_layer_name:
                    # 現在のインデックスで親レイヤーを検索
                    parent_idx = self._find_layer_index_by_name(yp, parent_layer_name)
                    if parent_idx >= 0:
                        layer_obj.parent_idx = parent_idx
                        print(f"   🔗 親子関係設定: '{layer_obj.name}' -> 親[{parent_idx}] '{parent_layer_name}'")
                    else:
                        print(f"   ❌ 親レイヤーが見つかりません: '{parent_layer_name}'")
                else:
                    print(f"   ❌ 親パスが見つかりません: '{parent_path}'")
    
    def _find_layer_index_by_name(self, yp, layer_name):
        """レイヤー名でインデックスを検索"""
        for i, layer in enumerate(yp.layers):
            if layer.name == layer_name:
                return i
        return -1
    
    def _create_group_layer_simple(self, layer_name, node_tree, ucupaint_importer):
        """Group Layerを作成（親子関係なし）"""
        try:
            print(f"📁 Group Layer作成: '{layer_name}'")
            
            layer = ucupaint_importer.add_new_layer(
                group_tree=node_tree,
                layer_name=layer_name,
                layer_type='GROUP'
            )
            
            if layer:
                print(f"✅ Group Layer作成完了: '{layer_name}'")
                return layer
            else:
                print(f"❌ Group Layer作成失敗: '{layer_name}'")
                return None
        except Exception as e:
            print(f"❌ Group Layer作成エラー: '{layer_name}' - {str(e)}")
            return None
    
    def _create_paint_layer_simple(self, context, layer_item, layer_name, node_tree, ucupaint_importer):
        """Paint Layerを作成（親子関係なし）"""
        try:
            print(f"🎨 Paint Layer作成: '{layer_name}'")
            
            # 既存画像をチェック
            existing_image = self._find_existing_image_by_krita_id(layer_item.layer_id)
            
            if existing_image:
                # 既存画像を使用
                if self._update_existing_image(context, layer_item, existing_image):
                    layer = ucupaint_importer.add_new_layer(
                        group_tree=node_tree,
                        layer_name=layer_name,
                        layer_type='IMAGE',
                        image=existing_image
                    )
                    
                    if layer:
                        print(f"✅ Paint Layer作成完了（既存画像使用）: '{layer_name}'")
                        return layer
                return None
            
            # 新規画像作成
            image_path = self._get_layer_image_path(context, layer_item)
            if not image_path:
                print(f"⚠️ 画像パス取得失敗: '{layer_name}' - 空の画像を作成します")
                # 空の画像を作成
                image = bpy.data.images.new(name=layer_name, width=1024, height=1024, alpha=True)
                image.generated_type = 'BLANK'
                image.generated_color = (0.0, 0.0, 0.0, 0.0)  # 透明
            else:
                # 外部画像として読み込み
                image = bpy.data.images.load(image_path, check_existing=False)
                image.name = layer_name
            
            # KritaレイヤーIDをカスタムプロパティとして保存
            image['krita_layer_id'] = layer_item.layer_id
            image['krita_layer_path'] = layer_item.layer_name
            
            # 相対パスに変換
            if bpy.data.filepath != '':
                try:
                    image.filepath = bpy.path.relpath(image.filepath)
                except:
                    pass
            
            # ucupaintレイヤー作成
            layer = ucupaint_importer.add_new_layer(
                group_tree=node_tree,
                layer_name=layer_name,
                layer_type='IMAGE',
                image=image
            )
            
            if layer:
                print(f"✅ Paint Layer作成完了: '{layer_name}'")
                return layer
            else:
                print(f"❌ Paint Layer作成失敗: '{layer_name}'")
                return None
                
        except Exception as e:
            print(f"❌ Paint Layer作成エラー: '{layer_name}' - {str(e)}")
            return None
    
    def _build_hierarchy_structure(self, group_layers):
        """Kritaの階層構造を解析してインポート順序を決定（Kritaの元の順序を保持）"""
        hierarchy = []
        
        print(f"📋 Kritaの元の順序でフラット化:")
        
        # Kritaの元の順序を保持してフラット化
        for i, layer in enumerate(group_layers):
            # 親パスを計算（選択したグループより上の階層のみを親とする）
            path_parts = layer.layer_name.split('/')
            if len(path_parts) > 2:  # body/body_shading/center_line の場合
                parent_path = '/'.join(path_parts[:-1])
            else:
                parent_path = None  # 選択グループの直下の場合は親なし
            
            depth = layer.layer_name.count('/')
            is_group = (layer.layer_type == 'grouplayer')
            layer_name = layer.layer_name.split('/')[-1]
            
            layer_info = {
                'layer': layer,
                'depth': depth,
                'parent_path': parent_path,
                'is_group': is_group
            }
            hierarchy.append(layer_info)
            
            # デバッグ出力
            layer_type = "🗂️" if is_group else "🎨"
            parent_info = f" (parent: {parent_path})" if parent_path else " (root)"
            print(f"  [{i:2d}] {layer_type} {layer_name}{parent_info}")
        
        print(f"元の順序合計: {len(hierarchy)}個のレイヤー")
        
        return hierarchy
    
    def _reorder_layers_for_hierarchy(self, node_tree, hierarchy):
        """レイヤー順序を階層に適した順序に調整"""
        yp = node_tree.yp
        
        # 目標順序：Kritaの元の順序
        target_order = [layer_info['layer'].layer_name.split('/')[-1] for layer_info in hierarchy]
        print(f"📋 目標順序: {target_order}")
        
        # 現在の順序
        current_order = [layer.name for layer in yp.layers]
        print(f"📋 現在順序: {current_order}")
        
        # ucupaintのレイヤー移動機能を使用して順序を調整
        try:
            # Blenderの標準的なリスト操作でレイヤーを並び替え
            # 目標順序に合わせて一つずつ移動
            for target_index, target_name in enumerate(target_order):
                # 現在のそのレイヤーの位置を見つける
                current_index = -1
                for i, layer in enumerate(yp.layers):
                    if layer.name == target_name:
                        current_index = i
                        break
                
                if current_index != -1 and current_index != target_index:
                    # レイヤーを目標位置に移動
                    print(f"🔄 移動: '{target_name}' [{current_index}] → [{target_index}]")
                    yp.layers.move(current_index, target_index)
                    
        except Exception as e:
            print(f"❌ レイヤー順序調整エラー: {str(e)}")
        
        # 調整後の順序を確認
        final_order = [layer.name for layer in yp.layers]
        print(f"📋 調整後順序: {final_order}")
    
    def _create_layer_with_hierarchy(self, context, layer_info, node_tree, ucupaint_importer, layer_map):
        """階層情報を考慮してレイヤーを作成"""
        layer = layer_info['layer']
        layer_name = layer.layer_name.split('/')[-1]  # 最後の部分のみを名前として使用
        
        print(f"🏗️ レイヤー作成: '{layer_name}' (type: {layer.layer_type})")
        
        # 親レイヤーのインデックスを取得
        parent_idx = -1
        if layer_info['parent_path']:
            parent_idx = self._find_parent_layer_index(layer_info['parent_path'], layer_map)
            print(f"   親レイヤーインデックス: {parent_idx}")
        
        if layer_info['is_group']:
            # Group Layerを作成
            return self._create_group_layer(layer_name, node_tree, ucupaint_importer, layer_map, layer_info, parent_idx)
        else:
            # 通常のレイヤーを作成
            return self._create_paint_layer(context, layer, layer_name, node_tree, ucupaint_importer, layer_map, parent_idx)
    
    def _find_parent_layer_index(self, parent_path, layer_map):
        """親レイヤーのインデックスを検索"""
        # layer_mapから親のパスに対応するレイヤーを検索
        for krita_path, ucupaint_idx in layer_map.items():
            if krita_path == parent_path:
                return ucupaint_idx
        return -1
    
    def _create_group_layer(self, layer_name, node_tree, ucupaint_importer, layer_map, layer_info, parent_idx):
        """Group Layerを作成"""
        try:
            print(f"📁 Group Layer作成: '{layer_name}'")
            
            # 追加前のレイヤー数を記録
            yp = node_tree.yp
            layer_count_before = len(yp.layers)
            
            # ucupaintのGroup Layer作成
            layer = ucupaint_importer.add_new_layer(
                group_tree=node_tree,
                layer_name=layer_name,
                layer_type='GROUP'
            )
            
            if layer:
                # 追加後のレイヤー数から新しいレイヤーのインデックスを推定
                layer_count_after = len(yp.layers)
                print(f"   デバッグ: レイヤー数変化: {layer_count_before} → {layer_count_after}")
                
                # 新しいレイヤーのインデックスを決定
                if layer_count_after > layer_count_before:
                    # 新しいレイヤーが追加された場合、追加位置を特定
                    # ucupaintは新しいレイヤーを先頭に挿入する可能性があるため、
                    # レイヤー名で確認
                    layer_idx = -1
                    for i, existing_layer in enumerate(yp.layers):
                        print(f"     yp.layers[{i}]: {existing_layer.name}")
                        if existing_layer.name == layer_name:
                            layer_idx = i
                            print(f"       ✓ 一致！インデックス: {i}")
                            break
                    
                    if layer_idx == -1:
                        # 名前で見つからない場合は最初に追加されたと仮定
                        layer_idx = 0
                        print(f"   デバッグ: 名前で見つからないため最初(0)を使用")
                else:
                    # レイヤー数が増えていない（エラー）
                    print(f"   ❌ エラー: レイヤーが追加されていません")
                    layer_idx = -1
                
                print(f"   デバッグ: 確定インデックス: {layer_idx}")
                
                if layer_idx >= 0:
                    layer_map[layer_info['layer'].layer_name] = layer_idx
                
                # 親子関係を設定
                if parent_idx >= 0:
                    layer.parent_idx = parent_idx
                    print(f"   親子関係設定: parent_idx = {parent_idx}")
                
                print(f"✅ Group Layer作成完了: '{layer_name}' (index: {layer_idx})")
                return True
            else:
                print(f"❌ Group Layer作成失敗: '{layer_name}'")
                return False
                
        except Exception as e:
            print(f"❌ Group Layer作成エラー: '{layer_name}' - {str(e)}")
            return False
    
    def _create_paint_layer(self, context, layer_item, layer_name, node_tree, ucupaint_importer, layer_map, parent_idx):
        """通常のレイヤー（paintlayer）を作成"""
        try:
            print(f"🎨 Paint Layer作成: '{layer_name}'")
            
            # 既存画像をチェック
            existing_image = self._find_existing_image_by_krita_id(layer_item.layer_id)
            if existing_image:
                print(f"🔄 既存画像を発見: '{existing_image.name}' - 更新モードで処理")
                success = self._update_existing_image(context, layer_item, existing_image)
                if success:
                    # 既存画像を使用してレイヤー作成
                    layer = ucupaint_importer.add_new_layer(
                        group_tree=node_tree,
                        layer_name=layer_name,
                        layer_type='IMAGE',
                        image=existing_image
                    )
                    
                    if layer:
                        yp = node_tree.yp
                        # 作成されたレイヤーの正確なインデックスを取得
                        common_module = ucupaint_importer._import_common_module()
                        print(f"   デバッグ: yp.layers総数: {len(yp.layers)}")
                        print(f"   デバッグ: 作成されたレイヤー: {layer} (name: {layer.name})")
                        
                        layer_idx = common_module.get_layer_index(layer)
                        print(f"   デバッグ: get_layer_index結果: {layer_idx}")
                        
                        # 代替方法: 名前でレイヤーを検索
                        actual_layer_idx = -1
                        for i, existing_layer in enumerate(yp.layers):
                            if existing_layer.name == layer.name:
                                actual_layer_idx = i
                                break
                        
                        print(f"   デバッグ: 名前検索によるインデックス: {actual_layer_idx}")
                        
                        # 名前検索の結果を使用
                        if actual_layer_idx >= 0:
                            layer_idx = actual_layer_idx
                        else:
                            # フォールバック: 最後のインデックス
                            layer_idx = len(yp.layers) - 1
                            print(f"   デバッグ: フォールバック - 最後のインデックス: {layer_idx}")
                        
                        layer_map[layer_item.layer_name] = layer_idx
                        
                        # 親子関係を設定
                        if parent_idx >= 0:
                            layer.parent_idx = parent_idx
                            print(f"   親子関係設定（既存画像）: parent_idx = {parent_idx}")
                        print(f"✅ Paint Layer作成完了（既存画像使用）: '{layer_name}' (index: {layer_idx})")
                        return True
                return False
            
            # 新規画像作成
            image_path = self._get_layer_image_path(context, layer_item)
            if not image_path:
                print(f"❌ 画像パス取得失敗: '{layer_name}'")
                return False
            
            # 外部画像として読み込み
            image = bpy.data.images.load(image_path, check_existing=False)
            image.name = layer_name
            
            # KritaレイヤーIDをカスタムプロパティとして保存
            image['krita_layer_id'] = layer_item.layer_id
            image['krita_layer_path'] = layer_item.layer_name
            
            # 相対パスに変換
            if bpy.data.filepath != '':
                try:
                    image.filepath = bpy.path.relpath(image.filepath)
                except:
                    pass
            
            # 追加前のレイヤー数を記録
            yp = node_tree.yp
            layer_count_before = len(yp.layers)
            
            # ucupaintレイヤー作成
            layer = ucupaint_importer.add_new_layer(
                group_tree=node_tree,
                layer_name=layer_name,
                layer_type='IMAGE',
                image=image
            )
            
            if layer:
                # 追加後のレイヤー数から新しいレイヤーのインデックスを推定
                layer_count_after = len(yp.layers)
                print(f"   デバッグ: レイヤー数変化: {layer_count_before} → {layer_count_after}")
                
                # 新しいレイヤーのインデックスを決定
                if layer_count_after > layer_count_before:
                    # 新しいレイヤーが追加された場合、追加位置を特定
                    layer_idx = -1
                    for i, existing_layer in enumerate(yp.layers):
                        print(f"     yp.layers[{i}]: {existing_layer.name}")
                        if existing_layer.name == layer_name:
                            layer_idx = i
                            print(f"       ✓ 一致！インデックス: {i}")
                            break
                    
                    if layer_idx == -1:
                        # 名前で見つからない場合は最初に追加されたと仮定
                        layer_idx = 0
                        print(f"   デバッグ: 名前で見つからないため最初(0)を使用")
                else:
                    # レイヤー数が増えていない（エラー）
                    print(f"   ❌ エラー: レイヤーが追加されていません")
                    layer_idx = -1
                
                print(f"   デバッグ: 確定インデックス: {layer_idx}")
                
                if layer_idx >= 0:
                    layer_map[layer_item.layer_name] = layer_idx
                
                # 親子関係を設定
                if parent_idx >= 0:
                    layer.parent_idx = parent_idx
                    print(f"   親子関係設定（新規画像）: parent_idx = {parent_idx}")
                print(f"✅ Paint Layer作成完了: '{layer_name}' (index: {layer_idx})")
                return True
            else:
                print(f"❌ Paint Layer作成失敗: '{layer_name}'")
                return False
                
        except Exception as e:
            print(f"❌ Paint Layer作成エラー: '{layer_name}' - {str(e)}")
            return False
    
    def _find_existing_image_by_krita_id(self, krita_layer_id):
        """KritaレイヤーIDで既存画像を検索"""
        for image in bpy.data.images:
            if hasattr(image, 'get') and image.get('krita_layer_id') == krita_layer_id:
                return image
        return None
    
    def _update_existing_image(self, context, layer_item, existing_image):
        """既存画像を更新（Kritaから新しい画像データをリロード）"""
        try:
            print(f"🔄 既存画像更新中: '{existing_image.name}'")
            
            # Kritaから最新の画像データを取得
            image_path = self._get_layer_image_path(context, layer_item)
            if not image_path:
                print(f"❌ 更新用画像パス取得失敗: '{layer_item.layer_name}'")
                return False
            
            print(f"✅ 更新用画像パス取得成功: {image_path}")
            
            # 既存画像のファイルパスを更新してリロード
            existing_image.filepath = image_path
            
            # 相対パスに変換
            if bpy.data.filepath != '':
                try:
                    existing_image.filepath = bpy.path.relpath(existing_image.filepath)
                except:
                    pass
            
            # 画像をリロード
            existing_image.reload()
            
            # カスタムプロパティを更新
            existing_image['krita_layer_id'] = layer_item.layer_id
            existing_image['krita_layer_path'] = layer_item.layer_name
            
            print(f"✅ 既存画像更新完了: '{existing_image.name}'")
            self.report({'INFO'}, f"既存画像 '{existing_image.name}' を更新しました")
            
            return True
            
        except Exception as e:
            print(f"❌ 既存画像更新エラー: {str(e)}")
            self.report({'WARNING'}, f"既存画像 '{existing_image.name}' の更新に失敗: {str(e)}")
            return False

    def _import_layer_to_ucupaint(self, context, layer_item, group_tree, ucupaint_importer):
        """単一レイヤーをucupaintにインポート"""
        try:
            print(f"📥 レイヤーインポート試行: '{layer_item.layer_name}'")
            
            # 既存画像をチェック
            existing_image = self._find_existing_image_by_krita_id(layer_item.layer_id)
            if existing_image:
                print(f"🔄 既存画像を発見: '{existing_image.name}' - 更新モードで処理")
                return self._update_existing_image(context, layer_item, existing_image)
            
            # Kritaからレイヤー画像を取得
            image_path = self._get_layer_image_path(context, layer_item)
            if not image_path:
                print(f"❌ 画像パス取得失敗: '{layer_item.layer_name}'")
                return False

            print(f"✅ 画像パス取得成功: {image_path}")

            # 外部画像として読み込み
            image = bpy.data.images.load(image_path, check_existing=False)
            
            # レイヤー名から階層を除いた名前を取得
            layer_name = layer_item.layer_name.split('/')[-1]
            
            # 画像名をレイヤー名に設定
            image.name = layer_name
            
            # KritaレイヤーIDをカスタムプロパティとして保存
            image['krita_layer_id'] = layer_item.layer_id
            image['krita_layer_path'] = layer_item.layer_name

            # 相対パスに変換（ucupaintの標準）
            if bpy.data.filepath != '':
                try:
                    image.filepath = bpy.path.relpath(image.filepath)
                except:
                    pass

            print(f"🎨 ucupaintレイヤー作成中: '{layer_name}'")

            # ucupaintレイヤーを作成
            layer = ucupaint_importer.add_new_layer(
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

            print(f"✅ ucupaintレイヤー作成成功: '{layer_name}'")
            return layer is not None

        except ExternalAddonError as e:
            self.report({'ERROR'}, str(e))
            return False
        except Exception as e:
            self.report({'WARNING'}, f"レイヤー '{layer_item.layer_name}' のインポートに失敗: {str(e)}")
            return False

    def _get_layer_image_path(self, context, layer_item):
        """Kritaからレイヤー画像のファイルパスを取得"""
        try:
            print(f"🔗 Kritaサーバーに接続中: レイヤー '{layer_item.layer_name}' (ID: {layer_item.layer_id})")
            
            client = get_client(context)
            if not client.connect():
                print(f"❌ Kritaサーバー接続失敗")
                return None

            try:
                # Kritaにレイヤー画像をエクスポートしてもらい、ファイルパスを取得
                print(f"📸 レイヤー画像取得中: {layer_item.layer_id}")
                image_path = client.get_layer_image(layer_item.layer_id)
                print(f"✅ 画像パス取得成功: {image_path}")
                return image_path
            finally:
                client.disconnect()

        except Exception as e:
            error_msg = str(e)
            print(f"❌ レイヤー画像取得エラー: {error_msg}")
            
            # "Layer has no bounds" エラーの場合は特別な処理
            if "Layer has no bounds" in error_msg:
                print(f"⚠️  レイヤー '{layer_item.layer_name}' は空のレイヤーです（描画内容なし）")
                self.report({'INFO'}, f"レイヤー '{layer_item.layer_name}' は空のため、スキップしました")
            
            return None


class KRITA_OT_cleanup_ucupaint_layers(Operator):
    """ucupaintレイヤーを全てクリーンアップ"""
    bl_idname = "krita.cleanup_ucupaint_layers"
    bl_label = "Cleanup Ucupaint Layers"
    bl_description = "現在のマテリアルからucupaintレイヤーを全て削除します"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            # アクティブなY Paintノードを検索
            yp_result = find_active_yp_node(context)
            if not yp_result:
                self.report({'WARNING'}, "アクティブなucupaint (Y Paint) ノードが見つかりません")
                return {'CANCELLED'}
            
            yp_node, yp = yp_result
            print(f"🧹 ucupaintレイヤークリーンアップ開始: マテリアル '{context.object.active_material.name}'")
            
            # ucupaintインポーターを取得
            ucupaint_importer = get_ucupaint_importer()
            if not ucupaint_importer.is_available():
                self.report({'ERROR'}, "ucupaintアドオンが利用できません")
                return {'CANCELLED'}
            
            # レイヤー削除前の状態を記録
            layer_count = len(yp.layers)
            removed_layers = []
            removed_images = []
            
            # ucupaintの標準削除関数をインポート
            try:
                layer_module = ucupaint_importer._import_layer_module()
                if hasattr(layer_module, 'remove_layer'):
                    remove_layer_func = layer_module.remove_layer
                else:
                    self.report({'ERROR'}, "ucupaintのremove_layer関数が見つかりません")
                    return {'CANCELLED'}
            except Exception as e:
                self.report({'ERROR'}, f"ucupaintモジュールインポートエラー: {str(e)}")
                return {'CANCELLED'}
            
            # 全レイヤーを削除
            # レイヤーは後ろから削除する（インデックスの変更を避けるため）
            for i in range(layer_count - 1, -1, -1):
                layer = yp.layers[i]
                layer_name = layer.name if hasattr(layer, 'name') else f"Layer {i}"
                
                try:
                    # レイヤーに関連する画像を記録
                    if hasattr(layer, 'image_name') and layer.image_name:
                        image = bpy.data.images.get(layer.image_name)
                        if image:
                            removed_images.append(image.name)
                    
                    # ucupaintの標準関数でレイヤーを削除
                    remove_layer_func(yp, i, remove_on_disk=False)
                    removed_layers.append(layer_name)
                    print(f"✅ レイヤー削除完了: '{layer_name}'")
                    
                except Exception as e:
                    print(f"❌ レイヤー削除エラー: '{layer_name}' - {str(e)}")
                    continue
            
            # ucupaintの状態をリセット
            self._reset_ucupaint_state_manual(yp)
            
            # ノードツリーを再構築
            try:
                ucupaint_importer.reconnect_and_rearrange_nodes(yp_node.node_tree)
                print("🔗 ノードツリー再接続完了")
            except Exception as e:
                print(f"⚠️ ノードツリー再接続エラー: {str(e)}")
            
            # Krita関連画像の処理
            krita_images_removed = self._cleanup_krita_images(removed_images)
            
            # アクティブグループ情報をクリア
            props = context.scene.krita_transfer_props
            props.active_group_id = ""
            props.active_group_name = ""
            props.active_group_path = ""
            
            # 結果レポート
            total_removed = len(removed_layers)
            if total_removed > 0:
                self.report({'INFO'}, f"クリーンアップ完了: {total_removed}個のレイヤーを削除しました")
                if krita_images_removed > 0:
                    self.report({'INFO'}, f"Krita関連画像 {krita_images_removed}個も削除しました")
            else:
                self.report({'INFO'}, "削除対象のレイヤーがありませんでした")
            
            print(f"🎉 ucupaintクリーンアップ完了: {total_removed}レイヤー削除")
            return {'FINISHED'}
            
        except Exception as e:
            print(f"❌ クリーンアップエラー: {str(e)}")
            self.report({'ERROR'}, f"クリーンアップ処理エラー: {str(e)}")
            return {'CANCELLED'}
    
    def _reset_ucupaint_state_manual(self, yp):
        """手動クリーンアップ用のucupaint状態リセット"""
        try:
            # アクティブレイヤーインデックスをリセット
            if hasattr(yp, 'active_layer_index'):
                yp.active_layer_index = -1
            
            # アクティブチャンネルインデックスをリセット
            if hasattr(yp, 'active_channel_index'):
                yp.active_channel_index = -1
            
            # その他の状態をリセット
            if hasattr(yp, 'active_mask_index'):
                yp.active_mask_index = -1
                
            if hasattr(yp, 'active_modifier_index'):
                yp.active_modifier_index = -1
                
            print("🔄 ucupaint状態リセット完了（手動クリーンアップ）")
            
        except Exception as e:
            print(f"⚠️ ucupaint状態リセット中にエラー: {str(e)}")
    
    
    def _cleanup_krita_images(self, removed_image_names):
        """Krita関連画像のクリーンアップ"""
        krita_images_count = 0
        
        for image_name in removed_image_names:
            image = bpy.data.images.get(image_name)
            if image and hasattr(image, 'get'):
                # Krita関連のカスタムプロパティがある画像を削除
                if image.get('krita_layer_id') or image.get('krita_layer_path'):
                    try:
                        # 画像が他で使用されていないかチェック
                        if image.users == 0:
                            bpy.data.images.remove(image)
                            krita_images_count += 1
                            print(f"🗑️ Krita関連画像削除: '{image_name}'")
                        else:
                            # カスタムプロパティのみクリア
                            if 'krita_layer_id' in image:
                                del image['krita_layer_id']
                            if 'krita_layer_path' in image:
                                del image['krita_layer_path']
                            print(f"🏷️ Krita関連プロパティクリア: '{image_name}'")
                    except Exception as e:
                        print(f"❌ 画像処理エラー: '{image_name}' - {str(e)}")
        
        return krita_images_count


def debug_ucupaint_structure(context):
    """
    ucupaintのレイヤー構造をデバッグ出力するヘルパー関数
    
    Args:
        context: Blenderコンテキスト
    """
    print("\n" + "=" * 60)
    print("🔍 ucupaintレイヤー構造デバッグ出力")
    print("=" * 60)
    
    try:
        # アクティブなY Paintノードを取得
        yp_result = find_active_yp_node(context)
        if not yp_result:
            print("❌ アクティブなucupaint (Y Paint) ノードが見つかりません")
            return
        
        yp_node, yp = yp_result
        layers = yp.layers
        
        if not layers:
            print("📋 ucupaintレイヤーがありません")
            return
        
        print(f"📊 総レイヤー数: {len(layers)}")
        print("-" * 40)
        
        # 各レイヤーの情報を表示
        for i, layer in enumerate(layers):
            # インデントを計算（階層の深さに応じて）
            depth = 0
            parent_idx = layer.parent_idx
            while parent_idx != -1 and parent_idx < len(layers):
                depth += 1
                parent_idx = layers[parent_idx].parent_idx
                if depth > 10:  # 無限ループ防止
                    break
            
            indent = "  " * depth
            
            # レイヤータイプのアイコン
            if layer.type == 'GROUP':
                icon = "🗂️"
                type_name = "Group"
            else:
                icon = "🎨"
                type_name = layer.type
            
            # 親レイヤー情報
            parent_info = ""
            if layer.parent_idx != -1 and layer.parent_idx < len(layers):
                parent_layer = layers[layer.parent_idx]
                parent_info = f" (parent: {parent_layer.name})"
            
            # 基本情報
            print(f"{indent}[{i:2d}] {icon} {layer.name} ({type_name}){parent_info}")
            
            # 詳細情報
            if hasattr(layer, 'enable'):
                print(f"{indent}     visible: {layer.enable}")
            if hasattr(layer, 'blend_mode'):
                print(f"{indent}     blend: {layer.blend_mode}")
            
            # グループレイヤーの場合、子レイヤー数を表示
            if layer.type == 'GROUP':
                children_count = 0
                for j, child in enumerate(layers):
                    if child.parent_idx == i:
                        children_count += 1
                print(f"{indent}     children: {children_count}")
        
        print("-" * 40)
        
        # 階層構造の整合性チェック
        print("🔍 階層構造の整合性チェック:")
        
        orphaned_layers = []
        invalid_parents = []
        
        for i, layer in enumerate(layers):
            if layer.parent_idx != -1:
                if layer.parent_idx >= len(layers):
                    invalid_parents.append((i, layer.name, layer.parent_idx))
                elif layer.parent_idx >= i:
                    # 親インデックスが自分以降を指している場合
                    invalid_parents.append((i, layer.name, layer.parent_idx))
        
        if invalid_parents:
            print("❌ 無効な親参照:")
            for idx, name, parent_idx in invalid_parents:
                print(f"   [{idx}] '{name}' -> parent_idx: {parent_idx}")
        else:
            print("✅ 親参照は正常です")
        
        # グループレイヤーの子カウント
        group_info = []
        for i, layer in enumerate(layers):
            if layer.type == 'GROUP':
                child_count = sum(1 for child in layers if child.parent_idx == i)
                group_info.append((i, layer.name, child_count))
        
        if group_info:
            print("\n📁 グループレイヤー詳細:")
            for idx, name, child_count in group_info:
                print(f"   [{idx}] '{name}': {child_count} children")
        
    except Exception as e:
        print(f"❌ ucupaint構造解析エラー: {str(e)}")
        import traceback
        traceback.print_exc()
    
    print("=" * 60)


    
    def invoke(self, context, event):
        """確認ダイアログを表示"""
        # アクティブなY Paintノードをチェック
        yp_result = find_active_yp_node(context)
        if not yp_result:
            self.report({'WARNING'}, "アクティブなucupaint (Y Paint) ノードが見つかりません")
            return {'CANCELLED'}
        
        yp_node, yp = yp_result
        layer_count = len(yp.layers)
        
        if layer_count == 0:
            self.report({'INFO'}, "削除対象のレイヤーがありません")
            return {'CANCELLED'}
        
        # 確認ダイアログを表示
        return context.window_manager.invoke_confirm(
            self, 
            event, 
            message=f"本当に {layer_count}個のucupaintレイヤーを全て削除しますか？この操作は元に戻せません。"
        )


class KRITA_OT_export_active_group(Operator):
    """アクティブグループの画像をKritaに送信"""
    bl_idname = "krita.export_active_group"
    bl_label = "Export Active Group to Krita"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.krita_transfer_props
        
        # アクティブグループがあるかチェック
        if not props.active_group_id:
            self.report({'WARNING'}, "アクティブグループが設定されていません")
            return {'CANCELLED'}
        
        print(f"🚀 アクティブグループの画像をKritaに送信開始: '{props.active_group_name}'")
        
        try:
            # KritaレイヤーIDで管理されている画像を検索
            active_group_images = self._find_active_group_images(props.active_group_id)
            
            if not active_group_images:
                self.report({'WARNING'}, f"アクティブグループ '{props.active_group_name}' に対応する画像が見つかりません")
                return {'CANCELLED'}
            
            print(f"📋 送信対象画像数: {len(active_group_images)}")
            
            # Kritaサーバーに接続
            from .krita_xmlrpc_client import KritaXMLRPCClient, KritaConnectionError, KritaServerError
            client = KritaXMLRPCClient(host=props.xmlrpc_host, port=props.xmlrpc_port)
            
            if not client.connect():
                self.report({'ERROR'}, "Kritaサーバーに接続できませんでした")
                return {'CANCELLED'}
            
            try:
                success_count = 0
                fail_count = 0
                
                for image in active_group_images:
                    try:
                        if self._export_image_to_krita(client, image):
                            success_count += 1
                            print(f"✅ 送信成功: '{image.name}'")
                        else:
                            fail_count += 1
                            print(f"❌ 送信失敗: '{image.name}'")
                    except Exception as e:
                        fail_count += 1
                        print(f"❌ 送信エラー: '{image.name}' - {str(e)}")
                
                # 結果レポート
                if success_count > 0:
                    self.report({'INFO'}, f"画像送信完了: 成功 {success_count}件, 失敗 {fail_count}件")
                else:
                    self.report({'WARNING'}, f"すべての画像送信に失敗しました (失敗 {fail_count}件)")
                
                return {'FINISHED'}
                
            finally:
                client.disconnect()
                
        except Exception as e:
            print(f"❌ アクティブグループ送信エラー: {str(e)}")
            self.report({'ERROR'}, f"送信処理エラー: {str(e)}")
            return {'CANCELLED'}
    
    def _find_active_group_images(self, active_group_id):
        """アクティブグループに属する画像を検索"""
        active_images = []
        
        for image in bpy.data.images:
            # KritaレイヤーIDが設定されている画像のみ
            if hasattr(image, 'get') and image.get('krita_layer_id'):
                krita_layer_id = image.get('krita_layer_id')
                krita_layer_path = image.get('krita_layer_path', '')
                
                # レイヤーパスからグループに属するかチェック
                if self._is_layer_in_group(krita_layer_path, active_group_id):
                    active_images.append(image)
                    print(f"📁 アクティブグループ画像発見: '{image.name}' (ID: {krita_layer_id})")
        
        return active_images
    
    def _is_layer_in_group(self, layer_path, group_id):
        """レイヤーが指定したグループに属するかチェック"""
        # 現在のプロパティのグループパスと比較
        props = bpy.context.scene.krita_transfer_props
        active_group_path = props.active_group_path
        
        if not active_group_path:
            return False
        
        # レイヤーパスがアクティブグループパス配下にあるかチェック
        return layer_path.startswith(active_group_path + '/')
    
    def _export_image_to_krita(self, client, image):
        """単一画像をKritaに送信"""
        try:
            krita_layer_id = image.get('krita_layer_id')
            if not krita_layer_id:
                print(f"⚠️ KritaレイヤーIDなし: '{image.name}'")
                return False
            
            print(f"📤 Kritaに画像送信中: '{image.name}' -> レイヤーID {krita_layer_id}")
            
            # 画像を一時ファイルとして保存
            temp_path = self._save_image_to_temp(image)
            if not temp_path:
                return False
            
            try:
                # Krita側のレイヤーに画像を更新
                result = client.set_layer_image(krita_layer_id, temp_path)
                
                if result:
                    print(f"✅ Krita更新成功: レイヤーID {krita_layer_id}")
                    return True
                else:
                    print(f"❌ Krita更新失敗: レイヤーID {krita_layer_id}")
                    return False
                    
            finally:
                # 一時ファイルを削除
                try:
                    os.remove(temp_path)
                except:
                    pass
                    
        except Exception as e:
            print(f"❌ 画像送信エラー: '{image.name}' - {str(e)}")
            return False
    
    def _save_image_to_temp(self, image):
        """画像を一時ファイルとして保存"""
        try:
            # 一時ディレクトリに保存
            temp_dir = tempfile.gettempdir()
            safe_name = "".join(c for c in image.name if c.isalnum() or c in (' ', '_', '-')).rstrip()
            temp_filename = f"blender_export_{safe_name}_{hash(image.name) % 10000}.png"
            temp_path = os.path.join(temp_dir, temp_filename)
            
            # Blenderの画像保存
            image.save_render(temp_path)
            
            if os.path.exists(temp_path):
                print(f"💾 一時ファイル保存成功: {temp_path}")
                return temp_path
            else:
                print(f"❌ 一時ファイル保存失敗: {temp_path}")
                return None
                
        except Exception as e:
            print(f"❌ 一時ファイル保存エラー: {str(e)}")
            return None


class KRITA_OT_debug_ucupaint_structure(Operator):
    """ucupaintレイヤー構造をデバッグ出力"""
    bl_idname = "krita.debug_ucupaint_structure"
    bl_label = "Debug Ucupaint Structure"
    bl_options = {'REGISTER'}

    def execute(self, context):
        """ucupaintレイヤー構造のデバッグ出力を実行"""
        try:
            # デバッグ関数を呼び出し
            debug_ucupaint_structure(context)
            self.report({'INFO'}, "ucupaintレイヤー構造をコンソールに出力しました")
            return {'FINISHED'}
        except Exception as e:
            print(f"❌ デバッグ出力エラー: {str(e)}")
            self.report({'ERROR'}, f"デバッグ出力エラー: {str(e)}")
            return {'CANCELLED'}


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
    KRITA_OT_export_active_group,
    KRITA_OT_cleanup_ucupaint_layers,
    KRITA_OT_debug_ucupaint_structure,
]
