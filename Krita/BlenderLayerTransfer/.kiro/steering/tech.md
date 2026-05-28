# 技術スタック

## アーキテクチャ
gRPCベースのクライアント・サーバーアーキテクチャ:
- **Blender側**: gRPCサーバー（grpcio）、ucupaint APIとの統合
- **Krita側**: gRPCクライアント（grpclib）、PyQt5 Docker UI
- **通信プロトコル**: Protocol Buffers 3、非同期gRPC（unary-unary）

## Krita側（現在のプロジェクト）

### コア技術
- **Python**: 3.10（Krita内蔵Pythonに依存）
- **gRPC**: grpclib（Pythonネイティブの非同期gRPCライブラリ）
- **Protocol Buffers**: betterproto（コード生成とシリアライゼーション）
- **画像処理**: OpenEXR + imath（高精度画像形式）
- **非同期処理**: asyncio（専用ワーカースレッドでイベントループを実行）
- **UI**: PyQt5（Krita標準）

### 主要依存関係
```toml
dependencies = [
    "betterproto[compiler]>=2.0.0b7",
    "grpcio>=1.75.1",
    "imath>=0.0.2",
    "openexr>=3.4.1",
    "typing-extensions>=4.15.0",
    "websockets>=15.0.1",
]
```

### 開発依存関係
```toml
dev = [
    "grpcio-tools>=1.75.1",
    "mypy-protobuf>=3.6.0",
    "pyqt5-stubs>=5.15.6.0",
    "pytest>=8.4.2",
]
```

## Blender側

### コア技術
- **Python**: 3.11（Blender 4.5.0内蔵）
- **gRPC**: grpcio（公式gRPCライブラリ）
- **Protocol Buffers**: betterproto
- **ucupaint API**: Blenderのテクスチャペイントアドオンとの統合

## 開発環境

### 必須ツール
- **Python**: 3.10（Krita側）、3.11（Blender側）
- **uv**: Pythonパッケージマネージャー
- **protoc**: Protocol Buffersコンパイラ
- **Krita**: 5.0以降（PyKrita API利用）
- **Blender**: 4.5.0以降（Extension API）

### よく使うコマンド
```bash
# 依存関係のインストール
uv sync

# protoファイルからコード生成
uv run python -m grpc_tools.protoc -I../API/schemas \
  --python_betterproto_out=./gen \
  ../API/schemas/blender.proto ../API/schemas/layer_types.proto

# テスト実行
uv run pytest

# 型チェック
uv run mypy .
```

### 環境変数
- なし（現時点でハードコードまたはUI設定）

### ポート構成
- **gRPCサーバー（Blender）**: デフォルト50051
- **WebSocket（将来）**: 未定

## データフォーマット

### Protocol Buffers
- `blender.proto`: Blenderサービス定義（Ping、PushStructure、SaveAllImages）
- `layer_types.proto`: レイヤー構造の型定義

### 画像形式
- **転送形式**: OpenEXR（.exr）
- **メタデータ形式**: JSON（Kritaドキュメントアノテーション）
- **アルファモード**: Straight Alpha

## 将来の技術スタック
- **WebSocket通信**: より柔軟な双方向通信のため
- **gRPC標準エラー**: 現在のカスタムエラーから移行予定（`.kiro/specs/grpc-standard-error-migration`）
- **GitHub Actions**: KritaとBlenderプラグインのリリース自動化（`.kiro/specs/github-actions-release-automation`）
