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
from typing import TYPE_CHECKING, Any, Optional, Literal
from dataclasses import dataclass, field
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


@dataclass
class LayerOptions:
    """レイヤー作成共通オプション"""

    width: int | None = None
    height: int | None = None
    uv_map: str | None = None
    interpolation: str | None = None
    texcoord_type: str | None = None
    channel_idx: str | None = None
    normal_blend_type: str | None = None
    add_mask: bool | None = None
    mask_type: str | None = None
    hdr: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        """Noneでないフィールドのみ辞書化"""
        return {k: v for k, v in self.__dict__.items() if v is not None}


class UcupaintApi:
    """ucupaintアドオンのインポートと機能提供"""

    def __init__(self):
        self._cached_modules = {}
        self._yp_node = None
        self._yp = None
        try:
            self._init_modules()
        except Exception as e:
            print(f"⚠️ UCUPaintモジュール初期化エラー: {e}")

    @staticmethod
    def _get_default_uv_map() -> str | None:
        """アクティブオブジェクトの最初のUVマップを取得"""
        obj = bpy.context.object
        if obj and obj.data and hasattr(obj.data, "uv_layers") and obj.data.uv_layers:
            return obj.data.uv_layers[0].name
        return None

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

        if not hasattr(self._yp_node.node_tree, "yp"):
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
            if node.type == "GROUP" and hasattr(node.node_tree, "yp"):
                return node
        return None

    def add_layer_from_file(
        self,
        name: str,
        filepath: str,
        blend_mode: str = "MIX",
        relative: bool = False,
        options: LayerOptions | None = None,
    ) -> int:
        """ファイルからレイヤー追加

        Args:
            name: レイヤー名
            filepath: 画像ファイルパス
            blend_mode: ブレンドモード
            relative: 相対パス使用
            options: width, height, uv_map等の追加オプション
        """
        self._ensure_yp()

        if not os.path.exists(filepath):
            raise ExternalAddonError(f"ファイルが見つかりません: {filepath}")

        directory = os.path.dirname(filepath)
        filename = os.path.basename(filepath)

        operator_params = {"relative": relative}
        if options:
            operator_params.update(options.to_dict())

        result = bpy.ops.wm.y_open_image_to_layer(
            directory=directory,
            files=[{"name": filename}],
            blend_type=blend_mode,
            **operator_params,
        )

        if result != {"FINISHED"}:
            raise ExternalAddonError(f"画像レイヤー作成失敗: {result}")

        layer_index = self._yp.active_layer_index
        if name:
            layer = self._yp.layers[layer_index]
            layer.name = name

        return layer_index

    def add_layer_from_image(
        self,
        name: str,
        image: bpy.types.Image,
        blend_mode: str = "MIX",
        options: LayerOptions | None = None,
    ) -> int:
        """Blender画像からレイヤー追加（y_open_available_data_to_layer使用）

        Args:
            name: レイヤー名
            image: Blender画像オブジェクト
            blend_mode: ブレンドモード
            options: interpolation, texcoord_type, uv_map等の追加オプション
        """
        self._ensure_yp()

        # 画像が存在しない場合はエラー
        if image.name not in bpy.data.images:
            raise ExternalAddonError(f"画像が見つかりません: {image.name}")

        operator_params = {
            "type": "IMAGE",
            "image_name": image.name,
            "blend_type": blend_mode,
            "channel_idx": "-1",  # デフォルトチャンネル
        }

        # オプションパラメータを追加
        if options:
            if options.interpolation:
                operator_params["interpolation"] = options.interpolation
            if options.texcoord_type:
                operator_params["texcoord_type"] = options.texcoord_type
            if options.uv_map:
                operator_params["uv_map"] = options.uv_map
            if options.channel_idx:
                operator_params["channel_idx"] = options.channel_idx

        # UVマップ自動設定
        if "uv_map" not in operator_params:
            uv_map = self._get_default_uv_map()
            if uv_map:
                operator_params["uv_map"] = uv_map

        # y_open_available_data_to_layer Operatorを実行
        result = bpy.ops.wm.y_open_available_data_to_layer(**operator_params)

        if result != {"FINISHED"}:
            raise ExternalAddonError(f"レイヤー作成失敗: {result}")

        # 作成されたレイヤーのインデックスを取得
        layer_index = self._yp.active_layer_index

        # レイヤー名を変更（画像名と異なる場合）
        if name and name != image.name:
            layer = self._yp.layers[layer_index]
            layer.name = name

        return layer_index

    def add_layer_solid(
        self,
        name: str,
        color: tuple[float, float, float],
        blend_mode: str = "MIX",
        options: LayerOptions | None = None,
    ) -> int:
        """単色レイヤー追加

        Args:
            name: レイヤー名
            color: RGBカラータプル
            blend_mode: ブレンドモード
            options: width, height, uv_map等の追加オプション
        """
        self._ensure_yp()

        operator_params = {
            "name": name,
            "type": "COLOR",
            "blend_type": blend_mode,
            "solid_color": color,
            "width": 1024,
            "height": 1024,
        }

        if options:
            operator_params.update(options.to_dict())

        result = bpy.ops.wm.y_new_layer(**operator_params)

        if result != {"FINISHED"}:
            raise ExternalAddonError(f"レイヤー作成失敗: {result}")

        return self._yp.active_layer_index

    def add_layer_empty(
        self,
        name: str,
        blend_mode: str = "MIX",
        width: int = 1024,
        height: int = 1024,
        options: LayerOptions | None = None,
    ) -> int:
        """空レイヤー追加

        Args:
            name: レイヤー名
            blend_mode: ブレンドモード
            width: 幅（デフォルト1024）
            height: 高さ（デフォルト1024）
            options: uv_map等の追加オプション
        """
        self._ensure_yp()

        operator_params = {
            "name": name,
            "type": "IMAGE",
            "blend_type": blend_mode,
            "width": width,
            "height": height,
        }

        if options:
            operator_params.update(options.to_dict())

        # UVマップ自動設定
        if "uv_map" not in operator_params:
            uv_map = self._get_default_uv_map()
            if uv_map:
                operator_params["uv_map"] = uv_map

        result = bpy.ops.wm.y_new_layer(**operator_params)

        if result != {"FINISHED"}:
            raise ExternalAddonError(f"レイヤー作成失敗: {result}")

        return self._yp.active_layer_index

    def add_layer_group(
        self,
        name: str,
        blend_mode: str = "MIX",
    ) -> int:
        """グループレイヤー追加

        Args:
            name: レイヤー名
            blend_mode: ブレンドモード
        """
        self._ensure_yp()

        operator_params = {
            "name": name,
            "type": "GROUP",
            "blend_type": blend_mode,
        }

        result = bpy.ops.wm.y_new_layer(**operator_params)

        if result != {"FINISHED"}:
            raise ExternalAddonError(f"グループレイヤー作成失敗: {result}")

        return self._yp.active_layer_index

    def reset_ucupaint_to_clean_state(self):
        """ucupaintを完全にクリーンな状態にリセット（Operator使用）

        Returns:
            dict: クリーンアップ結果
                - cleaned_count: 削除したレイヤー数
                - cleaned_images: 削除した画像名のリスト
                - errors: エラーメッセージのリスト
        """
        self._ensure_yp()

        try:
            layer_count = len(self._yp.layers)

            if layer_count == 0:
                print("✅ レイヤーなし - リセット不要")
                return

            print(f"🧹 UCUPaintクリーンアップ開始: {layer_count}個のレイヤーを削除")

            # 全レイヤーをOperatorで削除（後ろから削除）
            deleted_count = 0
            while len(self._yp.layers) > 0:
                # 最後のレイヤーをアクティブに
                self._yp.active_layer_index = len(self._yp.layers) - 1

                # レイヤー削除Operatorを実行
                try:
                    result = bpy.ops.wm.y_remove_layer()

                    if result == {"FINISHED"}:
                        deleted_count += 1
                        if deleted_count % 5 == 0:  # 進捗表示
                            print(f"  削除中... [{deleted_count}/{layer_count}]")
                    else:
                        break
                except Exception as e:
                    break

            print(f"✅ UCUPaintクリーンアップ完了: {deleted_count}個のレイヤーを削除")

            # 孤立したデータブロック（画像など）もクリーンアップして完全な初期状態に戻す
            try:
                bpy.ops.outliner.orphans_purge(do_recursive=True)
                print("🧽 Blender孤立データを削除")
            except Exception as purge_error:
                print(f"⚠️ 孤立データ削除に失敗: {purge_error}")

        except Exception as e:
            print(f"❌ UCUPaint完全リセットエラー: {str(e)}")
            import traceback

            traceback.print_exc()

    def get_active_layer_index(self):
        """現在のアクティブレイヤーインデックスを取得"""
        self._ensure_yp()
        return self._yp.active_layer_index

    def move_layer(
        self,
        direction: str = "UP",
        inout: str | None = None,
        layer_index: int | None = None,
    ) -> bool:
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
        if direction not in ["UP", "DOWN"]:
            raise ExternalAddonError(
                f"無効なdirection: {direction}。'UP'または'DOWN'を指定してください"
            )

        if inout is not None and inout not in ["IN", "OUT"]:
            raise ExternalAddonError(
                f"無効なinout: {inout}。None、'IN'、または'OUT'を指定してください"
            )

        # レイヤーインデックスの設定
        if layer_index is not None:
            if not (0 <= layer_index < len(self._yp.layers)):
                raise ExternalAddonError(f"無効なレイヤーインデックス: {layer_index}")
            self._yp.active_layer_index = layer_index

        current_index = self._yp.active_layer_index

        # 境界チェック（通常移動の場合のみ）
        if inout is None:
            if direction == "UP" and current_index <= 0:
                print(f"⚠️ レイヤーは既に最上位です")
                return False
            elif direction == "DOWN" and current_index >= len(self._yp.layers) - 1:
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

            if result == {"FINISHED"}:
                print(f"✅ レイヤー移動成功: {operation_desc}")
                return True
            else:
                print(f"❌ レイヤー移動失敗: {operation_desc} - {result}")
                return False

        except Exception as e:
            print(f"❌ レイヤー移動エラー: {operation_desc} - {str(e)}")
            raise ExternalAddonError(f"レイヤー移動エラー: {str(e)}")

# グローバルインスタンス
_ucupaint_importer = None


def get_ucupaint_importer() -> UcupaintApi:
    """ucupaintインポーターのシングルトンインスタンスを取得"""
    global _ucupaint_importer
    if _ucupaint_importer is None:
        _ucupaint_importer = UcupaintApi()
    return _ucupaint_importer
