# プロジェクト構造

## ルートディレクトリ構成

```
BlenderLayerTransfer/
├── API/                        # 共有APIスキーマ
│   └── schemas/               # Protocol Buffers定義
│       ├── blender.proto      # Blenderサービス定義
│       └── layer_types.proto  # レイヤー型定義
├── Blender/                    # Blenderアドオン
│   ├── blender_manifest.toml  # アドオンマニフェスト
│   ├── __init__.py            # アドオンエントリーポイント
│   ├── rpc_server.py          # gRPCサーバー
│   ├── rpc_service.py         # サービス実装
│   ├── layer_sync.py          # レイヤー同期ロジック
│   ├── ucupaint_api.py        # ucupaint統合
│   ├── operators.py           # Blenderオペレーター
│   ├── ui_panels.py           # UIパネル
│   ├── properties.py          # プロパティ定義
│   ├── error_handler.py       # エラーハンドリング
│   └── main_thread_dispatcher.py  # メインスレッド実行
├── Krita/                      # Kritaプラグイン
│   └── BlenderLayerTransfer/  # Krita拡張本体（現在のプロジェクト）
└── .kiro/                      # Kiro spec-driven development
    ├── specs/                  # 機能仕様
    └── steering/               # ステアリングドキュメント
```

## Krita側サブディレクトリ構造

現在のディレクトリ: `Krita/BlenderLayerTransfer/`

```
BlenderLayerTransfer/
├── .kiro/                      # Kiroドキュメント
│   ├── specs/                  # 機能仕様
│   └── steering/               # ステアリングドキュメント
├── .venv/                      # Python仮想環境（uv管理）
├── gen/                        # 生成されたコード
│   └── layer_transfer/         # betterprotoで生成されたgRPCスタブ
│       └── __init__.py
├── __init__.py                 # Kritaプラグインエントリーポイント
├── context.py                  # グローバルコンテキスト管理
├── ui.py                       # Docker UI（PyQt5）
├── rpc_client.py               # gRPCクライアント（grpclib）
├── operations.py               # 操作ロジック（レイヤー転送、保存）
├── layer.py                    # レイヤーマネージャー
├── pyproject.toml              # Pythonプロジェクト設定（uv）
├── CLAUDE.md                   # Claude Codeプロジェクト設定
└── save_all_images_plan.md     # SaveAllImages機能の実装計画
```

## コード組織パターン

### Krita側

#### モジュール構成
- **`__init__.py`**: Kritaプラグイン登録、Extensionクラス、Dockerウィジェット登録
- **`ui.py`**: `BLTDocker`（PyQt5ウィジェット）、UI構築、イベントハンドリング
- **`operations.py`**: `Operations`クラス、非同期RPC呼び出し、メタデータ管理
- **`rpc_client.py`**: `BlenderRPCClient`（`BlenderStub`を継承）、都度接続管理
- **`layer.py`**: `LayerManager`クラス、レイヤーのインポート/エクスポート
- **`context.py`**: `ctx`グローバル辞書、ImageMagickパスなどの設定保持

#### 非同期パターン
- **asyncio**: すべてのRPC呼び出しは非同期
- **QEventLoop**: `qasyncio`を使用してQt UIループとasyncioを統合
- **タイムアウト**: 操作ごとに設定可能なタイムアウト（デフォルト値あり）

#### メタデータ永続化
- **Kritaドキュメントアノテーション**: `doc.setAnnotation(key, json.dumps(data))`でメタデータを保存
- **キー**:
  - `blt_connection_directory`: 画像ディレクトリパス
  - `blt_timeouts`: 操作別タイムアウト設定
  - `blt_last_export`: レイヤー別最終エクスポート時刻（計画中）

### Blender側

#### モジュール構成
- **`__init__.py`**: アドオン登録、クラス登録、起動/終了処理
- **`rpc_server.py`**: gRPCサーバー起動・停止、バックグラウンドスレッド管理
- **`rpc_service.py`**: `BlenderServicer`実装、RPCメソッド処理
- **`layer_sync.py`**: ucupaint APIとの統合、レイヤー構造の作成
- **`ucupaint_api.py`**: Blenderのucupaintアドオンとのインターフェース
- **`operators.py`**: Blenderオペレーター（サーバー起動、レイヤー送信など）
- **`ui_panels.py`**: Blender UIパネル（3D Viewportサイドバー）
- **`properties.py`**: Blenderプロパティグループ（設定保持）
- **`error_handler.py`**: エラーハンドリングユーティリティ
- **`main_thread_dispatcher.py`**: メインスレッドで操作を実行するためのディスパッチャー

#### スレッドパターン
- **gRPCサーバースレッド**: バックグラウンドスレッドでgRPCサーバーを実行
- **メインスレッドディスパッチャー**: BlenderのAPIはメインスレッドからのみ呼び出し可能

## ファイル命名規則

### Python
- **モジュール**: `snake_case.py`（例: `rpc_client.py`, `layer_sync.py`）
- **クラス**: `PascalCase`（例: `BlenderRPCClient`, `LayerManager`）
- **関数/メソッド**: `snake_case`（例: `load_layers`, `push_structure`）
- **定数**: `UPPER_SNAKE_CASE`（例: `DEFAULT_TIMEOUTS`）

### Protocol Buffers
- **ファイル**: `snake_case.proto`（例: `blender.proto`, `layer_types.proto`）
- **メッセージ**: `PascalCase`（例: `PingRequest`, `LayerNode`）
- **フィールド**: `snake_case`（例: `layer_id`, `saved_at_epoch_ms`）

### 生成コード
- **ディレクトリ**: `gen/`
- **パッケージ**: protoのパッケージ名に対応（例: `layer_transfer`）

## インポート組織

### Krita側
```python
# 標準ライブラリ
import sys
import os
from pathlib import Path
from typing import Optional, Any

# サードパーティ
from grpclib.client import Channel
from PyQt5.QtCore import *
from PyQt5.QtWidgets import *
from krita import *
from PyKrita.krita import *

# プロジェクト内
from .gen.layer_transfer import BlenderStub
from .rpc_client import BlenderRPCClient
from .operations import Operations
from .layer import LayerManager
from .context import ctx
```

### Blender側
```python
# 標準ライブラリ
import asyncio
import threading
from pathlib import Path
from typing import Optional

# Blender
import bpy
from bpy.types import Operator, Panel, PropertyGroup
from bpy.props import StringProperty, IntProperty

# プロジェクト内
from .rpc_server import BlenderRPCServer
from .rpc_service import BlenderServicer
from .layer_sync import LayerSyncManager
from .ucupaint_api import UcupaintAPI
```

## キーアーキテクチャ原則

1. **関心の分離**: UI、RPC通信、ビジネスロジック、データ層を明確に分離
2. **非同期優先**: すべてのネットワーク操作は非同期
3. **エラーハンドリング**: すべてのRPC呼び出しにtry-exceptとタイムアウト
4. **メタデータ永続化**: ユーザー設定はドキュメントに保存
5. **最小権限**: 必要最小限の依存関係のみ
6. **テスタビリティ**: RPCクライアント/サーバーは独立してテスト可能
7. **ドキュメント駆動**: コード生成はProtocol Buffersから
