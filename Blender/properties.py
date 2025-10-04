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
プロパティグループとアドオン設定
"""

from bpy.props import (
    StringProperty,
    BoolProperty,
    EnumProperty,
    CollectionProperty,
    IntProperty,
    PointerProperty,
)
from bpy.types import PropertyGroup, AddonPreferences
import bpy


class ImageItem(PropertyGroup):
    """Imageポインタを保持するプロパティグループ"""

    id: StringProperty(
        name="ID",
        description="画像の識別子",
        default=""
    )

    image: PointerProperty(
        type=bpy.types.Image,
        name="Image",
        description="Blenderイメージデータ"
    )


class RpcProperties(PropertyGroup):
    """RPC接続管理用プロパティ"""

    host: StringProperty(
        name="Host", description="RPC server host", default="localhost"
    )

    port: IntProperty(
        name="Port",
        description="RPC server port",
        default=9001,
        min=1024,
        max=65535,
    )

    is_server_running: BoolProperty(
        name="Server Running",
        description="サーバーが起動中かどうか",
        default=False
    )

    # is_connected: BoolProperty(
    #     name="Is Connected", description="接続状態", default=False
    # )


# class ExternalLayerItem(PropertyGroup):
#     """Kritaレイヤー情報を保持するプロパティ"""

#     layer_id: StringProperty(name="Layer ID", default="")
#     layer_name: StringProperty(name="Layer Name", default="")
#     visible: BoolProperty(name="Visible", default=True)
#     opacity: IntProperty(name="Opacity", default=100, min=0, max=100)
#     width: IntProperty(name="Width", default=0)
#     height: IntProperty(name="Height", default=0)
#     blend_mode: StringProperty(name="Blend Mode", default="normal")

#     # 新しいフィールド
#     layer_type: StringProperty(name="Layer Type", default="paintlayer")
#     depth: IntProperty(name="Depth", default=0, min=0)
#     locked: BoolProperty(name="Locked", default=False)
#     pinned: BoolProperty(name="Pinned", default=False)
#     x: IntProperty(name="X Position", default=0)
#     y: IntProperty(name="Y Position", default=0)
#     color_label: IntProperty(name="Color Label", default=0, min=0, max=255)
#     position_in_parent: IntProperty(name="Position in Parent", default=0)
#     has_mask: BoolProperty(name="Has Mask", default=False)


class AddonProperties(PropertyGroup):
    """プロパティグループ：アドオンの設定を保持"""

    # RPC接続設定
    rpc: PointerProperty(type=RpcProperties)

    # 画像保存ディレクトリ設定
    image_directory: StringProperty(
        name="Image Directory",
        description="Kritaから画像を書き出すディレクトリパス",
        default="",
        subtype="DIR_PATH",
    )

    # イメージコレクション
    images: CollectionProperty(
        type=ImageItem,
        name="Image Collection",
        description="保持しているBlenderイメージのコレクション"
    )


    # Kritaレイヤー一覧
    # krita_layers: CollectionProperty(type=ExternalLayerItem)
    # selected_layer_index: IntProperty(default=-1)

    # UIモード切り替え
    # mode: EnumProperty(
    #     name="Mode",
    #     description="UIモードの選択",
    #     items=[
    #         ("SIMPLE", "Simple Mode", "シンプルモード"),
    #         ("UCUPAINT", "Ucupaint Mode", "Ucupaintモード"),
    #     ],
    #     default="SIMPLE",
    # )

    # アクティブグループ管理
    # active_group_id: StringProperty(
    #     name="Active Group ID",
    #     description="最後にインポートしたアクティブグループのレイヤーID",
    #     default="",
    # )

    # active_group_name: StringProperty(
    #     name="Active Group Name",
    #     description="最後にインポートしたアクティブグループ名",
    #     default="",
    # )

    # 自動クリーンアップ設定
    # auto_cleanup_on_group_change: BoolProperty(
    #     name="Auto Cleanup on Group Change",
    #     description="グループ切り替え時に既存のucupaintレイヤーを自動クリーンアップ",
    #     default=True,
    # )


# 登録用のクラスリスト
property_classes = [
    ImageItem,
    RpcProperties,
    AddonProperties,
]
