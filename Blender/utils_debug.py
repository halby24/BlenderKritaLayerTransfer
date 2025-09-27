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
from .external_addon_utils import get_ucupaint_importer, find_active_yp_node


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
            
            # ucupaintの内部状態を完全にリセット
            try:
                ucupaint_importer.reset_ucupaint_to_clean_state(yp_node.node_tree)
                print("🔄 UCUPaint完全リセット完了")
            except Exception as e:
                print(f"⚠️ UCUPaint完全リセットエラー - 手動リセットにフォールバック: {str(e)}")
                self._reset_ucupaint_state_manual(yp)
                
                # 手動リセット後のノードツリー再構築
                try:
                    ucupaint_importer.reconnect_and_rearrange_nodes(yp_node.node_tree)
                    print("🔗 ノードツリー再接続完了（手動リセット後）")
                except Exception as e2:
                    print(f"⚠️ ノードツリー再接続エラー: {str(e2)}")
            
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


# エクスポート用のクラスリスト
utils_debug_classes = [
    KRITA_OT_cleanup_ucupaint_layers,
    KRITA_OT_debug_ucupaint_structure,
]