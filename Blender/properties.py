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

class AddonProperties(PropertyGroup):
    """プロパティグループ：アドオンの設定を保持"""

    # RPC接続設定
    rpc: PointerProperty(type=RpcProperties)

    # 画像保存ディレクトリ設定
    image_directory: StringProperty(
        name="Image Directory",
        description="Painterから画像を書き出すディレクトリパス",
        default="",
        subtype="DIR_PATH",
    )

    # イメージコレクション
    images: CollectionProperty(
        type=ImageItem,
        name="Image Collection",
        description="保持しているBlenderイメージのコレクション"
    )


# 登録用のクラスリスト
property_classes: list[type] = [
    ImageItem,
    RpcProperties,
    AddonProperties,
]
