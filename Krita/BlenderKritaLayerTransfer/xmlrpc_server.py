#!/usr/bin/env python
# -*- coding: utf-8 -*-

from xmlrpc.server import SimpleXMLRPCServer
from xmlrpc.server import SimpleXMLRPCRequestHandler
import logging
import sys
from typing import Any, List, Dict, Optional
import base64
import json

# ログ設定
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class RequestHandler(SimpleXMLRPCRequestHandler):
    """カスタムリクエストハンドラー"""
    rpc_paths = ('/RPC2',)
    
    def log_request(self, code='-', size='-'):
        """リクエストログをカスタマイズ"""
        logger.info(f"Request from {self.client_address[0]} - Code: {code}")


class KritaXMLRPCServer:
    """Krita用XMLRPCサーバー"""
    
    def __init__(self, host: str = 'localhost', port: int = 9001):
        """
        サーバーの初期化
        
        Args:
            host: ホスト名
            port: ポート番号
        """
        self.host = host
        self.port = port
        self.server = None
        
    def start(self):
        """サーバーを起動"""
        try:
            # サーバーインスタンスを作成
            self.server = SimpleXMLRPCServer(
                (self.host, self.port),
                requestHandler=RequestHandler,
                allow_none=True,
                logRequests=False
            )
            
            # introspection機能を有効化（デバッグ用）
            self.server.register_introspection_functions()
            
            # サーバーメソッドを登録
            self._register_functions()
            
            logger.info(f"XMLRPCサーバーを起動しました: {self.host}:{self.port}")
            print(f"サーバーが {self.host}:{self.port} で待機中...")
            
            # サーバーを実行
            self.server.serve_forever()
            
        except KeyboardInterrupt:
            logger.info("サーバーを停止中...")
            self.stop()
        except Exception as e:
            logger.error(f"サーバー起動エラー: {e}")
            raise
    
    def stop(self):
        """サーバーを停止"""
        if self.server:
            self.server.shutdown()
            logger.info("サーバーが停止しました")
    
    def _register_functions(self):
        """XMLRPCで公開する関数を登録"""
        # 基本的なメソッドを登録
        self.server.register_function(self.ping, 'ping')
        self.server.register_function(self.echo, 'echo')
        self.server.register_function(self.get_server_info, 'get_server_info')
        
        # レイヤー操作メソッド
        self.server.register_function(self.get_layers, 'get_layers')
        self.server.register_function(self.get_layer_info, 'get_layer_info')
        self.server.register_function(self.set_layer_visible, 'set_layer_visible')
        self.server.register_function(self.set_layer_opacity, 'set_layer_opacity')
        self.server.register_function(self.create_layer, 'create_layer')
        self.server.register_function(self.delete_layer, 'delete_layer')
        self.server.register_function(self.rename_layer, 'rename_layer')
        self.server.register_function(self.move_layer, 'move_layer')
        
        # 画像転送メソッド
        self.server.register_function(self.send_image_to_krita, 'send_image_to_krita')
        self.server.register_function(self.get_image_from_krita, 'get_image_from_krita')
        self.server.register_function(self.get_layer_image, 'get_layer_image')
        self.server.register_function(self.set_layer_image, 'set_layer_image')
        
        # ドキュメント操作メソッド
        self.server.register_function(self.get_document_info, 'get_document_info')
        self.server.register_function(self.save_document, 'save_document')
        self.server.register_function(self.export_document, 'export_document')
    
    # ========== 基本メソッド ==========
    
    def ping(self) -> str:
        """サーバーの生存確認"""
        logger.debug("ping called")
        return "pong"
    
    def echo(self, message: str) -> str:
        """メッセージをエコーバック"""
        logger.debug(f"echo called with: {message}")
        return f"Echo: {message}"
    
    def get_server_info(self) -> Dict[str, Any]:
        """サーバー情報を取得"""
        return {
            'host': self.host,
            'port': self.port,
            'python_version': sys.version,
            'server_type': 'KritaXMLRPCServer',
            'version': '1.0.0'
        }
    
    # ========== レイヤー操作メソッド ==========
    
    def get_layers(self) -> List[Dict[str, Any]]:
        """全レイヤーのリストを取得"""
        logger.info("get_layers called")
        # TODO: Kritaから実際のレイヤー情報を取得
        return [
            {"id": "layer_1", "name": "Background", "visible": True, "opacity": 100},
            {"id": "layer_2", "name": "Layer 1", "visible": True, "opacity": 75},
        ]
    
    def get_layer_info(self, layer_id: str) -> Dict[str, Any]:
        """特定レイヤーの詳細情報を取得"""
        logger.info(f"get_layer_info called for: {layer_id}")
        # TODO: Kritaから実際のレイヤー情報を取得
        return {
            "id": layer_id,
            "name": "Layer Name",
            "visible": True,
            "opacity": 100,
            "blend_mode": "normal",
            "width": 1920,
            "height": 1080,
            "x": 0,
            "y": 0
        }
    
    def set_layer_visible(self, layer_id: str, visible: bool) -> bool:
        """レイヤーの表示/非表示を設定"""
        logger.info(f"set_layer_visible: {layer_id} -> {visible}")
        # TODO: Kritaでレイヤーの表示状態を変更
        return True
    
    def set_layer_opacity(self, layer_id: str, opacity: int) -> bool:
        """レイヤーの不透明度を設定（0-100）"""
        logger.info(f"set_layer_opacity: {layer_id} -> {opacity}%")
        # TODO: Kritaでレイヤーの不透明度を変更
        return True
    
    def create_layer(self, name: str, layer_type: str = "paint") -> str:
        """新しいレイヤーを作成"""
        logger.info(f"create_layer: {name} (type: {layer_type})")
        # TODO: Kritaで新しいレイヤーを作成
        return f"layer_{name}"
    
    def delete_layer(self, layer_id: str) -> bool:
        """レイヤーを削除"""
        logger.info(f"delete_layer: {layer_id}")
        # TODO: Kritaでレイヤーを削除
        return True
    
    def rename_layer(self, layer_id: str, new_name: str) -> bool:
        """レイヤーの名前を変更"""
        logger.info(f"rename_layer: {layer_id} -> {new_name}")
        # TODO: Kritaでレイヤー名を変更
        return True
    
    def move_layer(self, layer_id: str, target_index: int) -> bool:
        """レイヤーの順序を変更"""
        logger.info(f"move_layer: {layer_id} to index {target_index}")
        # TODO: Kritaでレイヤーの順序を変更
        return True
    
    # ========== 画像転送メソッド ==========
    
    def send_image_to_krita(self, image_data: str, layer_id: Optional[str] = None) -> bool:
        """画像データをKritaに送信（base64エンコード）"""
        logger.info(f"send_image_to_krita: data_size={len(image_data)}, layer={layer_id}")
        try:
            # TODO: base64デコードしてKritaに画像を送信
            image_bytes = base64.b64decode(image_data)
            logger.info(f"Decoded image size: {len(image_bytes)} bytes")
            return True
        except Exception as e:
            logger.error(f"Failed to send image: {e}")
            return False
    
    def get_image_from_krita(self) -> str:
        """Kritaから現在の画像を取得（base64エンコード）"""
        logger.info("get_image_from_krita called")
        # TODO: Kritaから画像を取得してbase64エンコード
        # ダミーデータを返す
        dummy_data = b"dummy image data"
        return base64.b64encode(dummy_data).decode('utf-8')
    
    def get_layer_image(self, layer_id: str) -> str:
        """特定レイヤーの画像を取得（base64エンコード）"""
        logger.info(f"get_layer_image: {layer_id}")
        # TODO: Kritaから特定レイヤーの画像を取得
        dummy_data = b"layer image data"
        return base64.b64encode(dummy_data).decode('utf-8')
    
    def set_layer_image(self, layer_id: str, image_data: str) -> bool:
        """特定レイヤーに画像を設定（base64エンコード）"""
        logger.info(f"set_layer_image: {layer_id}, data_size={len(image_data)}")
        try:
            # TODO: base64デコードして特定レイヤーに画像を設定
            image_bytes = base64.b64decode(image_data)
            logger.info(f"Setting image to layer {layer_id}: {len(image_bytes)} bytes")
            return True
        except Exception as e:
            logger.error(f"Failed to set layer image: {e}")
            return False
    
    # ========== ドキュメント操作メソッド ==========
    
    def get_document_info(self) -> Dict[str, Any]:
        """現在のドキュメント情報を取得"""
        logger.info("get_document_info called")
        # TODO: Kritaから実際のドキュメント情報を取得
        return {
            "name": "Untitled",
            "width": 1920,
            "height": 1080,
            "resolution": 300,
            "color_model": "RGBA",
            "color_depth": "U8",
            "layer_count": 2
        }
    
    def save_document(self, file_path: Optional[str] = None) -> bool:
        """ドキュメントを保存"""
        logger.info(f"save_document: {file_path}")
        # TODO: Kritaでドキュメントを保存
        return True
    
    def export_document(self, file_path: str, format: str = "png") -> bool:
        """ドキュメントをエクスポート"""
        logger.info(f"export_document: {file_path} (format: {format})")
        # TODO: Kritaでドキュメントをエクスポート
        return True


def main():
    """メイン関数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Krita XMLRPC Server')
    parser.add_argument(
        '--host', 
        default='localhost',
        help='ホスト名（デフォルト: localhost）'
    )
    parser.add_argument(
        '--port', 
        type=int,
        default=9001,
        help='ポート番号（デフォルト: 9001）'
    )
    
    args = parser.parse_args()
    
    # サーバーを起動
    server = KritaXMLRPCServer(host=args.host, port=args.port)
    server.start()


if __name__ == '__main__':
    main()