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
    
    def add_new_layer(self, group_tree, layer_name, layer_type='IMAGE', 
                      channel_idx=0, blend_type='MIX', normal_blend_type='MIX',
                      normal_map_type='NORMAL_MAP', texcoord_type='UV', 
                      image=None, **kwargs):
        """ucupaintにレイヤーを追加"""
        if not self.is_available():
            raise ExternalAddonError("ucupaintアドオンが利用できません")
        
        layer_module = self._import_layer_module()
        return layer_module.add_new_layer(
            group_tree=group_tree,
            layer_name=layer_name,
            layer_type=layer_type,
            channel_idx=channel_idx,
            blend_type=blend_type,
            normal_blend_type=normal_blend_type,
            normal_map_type=normal_map_type,
            texcoord_type=texcoord_type,
            image=image,
            **kwargs
        )
    
    def reconnect_and_rearrange_nodes(self, node_tree):
        """ucupaintのノードツリーを再接続・再配置"""
        if not self.is_available():
            return False
        
        try:
            common_module = self._import_common_module()
            common_module.reconnect_yp_nodes(node_tree)
            common_module.rearrange_yp_nodes(node_tree)
            return True
        except Exception:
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