#!/usr/bin/env python
# -*- coding: utf-8 -*-

import xmlrpc.client
import time
import sys
from typing import Any


class TestXMLRPCClient:
    """XMLRPCサーバーのテストクライアント"""
    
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
        
        print("\n" + "="*50)
        print("XMLRPCサーバーのテストを開始")
        print("="*50 + "\n")
        
        # 各テストを実行
        self.test_basic_methods()
        self.test_data_operations()
        self.test_calculation_methods()
        self.test_introspection()
        
        print("\n" + "="*50)
        print("すべてのテストが完了しました")
        print("="*50)
    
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
            test_message = "Hello, XMLRPC!"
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
                    # Pythonバージョンは最初の行のみ表示
                    value = value.split('\n')[0]
                print(f"      {key}: {value}")
        except Exception as e:
            print(f"  ✗ get_server_info() エラー: {e}")
        
        print()
    
    def test_data_operations(self):
        """データ操作メソッドのテスト"""
        print("【データ操作メソッドのテスト】")
        
        # データ保存テスト
        test_data = [
            ("user_name", "Alice"),
            ("user_age", 30),
            ("settings", {"theme": "dark", "language": "ja"}),
            ("numbers", [1, 2, 3, 4, 5])
        ]
        
        for key, value in test_data:
            try:
                result = self.proxy.store_data(key, value)
                assert result == True, "データ保存に失敗"
                print(f"  ✓ store_data('{key}', {value}) -> {result}")
            except Exception as e:
                print(f"  ✗ store_data('{key}') エラー: {e}")
        
        # データ取得テスト
        for key, expected_value in test_data:
            try:
                result = self.proxy.get_data(key)
                assert result == expected_value, f"予期しない値: {result}"
                print(f"  ✓ get_data('{key}') -> {result}")
            except Exception as e:
                print(f"  ✗ get_data('{key}') エラー: {e}")
        
        # キー一覧取得テスト
        try:
            keys = self.proxy.list_keys()
            expected_keys = [item[0] for item in test_data]
            assert set(keys) == set(expected_keys), f"キー一覧が一致しません: {keys}"
            print(f"  ✓ list_keys() -> {keys}")
        except Exception as e:
            print(f"  ✗ list_keys() エラー: {e}")
        
        # データ削除テスト
        try:
            result = self.proxy.delete_data("user_age")
            assert result == True, "データ削除に失敗"
            print(f"  ✓ delete_data('user_age') -> {result}")
            
            # 削除確認
            result = self.proxy.get_data("user_age")
            assert result is None, "削除されたデータが残っています"
            print(f"  ✓ get_data('user_age') after delete -> {result}")
        except Exception as e:
            print(f"  ✗ delete_data() エラー: {e}")
        
        print()
    
    def test_calculation_methods(self):
        """計算メソッドのテスト"""
        print("【計算メソッドのテスト】")
        
        # 加算テスト
        try:
            result = self.proxy.add(10, 25)
            assert result == 35, f"計算結果が不正: {result}"
            print(f"  ✓ add(10, 25) -> {result}")
        except Exception as e:
            print(f"  ✗ add() エラー: {e}")
        
        # 乗算テスト
        try:
            result = self.proxy.multiply(7, 6)
            assert result == 42, f"計算結果が不正: {result}"
            print(f"  ✓ multiply(7, 6) -> {result}")
        except Exception as e:
            print(f"  ✗ multiply() エラー: {e}")
        
        # 数式計算テスト
        expressions = [
            ("1 + 2 * 3", 7),
            ("max(10, 20, 5)", 20),
            ("abs(-42)", 42),
            ("round(3.7)", 4)
        ]
        
        for expr, expected in expressions:
            try:
                result = self.proxy.calculate(expr)
                assert result == expected, f"計算結果が不正: {result}"
                print(f"  ✓ calculate('{expr}') -> {result}")
            except Exception as e:
                print(f"  ✗ calculate('{expr}') エラー: {e}")
        
        print()
    
    def test_introspection(self):
        """イントロスペクション機能のテスト"""
        print("【イントロスペクション機能のテスト】")
        
        try:
            # 利用可能なメソッド一覧を取得
            methods = self.proxy.system.listMethods()
            print(f"  ✓ 利用可能なメソッド数: {len(methods)}")
            
            # カスタムメソッドのみ表示
            custom_methods = [m for m in methods if not m.startswith('system.')]
            print("  ✓ カスタムメソッド一覧:")
            for method in sorted(custom_methods):
                print(f"      - {method}")
                
            # メソッドのヘルプを取得（例）
            method_name = "add"
            if method_name in methods:
                try:
                    signature = self.proxy.system.methodSignature(method_name)
                    print(f"  ✓ {method_name}() のシグネチャ: {signature}")
                except:
                    pass  # シグネチャが定義されていない場合
                    
        except Exception as e:
            print(f"  ✗ イントロスペクション エラー: {e}")
        
        print()


def main():
    """メイン関数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='XMLRPC Server Test Client')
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
    client = TestXMLRPCClient(host=args.host, port=args.port)
    client.run_all_tests()


if __name__ == '__main__':
    main()