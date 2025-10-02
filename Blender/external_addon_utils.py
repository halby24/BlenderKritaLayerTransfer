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
import os
from typing import TYPE_CHECKING, Optional
import importlib.util

if TYPE_CHECKING:
    from ucupaint import common, Layer, Root
else:
    try:
        from bl_ext.blender_org.ucupaint import common, Layer, Root
    except ImportError:
        common = None
        Layer = None
        Root = None


class ExternalAddonError(Exception):
    """外部アドオン関連のエラー"""
    pass

class UcupaintImporter:
    """ucupaintアドオンのインポートと機能提供"""

    def __init__(self):
        self._cached_modules = {}
        self._yp_node = None
        self._yp = None
        try:
            self._init_modules()
        except Exception as e:
            print(f"⚠️ UCUPaintモジュール初期化エラー: {e}")

    def _init_modules(self):
        """初期化時に必要なモジュールをまとめて取得"""
        # 必要なモジュールを事前に取得してチェック
        exist_common = importlib.util.find_spec("bl_ext.blender_org.ucupaint.common")
        exist_layer = importlib.util.find_spec("bl_ext.blender_org.ucupaint.Layer")

        if exist_common is None or exist_layer is None:
            raise ImportError("ucupaintモジュールが見つかりません")

        print("✅ UCUPaintモジュールの初期化完了")

    def _get_yp(self):
        """現在のコンテキストからY Paintノードを取得"""
        if not bpy.context.object or not bpy.context.object.active_material:
            raise ExternalAddonError("アクティブなマテリアルが見つかりません")

        self._yp_node = self._find_yp_node(bpy.context.object.active_material)
        if not self._yp_node:
            raise ExternalAddonError("ucupaintノードが見つかりません")

        if not hasattr(self._yp_node.node_tree, 'yp'):
            raise ExternalAddonError("ucupaintノードにypプロパティがありません")

        self._yp: Root.YPaint = self._yp_node.node_tree.yp

    def _ensure_yp(self):
        """ypが初期化されていることを確認（必要なら取得）"""
        if self._yp is None or self._yp_node is None:
            self._get_yp()

    def _find_yp_node(self, material: bpy.types.Material) -> Optional[bpy.types.Node]:
        """マテリアル内でY Paintノードを検索"""
        if not material or not material.node_tree:
            return None

        for node in material.node_tree.nodes:
            if node.type == 'GROUP' and hasattr(node.node_tree, 'yp'):
                return node
        return None

    def add_layer(self,
                  name: str,
                  layer_type: str = 'IMAGE',
                  source: str | None = None,
                  source_data=None,
                  blend_mode: str = 'MIX',
                  **options):
        """統一インターフェース: すべてのレイヤー作成を一元管理

        Args:
            name: レイヤー名
            layer_type: 'IMAGE', 'COLOR', 'BACKGROUND' など
            source: データソースの種類
                - 'file': source_dataは画像ファイルパス
                - 'image': source_dataはBlender画像オブジェクト
                - 'solid': source_dataはRGBカラータプル
                - None: 空のレイヤー作成
            source_data: ソースに応じたデータ
            blend_mode: ブレンドモード
            **options: width, height, uv_map など追加オプション
        """
        self._ensure_yp()

        # ソースタイプに応じた処理分岐
        if source == 'file':
            return self._create_from_file(name, source_data, blend_mode, **options)
        elif source == 'image':
            return self._create_from_image(name, source_data, layer_type, blend_mode, **options)
        elif source == 'solid':
            return self._create_solid_color(name, source_data, blend_mode, **options)
        else:
            return self._create_empty(name, layer_type, blend_mode, **options)

    # プライベートメソッド（内部実装）
    def _create_from_file(self, name: str, filepath: str, blend_mode: str, **options):
        """ファイルから作成（y_open_image_to_layer使用）"""
        if not os.path.exists(filepath):
            raise ExternalAddonError(f"ファイルが見つかりません: {filepath}")

        directory = os.path.dirname(filepath)
        filename = os.path.basename(filepath)

        # y_open_image_to_layerオペレーター使用
        result = bpy.ops.wm.y_open_image_to_layer(
            directory=directory,
            files=[{'name': filename}],
            blend_type=blend_mode,
            **self._filter_params(options, ['relative'])
        )

        if result != {'FINISHED'}:
            raise ExternalAddonError(f"画像レイヤー作成失敗: {result}")

        # 作成後にレイヤー名を変更（必要な場合）
        layer_index = self._yp.active_layer_index
        if name:
            layer = self._yp.layers[layer_index]
            layer.name = name

        return layer_index

    def _create_from_image(self, name, image, layer_type, blend_mode, **options):
        """Blender画像オブジェクトから作成"""
        return self._call_new_layer_operator(
            name=name,
            type=layer_type,
            blend_type=blend_mode,
            image=image,
            **options
        )

    def _create_solid_color(self, name, color, blend_mode, **options):
        """単色レイヤー作成"""
        return self._call_new_layer_operator(
            name=name,
            type='COLOR',
            blend_type=blend_mode,
            solid_color=color,
            **options
        )

    def _create_empty(self, name, layer_type, blend_mode, **options):
        """空レイヤー作成"""
        return self._call_new_layer_operator(
            name=name,
            type=layer_type,
            blend_type=blend_mode,
            **options
        )

    def _call_new_layer_operator(self, **params):
        """y_new_layerオペレーターの共通呼び出し"""
        # 画像重複チェック
        if params.get('type') == 'IMAGE':
            adjusted_name = self._handle_duplicate_image_data(params['name'], params['type'])
            if adjusted_name != params['name']:
                print(f"🔄 画像重複により名前調整: '{params['name']}' → '{adjusted_name}'")
                params['name'] = adjusted_name

        # パラメータ整形
        operator_params = self._prepare_operator_params(params)

        # オペレーター実行
        result = bpy.ops.wm.y_new_layer(**operator_params)

        if result != {'FINISHED'}:
            raise ExternalAddonError(f"レイヤー作成失敗: {result}")

        return self._yp.active_layer_index

    def _prepare_operator_params(self, params):
        """オペレーターパラメータの準備"""
        operator_params = {
            'name': params.get('name'),
            'type': params.get('type', 'IMAGE'),
            'blend_type': params.get('blend_type', 'MIX'),
            'width': params.get('width', 1024),
            'height': params.get('height', 1024),
        }

        # UVマップの設定
        if 'uv_map' in params:
            operator_params['uv_map'] = params['uv_map']
        elif params.get('type') in ['IMAGE', 'NOISE', 'BRICK', 'CHECKER', 'GRADIENT']:
            obj = bpy.context.object
            if obj and obj.data and hasattr(obj.data, 'uv_layers') and obj.data.uv_layers:
                operator_params['uv_map'] = obj.data.uv_layers[0].name

        # タイプ別設定
        if params.get('type') == 'COLOR' and 'solid_color' in params:
            operator_params['solid_color'] = params['solid_color']

        # その他のパラメータを追加
        for key in params:
            if key not in ['name', 'type', 'blend_type', 'width', 'height', 'image', 'solid_color', 'uv_map']:
                operator_params[key] = params[key]

        return operator_params

    def _filter_params(self, params, allowed_keys):
        """許可されたキーのみフィルタリング"""
        return {k: v for k, v in params.items() if k in allowed_keys}

    def add_color_layer(self, name, color=(1, 1, 1), **options):
        """カラーレイヤー作成の簡易メソッド"""
        return self.add_layer(name, layer_type='COLOR', source='solid', source_data=color, **options)

    def _handle_duplicate_image_data(self, layer_name, layer_type):
        """Blender画像データブロックの重複を処理

        Returns:
            str: 調整後のレイヤー名
        """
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
        counter = 1
        while True:
            candidate_name = f"{base_name}_{counter:03d}"
            if not bpy.data.images.get(candidate_name):
                return candidate_name
            counter += 1
            if counter > 999:  # 無限ループ防止
                import time
                return f"{base_name}_{int(time.time()) % 10000}"


    def reset_ucupaint_to_clean_state(self):
        """ucupaintを完全にクリーンな状態にリセット（Operator使用）

        Returns:
            dict: クリーンアップ結果
                - cleaned_count: 削除したレイヤー数
                - cleaned_images: 削除した画像名のリスト
                - errors: エラーメッセージのリスト
        """
        self._ensure_yp()

        cleanup_result = {
            'cleaned_count': 0,
            'cleaned_images': [],
            'errors': []
        }

        try:
            layer_count = len(self._yp.layers)

            if layer_count == 0:
                print("✅ レイヤーなし - リセット不要")
                # Krita関連画像の削除のみ実行
                cleaned_images = self._cleanup_krita_images_from_data_blocks()
                cleanup_result['cleaned_images'] = cleaned_images
                return cleanup_result

            print(f"🧹 UCUPaintクリーンアップ開始: {layer_count}個のレイヤーを削除")

            # 画像情報を収集
            removed_images = []
            for layer in self._yp.layers:
                try:
                    image = self.get_layer_image(layer)
                    if image:
                        removed_images.append(image.name)
                except:
                    pass

            # 全レイヤーをOperatorで削除（後ろから削除）
            deleted_count = 0
            while len(self._yp.layers) > 0:
                # 最後のレイヤーをアクティブに
                self._yp.active_layer_index = len(self._yp.layers) - 1

                # レイヤー削除Operatorを実行
                try:
                    result = bpy.ops.wm.y_remove_layer()

                    if result == {'FINISHED'}:
                        deleted_count += 1
                        if deleted_count % 5 == 0:  # 進捗表示
                            print(f"  削除中... [{deleted_count}/{layer_count}]")
                    else:
                        cleanup_result['errors'].append(f"レイヤー削除失敗: {result}")
                        print(f"⚠️ レイヤー削除失敗: {result}")
                        break
                except Exception as e:
                    cleanup_result['errors'].append(f"レイヤー削除エラー: {str(e)}")
                    print(f"⚠️ レイヤー削除エラー: {str(e)}")
                    break

            # Krita関連画像も削除
            cleaned_images = self._cleanup_krita_images_from_data_blocks()

            cleanup_result['cleaned_count'] = deleted_count
            cleanup_result['cleaned_images'] = cleaned_images

            print(f"✅ UCUPaintクリーンアップ完了: {deleted_count}個のレイヤーを削除")
            return cleanup_result

        except Exception as e:
            print(f"❌ UCUPaint完全リセットエラー: {str(e)}")
            import traceback
            traceback.print_exc()

            # エラー時もフラグを解除
            try:
                self._yp.halt_reconnect = False
                self._yp.halt_update = False
            except:
                pass

            cleanup_result['errors'].append(str(e))
            return cleanup_result

    def get_active_layer_index(self):
        """現在のアクティブレイヤーインデックスを取得"""
        self._ensure_yp()
        return self._yp.active_layer_index

    def get_active_layer(self):
        """現在のアクティブレイヤーを取得"""
        self._ensure_yp()
        active_index = self._yp.active_layer_index
        if 0 <= active_index < len(self._yp.layers):
            return self._yp.layers[active_index]
        else:
            return None

    def _get_layer_by_index(self, index: int) -> Optional[Layer.YLayer]:
        """インデックスからレイヤーを取得"""
        self._ensure_yp()
        if 0 <= index < len(self._yp.layers):
            return self._yp.layers[index]
        return None

    def move_layer(self, direction: str = 'UP', inout: str | None = None, layer_index: int | None = None) -> bool:
        """レイヤーを移動（統一インターフェース）

        Args:
            direction: 移動方向 ('UP' または 'DOWN')
            inout: グループ内外移動の指定
                - None: 通常の移動 (y_move_layer使用)
                - 'IN': グループ内に移動 (y_move_in_out_layer_group使用)
                - 'OUT': グループ外に移動 (y_move_in_out_layer_group使用)
            layer_index: 移動するレイヤーのインデックス。Noneの場合はアクティブレイヤーを移動

        Returns:
            bool: 成功した場合True
        """
        self._ensure_yp()

        # パラメータ検証
        if direction not in ['UP', 'DOWN']:
            raise ExternalAddonError(f"無効なdirection: {direction}。'UP'または'DOWN'を指定してください")

        if inout is not None and inout not in ['IN', 'OUT']:
            raise ExternalAddonError(f"無効なinout: {inout}。None、'IN'、または'OUT'を指定してください")

        # レイヤーインデックスの設定
        if layer_index is not None:
            if not (0 <= layer_index < len(self._yp.layers)):
                raise ExternalAddonError(f"無効なレイヤーインデックス: {layer_index}")
            self._yp.active_layer_index = layer_index

        current_index = self._yp.active_layer_index

        # 境界チェック（通常移動の場合のみ）
        if inout is None:
            if direction == 'UP' and current_index <= 0:
                print(f"⚠️ レイヤーは既に最上位です")
                return False
            elif direction == 'DOWN' and current_index >= len(self._yp.layers) - 1:
                print(f"⚠️ レイヤーは既に最下位です")
                return False

        try:
            # オペレーターの選択と実行
            if inout is None:
                # 通常の移動
                result = bpy.ops.wm.y_move_layer(direction=direction)
                operation_desc = f"通常移動({direction})"
            else:
                # グループ内外移動
                result = bpy.ops.wm.y_move_in_out_layer_group(direction=direction)
                operation_desc = f"グループ{inout}移動({direction})"

            if result == {'FINISHED'}:
                print(f"✅ レイヤー移動成功: {operation_desc}")
                return True
            else:
                print(f"❌ レイヤー移動失敗: {operation_desc} - {result}")
                return False

        except Exception as e:
            print(f"❌ レイヤー移動エラー: {operation_desc} - {str(e)}")
            raise ExternalAddonError(f"レイヤー移動エラー: {str(e)}")

    def _cleanup_krita_images_from_data_blocks(self):
        """BlenderデータブロックからKrita関連画像を削除

        Returns:
            list: 削除した画像名のリスト
        """
        removed_images = []

        try:
            krita_images_to_remove = []

            # Krita関連画像を特定
            for img in bpy.data.images:
                if hasattr(img, 'get'):
                    is_krita_image = (img.get('krita_layer_id') or img.get('krita_layer_path'))
                    if is_krita_image:
                        krita_images_to_remove.append(img)

            # Krita関連画像を削除
            for img in krita_images_to_remove:
                try:
                    img_name = img.name
                    # fake_userを無効化
                    if img.use_fake_user:
                        img.use_fake_user = False

                    # 削除実行
                    bpy.data.images.remove(img)
                    removed_images.append(img_name)
                    print(f"🗑️ Krita画像削除: '{img_name}'")
                except Exception as e:
                    print(f"⚠️ Krita画像削除エラー: '{img.name}' - {str(e)}")

            if len(removed_images) > 0:
                print(f"🧹 Krita関連画像 {len(removed_images)}個を削除しました")

        except Exception as e:
            print(f"⚠️ Krita画像クリーンアップエラー: {str(e)}")

        return removed_images

    def _ensure_unique_layer_name(self, preferred_name, exclude_layer=None):
        """重複しないレイヤー名を確保"""
        base_name = preferred_name
        counter = 1
        current_name = preferred_name

        while True:
            # 同名のレイヤーが存在するかチェック（exclude_layerは除外）
            name_exists = False
            for layer in self._yp.layers:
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

    def get_layer_image(self, layer_index: int):
        """UCUPaintレイヤーから画像を取得（統一インターフェイス）

        Args:
            layer: レイヤーオブジェクトまたはインデックス
        """
        self._ensure_yp()

        # インデックスが渡された場合はレイヤーオブジェクトに変換
        layer = self._get_layer_by_index(layer_index)
        if not layer:
            raise ExternalAddonError(f"レイヤーが見つかりません: {layer_index}")

        layer_name = getattr(layer, 'name', 'unknown')
        layer_type = getattr(layer, 'type', 'unknown')

        # UCUPaintのget_layer_sourceを使用
        source_node = common.get_layer_source(layer)

        if source_node is None:
            # グループレイヤーの場合は正常
            if layer_type == 'GROUP':
                return None
            print(f"⚠️ source_nodeがNone - レイヤー '{layer_name}' (type: {layer_type}) にソースノードが見つかりません")
            return None

        if not hasattr(source_node, 'image'):
            # GROUP_INPUTノードの場合は正常（グループレイヤー）
            node_type = getattr(source_node, 'type', 'unknown')
            if node_type == 'GROUP_INPUT':
                return None
            print(f"⚠️ source_nodeにimage属性がありません - レイヤー '{layer_name}', ノードタイプ: {node_type}")
            return None

        image = source_node.image

        if image is None:
            print(f"⚠️ source_node.imageがNone - レイヤー '{layer_name}' に画像が設定されていません")
            return None

        return image

    def _rename_layer_image_direct(self, layer: Layer.YLayer, target_layer_name: str):
        """UCUPaintレイヤーから直接画像を取得してリネーム"""
        # グループレイヤーの場合は画像リネームをスキップ
        if layer.type != 'IMAGE':
            raise ExternalAddonError(f"レイヤー '{getattr(layer, 'name', 'unknown')}' は画像レイヤーではありません")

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

    def collect_all_layer_images(self):
        """UCUPaintの全image layerから画像を収集

        Returns:
            list: (layer_index, layer_name, image)のタプルのリスト
        """
        self._ensure_yp()
        collected_images = []

        for i, layer in enumerate(self._yp.layers):
            layer_name = getattr(layer, 'name', 'unknown')
            layer_type = getattr(layer, 'type', 'unknown')

            # IMAGE タイプのレイヤーのみ処理
            if layer_type == 'IMAGE':
                try:
                    image = self.get_layer_image(i)
                    if image:
                        collected_images.append((i, layer_name, image))
                        print(f"📷 画像収集: [{i}] '{layer_name}' - {image.name}")
                except Exception as e:
                    print(f"⚠️ 画像取得エラー: [{i}] '{layer_name}' - {str(e)}")

        print(f"✅ 収集完了: {len(collected_images)}個の画像")
        return collected_images
    
    def get_active_layer_image(self):
        """UCUPaintのアクティブレイヤーの画像を取得
        
        Returns:
            tuple: (layer_index, layer_name, image) または None
        """
        self._ensure_yp()
        
        # アクティブレイヤーインデックスを取得
        active_index = self._yp.active_layer_index
        if active_index < 0 or active_index >= len(self._yp.layers):
            return None
            
        layer = self._yp.layers[active_index]
        layer_name = getattr(layer, 'name', 'unknown')
        layer_type = getattr(layer, 'type', 'unknown')
        
        # IMAGE タイプのレイヤーのみ処理
        if layer_type != 'IMAGE':
            print(f"⚠️ アクティブレイヤー '{layer_name}' は画像レイヤーではありません (type: {layer_type})")
            return None
            
        try:
            image = self.get_layer_image(active_index)
            if image:
                print(f"📷 アクティブレイヤー画像取得: [{active_index}] '{layer_name}' - {image.name}")
                return (active_index, layer_name, image)
        except Exception as e:
            print(f"⚠️ アクティブレイヤー画像取得エラー: [{active_index}] '{layer_name}' - {str(e)}")
            
        return None

    def set_layer_metadata(self, layer_index: int, key: str, value) -> bool:
        """UCUPaintレイヤーにメタデータを設定

        Args:
            layer_index: レイヤーインデックス
            key: メタデータのキー
            value: 設定する値

        Returns:
            bool: 成功した場合True
        """
        self._ensure_yp()

        if not (0 <= layer_index < len(self._yp.layers)):
            print(f"⚠️ 無効なレイヤーインデックス: {layer_index}")
            return False

        layer = self._yp.layers[layer_index]

        try:
            # UCUPaintレイヤーのカスタムプロパティとして保存
            setattr(layer, key, value)
            return True
        except Exception as e:
            print(f"❌ メタデータ設定エラー: {str(e)}")
            return False

    def get_layer_metadata(self, layer_index: int, key: str, default=None):
        """UCUPaintレイヤーからメタデータを取得

        Args:
            layer_index: レイヤーインデックス
            key: メタデータのキー
            default: デフォルト値

        Returns:
            メタデータの値、存在しない場合はdefault
        """
        self._ensure_yp()

        if not (0 <= layer_index < len(self._yp.layers)):
            print(f"⚠️ 無効なレイヤーインデックス: {layer_index}")
            return default

        layer = self._yp.layers[layer_index]
        return getattr(layer, key, default)

    def find_layer_by_metadata(self, key: str, value) -> int:
        """メタデータからレイヤーを検索

        Args:
            key: 検索するメタデータのキー
            value: 検索する値

        Returns:
            int: 見つかったレイヤーのインデックス、見つからない場合は-1
        """
        self._ensure_yp()

        for i, layer in enumerate(self._yp.layers):
            if getattr(layer, key, None) == value:
                return i
        return -1

# グローバルインスタンス
_ucupaint_importer = None

def get_ucupaint_importer() -> UcupaintImporter:
    """ucupaintインポーターのシングルトンインスタンスを取得"""
    global _ucupaint_importer
    if _ucupaint_importer is None:
        _ucupaint_importer = UcupaintImporter()
    return _ucupaint_importer
