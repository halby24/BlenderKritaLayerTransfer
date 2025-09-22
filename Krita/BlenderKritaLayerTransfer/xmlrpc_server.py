#!/usr/bin/env python
# -*- coding: utf-8 -*-

from xmlrpc.server import SimpleXMLRPCServer
from xmlrpc.server import SimpleXMLRPCRequestHandler
from xmlrpc.server import Fault
import logging
import sys
from typing import Any, List, Dict, Optional
import base64
import json

# Kritaモジュールをインポート（スタンドアロンサーバー用）
try:
    from krita import *
    from krita_layer_manager import KritaLayerManager
    KRITA_AVAILABLE = True
except ImportError:
    # Krita環境外で実行された場合
    KRITA_AVAILABLE = False
    KritaLayerManager = None

# ログ設定
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# エラーコード定数
class ErrorCodes:
    KRITA_NOT_AVAILABLE = 1001
    KRITA_NO_DOCUMENT = 1002
    KRITA_LAYER_ERROR = 1003
    KRITA_GENERAL_ERROR = 1000


class KritaNotAvailableError(Fault):
    """Kritaが利用できない場合のエラー"""
    def __init__(self, message: str = "Krita is not available"):
        super().__init__(ErrorCodes.KRITA_NOT_AVAILABLE, message)


class KritaDocumentError(Fault):
    """Kritaドキュメント関連のエラー"""
    def __init__(self, message: str = "No active document in Krita"):
        super().__init__(ErrorCodes.KRITA_NO_DOCUMENT, message)


class KritaLayerError(Fault):
    """Kritaレイヤー関連のエラー"""
    def __init__(self, message: str, layer_id: str = None):
        if layer_id:
            message = f"{message} (Layer ID: {layer_id})"
        super().__init__(ErrorCodes.KRITA_LAYER_ERROR, message)


class KritaServerError(Fault):
    """Kritaサーバー関連の一般的なエラー"""
    def __init__(self, message: str):
        super().__init__(ErrorCodes.KRITA_GENERAL_ERROR, message)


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

        # KritaLayerManagerを初期化（利用可能な場合のみ）
        if KRITA_AVAILABLE:
            self.layer_manager = KritaLayerManager()
        else:
            self.layer_manager = None
            logger.warning("Krita not available - using dummy data")

    def start(self):
        """サーバーを起動"""
        try:
            # IPv6デュアルスタックを有効化するための設定
            import socket
            
            # サーバーインスタンスを作成
            class DualStackXMLRPCServer(SimpleXMLRPCServer):
                address_family = socket.AF_INET6
                
                def server_bind(self):
                    # IPv6ソケットでIPv4も受け入れる（デュアルスタック）
                    self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
                    super().server_bind()
            
            # IPv6アドレス形式に変換（localhostの場合は::1を使用）
            host_addr = '::' if self.host == 'localhost' or self.host == '0.0.0.0' else self.host
            
            self.server = DualStackXMLRPCServer(
                (host_addr, self.port),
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

        if not self.layer_manager:
            raise KritaNotAvailableError("Krita layer manager is not available")

        try:
            layers = self.layer_manager.get_layers()
            logger.info(f"Retrieved {len(layers)} layers from Krita")

            # デバッグ用ログ
            logger.debug(f"Layers data type: {type(layers)}")
            for i, layer in enumerate(layers):
                logger.debug(f"Layer {i} type: {type(layer)}")
                logger.debug(f"Layer {i} data: {layer}")

            return layers
        except Exception as e:
            logger.error(f"Failed to get layers from Krita: {e}")
            raise KritaServerError(f"Failed to retrieve layers: {str(e)}")

    def get_layer_info(self, layer_id: str) -> Dict[str, Any]:
        """特定レイヤーの詳細情報を取得"""
        logger.info(f"get_layer_info called for: {layer_id}")

        if not self.layer_manager:
            raise KritaNotAvailableError("Krita layer manager is not available")

        try:
            layer_info = self.layer_manager.get_layer_info(layer_id)
            if not layer_info:
                raise KritaLayerError("Layer not found", layer_id)
            logger.info(f"Retrieved layer info for: {layer_id}")
            return layer_info
        except Exception as e:
            logger.error(f"Failed to get layer info for {layer_id}: {e}")
            raise KritaLayerError(f"Failed to get layer info: {str(e)}", layer_id)

    def set_layer_visible(self, layer_id: str, visible: bool) -> bool:
        """レイヤーの表示/非表示を設定"""
        logger.info(f"set_layer_visible: {layer_id} -> {visible}")

        if not self.layer_manager:
            raise KritaNotAvailableError("Krita layer manager is not available")

        try:
            success = self.layer_manager.set_layer_visible(layer_id, visible)
            if not success:
                raise KritaLayerError("Failed to set layer visibility", layer_id)
            logger.info(f"Layer visibility set: {layer_id} -> {visible}")
            return True
        except Exception as e:
            logger.error(f"Failed to set layer visibility {layer_id}: {e}")
            raise KritaLayerError(f"Failed to set layer visibility: {str(e)}", layer_id)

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

        if not self.layer_manager:
            raise KritaNotAvailableError("Krita layer manager is not available")

        try:
            doc_info = self.layer_manager.get_document_info()
            if not doc_info:
                raise KritaDocumentError("No active document available")
            logger.info("Retrieved document info from Krita")
            return doc_info
        except Exception as e:
            logger.error(f"Failed to get document info: {e}")
            raise KritaDocumentError(f"Failed to get document info: {str(e)}")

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
