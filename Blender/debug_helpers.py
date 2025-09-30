"""
デバッグ用ヘルパー関数群
汎用的な木構造データの可視化とデバッグ支援機能を提供
"""

import json
import sys
from typing import Dict, Any, List, Union, Optional, Callable

def writeln(s: str) -> None:
    print(s)
    # sys.stdout.buffer.write(s.encode('cp932'))
    # sys.stdout.buffer.write("\n".encode('cp932'))
    # sys.stdout.buffer.flush()

def print_tree_structure(
    data: Union[Dict, List, Any],
    title: str = "Tree Structure",
    max_depth: int = 10,
    show_types: bool = True,
    show_values: bool = True,
    max_value_length: int = 50,
    indent_char: str = "  ",
    custom_formatter: Optional[Callable[[Any], str]] = None
) -> None:
    """
    辞書やリストなどの階層構造データを見やすい木構造形式で出力する

    Args:
        data: 出力対象のデータ (dict, list, その他)
        title: 出力のタイトル
        max_depth: 最大表示深度
        show_types: 型情報を表示するか
        show_values: 値を表示するか
        max_value_length: 値の最大表示長
        indent_char: インデント文字
        custom_formatter: カスタムフォーマット関数
    """
    print(f"\n=== {title} ===")
    _print_tree_recursive(
        data, 0, max_depth, show_types, show_values,
        max_value_length, indent_char, custom_formatter
    )
    print("=" * (len(title) + 8))


def _print_tree_recursive(
    data: Any,
    current_depth: int,
    max_depth: int,
    show_types: bool,
    show_values: bool,
    max_value_length: int,
    indent_char: str,
    custom_formatter: Optional[Callable[[Any], str]]
) -> None:
    """内部的な再帰処理関数"""
    if current_depth > max_depth:
        print(f"{indent_char * current_depth}... (max depth reached)")
        return

    indent = indent_char * current_depth

    # カスタムフォーマッターが指定されている場合
    if custom_formatter:
        try:
            formatted = custom_formatter(data)
            print(f"{indent}{formatted}")
            return
        except:
            pass  # カスタムフォーマッターが失敗した場合は通常処理を続行

    # 辞書の場合
    if isinstance(data, dict):
        type_info = f" ({type(data).__name__})" if show_types else ""
        print(f"{indent}Dict{type_info} [{len(data)} items]:")

        for key, value in data.items():
            key_str = _format_value(key, max_value_length)
            value_preview = ""

            if show_values and not isinstance(value, (dict, list)):
                value_str = _format_value(value, max_value_length)
                value_preview = f" = {value_str}"

            type_info = f" ({type(value).__name__})" if show_types else ""
            print(f"{indent}{indent_char}{key_str}{type_info}{value_preview}")

            # 再帰的に子要素を処理
            if isinstance(value, (dict, list)):
                _print_tree_recursive(
                    value, current_depth + 2, max_depth, show_types,
                    show_values, max_value_length, indent_char, custom_formatter
                )

    # リストの場合
    elif isinstance(data, list):
        type_info = f" ({type(data).__name__})" if show_types else ""
        print(f"{indent}List{type_info} [{len(data)} items]:")

        for i, item in enumerate(data):
            item_preview = ""

            if show_values and not isinstance(item, (dict, list)):
                item_str = _format_value(item, max_value_length)
                item_preview = f" = {item_str}"

            type_info = f" ({type(item).__name__})" if show_types else ""
            print(f"{indent}{indent_char}[{i}]{type_info}{item_preview}")

            # 再帰的に子要素を処理
            if isinstance(item, (dict, list)):
                _print_tree_recursive(
                    item, current_depth + 2, max_depth, show_types,
                    show_values, max_value_length, indent_char, custom_formatter
                )

    # その他のオブジェクトの場合
    else:
        type_info = f" ({type(data).__name__})" if show_types else ""
        value_str = _format_value(data, max_value_length) if show_values else ""
        print(f"{indent}Value{type_info}: {value_str}")


def _format_value(value: Any, max_length: int) -> str:
    """値を文字列にフォーマットして長さ制限を適用"""
    try:
        if value is None:
            return "None"
        elif isinstance(value, str):
            formatted = repr(value)
        else:
            formatted = str(value)

        if len(formatted) > max_length:
            return formatted[:max_length-3] + "..."
        return formatted
    except:
        return f"<{type(value).__name__}>"


def print_dict_summary(data: Dict[str, Any], title: str = "Dictionary Summary") -> None:
    """
    辞書の概要情報を表示（キーの一覧、型情報、サイズなど）

    Args:
        data: 分析対象の辞書
        title: 出力のタイトル
    """
    print(f"\n=== {title} ===")
    print(f"Total keys: {len(data)}")
    print(f"Keys: {list(data.keys())}")

    print("\nKey types:")
    for key, value in data.items():
        print(f"  {key}: {type(value).__name__}")

    print("\nNested structures:")
    for key, value in data.items():
        if isinstance(value, dict):
            print(f"  {key}: Dict with {len(value)} keys")
        elif isinstance(value, list):
            print(f"  {key}: List with {len(value)} items")
    print("=" * (len(title) + 8))


