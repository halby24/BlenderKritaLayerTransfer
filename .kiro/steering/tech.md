# Technology Stack

## Architecture

### System Design

Blender Krita Layer Transferは、クライアント・サーバーアーキテクチャを採用したデュアルアプリケーション統合システムです。

```
┌─────────────────┐         gRPC          ┌─────────────────┐
│                 │◄─────────────────────►│                 │
│  Blender Addon  │                        │  Krita Plugin   │
│   (Server)      │                        │   (Client)      │
│                 │                        │                 │
└─────────────────┘                        └─────────────────┘
```

- **Blender側**: gRPCサーバーとして動作
- **Krita側**: gRPCクライアントとして動作
- **通信方式**: 非同期gRPC（Protocol Buffers）
- **画像転送**: ファイルパス経由でのPNG画像共有

## Development Environment

### Blender Addon

#### 必要環境
- **Blender**: 4.5.0以降
- **Python**: 3.13以降（Blender内蔵）
- **プラットフォーム**: Windows x64, macOS ARM64, Linux x64

#### 主要依存ライブラリ
```toml
[project.dependencies]
betterproto[compiler] = ">=2.0.0b7"  # Protocol Buffers実装
grpcio = ">=1.75.1"                  # gRPCランタイム
grpcio-tools = ">=1.75.1"            # gRPCコード生成ツール
websockets = ">=15.0.1"              # WebSocket通信サポート
```

#### 開発用依存ライブラリ
```toml
[project.dev-dependencies]
blender-stubs = ">=3.12.27"          # Blender API型定義
fake-bpy-module = ">=20250919"       # Blender bpy型スタブ
debugpy = ">=1.8.17"                 # デバッグサポート
mypy-protobuf = ">=3.6.0"            # Protocol Buffers型チェック
typing-extensions = ">=4.15.0"       # 型ヒント拡張
```

### Krita Plugin

#### 必要環境
- **Krita**: 5.0以降
- **Python**: 3.x（Krita内蔵）
- **PyQt5**: Krita内蔵

#### 主要依存ライブラリ
- **krita**: Krita Python API
- **PyQt5**: UI構築
- **grpclib** または **betterproto.grpc**: gRPCクライアント実装

## Technology Details

### Communication Protocol

#### gRPC
- **フレームワーク**: grpclib（非同期）+ betterproto（Protocol Buffers）
- **デフォルトポート**: 50051
- **プロトコル**: HTTP/2
- **シリアライゼーション**: Protocol Buffers

#### Protocol Buffers定義
- **スキーマ**: `API/` ディレクトリ内に定義（推定）
- **スタブ生成**: betterproto compiler使用
- **型安全性**: mypy-protobufによる静的型チェック

#### 通信方式
- **非同期処理**: asyncio + threading（Blender）、PyQt5イベントループ（Krita）
- **接続確認**: Pingメソッド
- **エラーハンドリング**: gRPC Status Codes

### Image Format

#### 転送フォーマット
- **形式**: PNG（Portable Network Graphics）
- **カラーモード**: RGB + Alpha
- **アルファモード**: Straight Alpha
- **ビット深度**: 8bit/channel（標準）

#### 画像転送プロセス
1. Kritaがレイヤー画像をPNGファイルとしてエクスポート
2. ファイルパスをgRPC経由でBlenderに送信
3. Blenderが指定パスから画像を読み込み
4. Blender内部で画像データとして管理

### UI Framework

#### Blender側
- **フレームワーク**: Blender Python API（bpy）
- **UIシステム**: Blender UILayout
- **パネル配置**: 3D Viewport Sidebar（N キー）> "Krita Transfer" タブ
- **オペレータパターン**: `bpy.types.Operator` 継承

#### Krita側
- **フレームワーク**: PyQt5
- **ウィジェット**: QDockWidget
- **配置**: Docker（右側デフォルト）
- **イベント処理**: Qt Signal/Slot パターン

## Common Commands

### Development Setup

#### プロジェクト初期化
```bash
# 仮想環境作成（開発用）
python -m venv .venv

# 依存関係インストール
pip install -e .
```

#### Protocol Buffers スタブ生成
```bash
# betterprotoでスタブ生成（推定）
cd API
python generate_stubs.py
```

### Blender Addon

#### インストール
1. `Blender` フォルダをZIPに圧縮
2. Blender > Edit > Preferences > Add-ons
3. Install... > ZIPファイル選択
4. "Blender Krita Layer Transfer" を有効化

#### アクセス
- **UI**: 3D Viewport > Sidebar (N) > Krita Transfer タブ
- **gRPCサーバー起動**: デフォルトで localhost:50051

### Krita Plugin

#### インストール
```bash
# Windowsの場合
cp -r Krita/BlenderKritaLayerTransfer %APPDATA%/krita/pykrita/
cp Krita/BlenderKritaLayerTransfer.desktop %APPDATA%/krita/pykrita/

# macOSの場合
cp -r Krita/BlenderKritaLayerTransfer ~/Library/Application\ Support/Krita/pykrita/
cp Krita/BlenderKritaLayerTransfer.desktop ~/Library/Application\ Support/Krita/pykrita/

# Linuxの場合
cp -r Krita/BlenderKritaLayerTransfer ~/.local/share/krita/pykrita/
cp Krita/BlenderKritaLayerTransfer.desktop ~/.local/share/krita/pykrita/
```

#### 有効化
1. Krita > Settings > Configure Krita > Python Plugin Manager
2. "Blender Krita Layer Transfer" をチェック
3. Kritaを再起動

#### アクセス
- **UI**: Settings > Dockers > Blender Layer Transfer

### Debug Mode

#### Blender側デバッグ
```python
# Blender Python Console（組み込み）
import sys
sys.path.append('/path/to/project')
```

#### Krita側デバッグ
```bash
# debugpyでリモートデバッグ（ポート5678）
# Krita Docker UIから「デバッガーを起動」ボタンをクリック
# VS Code等のIDEから接続
```

#### ログ確認
- **Blender**: システムコンソール（Window > Toggle System Console on Windows）
- **Krita**: Docker内のログ表示エリア

## Environment Variables

### 開発時に使用される可能性のある環境変数

```bash
# Python パスの設定（開発時）
PYTHONPATH=/path/to/project/API/gen/python

# gRPCデバッグログ
GRPC_VERBOSITY=DEBUG
GRPC_TRACE=all

# Blender実行パス（テスト自動化用）
BLENDER_EXECUTABLE=/path/to/blender
```

## Port Configuration

### デフォルトポート設定

| サービス | ポート | 用途 |
|---------|--------|------|
| gRPC Server (Blender) | 50051 | Blender⇔Krita通信 |
| debugpy (Krita) | 5678 | リモートデバッグ |

### ポート変更方法
- **Blender側**: UI パネルから設定可能（実装予定）
- **Krita側**: Docker UI の「ポート」スピンボックスで変更

## Build & Distribution

### Blender Addon パッケージング
```bash
# ZIPアーカイブ作成
cd Blender
zip -r ../BlenderKritaLayerTransfer.zip .
```

### Krita Plugin パッケージング
```bash
# 配布用ディレクトリコピー
cp -r Krita/BlenderKritaLayerTransfer dist/
cp Krita/BlenderKritaLayerTransfer.desktop dist/
```

## License

- **ライセンス**: GNU General Public License v3.0 or later (GPL-3.0-or-later)
- **SPDX識別子**: SPDX:GPL-3.0-or-later
