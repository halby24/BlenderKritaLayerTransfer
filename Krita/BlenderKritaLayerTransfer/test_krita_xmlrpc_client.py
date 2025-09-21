#!/usr/bin/env python
# -*- coding: utf-8 -*-

import xmlrpc.client
import base64
import json
from typing import Any, Dict, List


class KritaXMLRPCTestClient:
    """Krita XMLRPCサーバーのテストクライアント"""
    
    def __init__(self, host: str = 'localhost', port: int = 9001):
        """
        テストクライアントの初期化
        
        Args:
            host: サーバーのホスト名
            port: サーバーのポート番号
        """
        self.server_url = f"http://{host}:{port}/RPC2"
        self.proxy = None
        
    def connect(self) -> bool:
        """サーバーに接続"""
        try:
            self.proxy = xmlrpc.client.ServerProxy(
                self.server_url,
                allow_none=True
            )
            # 接続テスト
            result = self.proxy.ping()
            print(f"✓ サーバーに接続しました: {self.server_url}")
            return True
        except Exception as e:
            print(f"✗ サーバー接続エラー: {e}")
            return False
    
    def run_all_tests(self):
        """すべてのテストを実行"""
        if not self.connect():
            print("サーバーに接続できませんでした")
            return
        
        print("\n" + "="*60)
        print("Krita XMLRPCサーバーのテストを開始")
        print("="*60 + "\n")
        
        # 各テストを実行
        self.test_basic_methods()
        self.test_layer_operations()
        self.test_image_transfer()
        self.test_document_operations()
        self.test_introspection()
        
        print("\n" + "="*60)
        print("すべてのテストが完了しました")
        print("="*60)
    
    def test_basic_methods(self):
        """基本メソッドのテスト"""
        print("【基本メソッドのテスト】")
        
        # ping テスト
        try:
            result = self.proxy.ping()
            assert result == "pong", f"予期しない応答: {result}"
            print(f"  ✓ ping() -> {result}")
        except Exception as e:
            print(f"  ✗ ping() エラー: {e}")
        
        # echo テスト
        try:
            test_message = "Krita XMLRPC Test"
            result = self.proxy.echo(test_message)
            assert result == f"Echo: {test_message}", f"予期しない応答: {result}"
            print(f"  ✓ echo('{test_message}') -> {result}")
        except Exception as e:
            print(f"  ✗ echo() エラー: {e}")
        
        # get_server_info テスト
        try:
            info = self.proxy.get_server_info()
            print(f"  ✓ get_server_info():")
            for key, value in info.items():
                if key == 'python_version':
                    value = value.split('\n')[0]
                print(f"      {key}: {value}")
        except Exception as e:
            print(f"  ✗ get_server_info() エラー: {e}")
        
        print()
    
    def test_layer_operations(self):
        """レイヤー操作メソッドのテスト"""
        print("【レイヤー操作メソッドのテスト】")
        
        # レイヤー一覧取得
        try:
            layers = self.proxy.get_layers()
            print(f"  ✓ get_layers() -> {len(layers)} layers")
            for layer in layers:
                print(f"      - {layer['name']} (visible: {layer['visible']}, opacity: {layer['opacity']}%)")
        except Exception as e:
            print(f"  ✗ get_layers() エラー: {e}")
        
        # レイヤー情報取得
        try:
            layer_info = self.proxy.get_layer_info("layer_1")
            print(f"  ✓ get_layer_info('layer_1'):")
            print(f"      Name: {layer_info['name']}")
            print(f"      Size: {layer_info['width']}x{layer_info['height']}")
            print(f"      Blend Mode: {layer_info['blend_mode']}")
        except Exception as e:
            print(f"  ✗ get_layer_info() エラー: {e}")
        
        # レイヤー表示/非表示
        try:
            result = self.proxy.set_layer_visible("layer_1", False)
            print(f"  ✓ set_layer_visible('layer_1', False) -> {result}")
        except Exception as e:
            print(f"  ✗ set_layer_visible() エラー: {e}")
        
        # レイヤー不透明度設定
        try:
            result = self.proxy.set_layer_opacity("layer_1", 50)
            print(f"  ✓ set_layer_opacity('layer_1', 50) -> {result}")
        except Exception as e:
            print(f"  ✗ set_layer_opacity() エラー: {e}")
        
        # レイヤー作成
        try:
            new_layer_id = self.proxy.create_layer("Test Layer", "paint")
            print(f"  ✓ create_layer('Test Layer', 'paint') -> {new_layer_id}")
        except Exception as e:
            print(f"  ✗ create_layer() エラー: {e}")
        
        # レイヤー名変更
        try:
            result = self.proxy.rename_layer("layer_1", "Renamed Layer")
            print(f"  ✓ rename_layer('layer_1', 'Renamed Layer') -> {result}")
        except Exception as e:
            print(f"  ✗ rename_layer() エラー: {e}")
        
        # レイヤー移動
        try:
            result = self.proxy.move_layer("layer_1", 2)
            print(f"  ✓ move_layer('layer_1', 2) -> {result}")
        except Exception as e:
            print(f"  ✗ move_layer() エラー: {e}")
        
        # レイヤー削除
        try:
            result = self.proxy.delete_layer("layer_test")
            print(f"  ✓ delete_layer('layer_test') -> {result}")
        except Exception as e:
            print(f"  ✗ delete_layer() エラー: {e}")
        
        print()
    
    def test_image_transfer(self):
        """画像転送メソッドのテスト"""
        print("【画像転送メソッドのテスト】")
        
        # テスト用のダミー画像データ
        dummy_image = b"This is dummy image data for testing"
        encoded_image = base64.b64encode(dummy_image).decode('utf-8')
        
        # 画像送信
        try:
            result = self.proxy.send_image_to_krita(encoded_image, "layer_1")
            print(f"  ✓ send_image_to_krita(data, 'layer_1') -> {result}")
            print(f"      送信データサイズ: {len(encoded_image)} bytes")
        except Exception as e:
            print(f"  ✗ send_image_to_krita() エラー: {e}")
        
        # 画像取得
        try:
            image_data = self.proxy.get_image_from_krita()
            decoded = base64.b64decode(image_data)
            print(f"  ✓ get_image_from_krita() -> データ取得成功")
            print(f"      受信データサイズ: {len(image_data)} bytes (デコード後: {len(decoded)} bytes)")
        except Exception as e:
            print(f"  ✗ get_image_from_krita() エラー: {e}")
        
        # レイヤー画像取得
        try:
            layer_image = self.proxy.get_layer_image("layer_1")
            decoded = base64.b64decode(layer_image)
            print(f"  ✓ get_layer_image('layer_1') -> データ取得成功")
            print(f"      受信データサイズ: {len(layer_image)} bytes")
        except Exception as e:
            print(f"  ✗ get_layer_image() エラー: {e}")
        
        # レイヤー画像設定
        try:
            result = self.proxy.set_layer_image("layer_1", encoded_image)
            print(f"  ✓ set_layer_image('layer_1', data) -> {result}")
        except Exception as e:
            print(f"  ✗ set_layer_image() エラー: {e}")
        
        print()
    
    def test_document_operations(self):
        """ドキュメント操作メソッドのテスト"""
        print("【ドキュメント操作メソッドのテスト】")
        
        # ドキュメント情報取得
        try:
            doc_info = self.proxy.get_document_info()
            print(f"  ✓ get_document_info():")
            print(f"      Name: {doc_info['name']}")
            print(f"      Size: {doc_info['width']}x{doc_info['height']} px")
            print(f"      Resolution: {doc_info['resolution']} dpi")
            print(f"      Color: {doc_info['color_model']} {doc_info['color_depth']}")
            print(f"      Layers: {doc_info['layer_count']}")
        except Exception as e:
            print(f"  ✗ get_document_info() エラー: {e}")
        
        # ドキュメント保存
        try:
            result = self.proxy.save_document("/tmp/test.kra")
            print(f"  ✓ save_document('/tmp/test.kra') -> {result}")
        except Exception as e:
            print(f"  ✗ save_document() エラー: {e}")
        
        # ドキュメントエクスポート
        try:
            result = self.proxy.export_document("/tmp/test.png", "png")
            print(f"  ✓ export_document('/tmp/test.png', 'png') -> {result}")
        except Exception as e:
            print(f"  ✗ export_document() エラー: {e}")
        
        print()
    
    def test_introspection(self):
        """イントロスペクション機能のテスト"""
        print("【イントロスペクション機能のテスト】")
        
        try:
            # 利用可能なメソッド一覧を取得
            methods = self.proxy.system.listMethods()
            print(f"  ✓ 利用可能なメソッド数: {len(methods)}")
            
            # カスタムメソッドのカテゴリ別に整理
            categories = {
                "基本": [],
                "レイヤー操作": [],
                "画像転送": [],
                "ドキュメント": [],
                "システム": []
            }
            
            for method in sorted(methods):
                if method.startswith('system.'):
                    categories["システム"].append(method)
                elif method in ['ping', 'echo', 'get_server_info']:
                    categories["基本"].append(method)
                elif 'layer' in method:
                    categories["レイヤー操作"].append(method)
                elif 'image' in method:
                    categories["画像転送"].append(method)
                elif 'document' in method:
                    categories["ドキュメント"].append(method)
            
            for category, methods_list in categories.items():
                if methods_list:
                    print(f"\n  {category}メソッド:")
                    for method in methods_list:
                        print(f"      - {method}")
                        
        except Exception as e:
            print(f"  ✗ イントロスペクション エラー: {e}")
        
        print()


def main():
    """メイン関数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Krita XMLRPC Server Test Client')
    parser.add_argument(
        '--host',
        default='localhost',
        help='サーバーのホスト名（デフォルト: localhost）'
    )
    parser.add_argument(
        '--port',
        type=int,
        default=9001,
        help='サーバーのポート番号（デフォルト: 9001）'
    )
    
    args = parser.parse_args()
    
    # テストクライアントを実行
    client = KritaXMLRPCTestClient(host=args.host, port=args.port)
    client.run_all_tests()


if __name__ == '__main__':
    main()