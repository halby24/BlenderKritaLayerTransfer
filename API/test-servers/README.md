# テストサーバー

このフォルダには、RPCサーバーのテスト起動用スクリプトが含まれています。

## ファイル一覧

- `test_blender_server.py` - Blenderサーバーのみを起動
- `test_painter_server.py` - ペイントツールサーバーのみを起動
- `test_both_servers.py` - 両方のサーバーを同時に起動

## 使用方法

### Blenderサーバーのみ起動
```bash
python test_blender_server.py
```
- ポート: 9002
- URL: http://localhost:9002

### ペイントツールサーバーのみ起動
```bash
python test_painter_server.py
```
- ポート: 9001
- URL: http://localhost:9001

### 両方のサーバーを同時起動
```bash
python test_both_servers.py
```
- Blenderサーバー: http://localhost:9002
- ペイントツールサーバー: http://localhost:9001

## 停止方法

全てのスクリプトは `Ctrl+C` で停止できます。

## 機能

- サーバー状態のリアルタイム表示
- ダミー実装による基本的なRPCメソッドのテスト
- 自動起動と適切な停止処理