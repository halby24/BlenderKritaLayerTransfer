from array import array
from dataclasses import dataclass
from genericpath import exists
from pathlib import Path
import bpy
from bpy.types import Context, Image

from .gen.layer_transfer import LayerNode, LayerType, BlendMode
from .ucupaint_api import UcupaintApi

# タイムアウト設定（秒）
TIMEOUT_FILE_IO = 10.0  # 画像読み込みタイムアウト
TIMEOUT_UCUPAINT_API = 30.0  # Ucupaint API呼び出しタイムアウト


class LayerSyncError(Exception):
    """レイヤー同期処理固有のエラー"""

    pass


def _check_ucupaint_enabled() -> bool:
    """Ucupaintアドオンが有効化されているか確認

    Returns:
        bool: 有効な場合True

    Raises:
        LayerSyncError: Ucupaintアドオンが無効の場合
    """
    try:
        # Ucupaintアドオンのインポートを試行
        from bl_ext.blender_org.ucupaint import common

        return True
    except ImportError:
        raise LayerSyncError(
            "Ucupaintアドオンが有効化されていません。アドオンを有効化してください。"
        )


@dataclass
class Layer:
    id: str  # 内部管理用ID（順序番号）
    original_id: str  # Painterレイヤー元ID（ファイル名と一致）
    name: str
    layer_type: LayerType
    depth: int
    opacity: float = 1.0
    blend_mode: BlendMode = BlendMode.NORMAL
    visible: bool = True


def flatten_layers(layers: list[LayerNode]) -> list[Layer]:
    """LayerNodeの階層構造を平坦化し、各階層で順序を反転してLayerに変換"""
    result: list[Layer] = []
    layer_id = 0

    def traverse(nodes: list[LayerNode], depth: int = 0):
        nonlocal layer_id
        # 現在の階層のノードを逆順で処理
        for node in nodes:
            # Leaf nodes:
            # LayerNodeをLayerに変換（プロパティを含む）
            layer = Layer(
                id=str(layer_id),
                original_id=node.id,  # Painterレイヤー元IDを保持
                name=node.name,
                layer_type=node.layer_type,
                depth=depth,
                opacity=node.opacity,
                blend_mode=node.blend_mode,
                visible=node.visible,
            )
            result.append(layer)
            layer_id += 1

            # 子要素があれば再帰的に処理
            if node.children:
                traverse(node.children, depth + 1)

    traverse(layers)

    # デバッグ出力
    for layer in result:
        indent = "  " * layer.depth
        print(
            f"{indent}{layer.name} (depth={layer.depth}, type={layer.layer_type.name})"
        )

    return result

def create_layers(context: Context, layers: list[Layer], directory: str) -> None:
    """平坦化されたレイヤー構造から直接ucupaintのレイヤー構造を構築

    Args:
        context: Blenderコンテキスト
        layers: 平坦化されたレイヤーリスト
        directory: 画像ファイルディレクトリパス

    Returns:
        None（すべて成功時）

    Raises:
        LayerSyncError: レイヤー作成失敗時（最初のエラーで即座にraise）
        FileNotFoundError: 画像ファイル不在時
        ValueError: 無効なファイルパス時
    """
    _check_ucupaint_enabled()

    ucupaint_api = UcupaintApi()

    # 既存のucupaintレイヤーを全削除してから同期を開始
    ucupaint_api.reset_ucupaint_to_clean_state()
    expected_depth = 0

    for layer in layers:
        if layer.layer_type == LayerType.GROUP:
            _create_group_layer(ucupaint_api, layer)
            expected_depth += 1
            print(f"✅ グループレイヤー '{layer.name}' 作成成功, blend_mode={layer.blend_mode.name}")
        elif layer.layer_type == LayerType.PAINT:
            _ = _create_paint_layer(ucupaint_api, context, layer, directory)
            print(f"✅ レイヤー '{layer.name}' 作成成功, blend_mode={layer.blend_mode.name}")

        if layer.depth < expected_depth:
            ucupaint_api.move_layer(direction="UP", inout="OUT")

