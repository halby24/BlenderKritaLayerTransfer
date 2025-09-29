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
from bpy.types import Operator
from .krita_xmlrpc_client import KritaServerError, KritaConnectionError
from .external_addon_utils import get_ucupaint_importer, find_active_yp_node, ExternalAddonError
from .layer_operations import get_client, get_debug_mode
import os
import tempfile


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

        # 既存レイヤーのクリーンアップ（常に実行）
        existing_layer_count = len(yp.layers)
        if existing_layer_count > 0:
            print(f"🧹 既存レイヤーをクリーンアップ: {existing_layer_count}個")
            cleanup_result = self._auto_cleanup_layers(yp, ucupaint, props)
            if cleanup_result['cleaned_count'] > 0:
                self.report({'INFO'}, f"{cleanup_result['cleaned_count']}個のレイヤーをクリーンアップしました")

        # グループ以下のレイヤーを収集
        group_layers = self._collect_group_children(props.krita_layers, selected_layer)

        if not group_layers:
            self.report({'WARNING'}, "グループ内にペイントレイヤーが見つかりません")
            return {'CANCELLED'}

        # 一括インポート処理
        imported_count = 0

        # ucupaintの更新を一時停止してパフォーマンス向上（標準フロー準拠）
        yp.halt_update = True
        yp.halt_reconnect = True

        try:
            # UCUPaint自然仕様に基づく階層構造の直接変換
            imported_count = self._import_layers_with_natural_hierarchy(context, group_layers, yp_node.node_tree, ucupaint)
        finally:
            # 更新フラグを解除してUCUPaintの標準動作に戻す
            yp.halt_reconnect = False
            yp.halt_update = False

        # アクティブグループ情報を保存
        props.active_group_id = selected_layer.layer_id
        props.active_group_name = selected_layer.layer_name.split('/')[-1]
        props.active_group_path = selected_layer.layer_name

        print(f"📌 アクティブグループを更新: '{props.active_group_path}' (ID: {props.active_group_id})")

        self.report({'INFO'}, f"グループ '{selected_layer.layer_name}' から {imported_count} 個のレイヤーをインポートしました")
        return {'FINISHED'}

    def _auto_cleanup_layers(self, yp, ucupaint_importer, props):
        """ucupaintレイヤーの自動クリーンアップ"""
        cleanup_result = {
            'cleaned_count': 0,
            'cleaned_images': [],
            'errors': []
        }

        try:
            yp_result = find_active_yp_node(bpy.context)
            if not yp_result:
                cleanup_result['errors'].append("Y Paintノードが見つかりません")
                return cleanup_result

            yp_node, yp = yp_result
            layer_count = len(yp.layers)

            if layer_count == 0:
                return cleanup_result

            print(f"🧹 自動クリーンアップ開始: {layer_count}個のレイヤーを削除")

            layer_module = ucupaint_importer._import_layer_module()
            if not hasattr(layer_module, 'remove_layer'):
                cleanup_result['errors'].append("ucupaintのremove_layer関数が見つかりません")
                return cleanup_result

            removed_images = []

            for i in range(layer_count - 1, -1, -1):
                try:
                    layer = yp.layers[i]
                    layer_name = layer.name if hasattr(layer, 'name') else f"Layer {i}"

                    if hasattr(layer, 'image_name') and layer.image_name:
                        image = bpy.data.images.get(layer.image_name)
                        if image:
                            removed_images.append(image.name)

                    remove_layer_func = layer_module.remove_layer
                    remove_layer_func(yp, i, remove_on_disk=False)
                    cleanup_result['cleaned_count'] += 1

                except Exception as e:
                    cleanup_result['errors'].append(f"レイヤー {i}: {str(e)}")
                    continue

            cleanup_result['cleaned_images'] = self._cleanup_krita_images_silent(removed_images)

            try:
                ucupaint_importer.reset_ucupaint_to_clean_state(yp_node.node_tree)
                print("🔄 UCUPaint完全リセット完了（自動クリーンアップ）")
            except Exception as e:
                print(f"⚠️ UCUPaint完全リセットエラー: {str(e)}")
                print("ℹ️ UCUPaintの状態リセットが失敗しましたが、処理を継続します")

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
                    if image.get('krita_layer_id') or image.get('krita_layer_path'):
                        if image.users == 0:
                            bpy.data.images.remove(image)
                            cleaned_count += 1
                        else:
                            if 'krita_layer_id' in image:
                                del image['krita_layer_id']
                            if 'krita_layer_path' in image:
                                del image['krita_layer_path']
            except Exception:
                continue

        return cleaned_count

    def _collect_group_children(self, all_layers, group_layer):
        """グループ以下の子レイヤーを再帰的に収集"""
        children = []
        group_path = group_layer.layer_name

        for layer in all_layers:
            if layer.layer_name.startswith(group_path + '/'):
                children.append(layer)
        
        print(f"📁 グループ '{group_path.split('/')[-1]}' 下のレイヤー: {len(children)}個")
        return children

    def _import_layers_with_natural_hierarchy(self, context, group_layers, node_tree, ucupaint_importer):
        """UCUPaint自然仕様に基づく階層構造の直接変換"""
        imported_count = 0
        yp = node_tree.yp
        
        # Kritaの階層パスからツリー構造を構築
        tree = self._build_hierarchy_tree(group_layers)
        
        print(f"🏗️ UCUPaint階層構造変換開始: {len(tree['children'])}個のルートノード")
        
        # 深さ優先探索で階層を再現
        for root_node in tree['children']:
            created_count = self._create_layer_hierarchy_dfs(
                context, root_node, node_tree, ucupaint_importer, yp, parent_index=-1
            )
            imported_count += created_count
        
        print(f"✅ UCUPaint階層構造変換完了: {imported_count}個のレイヤー")
        
        # ucupaintレイヤー構造をデバッグ出力
        from .utils_debug import debug_ucupaint_structure
        debug_ucupaint_structure(context)
        
        return imported_count
    
    def _build_hierarchy_tree(self, group_layers):
        """Kritaの階層パスからツリー構造を構築"""
        tree = {'name': 'ROOT', 'children': [], 'layer': None, 'is_group': False}
        node_map = {'': tree}  # パス -> ノードのマップ
        
        # Kritaの元の順序を保持
        sorted_layers = group_layers
        
        for layer in sorted_layers:
            path_parts = layer.layer_name.split('/')
            layer_name = path_parts[-1]
            parent_path = '/'.join(path_parts[:-1]) if len(path_parts) > 1 else ''
            
            # 親ノードを取得または作成
            if parent_path not in node_map:
                # 親グループが明示的に存在しない場合、仮想的に作成
                parent_parts = parent_path.split('/')
                current_path = ''
                for part in parent_parts:
                    if current_path:
                        current_path += '/' + part
                    else:
                        current_path = part
                    
                    if current_path not in node_map:
                        parent_node = node_map.get('/'.join(current_path.split('/')[:-1]) if '/' in current_path else '', tree)
                        virtual_node = {
                            'name': part,
                            'children': [],
                            'layer': None,
                            'is_group': True,
                            'path': current_path
                        }
                        parent_node['children'].append(virtual_node)
                        node_map[current_path] = virtual_node
            
            parent_node = node_map.get(parent_path, tree)
            
            # 現在のノードを作成
            node = {
                'name': layer_name,
                'children': [],
                'layer': layer,
                'is_group': layer.layer_type == 'grouplayer',
                'path': layer.layer_name
            }
            
            parent_node['children'].append(node)
            node_map[layer.layer_name] = node
        
        return tree
    
    def _create_layer_hierarchy_dfs(self, context, node, node_tree, ucupaint_importer, yp, parent_index):
        """深さ優先探索でUCUPaint階層を構築
        
        UCUPaintの仕様:
        - アクティブレイヤーが通常レイヤー→その直上に作成
        - アクティブレイヤーがグループ→グループ内最上部に作成
        """
        created_count = 0
        
        # 親をアクティブに設定
        if parent_index >= 0:
            yp.active_layer_index = parent_index
        else:
            # ルートレベルに作成（最後のレイヤーをアクティブに）
            if len(yp.layers) > 0:
                yp.active_layer_index = len(yp.layers) - 1
            else:
                yp.active_layer_index = -1
        
        # 現在のレイヤーを作成
        layer_obj = None
        created_layer_name = None
        
        if node['layer']:
            # 実際のレイヤーがある場合
            if node['is_group']:
                layer_obj = self._create_group_layer_simple(node['name'], node_tree, ucupaint_importer)
            else:
                layer_obj = self._create_paint_layer_simple(
                    context, node['layer'], node['name'], node_tree, ucupaint_importer
                )
            
            if layer_obj:
                created_count += 1
                created_layer_name = node['name']
        elif node['is_group']:
            # 仮想グループノード（Kritaに存在しないが階層のために必要）
            layer_obj = self._create_group_layer_simple(node['name'], node_tree, ucupaint_importer)
            if layer_obj:
                created_count += 1
                created_layer_name = node['name']
        
        # 子ノードを処理（グループの場合のみ）
        if node['children'] and node['is_group'] and created_layer_name:
            # 作成されたグループのインデックスを取得
            group_index = self._find_layer_index_by_name(yp, created_layer_name)
            
            if group_index >= 0:
                # 子ノードを逆順で処理
                # グループをアクティブにした状態で子を作成すると、グループ内の最上部に追加される
                # 逆順で処理することで、最終的に元の順序を再現
                for child in reversed(node['children']):
                    yp.active_layer_index = group_index
                    child_count = self._create_layer_hierarchy_dfs(
                        context, child, node_tree, ucupaint_importer, yp, group_index
                    )
                    created_count += child_count
                    # 子が追加されるたびに親グループのインデックスが変わる可能性がある
                    group_index = self._find_layer_index_by_name(yp, created_layer_name)
        
        return created_count
    
    def _get_layer_display_name(self, layer):
        """レイヤーの表示名を取得（画像名優先・統一インターフェイス使用）"""
        # グループレイヤーの場合はlayer.nameを使用
        if hasattr(layer, 'type') and layer.type == 'GROUP':
            return layer.name
        
        # 画像レイヤーの場合は統一インターフェイスで画像名を取得
        try:
            ucupaint = get_ucupaint_importer()
            if ucupaint.is_available():
                image = ucupaint.get_layer_image(layer)
                if image:
                    return image.name
        except Exception as e:
            print(f"⚠️ 統一インターフェイス画像名取得エラー: {str(e)}")
        
        # フォールバック: layer.name
        return layer.name if hasattr(layer, 'name') else "不明"

    def _find_layer_index_by_name(self, yp, layer_name):
        """レイヤー名でインデックスを検索（画像名も考慮）"""
        for i, layer in enumerate(yp.layers):
            display_name = self._get_layer_display_name(layer)
            if display_name == layer_name:
                return i
        return -1

    def _create_group_layer_simple(self, layer_name, node_tree, ucupaint_importer):
        """Group Layerを作成（UCUPaint自然仕様使用）"""
        try:
            layer = ucupaint_importer.add_new_layer(
                group_tree=node_tree,
                layer_name=layer_name,
                layer_type='GROUP',
                use_operator=True  # UCUPaintがアクティブレイヤーに基づいて自動配置
            )

            if layer:
                print(f"✅ Group Layer作成: '{layer_name}'")

            return layer
        except Exception as e:
            print(f"❌ Group Layer作成エラー: '{layer_name}' - {str(e)}")
            import traceback
            traceback.print_exc()
            return None

    def _create_paint_layer_simple(self, context, layer_item, layer_name, node_tree, ucupaint_importer):
        """Paint Layerを作成（UCUPaint自然仕様使用）"""
        try:
            # 画像ファイルから直接レイヤー作成
            image_path = self._get_layer_image_path(context, layer_item)
            if not image_path:
                print(f"⚠️ 画像パス取得失敗: '{layer_name}' - 空のレイヤーを作成します")
                # 画像なしでレイヤーを作成（UCUPaintがアクティブレイヤーに基づいて自動配置）
                layer = ucupaint_importer.add_new_layer(
                    group_tree=node_tree,
                    layer_name=layer_name,
                    layer_type='IMAGE',
                    blend_type='MIX',
                    use_operator=True
                )
            else:
                # y_open_image_to_layerを使用して画像ファイルから直接作成
                print(f"🖼️ 画像ファイルからレイヤー作成試行: '{layer_name}' <- '{image_path}'")
                layer = ucupaint_importer.add_new_layer_from_image_file(
                    image_path=image_path,
                    layer_name=layer_name,
                    blend_type='MIX'
                )

                if not layer:
                    print(f"❌ 画像レイヤー作成失敗: '{layer_name}'")
                    return None

                # 作成されたレイヤーの画像にKritaレイヤーIDを設定（統一インターフェイス使用）
                if layer:
                    ucupaint = get_ucupaint_importer()
                    if ucupaint.is_available():
                        image = ucupaint.get_layer_image(layer)
                        if image:
                            image['krita_layer_id'] = layer_item.layer_id
                            image['krita_layer_path'] = layer_item.layer_name
                            print(f"📋 Kritaメタデータ設定: '{image.name}'")
                        else:
                            print(f"⚠️ レイヤー '{layer_name}' の画像が見つかりません")

            if layer:
                print(f"✅ Paint Layer作成: '{layer_name}'")

            return layer

        except Exception as e:
            print(f"❌ Paint Layer作成エラー: '{layer_name}' - {str(e)}")
            import traceback
            traceback.print_exc()
            return None

    def _build_hierarchy_structure(self, group_layers):
        """Kritaの階層構造を解析してインポート順序を決定（Kritaの元の順序を保持）"""
        hierarchy = []

        # Kritaの元の順序を保持してフラット化
        for layer in group_layers:
            # 親パスを計算（選択したグループより上の階層のみを親とする）
            path_parts = layer.layer_name.split('/')
            if len(path_parts) > 2:  # body/body_shading/center_line の場合
                parent_path = '/'.join(path_parts[:-1])
            else:
                parent_path = None  # 選択グループの直下の場合は親なし

            depth = layer.layer_name.count('/')
            is_group = (layer.layer_type == 'grouplayer')

            layer_info = {
                'layer': layer,
                'depth': depth,
                'parent_path': parent_path,
                'is_group': is_group
            }
            hierarchy.append(layer_info)

        return hierarchy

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


# エクスポート用のクラスリスト
ucupaint_operation_classes = [
    KRITA_OT_import_group_layers,
    KRITA_OT_export_active_group,
]