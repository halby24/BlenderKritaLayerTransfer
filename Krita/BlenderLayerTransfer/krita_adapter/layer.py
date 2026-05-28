#!/usr/bin/env python
# -*- coding: utf-8 -*-

from .doc import Doc
from krita import *
from PyKrita.krita import *
from typing import List, Optional, Callable
from ..gen.layer_transfer import LayerNode, LayerType, BlendMode, LayerMask


class LayerManager:
    """Kritaのレイヤー操作を管理するクラス"""

    def __init__(self, logger: Optional[Callable[[str], None]] = None):
        self.krita_instance = Krita.instance()
        self._logger: Callable[[str], None] = logger or print

    def _log(self, message: str):
        self._logger(message)

    def get_selected_layer(self) -> Node | None:
        doc = Doc.doc()
        if not doc:
            return None
        return doc.activeNode()

    def collect_layers(self, node: Node) -> list[LayerNode]:
        """ノードを再帰的に収集してLayerTree構造を作成"""
        layer_nodes = self._collect_layers_recursive(node)

        # 収集完了後にログ出力
        self._log("レイヤー構造:")
        for layer in layer_nodes:
            self._log_layer_tree(layer, indent=0)

        return layer_nodes

    def _collect_layers_recursive(self, node: Node) -> list[LayerNode]:
        """ノードを再帰的に収集する内部メソッド"""
        children = node.childNodes()

        layer_nodes: list[LayerNode] = []
        for child in children:
            child_type = child.type()
            if self._is_mask(child):
                continue

            # 子レイヤーを再帰的に収集
            child_layers: list[LayerNode] = []
            if child_type == "grouplayer":
                child_layers = self._collect_layers_recursive(child)

            layer_node = LayerNode(
                id=child.uniqueId().toString(),
                name=child.name(),
                layer_type=self._map_layer_type(child_type),
                visible=child.visible(),
                opacity=child.opacity() / 255.0,  # 0.0-1.0の範囲に正規化
                blend_mode=self._map_blend_mode(child.blendingMode()),
                children=child_layers,
                mask=self._get_layer_mask(child),
            )
            layer_nodes.append(layer_node)

        return layer_nodes

    def _log_layer_tree(self, layer: LayerNode, indent: int):
        """レイヤーツリーを視覚的にログ出力"""
        prefix = "  " * indent + ("└─ " if indent > 0 else "")
        layer_type_str = {
            LayerType.PAINT: "P",
            LayerType.GROUP: "G",
            LayerType.FILL: "F",
        }.get(layer.layer_type, "?")
        mask_str = "🎭" if layer.mask else ""
        self._log(f"{prefix}[{layer_type_str}] {layer.name} {mask_str}")
        for child in layer.children:
            self._log_layer_tree(child, indent + 1)

    def get_pixel_data(
        self,
        layer: Node,
    ) -> bytes | None:
        document_info = Doc.getColorInfo()

        bounds = layer.bounds()
        if bounds.isEmpty():
            return None

        pixel_data = layer.pixelData(
            0,
            0,
            document_info.width,
            document_info.height,
        )
        pixel_data_bytes = bytes(pixel_data)
        return pixel_data_bytes

    def set_pixel_data(
        self,
        layer: Node,
        pixel_data: bytes,
    ) -> bool:
        document_info = Doc.getColorInfo()

        bounds = layer.bounds()
        if bounds.isEmpty():
            return False

        layer.setPixelData(
            pixel_data,
            0,
            0,
            document_info.width,
            document_info.height,
        )
        return True

    def _map_layer_type(self, krita_type: str) -> LayerType:
        """KritaのレイヤータイプをProtobufのLayerTypeに変換"""
        mapping = {
            "paintlayer": LayerType.PAINT,
            "grouplayer": LayerType.GROUP,
            "filllayer": LayerType.FILL,
        }
        return mapping.get(krita_type, LayerType.UNSPECIFIED)

    def _map_blend_mode(self, krita_blend_mode: str) -> BlendMode:
        """Kritaのブレンドモードをprotobufの値にマッピング"""
        mapping = {
            "normal": BlendMode.NORMAL,
            "multiply": BlendMode.MULTIPLY,
            "screen": BlendMode.SCREEN,
            "overlay": BlendMode.OVERLAY,
            "soft_light": BlendMode.SOFT_LIGHT,
            "hard_light": BlendMode.HARD_LIGHT,
            "color_dodge": BlendMode.COLOR_DODGE,
            "color_burn": BlendMode.COLOR_BURN,
            "darken": BlendMode.DARKEN,
            "lighten": BlendMode.LIGHTEN,
            "add": BlendMode.ADD,
            "subtract": BlendMode.SUBTRACT,
            "difference": BlendMode.DIFFERENCE,
            "exclusion": BlendMode.EXCLUSION,
            "hue": BlendMode.HUE,
            "saturation": BlendMode.SATURATION,
            "color": BlendMode.COLOR,
            "luminosity": BlendMode.LUMINOSITY,
        }
        return mapping.get(krita_blend_mode.lower(), BlendMode.NORMAL)

    def _is_mask(self, layer: Node) -> bool:
        """レイヤーがマスクかどうかを判定"""
        mask_types = {
            "filtermask",
            "selectionmask",
            "transparencymask",
            "transformmask",
            "colorizemask",
        }
        return layer.type().lower() in mask_types

    def _get_layer_mask(self, layer: Node) -> Optional[LayerMask]:
        try:
            # レイヤーの子を走査してTransparencyMaskがあるかチェック
            children = layer.childNodes()
            for child in children:
                if child.type().lower() == "transparencymask":
                    return LayerMask(
                        id=child.uniqueId().toString(),
                        enabled=child.visible(),
                        linked=True,  # Kritaではデフォルトでリンク
                    )
        except AttributeError:
            pass
        return None

    def get_layer_by_id(self, layer_id: str):
        doc = Doc.doc()
        if not doc:
            return None

        root_node = doc.rootNode()
        return self._find_layer_by_id(root_node, layer_id)

    def _find_layer_by_id(self, node: Node, layer_id: str) -> Node | None:
        """ノードを再帰的に検索してIDに一致するレイヤーを見つける"""
        children = node.childNodes()
        for child in children:
            if child.uniqueId().toString() == layer_id:
                return child
            # 子ノードも検索
            found = self._find_layer_by_id(child, layer_id)
            if found:
                return found
        return None

    def collect_image_layers_and_masks(self, node: Node) -> List[Node]:
        """ノードを再帰的に探索してpaintlayerとtransparencymaskだけをピックアップ"""
        result: List[Node] = []
        children = node.childNodes()

        for child in children:
            child_type = child.type().lower()

            # paintlayerまたはtransparencymaskの場合は追加
            if child_type == "paintlayer" or child_type == "transparencymask":
                result.append(child)

            # グループレイヤーの場合は再帰的に探索
            if child_type == "grouplayer":
                result.extend(self.collect_image_layers_and_masks(child))

        return result
