#!/usr/bin/env python
# -*- coding: utf-8 -*-

import xmlrpc.client
import base64
import logging
from typing import Any, Dict, List, Optional
import json

# ログ設定
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# エラーコード定数（サーバーと同じ）
class ErrorCodes:
    KRITA_NOT_AVAILABLE = 1001
    KRITA_NO_DOCUMENT = 1002
    KRITA_LAYER_ERROR = 1003
    KRITA_GENERAL_ERROR = 1000


class KritaConnectionError(Exception):
    """Krita接続関連のエラー"""
    pass


class KritaServerError(Exception):
    """Kritaサーバー関連のエラー"""
    def __init__(self, message: str, error_code: int = None):
        super().__init__(message)
        self.error_code = error_code


class KritaXMLRPCClient:
    """Krita XMLRPCサーバー用クライアント"""
    
    def __init__(self, host: str = 'localhost', port: int = 9001):
        """
        クライアントの初期化
        
        Args:
            host: サーバーのホスト名
            port: サーバーのポート番号
        """
        self.host = host
        self.port = port
        self.server_url = f"http://{host}:{port}/RPC2"
        self.proxy = None
        self.connected = False
        
    def connect(self, debug_info: list = None) -> bool:
        """
        サーバーに接続
        
        Args:
            debug_info: デバッグ情報を格納するリスト（オプション）
            
        Returns:
            bool: 接続に成功した場合True
        """
        import time
        
        try:
            # ServerProxy作成
            proxy_start = time.time()
            self.proxy = xmlrpc.client.ServerProxy(
                self.server_url,
                allow_none=True
            )
            proxy_end = time.time()
            if debug_info is not None:
                debug_info.append(f"    - ServerProxy作成: {proxy_end - proxy_start:.3f}秒")
            
            # 接続テスト（ping）
            ping_start = time.time()
            result = self.proxy.ping()
            ping_end = time.time()
            if debug_info is not None:
                debug_info.append(f"    - ping呼び出し: {ping_end - ping_start:.3f}秒")
            
            if result == "pong":
                self.connected = True
                logger.info(f"Kritaサーバーに接続しました: {self.server_url}")
                return True
            else:
                logger.error(f"予期しない応答: {result}")
                return False
        except Exception as e:
            logger.error(f"サーバー接続エラー: {e}")
            self.connected = False
            return False
    
    def disconnect(self):
        """サーバーから切断"""
        self.proxy = None
        self.connected = False
        logger.info("サーバーから切断しました")
    
    def is_connected(self) -> bool:
        """接続状態を確認"""
        if not self.connected or not self.proxy:
            return False
        
        try:
            result = self.proxy.ping()
            return result == "pong"
        except:
            self.connected = False
            return False
    
    def _ensure_connected(self):
        """接続を確認し、必要に応じて再接続"""
        if not self.is_connected():
            if not self.connect():
                raise KritaConnectionError("Kritaサーバーに接続できません")
    
    def _handle_fault(self, fault: xmlrpc.client.Fault) -> Exception:
        """XMLRPCのFault例外を適切なKritaエラーに変換"""
        error_code = fault.faultCode
        message = fault.faultString
        
        if error_code == ErrorCodes.KRITA_NOT_AVAILABLE:
            return KritaServerError(f"Krita not available: {message}", error_code)
        elif error_code == ErrorCodes.KRITA_NO_DOCUMENT:
            return KritaServerError(f"No document: {message}", error_code)
        elif error_code == ErrorCodes.KRITA_LAYER_ERROR:
            return KritaServerError(f"Layer error: {message}", error_code)
        elif error_code == ErrorCodes.KRITA_GENERAL_ERROR:
            return KritaServerError(f"Krita error: {message}", error_code)
        else:
            return KritaServerError(f"Unknown error: {message}", error_code)
    
    def _call_method(self, method_name: str, *args, **kwargs):
        """XMLRPCメソッドを呼び出し、Fault例外を適切に処理"""
        try:
            method = getattr(self.proxy, method_name)
            return method(*args, **kwargs)
        except xmlrpc.client.Fault as fault:
            logger.error(f"XMLRPC Fault in {method_name}: {fault.faultCode} - {fault.faultString}")
            raise self._handle_fault(fault)
        except Exception as e:
            logger.error(f"Error in {method_name}: {e}")
            raise
    
    # ========== 基本メソッド ==========
    
    def ping(self) -> str:
        """サーバーの生存確認"""
        self._ensure_connected()
        return self._call_method('ping')
    
    def echo(self, message: str) -> str:
        """メッセージをエコーバック"""
        self._ensure_connected()
        return self._call_method('echo', message)
    
    def get_server_info(self) -> Dict[str, Any]:
        """サーバー情報を取得"""
        self._ensure_connected()
        return self._call_method('get_server_info')
    
    # ========== レイヤー操作メソッド ==========
    
    def get_layers(self) -> Dict[str, Any]:
        """
        階層構造を保持したレイヤー情報を取得
        
        Returns:
            Dict[str, Any]: 階層構造のレイヤー情報
        """
        self._ensure_connected()
        result = self._call_method('get_layers')
        
        # デバッグ用ログ
        logger.debug(f"get_layers result type: {type(result)}")
        logger.debug(f"get_layers result: {result}")
        
        # 新しいデータ構造（辞書形式）を期待
        if isinstance(result, dict):
            # 新しい階層構造のデータ形式
            return result
        elif isinstance(result, list):
            # 旧形式（互換性のため）- フラットなリストを新しい形式に変換
            logger.warning("Received old format (list), converting to new format")
            return {
                'layers': result,
                'total_count': len(result),
                'document_info': {}
            }
        else:
            logger.error(f"Unexpected data format: {type(result)}: {result}")
            return {
                'layers': [],
                'total_count': 0,
                'document_info': {}
            }
    
    def get_layer_info(self, layer_id: str) -> Dict[str, Any]:
        """
        特定レイヤーの詳細情報を取得
        
        Args:
            layer_id: レイヤーID
            
        Returns:
            Dict: レイヤーの詳細情報
        """
        self._ensure_connected()
        return self._call_method('get_layer_info', layer_id)
    
    def set_layer_visible(self, layer_id: str, visible: bool) -> bool:
        """
        レイヤーの表示/非表示を設定
        
        Args:
            layer_id: レイヤーID
            visible: 表示状態
            
        Returns:
            bool: 設定に成功した場合True
        """
        self._ensure_connected()
        return self._call_method('set_layer_visible', layer_id, visible)
    
    def set_layer_opacity(self, layer_id: str, opacity: int) -> bool:
        """
        レイヤーの不透明度を設定
        
        Args:
            layer_id: レイヤーID
            opacity: 不透明度（0-100）
            
        Returns:
            bool: 設定に成功した場合True
        """
        self._ensure_connected()
        if not 0 <= opacity <= 100:
            raise ValueError("不透明度は0-100の範囲で指定してください")
        return self._call_method('set_layer_opacity', layer_id, opacity)
    
    def create_layer(self, name: str, layer_type: str = "paint") -> str:
        """
        新しいレイヤーを作成
        
        Args:
            name: レイヤー名
            layer_type: レイヤータイプ
            
        Returns:
            str: 作成されたレイヤーのID
        """
        self._ensure_connected()
        return self._call_method('create_layer', name, layer_type)
    
    def delete_layer(self, layer_id: str) -> bool:
        """
        レイヤーを削除
        
        Args:
            layer_id: レイヤーID
            
        Returns:
            bool: 削除に成功した場合True
        """
        self._ensure_connected()
        return self._call_method('delete_layer', layer_id)
    
    def rename_layer(self, layer_id: str, new_name: str) -> bool:
        """
        レイヤーの名前を変更
        
        Args:
            layer_id: レイヤーID
            new_name: 新しい名前
            
        Returns:
            bool: 変更に成功した場合True
        """
        self._ensure_connected()
        return self._call_method('rename_layer', layer_id, new_name)
    
    def move_layer(self, layer_id: str, target_index: int) -> bool:
        """
        レイヤーの順序を変更
        
        Args:
            layer_id: レイヤーID
            target_index: 移動先のインデックス
            
        Returns:
            bool: 移動に成功した場合True
        """
        self._ensure_connected()
        return self._call_method('move_layer', layer_id, target_index)
    
    # ========== 画像転送メソッド ==========
    
    def send_image_to_krita(self, image_data: bytes, layer_id: Optional[str] = None) -> bool:
        """
        画像データをKritaに送信
        
        Args:
            image_data: 画像のバイナリデータ
            layer_id: 対象レイヤーID（省略時は新規レイヤー）
            
        Returns:
            bool: 送信に成功した場合True
        """
        self._ensure_connected()
        encoded_data = base64.b64encode(image_data).decode('utf-8')
        return self._call_method('send_image_to_krita', encoded_data, layer_id)
    
    def get_image_from_krita(self) -> bytes:
        """
        Kritaから現在の画像を取得
        
        Returns:
            bytes: 画像のバイナリデータ
        """
        self._ensure_connected()
        encoded_data = self._call_method('get_image_from_krita')
        return base64.b64decode(encoded_data)
    
    def get_layer_image(self, layer_id: str) -> str:
        """
        特定レイヤーの画像パスを取得（一時ディレクトリ使用、後方互換性のために残存）
        
        Args:
            layer_id: レイヤーID
            
        Returns:
            str: 一時PNG画像のファイルパス
        """
        self._ensure_connected()
        # PNG画像のファイルパスを受け取る
        return self._call_method('get_layer_image', layer_id)

    def export_layer_to_path(self, layer_id: str, export_path: str) -> bool:
        """
        特定レイヤーを指定パスにエクスポート
        
        Args:
            layer_id: レイヤーID
            export_path: エクスポート先のファイルパス
            
        Returns:
            bool: エクスポートに成功した場合True
        """
        self._ensure_connected()
        return self._call_method('export_layer_to_path', layer_id, export_path)
    
    def set_layer_image(self, layer_id: str, image_path: str) -> bool:
        """
        特定レイヤーに画像を設定
        
        Args:
            layer_id: レイヤーID
            image_path: PNG画像のファイルパス
            
        Returns:
            bool: 設定に成功した場合True
        """
        self._ensure_connected()
        # PNG画像のファイルパスを送信
        return self._call_method('set_layer_image', layer_id, image_path)
    
    # ========== ドキュメント操作メソッド ==========
    
    def get_document_info(self) -> Dict[str, Any]:
        """
        現在のドキュメント情報を取得
        
        Returns:
            Dict: ドキュメント情報
        """
        self._ensure_connected()
        return self._call_method('get_document_info')
    
    def save_document(self, file_path: Optional[str] = None) -> bool:
        """
        ドキュメントを保存
        
        Args:
            file_path: 保存先パス（省略時は現在のファイル）
            
        Returns:
            bool: 保存に成功した場合True
        """
        self._ensure_connected()
        return self._call_method('save_document', file_path)
    
    def export_document(self, file_path: str, format: str = "png") -> bool:
        """
        ドキュメントをエクスポート
        
        Args:
            file_path: エクスポート先パス
            format: ファイル形式
            
        Returns:
            bool: エクスポートに成功した場合True
        """
        self._ensure_connected()
        return self._call_method('export_document', file_path, format)
    
    # ========== 便利メソッド ==========
    
    def get_layer_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """
        名前でレイヤーを検索
        
        Args:
            name: レイヤー名
            
        Returns:
            Optional[Dict]: 見つかったレイヤー情報、見つからない場合はNone
        """
        layers = self.get_layers()
        for layer in layers:
            if layer.get('name') == name:
                return layer
        return None
    
    def hide_all_layers(self) -> bool:
        """
        すべてのレイヤーを非表示にする
        
        Returns:
            bool: すべての操作に成功した場合True
        """
        layers = self.get_layers()
        success = True
        for layer in layers:
            if not self.set_layer_visible(layer['id'], False):
                success = False
                logger.error(f"レイヤー {layer['name']} の非表示に失敗")
        return success
    
    def show_all_layers(self) -> bool:
        """
        すべてのレイヤーを表示する
        
        Returns:
            bool: すべての操作に成功した場合True
        """
        layers = self.get_layers()
        success = True
        for layer in layers:
            if not self.set_layer_visible(layer['id'], True):
                success = False
                logger.error(f"レイヤー {layer['name']} の表示に失敗")
        return success
    
    def get_available_methods(self) -> List[str]:
        """
        利用可能なメソッド一覧を取得
        
        Returns:
            List[str]: メソッド名のリスト
        """
        self._ensure_connected()
        return self._call_method('system.listMethods')


# コンテキストマネージャーとして使用可能
class KritaClient(KritaXMLRPCClient):
    """コンテキストマネージャー対応のKritaクライアント"""
    
    def __enter__(self):
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()


def main():
    """サンプル使用例"""
    # 基本的な使用方法
    client = KritaXMLRPCClient()
    
    if client.connect():
        try:
            # サーバー情報を取得
            info = client.get_server_info()
            print(f"サーバー情報: {info}")
            
            # レイヤー一覧を取得
            layers = client.get_layers()
            print(f"レイヤー数: {len(layers)}")
            for layer in layers:
                print(f"  - {layer['name']} (visible: {layer['visible']})")
            
            # ドキュメント情報を取得
            doc_info = client.get_document_info()
            print(f"ドキュメント: {doc_info['width']}x{doc_info['height']} px")
            
        finally:
            client.disconnect()
    else:
        print("Kritaサーバーに接続できませんでした")
    
    # コンテキストマネージャーを使用した例
    print("\n--- コンテキストマネージャー使用例 ---")
    try:
        with KritaClient() as krita:
            result = krita.ping()
            print(f"Ping結果: {result}")
    except ConnectionError:
        print("接続エラー: Kritaサーバーが起動していません")


if __name__ == '__main__':
    main()