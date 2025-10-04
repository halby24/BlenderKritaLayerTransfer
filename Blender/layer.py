from dataclasses import dataclass
from bpy.types import Context, Image

from layer_transfer import LayerNode, LayerType
from .ucupaint_api import UcupaintApi


@dataclass
class Layer:
    id: str
    name: str
    layer_type: LayerType
    depth: int


def flatten_layers(layers: list[LayerNode]) -> list[Layer]:
    """LayerNodeの階層構造を平坦化し、各階層で順序を反転してLayerに変換"""
    result: list[Layer] = []
    layer_id = 0

    def traverse(nodes: list[LayerNode], depth: int = 0):
        nonlocal layer_id
        # 現在の階層のノードを逆順で処理
        for node in reversed(nodes):
            # LayerNodeをLayerに変換
            layer = Layer(
                id=str(layer_id),
                name=node.name,
                layer_type=node.layer_type,
                depth=depth,
            )
            result.append(layer)
            layer_id += 1

            # 子要素があれば再帰的に処理
            if node.children:
                traverse(node.children, depth + 1)

    traverse(layers)
    return result


def create_layers(context: Context, layers: list[Layer]):
    """平坦化されたレイヤー構造から直接ucupaintのレイヤー構造を構築"""
    ucupaint_api = UcupaintApi()
    expected_depth = 0

    for layer in layers:
        layer_index = None

        if layer.layer_type == LayerType.GROUP:
            layer_index = _create_group_layer(ucupaint_api, layer.name)
            expected_depth += 1
        elif layer.layer_type == LayerType.PAINT:
            layer_index = _create_paint_layer(ucupaint_api, context, layer, layer.name)

        if layer.depth < expected_depth:
            ucupaint_api.move_layer(direction="UP", inout="OUT")


def _create_group_layer(ucupaint_api: UcupaintApi, layer_name: str):
    """Group Layerを作成（UCUPaint自然仕様使用）"""
    return ucupaint_api.add_layer(
        name=layer_name,
        layer_type="GROUP",
    )


def _create_paint_layer(
    ucupaint_api: UcupaintApi, context: Context, layer: Layer, layer_name: str
):
    """Paint Layerを作成（UCUPaint自然仕様使用）"""
    # 今のところ空のレイヤーを作成
    layer_index = ucupaint_api.add_layer(
        name=layer_name, layer_type="IMAGE", blend_mode="MIX"
    )

    if layer_index is None:
        raise RuntimeError(f"レイヤー '{layer_name}' の作成に失敗しました")

    return layer_index