def find_in_tree(
    data: Union[Dict, List, Any],
    search_key: str = None,
    search_value: Any = None,
    case_sensitive: bool = True
) -> List[str]:
    """
    木構造内で指定されたキーや値を検索し、パスを返す

    Args:
        data: 検索対象のデータ
        search_key: 検索するキー名
        search_value: 検索する値
        case_sensitive: 大文字小文字を区別するか

    Returns:
        見つかった要素のパスのリスト
    """
    results = []
    _find_recursive(data, search_key, search_value, case_sensitive, results, "")
    return results


def _find_recursive(
    data: Any,
    search_key: str,
    search_value: Any,
    case_sensitive: bool,
    results: List[str],
    current_path: str
) -> None:
    """検索の再帰処理"""
    if isinstance(data, dict):
        for key, value in data.items():
            new_path = f"{current_path}.{key}" if current_path else key

            # キー名での検索
            if search_key is not None:
                key_match = (key == search_key) if case_sensitive else (key.lower() == search_key.lower())
                if key_match:
                    results.append(new_path)

            # 値での検索
            if search_value is not None and value == search_value:
                results.append(new_path)

            # 再帰的に検索
            _find_recursive(value, search_key, search_value, case_sensitive, results, new_path)

    elif isinstance(data, list):
        for i, item in enumerate(data):
            new_path = f"{current_path}[{i}]" if current_path else f"[{i}]"

            # 値での検索
            if search_value is not None and item == search_value:
                results.append(new_path)

            # 再帰的に検索
            _find_recursive(item, search_key, search_value, case_sensitive, results, new_path)


def export_tree_to_json(data: Any, filepath: str, indent: int = 2) -> None:
    """
    木構造データをJSONファイルとして出力

    Args:
        data: 出力するデータ
        filepath: 出力先ファイルパス
        indent: JSONのインデント
    """
    try:
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=indent, default=str)
        print(f"Data exported to: {filepath}")
    except Exception as e:
        print(f"Export failed: {e}")


def compare_tree_structures(data1: Any, data2: Any, title: str = "Structure Comparison") -> None:
    """
    2つの木構造を比較して差分を表示

    Args:
        data1: 比較対象1
        data2: 比較対象2
        title: 比較のタイトル
    """
    print(f"\n=== {title} ===")

    if type(data1) != type(data2):
        print(f"Type difference: {type(data1).__name__} vs {type(data2).__name__}")
        return

    if isinstance(data1, dict) and isinstance(data2, dict):
        keys1 = set(data1.keys())
        keys2 = set(data2.keys())

        only_in_1 = keys1 - keys2
        only_in_2 = keys2 - keys1
        common = keys1 & keys2

        if only_in_1:
            print(f"Keys only in first: {list(only_in_1)}")
        if only_in_2:
            print(f"Keys only in second: {list(only_in_2)}")

        print(f"Common keys: {len(common)}")

        for key in common:
            if data1[key] != data2[key]:
                print(f"Different values for '{key}':")
                print(f"  First:  {_format_value(data1[key], 100)}")
                print(f"  Second: {_format_value(data2[key], 100)}")

    elif isinstance(data1, list) and isinstance(data2, list):
        print(f"List lengths: {len(data1)} vs {len(data2)}")

        min_len = min(len(data1), len(data2))
        for i in range(min_len):
            if data1[i] != data2[i]:
                print(f"Different values at index {i}:")
                print(f"  First:  {_format_value(data1[i], 100)}")
                print(f"  Second: {_format_value(data2[i], 100)}")

    else:
        if data1 == data2:
            print("Values are identical")
        else:
            print(f"Values differ: {_format_value(data1, 100)} vs {_format_value(data2, 100)}")

    print("=" * (len(title) + 8))


# 使用例とテスト用のサンプルデータ
def _demo_usage():
    """使用例のデモンストレーション"""
    sample_data = {
        "project": {
            "name": "BlenderKritaLayerTransfer",
            "version": "1.0.0",
            "layers": [
                {"id": 1, "name": "Background", "type": "normal", "opacity": 255},
                {"id": 2, "name": "Group Layer", "type": "group", "children": [
                    {"id": 3, "name": "Sub Layer 1", "type": "normal"},
                    {"id": 4, "name": "Sub Layer 2", "type": "overlay"}
                ]},
                {"id": 5, "name": "Top Layer", "type": "normal", "visible": True}
            ],
            "settings": {
                "export_format": "png",
                "compression": 9,
                "metadata": {
                    "author": "User",
                    "created": "2025-09-29",
                    "tags": ["blender", "krita", "layers"]
                }
            }
        }
    }

    print("=== Debug Helpers Demo ===")

    # 基本的な木構造表示
    print_tree_structure(sample_data, "Sample Project Data")

    # 概要表示
    print_dict_summary(sample_data, "Project Data Summary")

    # 検索機能
    print("\n=== Search Results ===")
    results = find_in_tree(sample_data, search_key="name")
    print(f"Found 'name' keys at: {results}")

    results = find_in_tree(sample_data, search_value="normal")
    print(f"Found 'normal' values at: {results}")


if __name__ == "__main__":
    _demo_usage()
