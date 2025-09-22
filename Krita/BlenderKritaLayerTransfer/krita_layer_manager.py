#!/usr/bin/env python
# -*- coding: utf-8 -*-

from krita import *
import logging
from typing import Any, List, Dict, Optional
import base64

logger = logging.getLogger(__name__)


class KritaLayerManager:
    """Kritaのレイヤー操作を管理するクラス"""

    def __init__(self, log_callback=None):
        self.krita_instance = Krita.instance()
        self.log_callback = log_callback

    def _log(self, message):
        """ログメッセージを出力"""
        if self.log_callback:
            self.log_callback(message)
        logger.info(message)

    def get_active_document(self):
        """アクティブなドキュメントを取得"""
        return self.krita_instance.activeDocument()

    def get_layers(self) -> List[Dict[str, Any]]:
        """全レイヤーのリストを取得"""
        self._log("get_layers called")
        doc = self.get_active_document()
        if not doc:
            self._log("No active document found")
            return []

        layers = []
        root_node = doc.rootNode()
        self._log(f"Root node found: {root_node.name() if root_node else 'None'}")
        self._collect_layers(root_node, layers)
        self._log(f"Collected {len(layers)} paint layers")
        for layer in layers:
            self._log(f"  - {layer['name']} (ID: {layer['id']})")
        return layers

    def _collect_layers(self, node, layers, depth=0, parent_path=""):
        """ノードを再帰的に収集してレイヤー情報を作成"""
        children = node.childNodes()
        self._log(f"  Checking node: {node.name()}, has {len(children)} children")
        
        for child in children:
            child_type = child.type()
            self._log(f"    Found child: {child.name()} (type: {child_type})")
            
            if child_type == 'paintlayer':  # ペイントレイヤーのみ
                bounds = child.bounds()
                # パス作成（グループレイヤーとの区切りはスラッシュ）
                layer_name = parent_path + ("/" if parent_path else "") + child.name()

                layer_info = {
                    'id': child.uniqueId().toString(),
                    'name': layer_name,  # フラット化された名前
                    'visible': child.visible(),
                    'opacity': child.opacity(),
                    'type': child.type(),
                    'blend_mode': child.blendingMode(),
                    'x': bounds.x(),
                    'y': bounds.y(),
                    'width': bounds.width(),
                    'height': bounds.height(),
                    'depth': depth,
                    'locked': child.locked(),
                    'pinned': child.pinToTimeline() if hasattr(child, 'pinToTimeline') else False
                }
                layers.append(layer_info)
                self._log(f"    Added paint layer: {layer_name} (ID: {child.uniqueId().toString()})")
            elif child_type == 'grouplayer':
                # グループレイヤーの場合は子レイヤーを再帰的に収集
                group_path = parent_path + ("/" if parent_path else "") + child.name()
                self._log(f"    Entering group: {child.name()}")
                self._collect_layers(child, layers, depth + 1, group_path)

    def get_layer_by_id(self, layer_id: str):
        """IDでレイヤーを取得"""
        doc = self.get_active_document()
        if not doc:
            return None

        root_node = doc.rootNode()
        return self._find_layer_by_id(root_node, layer_id)

    def _find_layer_by_id(self, node, layer_id: str):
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

    def get_layer_info(self, layer_id: str) -> Dict[str, Any]:
        """特定レイヤーの詳細情報を取得"""
        layer = self.get_layer_by_id(layer_id)
        if not layer:
            return {}

        bounds = layer.bounds()
        return {
            'id': layer.uniqueId().toString(),
            'name': layer.name(),
            'visible': layer.visible(),
            'opacity': layer.opacity(),
            'type': layer.type(),
            'blend_mode': layer.blendingMode(),
            'x': bounds.x(),
            'y': bounds.y(),
            'width': bounds.width(),
            'height': bounds.height(),
            'locked': layer.locked(),
            'has_mask': layer.hasKeyframeAtTime(0) if hasattr(layer, 'hasKeyframeAtTime') else False,
            'color_label': layer.colorLabel() if hasattr(layer, 'colorLabel') else 0,
            'position_in_parent': layer.index() if hasattr(layer, 'index') else 0
        }

    def set_layer_visible(self, layer_id: str, visible: bool) -> bool:
        """レイヤーの表示/非表示を設定"""
        layer = self.get_layer_by_id(layer_id)
        if not layer:
            return False

        layer.setVisible(visible)
        return True

    def set_layer_opacity(self, layer_id: str, opacity: int) -> bool:
        """レイヤーの不透明度を設定（0-255）"""
        layer = self.get_layer_by_id(layer_id)
        if not layer:
            return False

        # 0-100の値を0-255に変換
        if opacity <= 100:
            opacity = int(opacity * 255 / 100)

        layer.setOpacity(opacity)
        return True

    def create_layer(self, name: str, layer_type: str = "paintlayer") -> str:
        """新しいレイヤーを作成"""
        doc = self.get_active_document()
        if not doc:
            return ""

        # レイヤーを作成
        layer = doc.createNode(name, layer_type)
        if not layer:
            return ""

        # ルートノードに追加
        root_node = doc.rootNode()
        root_node.addChildNode(layer, None)

        return layer.uniqueId().toString()

    def delete_layer(self, layer_id: str) -> bool:
        """レイヤーを削除"""
        layer = self.get_layer_by_id(layer_id)
        if not layer:
            return False

        parent = layer.parentNode()
        if not parent:
            return False

        return parent.removeChildNode(layer)

    def rename_layer(self, layer_id: str, new_name: str) -> bool:
        """レイヤーの名前を変更"""
        layer = self.get_layer_by_id(layer_id)
        if not layer:
            return False

        layer.setName(new_name)
        return True

    def move_layer(self, layer_id: str, target_index: int) -> bool:
        """レイヤーの順序を変更"""
        layer = self.get_layer_by_id(layer_id)
        if not layer:
            return False

        parent = layer.parentNode()
        if not parent:
            return False

        # レイヤーを一度削除して指定位置に挿入
        parent.removeChildNode(layer)

        # インデックス調整（Kritaは下から上へのインデックス）
        children = parent.childNodes()
        if target_index >= len(children):
            parent.addChildNode(layer, None)  # 最上位に追加
        else:
            above_layer = children[target_index] if target_index < len(children) else None
            parent.addChildNode(layer, above_layer)

        return True

    def get_layer_image(self, layer_id: str) -> str:
        """レイヤーの画像データをbase64で取得"""
        self._log(f"get_layer_image called with layer_id: {layer_id}")
        
        layer = self.get_layer_by_id(layer_id)
        if not layer:
            error_msg = f"Layer not found for ID: {layer_id}"
            self._log(f"ERROR: {error_msg}")
            raise ValueError(f"Layer not found: {layer_id}")

        try:
            # レイヤーのピクセルデータを取得
            bounds = layer.bounds()
            self._log(f"Layer bounds for {layer_id}: x={bounds.x()}, y={bounds.y()}, w={bounds.width()}, h={bounds.height()}")
            
            if bounds.isEmpty():
                error_msg = f"Layer has empty bounds: {layer_id}"
                self._log(f"ERROR: {error_msg}")
                raise ValueError(f"Layer has no bounds: {layer_id}")

            pixel_data = layer.pixelData(bounds.x(), bounds.y(), bounds.width(), bounds.height())
            if not pixel_data:
                error_msg = f"Failed to get pixel data from layer: {layer_id}"
                self._log(f"ERROR: {error_msg}")
                raise ValueError(f"Failed to get pixel data from layer: {layer_id}")

            # base64エンコード
            encoded_data = base64.b64encode(pixel_data).decode('utf-8')
            self._log(f"Successfully encoded layer image for {layer_id}, size: {len(encoded_data)} bytes")
            return encoded_data

        except Exception as e:
            self._log(f"ERROR: Failed to get layer image for {layer_id}: {e}")
            raise

    def set_layer_image(self, layer_id: str, image_data: str) -> bool:
        """レイヤーに画像データを設定（base64）"""
        self._log(f"set_layer_image called with layer_id: {layer_id}")
        
        layer = self.get_layer_by_id(layer_id)
        if not layer:
            self._log(f"ERROR: Layer not found for ID: {layer_id}")
            return False

        try:
            # base64デコード
            pixel_data = base64.b64decode(image_data)
            self._log(f"Decoded image data: {len(pixel_data)} bytes")

            # レイヤーにピクセルデータを設定
            bounds = layer.bounds()
            if bounds.isEmpty():
                # デフォルトサイズを使用
                bounds = layer.parentNode().bounds() if layer.parentNode() else None
                if not bounds or bounds.isEmpty():
                    self._log(f"ERROR: No valid bounds found for layer: {layer_id}")
                    return False

            layer.setPixelData(pixel_data, bounds.x(), bounds.y(), bounds.width(), bounds.height())
            
            # ビューポート表示を更新
            doc = self.get_active_document()
            if doc:
                doc.refreshProjection()
                self._log(f"Refreshed document projection after setting layer image")
                
                # Kritaアプリケーション全体の表示を更新
                self.krita_instance.action('view_refresh').trigger()
                self._log(f"Triggered view refresh")
            
            self._log(f"Successfully set layer image for {layer_id}")
            return True

        except Exception as e:
            self._log(f"ERROR: Failed to set layer image for {layer_id}: {e}")
            logger.error(f"Failed to set layer image: {e}")
            return False

    def get_document_info(self) -> Dict[str, Any]:
        """現在のドキュメント情報を取得"""
        doc = self.get_active_document()
        if not doc:
            return {}

        return {
            'name': doc.name(),
            'file_name': doc.fileName(),
            'width': doc.width(),
            'height': doc.height(),
            'resolution': doc.resolution(),
            'color_model': doc.colorModel(),
            'color_depth': doc.colorDepth(),
            'color_profile': doc.colorProfile(),
            'layer_count': len(self.get_layers()),
            'modified': doc.modified()
        }

    def save_document(self, file_path: Optional[str] = None) -> bool:
        """ドキュメントを保存"""
        doc = self.get_active_document()
        if not doc:
            return False

        try:
            if file_path:
                return doc.saveAs(file_path)
            else:
                return doc.save()
        except Exception as e:
            logger.error(f"Failed to save document: {e}")
            return False

    def export_document(self, file_path: str, format_type: str = "png") -> bool:
        """ドキュメントをエクスポート"""
        doc = self.get_active_document()
        if not doc:
            return False

        try:
            # エクスポート情報を設定
            info_object = InfoObject()
            info_object.setProperty("compressionLevel", 9)  # PNG圧縮レベル
            info_object.setProperty("forceSRGB", False)

            return doc.exportImage(file_path, info_object)
        except Exception as e:
            logger.error(f"Failed to export document: {e}")
            return False