def _load_image(filepath: str, layer_name: str) -> Image:
    image = bpy.data.images.load(filepath)
    image.name = layer_name
    _configure_image_settings(image)
    print(f"✅ 画像読み込み成功: '{layer_name}' <- {filepath} (Linear Rec.709, Straight Alpha)")
    return image

def _configure_image_settings(image: Image) -> None:
    image.colorspace_settings.name = "Linear Rec.709"
    image.alpha_mode = "STRAIGHT"

def _create_image_transparent(layer_name: str) -> Image:
    size = 16
    image = bpy.data.images.new(
        name=layer_name, width=size, height=size, alpha=True,
    )
    image.pixels = array("f", [0, 0, 0, 0] * size * size)
    image.update()
    print(f"🆕 透明画像生成: '{layer_name}'")
    return image

def _map_blend_mode(painter_blend_mode: BlendMode) -> str:
    """Painterブレンドモード → ucupaintブレンドモード変換"""
    # ブレンドモードマッピングテーブル
    blend_mode_map = {
        BlendMode.NORMAL: "MIX",
        BlendMode.MULTIPLY: "MULTIPLY",
        BlendMode.SCREEN: "SCREEN",
        BlendMode.OVERLAY: "OVERLAY",
        BlendMode.ADD: "ADD",
        BlendMode.SUBTRACT: "SUBTRACT",
        BlendMode.DARKEN: "DARKEN",
        BlendMode.LIGHTEN: "LIGHTEN",
        BlendMode.COLOR_DODGE: "COLOR_DODGE",
        BlendMode.COLOR_BURN: "COLOR_BURN",
        BlendMode.SOFT_LIGHT: "SOFT_LIGHT",
        BlendMode.HARD_LIGHT: "HARD_LIGHT",
        BlendMode.DIFFERENCE: "DIFFERENCE",
    }

    # マッピングテーブルから取得、サポート外は"MIX"にフォールバック
    ucupaint_mode = blend_mode_map.get(painter_blend_mode, "MIX")

    # サポート外のブレンドモード使用時は警告ログを出力
    if painter_blend_mode not in blend_mode_map:
        print(
            f"⚠️ サポート外のブレンドモード: {painter_blend_mode.name} → MIX にフォールバック"
        )

    return ucupaint_mode

def _create_group_layer(ucupaint_api: UcupaintApi, layer: Layer):
    """Group Layerを作成"""
    ucupaint_blend_mode = _map_blend_mode(layer.blend_mode)
    return ucupaint_api.add_layer_group(
        name=layer.name,
        blend_mode=ucupaint_blend_mode,
    )

def _create_paint_layer(
    ucupaint_api: UcupaintApi, context: Context, layer: Layer, directory: str
) -> int:
    """Paint Layerを作成（画像読み込み・プロパティ設定を含む）

    Args:
        ucupaint_api: Ucupaint API
        context: Blenderコンテキスト
        layer: レイヤー情報
        directory: 画像ファイルディレクトリパス

    Returns:
        レイヤーインデックス

    Raises:
        LayerSyncError: 画像読み込み/レイヤー作成失敗時
    """
    filepath = f"{directory}/{layer.original_id}.exr"

    if exists(filepath):
        image = _load_image(filepath, layer.name)
    else:
        image = _create_image_transparent(layer.name)

    # ブレンドモードを変換
    ucupaint_blend_mode = _map_blend_mode(layer.blend_mode)

    # ucupaintレイヤーを作成（Image Object、ブレンドモード、不透明度、可視性を設定）
    layer_index = ucupaint_api.add_layer_from_image(
        layer.name,
        image,
        blend_mode=ucupaint_blend_mode,
    )
    ucupaint_api.set_layer_opacity(layer.opacity, layer_index)

    return layer_index
