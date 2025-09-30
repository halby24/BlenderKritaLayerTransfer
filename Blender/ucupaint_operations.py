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
from .debug_helpers import print_tree_structure
import os
import tempfile
import json
import time
import uuid


class KRITA_OT_import_group_layers(Operator):
    """選択したグループ以下の階層を一括でucupaintにインポート"""
    bl_idname = "krita.import_group_layers"
    bl_label = "Import Group Layers"
    bl_options = {'REGISTER', 'UNDO'}

    def __init__(self):
        """初期化時点でucupaint_importerを保持"""
        self.ucupaint_importer = get_ucupaint_importer()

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
        if not self.ucupaint_importer.is_available():
            debug_info = self.ucupaint_importer.debug_availability()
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
            cleanup_result = self._auto_cleanup_layers(yp, props)
            if cleanup_result['cleaned_count'] > 0:
                self.report({'INFO'}, f"{cleanup_result['cleaned_count']}個のレイヤーをクリーンアップしました")

        # グループ以下のレイヤーを収集
        group_layers = self._collect_group_children(props.krita_layers, selected_layer, props.selected_layer_index)

        if not group_layers:
            self.report({'WARNING'}, "グループ内にペイントレイヤーが見つかりません")
            return {'CANCELLED'}

        # 一括インポート処理
        imported_count = 0

        # ucupaintの更新を一時停止してパフォーマンス向上（標準フロー準拠）
        yp.halt_update = True
        yp.halt_reconnect = True

        imported_count = self._import_layers(context, group_layers, yp_node.node_tree)

        # アクティブグループ情報を保存
        props.active_group_id = selected_layer.layer_id
        props.active_group_name = selected_layer.layer_name.split('/')[-1]
        props.active_group_path = selected_layer.layer_name

        print(f"📌 アクティブグループを更新: '{props.active_group_path}' (ID: {props.active_group_id})")

        self.report({'INFO'}, f"グループ '{selected_layer.layer_name}' から {imported_count} 個のレイヤーをインポートしました")
        return {'FINISHED'}

    def _auto_cleanup_layers(self, yp, props):
        """ucupaintレイヤーの自動クリーンアップ"""
        cleanup_result = {
            'cleaned_count': 0,
            'cleaned_images': [],
            'errors': []
        }

        yp_result = find_active_yp_node(bpy.context)
        if not yp_result:
            cleanup_result['errors'].append("Y Paintノードが見つかりません")
            return cleanup_result

        yp_node, yp = yp_result
        layer_count = len(yp.layers)

        if layer_count == 0:
            return cleanup_result

        layer_module = self.ucupaint_importer._import_layer_module()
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

        self.ucupaint_importer.reset_ucupaint_to_clean_state()

        props.active_group_id = ""
        props.active_group_name = ""
        props.active_group_path = ""

        return cleanup_result

    def _cleanup_krita_images_silent(self, removed_image_names):
        """Krita関連画像を静かにクリーンアップ"""
        cleaned_count = 0

        for image_name in removed_image_names:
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

        return cleaned_count

    def _collect_group_children(self, all_layers, group_layer, group_index):
        """フラットなリストからdepthを利用してグループの子レイヤーを抽出

        Args:
            all_layers: すべてのレイヤーのリスト
            group_layer: グループレイヤー
            group_index: グループレイヤーのインデックス

        Returns:
            list: グループの直接の子レイヤーのリスト
        """
        children = []
        group_depth = group_layer.depth

        # グループレイヤーより後のレイヤーを走査
        for i in range(group_index + 1, len(all_layers)):
            layer = all_layers[i]

            # 現在のレイヤーの深度がグループより浅い場合、グループの範囲外
            if layer.depth <= group_depth:
                break

            # 深度がグループより1つ深い場合のみ直接の子レイヤー
            if layer.depth == group_depth + 1:
                children.append(layer)

        print(f"📁 グループ '{group_layer.layer_name}' (depth: {group_depth}) 下の直接の子レイヤー: {len(children)}個")
        return children

    def _import_layers(self, context, group_layers, node_tree):
        """平坦化されたレイヤー構造から直接ucupaintのレイヤー構造を構築"""
        for layer in group_layers:
            if layer.layer_type == 'grouplayer':
                self._create_group_layer(layer.layer_name, node_tree)

    def _import_layers_with_natural_hierarchy(self, context, group_layers, node_tree):
        """UCUPaint自然仕様に基づく階層構造の直接変換"""
        imported_count = 0
        yp = node_tree.yp

        # Kritaの階層パスからツリー構造を構築
        tree = self._build_hierarchy_tree(group_layers)

        print(f"🏗️ UCUPaint階層構造変換開始: {len(tree['children'])}個のルートノード")

        # 深さ優先探索で階層を再現
        for root_node in tree['children']:
            created_count = self._create_layer_hierarchy_dfs(
                context, root_node, node_tree, yp, parent_index=-1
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

    def _count_tree_nodes(self, tree):
        """ツリー内のノード数をカウント"""
        count = 1 if tree['name'] != 'ROOT' else 0
        for child in tree['children']:
            count += self._count_tree_nodes(child)
        return count

    def _create_layer_hierarchy_dfs(self, context, node, node_tree, yp, parent_index):
        """深さ優先探索でUCUPaint階層を構築（直接参照方式）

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

        # レイヤー作成前の状態を記録
        pre_creation_layer_count = len(yp.layers)
        pre_creation_active_index = yp.active_layer_index

        print(f"\n🎯 レイヤー作成: '{node['name']}' (type: {'GROUP' if node['is_group'] else 'IMAGE'})")
        print(f"   作成前: {pre_creation_layer_count}個のレイヤー, アクティブ={pre_creation_active_index}")

        # 現在のレイヤーを作成
        layer_obj = None
        created_layer_index = -1

        if node['layer']:
            # 実際のレイヤーがある場合
            if node['is_group']:
                layer_obj = self._create_group_layer(node['name'], node_tree)
            else:
                layer_obj = self._create_paint_layer(
                    context, node['layer'], node['name'], node_tree
                )

            if layer_obj:
                created_count += 1
                print(f"   ✅ 作成成功: '{node['name']}'")
                # 作成直後にメタデータを直接埋め込み（インデックス0のレイヤーに）
                reference_id = self._embed_layer_metadata(yp.layers[0], node)
                # 参照IDをノードに保存（子処理で使用）
                node['actual_reference_id'] = reference_id
                # 参照IDでレイヤーのインデックスを検索
                created_layer_index = self._get_newly_created_layer_index(yp, pre_creation_layer_count, pre_creation_active_index, reference_id)
                print(f"   作成されたレイヤーのインデックス: {created_layer_index}")
        elif node['is_group']:
            # 仮想グループノード（Kritaに存在しないが階層のために必要）
            layer_obj = self._create_group_layer(node['name'], node_tree)
            if layer_obj:
                created_count += 1
                print(f"   ✅ 仮想グループ作成成功: '{node['name']}'")
                # 仮想グループにもメタデータを埋め込み（インデックス0のレイヤーに）
                reference_id = self._embed_layer_metadata(yp.layers[0], node)
                # 参照IDをノードに保存（子処理で使用）
                node['actual_reference_id'] = reference_id
                # 参照IDでレイヤーのインデックスを検索
                created_layer_index = self._get_newly_created_layer_index(yp, pre_creation_layer_count, pre_creation_active_index, reference_id)
                print(f"   作成されたレイヤーのインデックス: {created_layer_index}")

        # 子ノードを処理（グループの場合のみ）
        if node['children'] and node['is_group'] and created_layer_index >= 0:
            print(f"\n📂 グループ '{node['name']}' の子要素処理開始 ({len(node['children'])}個)")

            # ノードに保存された参照IDを使用
            group_reference_id = node.get('actual_reference_id', '')
            if not group_reference_id:
                print(f"   ❌ エラー: グループ '{node['name']}' の参照IDが保存されていません")
                raise RuntimeError(f"グループレイヤー '{node['name']}' の参照ID取得に失敗しました")

            print(f"   グループ参照ID: {group_reference_id[:8]}...")

            # 子ノードを逆順で処理
            # グループをアクティブにした状態で子を作成すると、グループ内の最上部に追加される
            # 逆順で処理することで、最終的に元の順序を再現
            for i, child in enumerate(reversed(node['children'])):
                # グループインデックスを動的に再検索（子が追加されるたびにインデックスが変わるため）
                current_group_index = self._find_layer_by_reference_id(yp, group_reference_id)

                print(f"\n   🔍 参照ID検索結果: {group_reference_id[:8]}... → インデックス {current_group_index}")

                if current_group_index < 0:
                    print(f"   ❌ 致命的エラー: グループ '{node['name']}' の参照ID {group_reference_id[:8]}...が見つかりません")
                    print(f"   💡 メタデータ埋め込みが失敗している可能性があります")
                    raise RuntimeError(f"グループレイヤー '{node['name']}' の参照ID検索に失敗しました")

                print(f"\n   👶 子[{i+1}/{len(node['children'])}]: '{child['name']}'を処理")
                print(f"      親グループ '{node['name']}' の現在のインデックス: {current_group_index}")

                # 確認のため、指定されたインデックスのレイヤー情報を出力
                if 0 <= current_group_index < len(yp.layers):
                    target_layer = yp.layers[current_group_index]
                    target_name = getattr(target_layer, 'name', 'unknown')
                    target_type = getattr(target_layer, 'type', 'unknown')
                    print(f"      アクティブに設定するレイヤー: [{current_group_index}] '{target_name}' ({target_type})")

                yp.active_layer_index = current_group_index

                child_count = self._create_layer_hierarchy_dfs(
                    context, child, node_tree, yp, current_group_index
                )
                created_count += child_count

        return created_count

    def _get_newly_created_layer_index(self, yp, pre_creation_layer_count, pre_creation_active_index, reference_id):
        """作成されたレイヤーのインデックスを参照IDで検索

        Args:
            yp: UCUPaintのYPaintプロパティ
            pre_creation_layer_count: 作成前のレイヤー数
            pre_creation_active_index: 作成前のアクティブインデックス
            reference_id: 作成されたレイヤーの参照ID

        Returns:
            int: 作成されたレイヤーのインデックス
        """
        current_layer_count = len(yp.layers)

        if current_layer_count <= pre_creation_layer_count:
            # レイヤーが作成されていない場合
            print(f"      ❌ レイヤー作成失敗: 作成前={pre_creation_layer_count}, 作成後={current_layer_count}")
            return -1

        # 参照IDで新規作成されたレイヤーを検索
        created_layer_index = self._find_layer_by_reference_id(yp, reference_id)

        if created_layer_index >= 0:
            print(f"      ✅ 参照ID検索成功: インデックス {created_layer_index}")
            return created_layer_index
        else:
            raise RuntimeError(f"新規作成されたレイヤーの参照ID {reference_id[:8]}... が見つかりません")

    def _embed_layer_metadata(self, ucupaint_layer, node):
        """UCUPaintレイヤーに直接メタデータを埋め込み

        Returns:
            str: 生成された参照ID
        """
        layer_name = getattr(ucupaint_layer, 'name', 'unknown')
        layer_type = getattr(ucupaint_layer, 'type', 'unknown')

        print(f"      💾 メタデータ埋め込み: '{layer_name}' ({layer_type})")

        # Kritaレイヤー情報を収集
        krita_layer = node.get('layer')
        reference_id = str(uuid.uuid4())

        metadata = {
            'krita_layer_id': krita_layer.layer_id if krita_layer else '',
            'krita_layer_path': node.get('path', ''),
            'krita_layer_type': krita_layer.layer_type if krita_layer else 'virtual_group',
            'creation_timestamp': time.time(),
            'is_virtual_group': krita_layer is None,
            'direct_reference_id': reference_id
        }

        print(f"         参照ID: {reference_id[:8]}...")
        print(f"         KritaID: {metadata['krita_layer_id'][:8] if metadata['krita_layer_id'] else 'なし'}...")

        # 参照IDを返す
        return reference_id

    def get_layer_krita_metadata(self, ucupaint_layer):
        """UCUPaintレイヤーからKritaメタデータを取得"""
        metadata_json = ucupaint_layer.get('krita_sync_data', '{}')
        return json.loads(metadata_json)

    def find_layer_by_krita_id(self, yp, krita_layer_id):
        """KritaレイヤーIDでUCUPaintレイヤーを検索（高速）"""
        for i, layer in enumerate(yp.layers):
            metadata = self.get_layer_krita_metadata(layer)
            if metadata.get('krita_layer_id') == krita_layer_id:
                return i, layer
        return -1, None

    def _find_layer_by_reference_id(self, yp, reference_id):
        """参照IDでUCUPaintレイヤーのインデックスを検索"""
        print(f"      🔍 参照ID検索: {reference_id[:8]}...")
        for i, layer in enumerate(yp.layers):
            layer_name = getattr(layer, 'name', 'unknown')
            layer_type = getattr(layer, 'type', 'unknown')
            metadata = self.get_layer_krita_metadata(layer)
            stored_ref_id = metadata.get('direct_reference_id', '')

            print(f"         [{i}] '{layer_name}' ({layer_type}) ref_id: {stored_ref_id[:8] if stored_ref_id else 'なし'}...")

            if stored_ref_id == reference_id:
                print(f"         ✅ マッチ: インデックス {i}")
                return i
        print(f"         ❌ 参照ID {reference_id[:8]}...が見つかりません")
        return -1

    def _create_group_layer(self, layer_name, node_tree):
        """Group Layerを作成（UCUPaint自然仕様使用）"""
        return self.ucupaint_importer.add_new_layer(
            layer_name=layer_name,
            layer_type='GROUP',
        )

    def _create_paint_layer(self, context, layer_item, layer_name, node_tree):
        """Paint Layerを作成（UCUPaint自然仕様使用）"""
        # 画像ファイルから直接レイヤー作成
        image_path = self._get_layer_image_path(context, layer_item)
        if not image_path:
            print(f"⚠️ 画像パス取得失敗: '{layer_name}' - 空のレイヤーを作成します")
            # 画像なしでレイヤーを作成（UCUPaintがアクティブレイヤーに基づいて自動配置）
            layer = self.ucupaint_importer.add_new_layer(
                layer_name=layer_name,
                layer_type='IMAGE',
                blend_type='MIX'
            )
        else:
            # y_open_image_to_layerを使用して画像ファイルから直接作成
            layer = self.ucupaint_importer.add_new_layer_from_image_file(
                image_path=image_path,
                layer_name=layer_name,
                blend_type='MIX'
            )

            if not layer:
                raise RuntimeError(f"レイヤー '{layer_name}' の作成に失敗しました")

            # 作成されたレイヤーの画像にKritaレイヤーIDを設定（統一インターフェイス使用）
            image = self.ucupaint_importer.get_layer_image(layer)
            if image:
                image['krita_layer_id'] = layer_item.layer_id
                image['krita_layer_path'] = layer_item.layer_name
            else:
                raise RuntimeError(f"レイヤー '{layer_name}' の画像が見つかりません")

        return layer

    def _get_layer_image_path(self, context, layer_item):
        """Kritaからレイヤー画像のファイルパスを取得"""
        try:
            client = get_client(context)
            if not client.connect():
                print(f"❌ Kritaサーバー接続失敗")
                raise RuntimeError("Kritaサーバーに接続できません")

            try:
                # Kritaにレイヤー画像をエクスポートしてもらい、ファイルパスを取得
                image_path = client.get_layer_image(layer_item.layer_id)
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
