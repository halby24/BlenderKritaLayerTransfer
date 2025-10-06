# Project Structure

## Root Directory Organization

```
BlenderKritaLayerTransfer/
├── .claude/                  # Claude Code設定（スラッシュコマンド等）
├── .kiro/                    # Kiro Spec-Driven Development設定
│   ├── specs/               # 機能仕様書
│   └── steering/            # ステアリングドキュメント
├── .venv/                    # Python仮想環境（開発用、.gitignore）
├── API/                      # Protocol Buffers定義とスタブ生成
│   └── gen/python/          # 生成されたPythonスタブ
├── Blender/                  # Blenderアドオン本体
├── Krita/                    # Kritaプラグイン本体
├── CLAUDE.md                 # プロジェクト固有のClaude Code指示
├── LICENSE                   # GPLv3ライセンス
├── README.md                 # プロジェクトドキュメント
├── RELEASE.md                # リリースノート
└── pyproject.toml            # Pythonプロジェクト設定
```

### ディレクトリの役割

- **.claude/**: Claude Code用のカスタムスラッシュコマンド定義
- **.kiro/**: Spec-Driven Development用の設定・仕様書・ステアリング
- **.venv/**: 開発用のPython仮想環境（バージョン管理対象外）
- **API/**: gRPC Protocol Buffers定義とコード生成スクリプト
- **Blender/**: Blenderアドオンのソースコード
- **Krita/**: Kritaプラグインのソースコード

## Subdirectory Structures

### Blender Addon (`Blender/`)

```
Blender/
├── operator/                 # オペレータークラス（サブディレクトリ）
│   ├── layer.py             # レイヤー操作オペレーター
│   └── ucupaint.py          # Ucupaint連携オペレーター
├── __init__.py              # アドオンエントリーポイント（登録/解除）
├── blender_manifest.toml    # Blender 4.5+ アドオンマニフェスト
├── layer.py                 # レイヤーデータモデル
├── operators.py             # メインオペレータークラス群
├── properties.py            # Blenderプロパティ定義（AddonProperties等）
├── rpc_server.py            # gRPCサーバー実装（非同期）
├── rpc_service.py           # gRPCサービス実装（BlenderBase継承）
├── ui_panels.py             # UIパネル定義（3D Viewportサイドバー）
└── ucupaint_api.py          # Ucupaintアドオン連携API
```

#### 主要ファイルの責務

| ファイル | 責務 |
|---------|------|
| `__init__.py` | アドオン登録/解除、bl_info定義、クラスリスト管理 |
| `properties.py` | シーンプロパティ、UIプロパティグループ定義 |
| `operators.py` | Blenderオペレーター（bpy.types.Operator継承） |
| `ui_panels.py` | UIパネル（bpy.types.Panel継承）、サイドバー配置 |
| `rpc_server.py` | gRPCサーバー起動/停止、スレッド管理 |
| `rpc_service.py` | gRPCサービスメソッド実装（betterproto ServiceBase） |
| `layer.py` | レイヤーデータクラス、レイヤー管理ロジック |
| `ucupaint_api.py` | 外部アドオン（Ucupaint）との連携 |

### Krita Plugin (`Krita/`)

```
Krita/
├── BlenderKritaLayerTransfer/    # プラグイン本体ディレクトリ
│   ├── __init__.py              # プラグインエントリーポイント
│   ├── context.py               # グローバルコンテキスト管理
│   ├── layer.py                 # レイヤーデータモデル
│   ├── operations.py            # ビジネスロジック実装
│   ├── rpc_client.py            # gRPCクライアント実装
│   └── ui.py                    # PyQt5 Docker UI実装
└── BlenderKritaLayerTransfer.desktop  # Kritaプラグイン定義ファイル
```

#### 主要ファイルの責務

| ファイル | 責務 |
|---------|------|
| `__init__.py` | Krita Extension登録、DockWidget登録 |
| `ui.py` | PyQt5 UI実装（BLTDocker）、シグナル/スロット接続 |
| `operations.py` | ビジネスロジック（Ping, レイヤー転送, 設定保存等） |
| `rpc_client.py` | gRPCクライアント通信実装 |
| `layer.py` | レイヤーデータ構造、Krita APIラッパー |
| `context.py` | プラグイン内共有データ管理（設定値等） |

### API Directory (`API/`)

```
API/
├── gen/                      # 生成されたコード（.gitignore推奨）
│   └── python/
│       └── layer_transfer/  # betterproto生成スタブ
│           ├── __init__.py
│           └── ...
├── proto/                    # Protocol Buffers定義（推定）
│   └── layer_transfer.proto
└── generate_stubs.py         # スタブ生成スクリプト
```

※ 注: `API/` ディレクトリの詳細構造は推定です。実際の実装で確認が必要です。

## Code Organization Patterns

### Blender Addon パターン

#### 1. Operator パターン
```python
# operators.py
class OBJECT_OT_example(bpy.types.Operator):
    bl_idname = "object.example"
    bl_label = "Example Operator"

    def execute(self, context):
        # ビジネスロジック
        return {'FINISHED'}
```

#### 2. Panel パターン
```python
# ui_panels.py
class VIEW3D_PT_krita_transfer(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Krita Transfer'
    bl_label = "Krita Transfer"

    def draw(self, context):
        # UI描画
        layout = self.layout
        layout.operator("object.example")
```

#### 3. Property Group パターン
```python
# properties.py
class AddonProperties(bpy.types.PropertyGroup):
    host: bpy.props.StringProperty(default="localhost")
    port: bpy.props.IntProperty(default=50051)
```

#### 4. gRPC Service パターン
```python
# rpc_service.py
class BlenderServiceImpl(BlenderBase):
    async def Ping(self, request):
        # サービス実装
        return PingResponse(message="pong")
```

### Krita Plugin パターン

#### 1. Docker Widget パターン
```python
# ui.py
class BLTDocker(DockWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Blender Layer Transfer")
        self.setup_ui()
```

#### 2. Operations 分離パターン
```python
# operations.py
class Operations:
    def action_ping(self):
        # ビジネスロジック実装
        # UIから独立した処理
```

#### 3. Context 共有パターン
```python
# context.py
class Context:
    def __init__(self):
        self._data = {}

    def set(self, key, value):
        self._data[key] = value

    def get(self, key):
        return self._data.get(key)

ctx = Context()  # グローバルインスタンス
```

## File Naming Conventions

### Python ファイル
- **スネークケース**: `rpc_server.py`, `ui_panels.py`, `layer_operators.py`
- **命名規則**:
  - オペレーター: `operators.py` または `operator/*.py`
  - UI: `ui_*.py`
  - RPC関連: `rpc_*.py`
  - データモデル: `layer.py`, `properties.py`

### Blender クラス命名
- **Operator**: `CATEGORY_OT_name` (例: `OBJECT_OT_krita_transfer`)
- **Panel**: `SPACE_PT_name` (例: `VIEW3D_PT_krita_transfer`)
- **PropertyGroup**: `CamelCase` + `Properties` (例: `AddonProperties`)

### Krita クラス命名
- **Extension**: `CamelCase` + `Extension` (例: `BLTExtension`)
- **Docker**: `CamelCase` + `Docker` (例: `BLTDocker`)
- **Operations**: `CamelCase` (例: `Operations`)

## Import Organization

### Blender Addon

#### 標準ライブラリ → Blender API → ローカルモジュール
```python
# __init__.py
import sys
import os

import bpy
from bpy.types import Context

from .ui_panels import ui_classes
from .properties import property_classes, AddonProperties
from .operators import operator_classes
```

### Krita Plugin

#### PyQt5 → Krita API → ローカルモジュール
```python
# ui.py
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *

from krita import *

from .operations import Operations
```

### API スタブ

#### 絶対パスをsys.pathに追加
```python
# rpc_server.py
import sys
from pathlib import Path

api_dir = Path(__file__).parent.parent / "API" / "gen" / "python"
sys.path.insert(0, str(api_dir))

from layer_transfer import BlenderBase
```

## Key Architectural Principles

### 1. 関心の分離 (Separation of Concerns)

- **UI**: `ui_panels.py` (Blender), `ui.py` (Krita)
- **ビジネスロジック**: `operators.py` (Blender), `operations.py` (Krita)
- **データモデル**: `properties.py`, `layer.py`
- **通信層**: `rpc_server.py`, `rpc_service.py`, `rpc_client.py`

### 2. 非同期処理

- **Blender**: asyncio + threading でgRPCサーバーを別スレッド実行
- **Krita**: PyQt5イベントループと協調してgRPC通信

### 3. クラス登録パターン

```python
# __init__.py
classes = property_classes + ui_classes + operator_classes

def register():
    for cls in classes:
        bpy.utils.register_class(cls)

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
```

### 4. コンテキスト依存の最小化

- Blenderオペレーターは `context` から必要な情報を取得
- プロパティはシーンに保存（`bpy.types.Scene.layer_transfer_props`）

### 5. エラーハンドリング

- try-except でエラーキャッチ
- ログ出力（Blender: print/logger, Krita: Docker UI ログエリア）
- ユーザーへのフィードバック（オペレーターの `self.report()`）

### 6. モジュール性

- 各機能が独立したファイルに分離
- 相互依存を最小化
- 外部アドオン連携（Ucupaint）はオプショナル

### 7. Protocol Buffers による型安全性

- betterproto でPython型ヒント付きスタブ生成
- mypy-protobuf で静的型チェック

### 8. 設定の永続化

- Blender: シーンプロパティに保存（.blendファイル）
- Krita: ドキュメントメタデータに保存（.kraファイル）

## Module Dependencies

### Blender Addon 依存関係

```
__init__.py
├── properties.py (property_classes, AddonProperties)
├── ui_panels.py (ui_classes)
└── operators.py (operator_classes)
    ├── rpc_server.py (start_server, stop_server)
    ├── rpc_service.py (BlenderServiceImpl)
    ├── layer.py (Layer classes)
    └── ucupaint_api.py (Ucupaint integration)
```

### Krita Plugin 依存関係

```
__init__.py (BLTExtension)
├── ui.py (BLTDocker)
│   └── operations.py (Operations)
│       ├── rpc_client.py (gRPC client)
│       ├── layer.py (Layer classes)
│       └── context.py (ctx singleton)
└── context.py (ctx singleton)
```

## Testing Strategy

### テスト実装の方針（今後の実装）

1. **単体テスト**
   - `layer.py`: データモデルのテスト
   - `rpc_service.py`: サービスメソッドのモックテスト

2. **統合テスト**
   - Blender⇔Krita間のgRPC通信テスト
   - レイヤー転送の End-to-End テスト

3. **UI テスト**
   - Blender: bpy.ops 呼び出しテスト
   - Krita: PyQt5 QTest フレームワーク

### テストファイル配置（推奨）

```
tests/
├── blender/
│   ├── test_operators.py
│   ├── test_rpc_service.py
│   └── test_layer.py
└── krita/
    ├── test_operations.py
    ├── test_rpc_client.py
    └── test_layer.py
```

## Documentation Standards

### コメント規約

- **日本語コメント**: ユーザー向け説明、ビジネスロジック
- **Docstring**: 関数・クラスの説明（日本語）
- **型ヒント**: Python 3.13+ 型アノテーション使用

### Docstring フォーマット

```python
def example_function(param1: str, param2: int) -> bool:
    """関数の簡潔な説明

    Args:
        param1: パラメータ1の説明
        param2: パラメータ2の説明

    Returns:
        bool: 戻り値の説明
    """
    return True
```
