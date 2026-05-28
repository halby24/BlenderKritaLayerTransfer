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

import sys
import os
from pathlib import Path
from typing import Any

# .venv内のパッケージをパスに追加
venv_site_packages_dir = Path(os.path.dirname(__file__)) / ".venv" / "Lib" / "site-packages"
modules_dir = Path(os.path.dirname(__file__)) / "modules"
if venv_site_packages_dir.exists() and str(venv_site_packages_dir) not in sys.path:
    sys.path.insert(0, str(venv_site_packages_dir))
    sys.path.insert(0, str(modules_dir))

import bpy
from .ui_panels import ui_classes
from .properties import property_classes, AddonProperties
from .operators import operator_classes
bl_info: dict[str, Any] = {
    "name": "Blender Layer Transfer",
    "author": "HALBY",
    "version": (1, 0, 0),
    "blender": (4, 5, 0),
    "location": "View3D > Sidebar > Layer Transfer",
    "description": "Transfer layers between Blender and Painter",
    "warning": "",
    "doc_url": "",
    "category": "Import-Export",
}

# 登録用のクラスリスト
classes = property_classes + ui_classes + operator_classes


def register():
    """アドオンを登録"""
    for cls in classes:
        bpy.utils.register_class(cls)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    # プロパティグループをシーンに追加
    bpy.types.Scene.layer_transfer_props = bpy.props.PointerProperty(
        type=AddonProperties
    )

    print("Blender Layer Transfer: アドオンが有効化されました")


def unregister():
    """アドオンの登録を解除"""
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

    # プロパティグループを削除
    del bpy.types.Scene.layer_transfer_props

    print("Blender Layer Transfer: アドオンが無効化されました")


if __name__ == "__main__":
    register()
