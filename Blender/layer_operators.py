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
レイヤー操作関連のオペレーターを統合するメインモジュール

このファイルは分割された各モジュールからクラスをインポートして統合します：
- layer_operations.py: 基本レイヤー操作
- ucupaint_operations.py: ucupaintグループ操作
- utils_debug.py: ユーティリティとデバッグ機能
"""

# 分割されたモジュールからクラスをインポート
from .layer_operations import layer_operation_classes
from .ucupaint_operations import ucupaint_operation_classes  
from .utils_debug import utils_debug_classes

# 全オペレータークラスを統合
layer_operator_classes = (
    layer_operation_classes + 
    ucupaint_operation_classes + 
    utils_debug_classes
)