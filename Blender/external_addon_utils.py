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

"""
外部アドオンとの連携ユーティリティ
外部アドオンのインポートと利用可能性チェックを提供
"""

import bpy
import sys
import os
import glob
from typing import Optional, Tuple, Dict, Any


class ExternalAddonError(Exception):
    """外部アドオン関連のエラー"""
    pass


class UcupaintImporter:
    """ucupaintアドオンのインポートと機能提供"""
    
    def __init__(self):
        self._cached_modules = {}
        self._is_available = None
    
    def is_available(self) -> bool:
        """ucupaintが利用可能かチェック"""
        if self._is_available is not None:
            return self._is_available
        
        try:
            self._import_layer_module()
            self._is_available = True
            return True
        except ImportError:
            self._is_available = False
            return False
    
    def _import_layer_module(self):
        """Layerモジュールをインポート（優先順位付き）"""
        if 'Layer' in self._cached_modules:
            return self._cached_modules['Layer']
        
        import_attempts = [
            'bl_ext.blender_org.ucupaint.Layer',  # Blender 4.2+ Extensions
            'blender_org.ucupaint.Layer',         # 旧Extensions形式
            'ucupaint.Layer'                      # 従来形式
        ]
        
        last_error = None
        for import_path in import_attempts:
            try:
                module = __import__(import_path, fromlist=[''])
                self._cached_modules['Layer'] = module
                return module
            except ImportError as e:
                last_error = e
                continue
        
        raise ImportError(f"ucupaintのLayerモジュールが見つかりません: {last_error}")
    
    def _import_common_module(self):
        """commonモジュールをインポート（優先順位付き）"""
        if 'common' in self._cached_modules:
            return self._cached_modules['common']
        
        import_attempts = [
            'bl_ext.blender_org.ucupaint.common',  # Blender 4.2+ Extensions
            'blender_org.ucupaint.common',         # 旧Extensions形式
            'ucupaint.common'                      # 従来形式
        ]
        
        last_error = None
        for import_path in import_attempts:
            try:
                module = __import__(import_path, fromlist=[''])
                self._cached_modules['common'] = module
                return module
            except ImportError as e:
                last_error = e
                continue
        
        raise ImportError(f"ucupaintのcommonモジュールが見つかりません: {last_error}")
    
    def check_layer_name_exists(self, layer_name):
        """指定した名前のレイヤーが既に存在するかチェック"""
        yp_result = find_active_yp_node(bpy.context)
        if not yp_result:
            return False
        
        yp_node, yp = yp_result
        for layer in yp.layers:
            if hasattr(layer, 'name') and layer.name == layer_name:
                return True
        return False
    
    def generate_unique_layer_name(self, base_name):
        """重複しないレイヤー名を生成"""
        if not self.check_layer_name_exists(base_name):
            return base_name
        
        counter = 1
        while True:
            candidate_name = f"{base_name}_{counter:03d}"
            if not self.check_layer_name_exists(candidate_name):
                return candidate_name
            counter += 1
            if counter > 999:  # 無限ループ防止
                import time
                return f"{base_name}_{int(time.time()) % 10000}"
    
    def add_new_layer_from_image_file(self, image_path, layer_name=None, 
                                      blend_type='MIX', parent_group_name=None, **kwargs):
        """画像ファイルからUCUPaintレイヤーを作成（y_open_image_to_layer使用）"""
        if not self.is_available():
            raise ExternalAddonError("ucupaintアドオンが利用できません")
        
        import bpy
        import os
        
        if not os.path.exists(image_path):
            raise ExternalAddonError(f"画像ファイルが見つかりません: {image_path}")
        
        directory = os.path.dirname(image_path)
        filename = os.path.basename(image_path)
        
        # レイヤー名が指定されていない場合はファイル名から生成
        if not layer_name:
            layer_name = os.path.splitext(filename)[0]
        
        # 親グループが指定されている場合、そのグループをアクティブにする
        parent_restored = False
        original_active_layer = None
        if parent_group_name:
            original_active_layer = self._set_active_layer_for_group_creation(parent_group_name)
            parent_restored = True
        
        try:
            # UCUPaintのy_open_image_to_layerを実行
            print(f"🖼️ 画像ファイルからレイヤー作成: '{image_path}' → '{layer_name}'")
            
            result = bpy.ops.wm.y_open_image_to_layer(
                files=[{"name": filename}],
                directory=directory,
                blend_type=blend_type,
                **kwargs
            )
            
            if result == {'FINISHED'}:
                print(f"✅ 画像レイヤー作成成功: '{layer_name}'")
                
                # 作成されたレイヤーを取得
                yp_result = find_active_yp_node(bpy.context)
                if yp_result:
                    yp_node, yp = yp_result
                    if yp.layers:
                        created_layer = yp.layers[0]  # 最新レイヤーは先頭
                        
                        # UCUPaintのget_layer_sourceを使用して画像を取得・リネーム
                        self._rename_layer_image_direct(created_layer, layer_name)
                        
                        print(f"✅ レイヤー作成完了: '{layer_name}'")
                        
                        return created_layer
                else:
                    print(f"⚠️ UCUPaintノード取得失敗")
                
                return True
            else:
                print(f"❌ 画像レイヤー作成失敗: {result}")
                return None
                
        except Exception as e:
            print(f"❌ 画像レイヤー作成エラー: {str(e)}")
            raise ExternalAddonError(f"画像レイヤー作成エラー: {str(e)}")
        finally:
            # アクティブレイヤーを元に戻す
            if parent_restored and original_active_layer is not None:
                self._restore_active_layer(original_active_layer)
    
    def add_new_layer_via_operator(self, layer_name, layer_type='IMAGE', 
                                   blend_type='MIX', image=None, solid_color=(1, 1, 1),
                                   uv_map='', width=1024, height=1024, allow_duplicate=False, 
                                   parent_group_name=None, **kwargs):
        """ucupaintのOperatorを直接呼び出してレイヤーを追加（UI完全準拠）
        
        Args:
            parent_group_name: 親グループレイヤー名。指定した場合、そのグループの子として作成
        """
        if not self.is_available():
            raise ExternalAddonError("ucupaintアドオンが利用できません")
        
        import bpy
        
        # 重複チェックと名前の調整
        original_name = layer_name
        if not allow_duplicate and self.check_layer_name_exists(layer_name):
            layer_name = self.generate_unique_layer_name(layer_name)
            print(f"🔄 レイヤー名重複検出: '{original_name}' → '{layer_name}'")
        
        # Blender画像データブロックの重複チェックと処理
        adjusted_name = self._handle_duplicate_image_data(layer_name, layer_type)
        if adjusted_name != layer_name:
            print(f"🔄 画像重複により名前調整: '{layer_name}' → '{adjusted_name}'")
            layer_name = adjusted_name
        
        # 親グループが指定されている場合、そのグループをアクティブにする
        parent_restored = False
        original_active_layer = None
        if parent_group_name:
            original_active_layer = self._set_active_layer_for_group_creation(parent_group_name)
            parent_restored = True
        
        # 基本パラメータを設定
        operator_params = {
            'name': layer_name,
            'type': layer_type,
            'blend_type': blend_type,
            'width': width,
            'height': height,
        }
        
        # UVマップの設定
        if uv_map:
            operator_params['uv_map'] = uv_map
        elif layer_type in ['IMAGE', 'NOISE', 'BRICK', 'CHECKER', 'GRADIENT']:
            # UV座標が必要なレイヤータイプの場合、デフォルトUVマップを取得
            obj = bpy.context.object
            if obj and obj.data and hasattr(obj.data, 'uv_layers') and obj.data.uv_layers:
                operator_params['uv_map'] = obj.data.uv_layers[0].name
        
        # レイヤータイプ別の特別な設定
        if layer_type == 'COLOR':
            operator_params['solid_color'] = solid_color
        elif layer_type == 'IMAGE' and image:
            # 画像レイヤーの場合、画像を事前に設定する方法は制限されているため
            # 作成後に画像を設定する必要がある
            pass
        
        # kwargsで上書き
        operator_params.update(kwargs)
        
        try:
            # UCUPaintのOperatorを直接実行（UI完全準拠）
            print(f"🎨 UCUPaint Operator実行: {operator_params}")
            result = bpy.ops.wm.y_new_layer(**operator_params)
            
            if result == {'FINISHED'}:
                print(f"✅ Operator実行成功: '{layer_name}'")
                
                # 作成されたレイヤーを取得
                yp_result = find_active_yp_node(bpy.context)
                if yp_result:
                    yp_node, yp = yp_result
                    if yp.layers:
                        created_layer = yp.layers[0]  # 最新レイヤーは先頭に追加される
                        
                        # 画像レイヤーで画像が指定されている場合は画像を設定
                        if layer_type == 'IMAGE' and image:
                            # 統一インターフェイスで既存画像を確認
                            current_image = self.get_layer_image(created_layer)
                            if current_image != image:
                                # 直接設定は推奨されないため、ログのみ
                                print(f"📷 画像設定要求: '{image.name}' (現在: '{current_image.name if current_image else 'なし'}')")
                            else:
                                print(f"📷 画像設定済み: '{image.name}'")
                        
                        return created_layer
                
                return True
            else:
                print(f"❌ Operator実行失敗: {result}")
                return None
                
        except Exception as e:
            print(f"❌ Operator実行エラー: {str(e)}")
            raise ExternalAddonError(f"ucupaint Operator実行エラー: {str(e)}")
        finally:
            # アクティブレイヤーを元に戻す
            if parent_restored and original_active_layer is not None:
                self._restore_active_layer(original_active_layer)
    
    def _handle_duplicate_image_data(self, layer_name, layer_type):
        """Blender画像データブロックの重複を処理
        
        Returns:
            str: 調整後のレイヤー名
        """
        import bpy
        
        # IMAGE以外のレイヤータイプでは画像は作成されない
        if layer_type not in ['IMAGE', 'COLOR']:
            return layer_name
        
        # 既存の画像データブロックをチェック
        existing_image = bpy.data.images.get(layer_name)
        if existing_image:
            # Krita関連画像かチェック
            is_krita_image = (hasattr(existing_image, 'get') and 
                            (existing_image.get('krita_layer_id') or existing_image.get('krita_layer_path')))
            
            # 使用されていない、またはKrita関連画像の場合は削除
            if existing_image.users == 0 or is_krita_image:
                try:
                    bpy.data.images.remove(existing_image)
                    print(f"🗑️ 既存画像削除: '{layer_name}' (users: {existing_image.users}, krita: {is_krita_image})")
                    return layer_name
                except Exception as e:
                    print(f"⚠️ 画像削除エラー: '{layer_name}' - {str(e)}")
                    # 削除に失敗した場合は名前を変更
                    return self._generate_unique_image_name(layer_name)
            else:
                # 使用中の画像がある場合はレイヤー名を変更
                print(f"⚠️ 画像'{layer_name}'は使用中 (users: {existing_image.users}) - レイヤー名を調整します")
                return self._generate_unique_image_name(layer_name)
        
        # 重複なしの場合はそのまま返す
        return layer_name
    
    def _generate_unique_image_name(self, base_name):
        """重複しない画像名を生成"""
        import bpy
        
        counter = 1
        while True:
            candidate_name = f"{base_name}_{counter:03d}"
            if not bpy.data.images.get(candidate_name):
                return candidate_name
            counter += 1
            if counter > 999:  # 無限ループ防止
                import time
                return f"{base_name}_{int(time.time()) % 10000}"
    
    def add_new_layer(self, group_tree, layer_name, layer_type='IMAGE', 
                      channel_idx=0, blend_type='MIX', normal_blend_type='MIX',
                      normal_map_type='NORMAL_MAP', texcoord_type='UV', 
                      uv_name='', image=None, vcol=None, segment=None, 
                      solid_color=(1, 1, 1), use_operator=True, parent_group_name=None, **kwargs):
        """ucupaintにレイヤーを追加（Operator使用か直接API使用かを選択可能）"""
        if not self.is_available():
            raise ExternalAddonError("ucupaintアドオンが利用できません")
        
        if use_operator:
            # Operatorを使用（UI完全準拠、推奨）
            return self.add_new_layer_via_operator(
                layer_name=layer_name,
                layer_type=layer_type,
                blend_type=blend_type,
                image=image,
                solid_color=solid_color,
                uv_map=uv_name,
                parent_group_name=parent_group_name,
                **kwargs
            )
        else:
            # 直接APIを使用（従来の方法、デバッグ用）
            # 必須パラメータのみを設定（確実に存在するもののみ）
            default_params = {
                'group_tree': group_tree,
                'layer_name': layer_name, 
                'layer_type': layer_type,
                'channel_idx': channel_idx,
                'blend_type': blend_type,
                'normal_blend_type': normal_blend_type,
                'normal_map_type': normal_map_type,
                'texcoord_type': texcoord_type,
                'uv_name': uv_name,
                'image': image,
                'vcol': vcol,
                'segment': segment,
                'solid_color': solid_color,
            }
            
            # kwargsで上書き
            default_params.update(kwargs)
            
            layer_module = self._import_layer_module()
            return layer_module.add_new_layer(**default_params)
    
    def reset_ucupaint_to_clean_state(self, node_tree):
        """ucupaintを完全にクリーンな状態にリセット（Operator使用）"""
        if not self.is_available():
            return False
        
        import bpy
        
        try:
            yp = node_tree.yp
            layer_count = len(yp.layers)
            
            if layer_count == 0:
                print("✅ レイヤーなし - リセット不要")
                # Krita関連画像の削除のみ実行
                self._cleanup_krita_images_from_data_blocks()
                return True
            
            print(f"🧹 UCUPaintクリーンアップ開始: {layer_count}個のレイヤーを削除")
            
            # 全レイヤーをOperatorで削除（後ろから削除）
            deleted_count = 0
            while len(yp.layers) > 0:
                # 最後のレイヤーをアクティブに
                yp.active_layer_index = len(yp.layers) - 1
                
                # レイヤー削除Operatorを実行
                try:
                    result = bpy.ops.wm.y_remove_layer()
                    
                    if result == {'FINISHED'}:
                        deleted_count += 1
                        if deleted_count % 5 == 0:  # 進捗表示
                            print(f"  削除中... [{deleted_count}/{layer_count}]")
                    else:
                        print(f"⚠️ レイヤー削除失敗: {result}")
                        break
                except Exception as e:
                    print(f"⚠️ レイヤー削除エラー: {str(e)}")
                    break
            
            # Krita関連画像も削除
            self._cleanup_krita_images_from_data_blocks()
            
            print(f"✅ UCUPaintクリーンアップ完了: {deleted_count}個のレイヤーを削除")
            return True
            
        except Exception as e:
            print(f"❌ UCUPaint完全リセットエラー: {str(e)}")
            import traceback
            traceback.print_exc()
            
            # エラー時もフラグを解除
            try:
                yp.halt_reconnect = False
                yp.halt_update = False
            except:
                pass
            
            return False
    
    def _set_active_layer_for_group_creation(self, parent_group_name):
        """親グループレイヤーをアクティブに設定してレイヤー作成準備
        
        Returns:
            int: 元のアクティブレイヤーインデックス（復元用）
        """
        import bpy
        
        yp_result = find_active_yp_node(bpy.context)
        if not yp_result:
            return None
        
        yp_node, yp = yp_result
        
        # 現在のアクティブレイヤーインデックスを保存
        original_active_index = yp.active_layer_index
        
        # 親グループレイヤーを検索
        parent_index = -1
        for i, layer in enumerate(yp.layers):
            if layer.name == parent_group_name and layer.type == 'GROUP':
                parent_index = i
                break
        
        if parent_index >= 0:
            # 親グループレイヤーをアクティブに設定
            yp.active_layer_index = parent_index
            print(f"👆 親グループ '{parent_group_name}' をアクティブに設定 (index: {parent_index})")
            return original_active_index
        else:
            print(f"⚠️ 親グループレイヤー '{parent_group_name}' が見つかりません")
            return original_active_index
    
    def _restore_active_layer(self, original_active_index):
        """アクティブレイヤーを元に戻す"""
        import bpy
        
        if original_active_index is None:
            return
        
        yp_result = find_active_yp_node(bpy.context)
        if not yp_result:
            return
        
        yp_node, yp = yp_result
        
        # 有効な範囲内であればアクティブレイヤーを復元
        if 0 <= original_active_index < len(yp.layers):
            yp.active_layer_index = original_active_index
            print(f"🔄 アクティブレイヤーを復元 (index: {original_active_index})")
        else:
            # 範囲外の場合は最初のレイヤーをアクティブに
            if len(yp.layers) > 0:
                yp.active_layer_index = 0
                print(f"🔄 アクティブレイヤーを先頭に設定 (元のindex {original_active_index} は範囲外)")
    
    def _cleanup_krita_images_from_data_blocks(self):
        """BlenderデータブロックからKrita関連画像を削除"""
        import bpy
        
        try:
            krita_images_to_remove = []
            
            # Krita関連画像を特定
            for img in bpy.data.images:
                if hasattr(img, 'get'):
                    is_krita_image = (img.get('krita_layer_id') or img.get('krita_layer_path'))
                    if is_krita_image:
                        krita_images_to_remove.append(img)
            
            # Krita関連画像を削除
            removed_count = 0
            for img in krita_images_to_remove:
                try:
                    # fake_userを無効化
                    if img.use_fake_user:
                        img.use_fake_user = False
                    
                    # 削除実行
                    bpy.data.images.remove(img)
                    removed_count += 1
                    print(f"🗑️ Krita画像削除: '{img.name}'")
                except Exception as e:
                    print(f"⚠️ Krita画像削除エラー: '{img.name}' - {str(e)}")
            
            if removed_count > 0:
                print(f"🧹 Krita関連画像 {removed_count}個を削除しました")
            
        except Exception as e:
            print(f"⚠️ Krita画像クリーンアップエラー: {str(e)}")
    
    def reconnect_and_rearrange_nodes(self, node_tree):
        """ucupaintのノードツリーを再接続・再配置"""
        if not self.is_available():
            return False
        
        try:
            common_module = self._import_common_module()
            
            # ノード再接続
            if hasattr(common_module, 'reconnect_yp_nodes'):
                common_module.reconnect_yp_nodes(node_tree)
            
            # ノード再配置  
            if hasattr(common_module, 'rearrange_yp_nodes'):
                common_module.rearrange_yp_nodes(node_tree)
            
            return True
        except Exception as e:
            print(f"⚠️ ノード再接続・再配置エラー: {str(e)}")
            return False
    
    def check_layer_channels_and_nodes(self, layer):
        """レイヤーチャンネルのI/Oとノードをチェック"""
        if not self.is_available():
            return False
        
        try:
            layer_module = self._import_layer_module()
            if hasattr(layer_module, 'check_all_layer_channel_io_and_nodes'):
                layer_module.check_all_layer_channel_io_and_nodes(layer)
                return True
        except Exception as e:
            print(f"⚠️ レイヤーチャンネルチェックエラー: {str(e)}")
        
        return False
    
    def check_start_end_nodes(self, node_tree):
        """開始・終了ルートチャンネルノードをチェック"""
        if not self.is_available():
            return False
        
        try:
            layer_module = self._import_layer_module()
            if hasattr(layer_module, 'check_start_end_root_ch_nodes'):
                layer_module.check_start_end_root_ch_nodes(node_tree)
                return True
        except Exception as e:
            print(f"⚠️ 開始・終了ノードチェックエラー: {str(e)}")
        
        return False
    
    def reconnect_layer_nodes(self, layer):
        """個別レイヤーのノードを再接続"""
        if not self.is_available():
            return False
        
        try:
            layer_module = self._import_layer_module()
            if hasattr(layer_module, 'reconnect_layer_nodes'):
                layer_module.reconnect_layer_nodes(layer)
                return True
        except Exception as e:
            print(f"⚠️ レイヤーノード再接続エラー: {str(e)}")
        
        return False
    
    def rearrange_layer_nodes(self, layer):
        """個別レイヤーのノードを再配置"""
        if not self.is_available():
            return False
        
        try:
            layer_module = self._import_layer_module()
            if hasattr(layer_module, 'rearrange_layer_nodes'):
                layer_module.rearrange_layer_nodes(layer)
                return True
        except Exception as e:
            print(f"⚠️ レイヤーノード再配置エラー: {str(e)}")
        
        return False
    
    def find_yp_node(self, material) -> Optional[Any]:
        """マテリアル内でY Paintノードを検索"""
        if not material or not material.node_tree:
            return None
        
        for node in material.node_tree.nodes:
            if node.type == 'GROUP' and hasattr(node.node_tree, 'yp'):
                return node
        return None
    
    def debug_availability(self) -> Dict[str, Any]:
        """ucupaintの可用性について詳細な情報を取得"""
        debug_info = {
            'available': False,
            'addon_states': {},
            'loaded_modules': [],
            'import_tests': {},
            'extensions_paths': [],
            'error_details': {}
        }
        
        # 1. アドオンの有効化状態をチェック
        try:
            import addon_utils
            addon_names = ['ucupaint', 'blender_org.ucupaint']
            for addon_name in addon_names:
                addon_state = addon_utils.check(addon_name)
                debug_info['addon_states'][addon_name] = {
                    'enabled': addon_state[0],
                    'loaded': addon_state[1]
                }
        except Exception as e:
            debug_info['error_details']['addon_check'] = str(e)
        
        # 2. sys.modulesでucupaint関連モジュールを検索
        ucupaint_modules = [name for name in sys.modules.keys() if 'ucupaint' in name.lower()]
        debug_info['loaded_modules'] = ucupaint_modules
        
        # 3. 直接インポートテスト
        import_tests = [
            'bl_ext.blender_org.ucupaint',
            'bl_ext.blender_org.ucupaint.Layer',
            'blender_org.ucupaint', 
            'blender_org.ucupaint.Layer',
            'ucupaint',
            'ucupaint.Layer'
        ]
        
        for test_import in import_tests:
            try:
                __import__(test_import)
                debug_info['import_tests'][test_import] = 'SUCCESS'
            except ImportError as e:
                debug_info['import_tests'][test_import] = f'FAILED: {e}'
            except Exception as e:
                debug_info['import_tests'][test_import] = f'ERROR: {e}'
        
        # 4. Blender extensionsディレクトリを確認
        extensions_paths = [
            os.path.expanduser("~/.config/blender/*/extensions/"),
            os.path.expanduser("~/AppData/Roaming/Blender Foundation/Blender/*/extensions/"),
            "/Applications/Blender.app/Contents/Resources/*/extensions/"
        ]
        
        for pattern_path in extensions_paths:
            for ext_path in glob.glob(pattern_path):
                if os.path.exists(ext_path):
                    try:
                        for item in os.listdir(ext_path):
                            item_path = os.path.join(ext_path, item)
                            if os.path.isdir(item_path):
                                subitems = os.listdir(item_path)
                                ucupaint_subitems = [sub for sub in subitems if 'ucupaint' in sub.lower()]
                                if ucupaint_subitems:
                                    debug_info['extensions_paths'].append({
                                        'path': item_path,
                                        'ucupaint_items': ucupaint_subitems
                                    })
                    except:
                        pass
        
        # 5. 利用可能性の最終判定
        debug_info['available'] = self.is_available()
        
        return debug_info
    
    def _ensure_unique_layer_name(self, yp, preferred_name, exclude_layer=None):
        """重複しないレイヤー名を確保"""
        base_name = preferred_name
        counter = 1
        current_name = preferred_name
        
        while True:
            # 同名のレイヤーが存在するかチェック（exclude_layerは除外）
            name_exists = False
            for layer in yp.layers:
                if layer != exclude_layer and hasattr(layer, 'name') and layer.name == current_name:
                    name_exists = True
                    break
            
            if not name_exists:
                return current_name
            
            # 重複している場合は番号を付ける
            counter += 1
            current_name = f"{base_name}_{counter:03d}"
    
    def _ensure_unique_image_name(self, preferred_name):
        """Blender画像名の重複を回避"""
        import bpy
        
        base_name = preferred_name
        counter = 1
        current_name = preferred_name
        
        while True:
            # 同名の画像が存在するかチェック
            if current_name not in bpy.data.images:
                return current_name
            
            # 重複している場合は番号を付ける
            counter += 1
            current_name = f"{base_name}_{counter:03d}"
    
    
    def get_layer_image(self, layer):
        """UCUPaintレイヤーから画像を取得（統一インターフェイス）"""
        try:
            # UCUPaintのget_layer_sourceを使用
            common_module = self._import_common_module()
            if not hasattr(common_module, 'get_layer_source'):
                return None
            
            source_node = common_module.get_layer_source(layer)
            if source_node and hasattr(source_node, 'image'):
                return source_node.image
            
            return None
            
        except Exception as e:
            print(f"⚠️ レイヤー画像取得エラー: {str(e)}")
            return None

    def _rename_layer_image_direct(self, layer, target_layer_name):
        """UCUPaintレイヤーから直接画像を取得してリネーム"""
        try:
            # 統一インターフェイスで画像を取得
            image = self.get_layer_image(layer)
            if not image:
                print(f"⚠️ レイヤー '{getattr(layer, 'name', 'unknown')}' に画像が関連付けられていません")
                return self._rename_blender_image_for_layer_fallback(target_layer_name)
            
            old_name = image.name
            
            # 重複回避してリネーム
            final_name = self._ensure_unique_image_name(target_layer_name)
            image.name = final_name
            
            print(f"📝 画像リネーム成功: '{old_name}' → '{final_name}' (UCUPaint直接取得)")
            return True
            
        except Exception as e:
            print(f"❌ UCUPaint直接画像リネームエラー: {str(e)}")
            # フォールバック: 従来の方法
            return self._rename_blender_image_for_layer_fallback(target_layer_name)

    def _rename_blender_image_for_layer_fallback(self, target_layer_name):
        """フォールバック: 最新の画像をリネーム"""
        try:
            import bpy
            
            print(f"🔍 フォールバック画像リネーム: 最新画像 → '{target_layer_name}'")
            
            # 最新の画像を取得（通常は最後に追加されたもの）
            if bpy.data.images:
                target_image = None
                for image in reversed(bpy.data.images):
                    # 一時画像や特殊画像をスキップ
                    if not image.name.startswith('Render Result') and not image.name.startswith('Viewer Node'):
                        target_image = image
                        break
                
                if target_image:
                    old_name = target_image.name
                    
                    # 重複回避してリネーム
                    final_name = self._ensure_unique_image_name(target_layer_name)
                    target_image.name = final_name
                    
                    print(f"📝 フォールバック画像リネーム成功: '{old_name}' → '{final_name}'")
                    return True
            
            print(f"⚠️ リネーム対象画像なし")
            return False
                
        except Exception as e:
            print(f"❌ フォールバック画像リネームエラー: {str(e)}")
            return False


# グローバルインスタンス
_ucupaint_importer = None

def get_ucupaint_importer() -> UcupaintImporter:
    """ucupaintインポーターのシングルトンインスタンスを取得"""
    global _ucupaint_importer
    if _ucupaint_importer is None:
        _ucupaint_importer = UcupaintImporter()
    return _ucupaint_importer


def is_ucupaint_available() -> bool:
    """ucupaintが利用可能かチェック（便利関数）"""
    return get_ucupaint_importer().is_available()


def find_active_yp_node(context) -> Optional[Tuple[Any, Any]]:
    """アクティブなY Paintノードを検索
    
    Returns:
        Optional[Tuple[node, yp]]: (Y Paintノード, ypプロパティ) のタプル、見つからない場合はNone
    """
    if not context.object or not context.object.active_material:
        return None
    
    importer = get_ucupaint_importer()
    yp_node = importer.find_yp_node(context.object.active_material)
    
    if yp_node and hasattr(yp_node.node_tree, 'yp'):
        return yp_node, yp_node.node_tree.yp
    
    return None