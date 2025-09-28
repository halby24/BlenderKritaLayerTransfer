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

        # 既存レイヤーの重複チェック
        existing_layer_count = len(yp.layers)
        if existing_layer_count > 0:
            print(f"ℹ️ 既存ucupaintレイヤー検出: {existing_layer_count}個")

            if is_group_change and props.auto_cleanup_on_group_change:
                cleanup_result = self._auto_cleanup_layers(yp, ucupaint, props)
                if cleanup_result['cleaned_count'] > 0:
                    print(f"🧹 グループ切り替え検出 - {cleanup_result['cleaned_count']}個のレイヤーを自動クリーンアップ")
                    self.report({'INFO'}, f"グループ切り替え: 既存の{cleanup_result['cleaned_count']}個のレイヤーをクリーンアップしました")
            elif is_group_change and not props.auto_cleanup_on_group_change:
                print(f"ℹ️ グループ切り替え検出（自動クリーンアップ無効）: '{props.active_group_name}' → '{selected_layer.layer_name}'")
                self.report({'WARNING'}, f"グループ切り替え検出: 既存{existing_layer_count}個のレイヤーが残っています（重複する可能性）")
            elif not is_group_change:
                print(f"ℹ️ 同じグループの更新モード: 既存{existing_layer_count}個のレイヤーが残っています（重複回避機能有効）")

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
            # 階層構造を考慮したインポート
            imported_count = self._import_hierarchy_to_ucupaint(context, group_layers, yp_node.node_tree, ucupaint)
        finally:
            # 更新を再開して標準フローに準拠した後処理を実行
            yp.halt_reconnect = False  # 先にreconnectフラグを解除
            yp.halt_update = False     # その後updateフラグを解除

            # ucupaintの標準フロー準拠: 全体レベルの後処理
            ucupaint.reconnect_and_rearrange_nodes(yp_node.node_tree)

            # 全体的な整合性チェック（標準フローで必須）
            ucupaint.check_start_end_nodes(yp_node.node_tree)

            # 全レイヤーのチャンネル整合性チェック
            for layer in yp.layers:
                ucupaint.check_layer_channels_and_nodes(layer)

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
            # yp_nodeを取得
            yp_result = find_active_yp_node(bpy.context)
            if not yp_result:
                cleanup_result['errors'].append("Y Paintノードが見つかりません")
                return cleanup_result

            yp_node, yp = yp_result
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

            # ucupaintの内部状態を完全にリセット
            try:
                ucupaint_importer.reset_ucupaint_to_clean_state(yp_node.node_tree)
                print("🔄 UCUPaint完全リセット完了（自動クリーンアップ）")
            except Exception as e:
                print(f"⚠️ UCUPaint完全リセットエラー - 手動リセットにフォールバック: {str(e)}")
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

        # 作成済みグループ名マップを初期化
        self._created_groups = {}  # Kritaパス -> 実際に作成されたグループ名

        # Kritaの元の順序を保持しつつ、グループを子レイヤーの直前に配置
        ordered_hierarchy = self._order_layers_for_creation(hierarchy)

        group_count = sum(1 for info in hierarchy if info['is_group'])
        normal_count = len(hierarchy) - group_count
        print(f"🏗️ 階層構造インポート開始: {len(hierarchy)}個のレイヤー（グループ: {group_count}, 通常: {normal_count}）")

        # 作成順序をデバッグ出力
        print("📋 作成順序:")
        for i, info in enumerate(ordered_hierarchy):
            layer_name = info['layer'].layer_name.split('/')[-1]
            layer_type = "📁 GROUP" if info['is_group'] else "🎨 LAYER"
            parent = info.get('parent_path', 'なし')
            if parent and parent != 'なし':
                parent = parent.split('/')[-1]
            print(f"  [{i+1}] {layer_type} '{layer_name}' (親: {parent})")

        # 第1フェーズ: 全レイヤーをフラットに作成（階層なし）
        for layer_info in ordered_hierarchy:
            try:
                # layer_nameを事前に抽出（エラー修正）
                layer_name = layer_info['layer'].layer_name.split('/')[-1]

                # フラット作成: 親子関係を指定しない
                layer_obj = self._create_layer_flat(
                    context, layer_info, node_tree, ucupaint_importer
                )
                if layer_obj:
                    krita_path = layer_info['layer'].layer_name
                    parent_path = layer_info.get('parent_path')
                    created_layers.append((layer_obj, krita_path, parent_path))

                    # 作成されたレイヤー名をシンプルに記録
                    layer_map[krita_path] = layer_name  # 期待するレイヤー名を記録
                    print(f"📝 layer_map登録: '{krita_path}' → '{layer_name}'")
                    imported_count += 1
            except Exception as e:
                print(f"❌ レイヤー作成エラー: {layer_info['layer'].layer_name} - {str(e)}")
                import traceback
                traceback.print_exc()
                continue

        print(f"✅ 第1フェーズ完了: {imported_count}個のレイヤー作成")

        # 第2フェーズ: レイヤー順序を調整（フラット版）
        print(f"🔄 レイヤー順序調整中（フラット）...")
        self._reorder_layers_flat(node_tree, hierarchy)

        # 第3フェーズ: フラット構造の確認
        print(f"🔍 フラット構造確認中...")
        self._verify_flat_structure(node_tree, hierarchy)

        print(f"✅ フラット構造インポート完了: {imported_count}個のレイヤー")

        # 第4フェーズ: 最終整合性チェック（Operator使用時は大部分が自動処理済み）
        print(f"🔧 最終整合性チェック実行中...")
        try:
            # 注意: Operator使用により、個別レイヤーの処理は自動実行済み
            # 全体レベルの整合性チェックのみ実行
            yp = node_tree.yp
            print(f"✅ Operator使用により自動処理済み（{len(yp.layers)}レイヤー）")
        except Exception as e:
            print(f"⚠️ 最終整合性チェックエラー（処理は継続）: {str(e)}")

        # 注意: 全体レベルの後処理は呼び出し元で実行される

        # ucupaintレイヤー構造をデバッグ出力
        from .utils_debug import debug_ucupaint_structure
        debug_ucupaint_structure(context)

        return imported_count

    def _create_layer_flat(self, context, layer_info, node_tree, ucupaint_importer):
        """フラットなレイヤーを作成（階層なし）"""
        layer_item = layer_info['layer']
        layer_name = layer_item.layer_name.split('/')[-1]  # 最後の部分のみを名前として使用
        
        print(f"🎨 フラットレイヤー作成: '{layer_name}' (タイプ: {'GROUP' if layer_info['is_group'] else 'IMAGE'})")

        if layer_info['is_group']:
            # Group Layerをフラットに作成（親なし）
            layer = self._create_group_layer_simple(layer_name, node_tree, ucupaint_importer, parent_group_name=None)
            return layer
        else:
            # 通常のレイヤーをフラットに作成（親なし）
            return self._create_paint_layer_simple(context, layer_item, layer_name, node_tree, ucupaint_importer, parent_group_name=None)

    def _create_layer_without_hierarchy(self, context, layer_info, node_tree, ucupaint_importer):
        """階層を含むレイヤーを作成（現在は使用停止）"""
        layer_item = layer_info['layer']
        layer_name = layer_item.layer_name.split('/')[-1]  # 最後の部分のみを名前として使用
        parent_path = layer_info.get('parent_path')

        # 親グループが存在する場合、実際に作成されたグループ名を取得
        parent_group_name = None
        if parent_path and hasattr(self, '_created_groups'):
            # 作成済みグループ名マップから実際の名前を取得
            parent_group_name = self._created_groups.get(parent_path)
            if parent_group_name:
                print(f"🔗 階層作成: '{layer_name}' の親グループ '{parent_group_name}' を指定")
            else:
                # マップにない場合は元の名前を使用
                parent_group_name = parent_path.split('/')[-1]
                print(f"⚠️ 親グループ '{parent_path}' がマップにありません。'{parent_group_name}' で試行")

        if layer_info['is_group']:
            # Group Layerを作成
            layer = self._create_group_layer_simple(layer_name, node_tree, ucupaint_importer, parent_group_name)
            if layer and hasattr(self, '_created_groups'):
                # 作成されたグループを登録
                actual_name = getattr(layer, 'name', layer_name)
                krita_path = layer_info['layer'].layer_name
                self._created_groups[krita_path] = actual_name
                print(f"📝 グループ登録: '{krita_path}' → '{actual_name}'")
            return layer
        else:
            # 通常のレイヤーを作成
            return self._create_paint_layer_simple(context, layer_item, layer_name, node_tree, ucupaint_importer, parent_group_name)

    def _set_hierarchy_relationships_after_reorder(self, node_tree, hierarchy, layer_map):
        """レイヤー順序調整後に親子関係を設定"""
        yp = node_tree.yp
        print(f"🔗 階層関係設定開始 - 対象レイヤー数: {len(hierarchy)}")
        print(f"📋 layer_map: {layer_map}")

        # まず全レイヤーのparent_idxを-1にリセット
        reset_count = 0
        for layer in yp.layers:
            if layer.type != 'GROUP':
                layer.parent_idx = -1
                reset_count += 1
        print(f"🔄 parent_idx リセット完了: {reset_count}個のレイヤー")

        # 階層に基づく親子関係設定
        set_count = 0
        for layer_info in hierarchy:
            layer_name = layer_info['layer'].layer_name.split('/')[-1]
            parent_path = layer_info.get('parent_path')

            print(f"🔍 処理中: レイヤー '{layer_name}', 親パス: '{parent_path}'")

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
                    print(f"   親レイヤー名: '{parent_layer_name}'")

                    if parent_layer_name:
                        parent_idx = self._find_layer_index_by_name(yp, parent_layer_name)
                        print(f"   親インデックス: {parent_idx}")

                        if parent_idx >= 0:
                            layer_obj.parent_idx = parent_idx
                            set_count += 1
                            print(f"   ✅ 階層設定完了: '{layer_name}' -> parent_idx={parent_idx}")
                        else:
                            print(f"   ❌ 親レイヤーのインデックスが見つかりません: '{parent_layer_name}'")
                    else:
                        print(f"   ❌ 親レイヤー名が見つかりません (parent_path: '{parent_path}')")
                else:
                    print(f"   ❌ レイヤーオブジェクトが見つかりません: '{layer_name}'")
            else:
                print(f"   ℹ️ ルートレイヤー: '{layer_name}'")

        print(f"🎯 階層関係設定完了: {set_count}個のレイヤーに親子関係を設定")

        # UCUPaintの後処理を実行（階層変更後のノード再接続）
        if set_count > 0:
            print(f"🔧 UCUPaint階層変更後の後処理実行中...")
            try:
                ucupaint_importer = get_ucupaint_importer()

                # 各レイヤーのノードチェックと再接続
                for layer in yp.layers:
                    if layer.parent_idx != -1:  # 階層を持つレイヤーのみ
                        ucupaint_importer.check_layer_channels_and_nodes(layer)
                        ucupaint_importer.reconnect_layer_nodes(layer)
                        ucupaint_importer.rearrange_layer_nodes(layer)

                # 全体レベルのノード再接続・再配置
                ucupaint_importer.reconnect_and_rearrange_nodes(node_tree)

                print(f"✅ UCUPaint階層変更後処理完了")

            except Exception as e:
                print(f"⚠️ UCUPaint階層変更後処理エラー: {str(e)}")
                # エラーが発生してもプロセスは継続

    def _order_layers_for_creation(self, hierarchy):
        """レイヤー作成順序を最適化（グループを子レイヤーの直前に配置）"""
        ordered = []
        processed = set()

        # Kritaの元の順序（上から下）で処理
        for layer_info in hierarchy:
            krita_path = layer_info['layer'].layer_name

            # 既に処理済みならスキップ
            if krita_path in processed:
                continue

            # グループレイヤーの場合
            if layer_info['is_group']:
                # このグループの子レイヤーを先に収集
                children = []
                for child_info in hierarchy:
                    if child_info.get('parent_path') == krita_path:
                        children.append(child_info)

                # グループ→子レイヤーの順で追加（UCUPaint逆順を考慮）
                if children:
                    # 子レイヤーを先に追加（逆順で表示される）
                    for child in reversed(children):
                        if child['layer'].layer_name not in processed:
                            ordered.append(child)
                            processed.add(child['layer'].layer_name)

                # グループを必ず追加（子の有無に関わらず）
                ordered.append(layer_info)
                processed.add(krita_path)
            else:
                # 通常レイヤーで親グループがない場合のみ追加
                parent_path = layer_info.get('parent_path')
                if not parent_path:
                    ordered.append(layer_info)
                    processed.add(krita_path)

        # UCUPaintは先頭に挿入するため逆順にする
        return list(reversed(ordered))
    
    def _reorder_layers_flat(self, node_tree, hierarchy):
        """フラットレイヤーの順序調整（簡単版）"""
        yp = node_tree.yp
        
        # 目標順序：Kritaの元の順序（階層名前部分のみ）
        target_order = [layer_info['layer'].layer_name.split('/')[-1] for layer_info in hierarchy]
        
        print(f"🎯 目標レイヤー順序: {target_order}")
        
        # 現在の順序を表示
        current_order = [layer.name for layer in yp.layers]
        print(f"📋 現在のレイヤー順序: {current_order}")
        
        # 簡単な順序調整（名前ベース）
        try:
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
                    yp.layers.move(current_index, target_index)
                    print(f"📦 レイヤー移動: '{target_name}' ({current_index} → {target_index})")
        
        except Exception as e:
            print(f"❌ フラットレイヤー順序調整エラー: {str(e)}")
    
    def _verify_flat_structure(self, node_tree, hierarchy):
        """フラット構造の確認と親参照修正"""
        yp = node_tree.yp
        print(f"🔍 フラット構造確認開始 - レイヤー数: {len(yp.layers)}")
        
        # フラット構造: 全レイヤーの親参照を-1に設定
        fixed_count = 0
        for i, layer in enumerate(yp.layers):
            if layer.parent_idx != -1:
                print(f"🔧 親参照修正: '{layer.name}' parent_idx {layer.parent_idx} → -1")
                layer.parent_idx = -1
                fixed_count += 1
        
        if fixed_count > 0:
            print(f"✅ 親参照修正完了: {fixed_count}個のレイヤー")
        else:
            print(f"✅ 親参照は既に正しく設定済み")
        
        # 全レイヤーを表示
        print("🎯 作成されたレイヤー一覧:")
        for i, layer in enumerate(yp.layers):
            print(f"   [{i}] '{layer.name}' (parent_idx: {layer.parent_idx})")
        
        # 期待するレイヤー名
        expected_names = [layer_info['layer'].layer_name.split('/')[-1] for layer_info in hierarchy]
        print(f"🎯 期待するレイヤー名: {expected_names}")
        
        print(f"📊 フラット構造確認完了")

    def _verify_hierarchy_relationships(self, node_tree, hierarchy):
        """Operator使用時の階層関係を確認（設定は行わない）"""
        yp = node_tree.yp
        print(f"🔍 階層関係確認開始 - レイヤー数: {len(yp.layers)}")

        # 作成されたレイヤー名を全て表示（デバッグ用）
        print("🎯 作成されたレイヤー一覧:")
        for i, layer in enumerate(yp.layers):
            print(f"   [{i}] '{layer.name}' (parent_idx: {layer.parent_idx})")

        correct_hierarchies = 0
        missing_hierarchies = 0

        for layer_info in hierarchy:
            # 実際に作成されたレイヤー名があればそれを使用、なければKrita名を使用
            actual_layer_name = layer_info.get('actual_layer_name')
            original_layer_name = layer_info['layer'].layer_name.split('/')[-1]
            search_layer_name = actual_layer_name if actual_layer_name else original_layer_name

            parent_path = layer_info.get('parent_path')

            print(f"🔍 検索中: '{search_layer_name}' (元名: '{original_layer_name}', parent_path: '{parent_path}')")

            if parent_path:
                # 現在のレイヤーを検索
                layer_obj = None
                layer_index = -1
                for i, layer in enumerate(yp.layers):
                    if layer.name == search_layer_name:
                        layer_obj = layer
                        layer_index = i
                        break

                if layer_obj:
                    if layer_obj.parent_idx != -1:
                        parent_layer = yp.layers[layer_obj.parent_idx] if layer_obj.parent_idx < len(yp.layers) else None
                        if parent_layer:
                            print(f"✅ 階層確認: '{search_layer_name}' → 親: '{parent_layer.name}' (index: {layer_obj.parent_idx})")
                            correct_hierarchies += 1
                        else:
                            print(f"❌ 無効な親参照: '{search_layer_name}' → parent_idx: {layer_obj.parent_idx}")
                            missing_hierarchies += 1
                    else:
                        print(f"❌ 階層未設定: '{search_layer_name}' (parent_idx: -1, 期待する親: {parent_path.split('/')[-1]})")
                        missing_hierarchies += 1
                else:
                    print(f"❌ レイヤー未発見: '{search_layer_name}'")
                    missing_hierarchies += 1
            else:
                print(f"ℹ️ ルートレイヤー: '{search_layer_name}'")

        print(f"📊 階層関係確認結果: 正常 {correct_hierarchies}, 未設定/エラー {missing_hierarchies}")

        # 階層が正しく設定されていない場合のフォールバック処理
        if missing_hierarchies > 0:
            print(f"⚠️ {missing_hierarchies}個の階層が未設定です。フォールバック処理は省略（Operator使用時）")


    def _find_layer_index_by_name(self, yp, layer_name):
        """レイヤー名でインデックスを検索"""
        for i, layer in enumerate(yp.layers):
            if layer.name == layer_name:
                return i
        return -1

    def _create_group_layer_simple(self, layer_name, node_tree, ucupaint_importer, parent_group_name=None):
        """Group Layerを作成（UCUPaint Operator使用、UI完全準拠）"""
        try:
            layer = ucupaint_importer.add_new_layer(
                group_tree=node_tree,
                layer_name=layer_name,
                layer_type='GROUP',
                use_operator=True,  # Operator使用でUI完全準拠
                parent_group_name=parent_group_name  # 親グループ指定
            )

            if layer:
                # フラット構造: 親参照を明示的に-1に設定
                if parent_group_name is None and hasattr(layer, 'parent_idx'):
                    layer.parent_idx = -1
                    print(f"🔧 フラット設定: '{layer_name}' の親参照を-1に設定")
                
                print(f"✅ Group Layer作成完了（Operator使用）: '{layer_name}' (ID: {id(layer)})")

                # 作成済みグループ名マップに登録（階層用）
                if hasattr(self, '_created_groups'):
                    # 実際に作成されたグループ名を記録
                    actual_name = getattr(layer, 'name', layer_name)
                    # このグループのKritaパスを見つけて登録
                    # 注: これは_create_layer_without_hierarchyから呼ばれているので、
                    # 呼び出し元でパスを管理する必要がある

            return layer
        except Exception as e:
            print(f"❌ Group Layer作成エラー: '{layer_name}' - {str(e)}")
            import traceback
            traceback.print_exc()
            return None

    def _create_paint_layer_simple(self, context, layer_item, layer_name, node_tree, ucupaint_importer, parent_group_name=None):
        """Paint Layerを作成"""
        try:
            # 既存画像をチェック
            existing_image = self._find_existing_image_by_krita_id(layer_item.layer_id)

            if existing_image:
                # 既存画像を使用（既存レイヤーがあるかもチェック）
                if self._update_existing_image(context, layer_item, existing_image):
                    # 同名のucupaintレイヤーが既に存在するかチェック
                    if ucupaint_importer.check_layer_name_exists(layer_name):
                        print(f"⚠️ 同名ucupaintレイヤーが既に存在: '{layer_name}' - 既存レイヤーを更新")
                        # 既存レイヤーの画像を更新
                        yp_result = find_active_yp_node(context)
                        if yp_result:
                            yp_node, yp = yp_result
                            for layer in yp.layers:
                                if hasattr(layer, 'name') and layer.name == layer_name:
                                    if hasattr(layer, 'image'):
                                        layer.image = existing_image
                                        print(f"✅ 既存ucupaintレイヤーの画像更新: '{layer_name}'")
                                    return layer
                        return None
                    else:
                        # 新規ucupaintレイヤーを作成
                        layer = ucupaint_importer.add_new_layer(
                            group_tree=node_tree,
                            layer_name=layer_name,
                            layer_type='IMAGE',
                            image=existing_image,
                            use_operator=True,
                            parent_group_name=parent_group_name
                        )
                        return layer
                return None

            # 画像ファイルから直接レイヤー作成
            image_path = self._get_layer_image_path(context, layer_item)
            if not image_path:
                print(f"⚠️ 画像パス取得失敗: '{layer_name}' - 空のレイヤーを作成します")
                # 画像なしでレイヤーを作成（y_new_layer使用）
                layer = ucupaint_importer.add_new_layer(
                    group_tree=node_tree,
                    layer_name=layer_name,
                    layer_type='IMAGE',
                    blend_type='MIX',
                    use_operator=True,
                    parent_group_name=parent_group_name
                )
            else:
                # y_open_image_to_layerを使用して画像ファイルから直接作成
                print(f"🖼️ 画像ファイルからレイヤー作成試行: '{layer_name}' <- '{image_path}'")
                layer = ucupaint_importer.add_new_layer_from_image_file(
                    image_path=image_path,
                    layer_name=layer_name,
                    blend_type='MIX',
                    parent_group_name=parent_group_name
                )

                if not layer:
                    print(f"❌ 画像レイヤー作成失敗: '{layer_name}'")
                    return None

                # 作成されたレイヤーの画像にKritaレイヤーIDを設定
                if layer and hasattr(layer, 'image') and layer.image:
                    layer.image['krita_layer_id'] = layer_item.layer_id
                    layer.image['krita_layer_path'] = layer_item.layer_name

            if layer:
                # フラット構造: 親参照を明示的に-1に設定
                if parent_group_name is None and hasattr(layer, 'parent_idx'):
                    layer.parent_idx = -1
                    print(f"🔧 フラット設定: '{layer_name}' の親参照を-1に設定")
                
                print(f"✅ Paint Layer作成完了: '{layer_name}' (ID: {id(layer)})")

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

    def _reorder_layers_for_hierarchy(self, node_tree, hierarchy):
        """レイヤー順序を階層に適した順序に調整"""
        yp = node_tree.yp

        # 目標順序：Kritaの元の順序
        target_order = [layer_info['layer'].layer_name.split('/')[-1] for layer_info in hierarchy]

        # ucupaintのレイヤー移動機能を使用して順序を調整
        try:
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
                    yp.layers.move(current_index, target_index)

        except Exception as e:
            print(f"❌ レイヤー順序調整エラー: {str(e)}")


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
            return layer  # レイヤーオブジェクトを返す（True/Falseではない）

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
