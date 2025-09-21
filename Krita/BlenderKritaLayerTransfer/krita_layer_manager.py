#!/usr/bin/env python
# -*- coding: utf-8 -*-

from krita import *
import logging
from typing import Any, List, Dict, Optional
import base64

logger = logging.getLogger(__name__)


class KritaLayerManager:
    """Kritaのレイヤー操作を管理するクラス"""
    
    def __init__(self):
        self.krita_instance = Krita.instance()
        
    def get_active_document(self):
        """アクティブなドキュメントを取得"""
        return self.krita_instance.activeDocument()
    
    def get_layers(self) -> List[Dict[str, Any]]:
        """全レイヤーのリストを取得"""
        doc = self.get_active_document()
        if not doc:
            return []
        
        layers = []
        root_node = doc.rootNode()
        self._collect_layers(root_node, layers)
        return layers
    
    def _collect_layers(self, node, layers, depth=0):
        """ノードを再帰的に収集してレイヤー情報を作成"""
        children = node.childNodes()
        # Kritaのレイヤーは上から下の順序で表示されるため、逆順で処理
        for child in reversed(children):
            if child.type() in ['paintlayer', 'grouplayer', 'filelayer', 'vectorlayer']:
                bounds = child.bounds()
                layer_info = {
                    'id': child.uniqueId(),
                    'name': child.name(),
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
                
                # グループレイヤーの場合は子レイヤーも収集
                if child.type() == 'grouplayer':
                    self._collect_layers(child, layers, depth + 1)
    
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
            if child.uniqueId() == layer_id:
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
            'id': layer.uniqueId(),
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
        
        return layer.uniqueId()
    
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
        layer = self.get_layer_by_id(layer_id)
        if not layer:
            return ""
        
        try:
            # レイヤーのピクセルデータを取得
            bounds = layer.bounds()
            if bounds.isEmpty():
                return ""
            
            pixel_data = layer.pixelData(bounds.x(), bounds.y(), bounds.width(), bounds.height())
            if not pixel_data:
                return ""
            
            # base64エンコード
            encoded_data = base64.b64encode(pixel_data).decode('utf-8')
            return encoded_data
            
        except Exception as e:
            logger.error(f"Failed to get layer image: {e}")
            return ""
    
    def set_layer_image(self, layer_id: str, image_data: str) -> bool:
        """レイヤーに画像データを設定（base64）"""
        layer = self.get_layer_by_id(layer_id)
        if not layer:
            return False
        
        try:
            # base64デコード
            pixel_data = base64.b64decode(image_data)
            
            # レイヤーにピクセルデータを設定
            bounds = layer.bounds()
            if bounds.isEmpty():
                # デフォルトサイズを使用
                bounds = layer.parentNode().bounds() if layer.parentNode() else None
                if not bounds or bounds.isEmpty():
                    return False
            
            layer.setPixelData(pixel_data, bounds.x(), bounds.y(), bounds.width(), bounds.height())
            return True
            
        except Exception as e:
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