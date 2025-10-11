# 技術設計書: エラーレスポンス保証

## Overview

本機能は、Kritaからのリクエストで実行した処理がBlender上でエラーになった際に、エラーレスポンスが確実に返却されるようにするエラーハンドリング機構を提供する。現在のシステムでは一部のエラーケースでレスポンスが返らない、またはタイムアウトが発生する問題があり、Krita側で適切なエラー処理ができない状況が存在する。本設計により、すべてのエラーケースで適切なgRPCステータスコードとエラーメッセージを返却し、クライアント側での堅牢なエラーハンドリングを実現する。

**Purpose:** Blender gRPCサービスにおけるエラーハンドリング機構を強化し、すべてのエラーケースで適切なgRPCレスポンスを返却する。

**Users:** Kritaプラグインユーザー、Blender gRPCサービス開発者、システム管理者が、エラー発生時に適切な情報を取得し、問題の診断と対処を迅速に行える。

**Impact:** 現在の`rpc_service.py`のエラーハンドリングを強化し、`operations.py`（Krita側）でのエラー表示処理を改善する。既存のエラー処理コードを拡張する形で実装し、後方互換性を維持する。

### Goals
- すべてのエラーケースで適切なgRPCステータスコードを返却する
- エラー情報に詳細なメッセージとコンテキストを含める
- タイムアウトを適切にハンドリングし、クライアントが無期限に待機しないようにする
- Krita側でユーザーフレンドリーなエラーメッセージを表示する
- エラー発生状況を追跡可能にするログ出力を実装する

### Non-Goals
- エラーの自動リカバリ機能（将来の拡張として検討）
- エラー統計の収集とダッシュボード表示
- ネットワークレベルのリトライ機構（grpclibの既存機能を利用）
- エラーレスポンスのローカライゼーション（現時点では日本語のみ）

## Architecture

### 既存アーキテクチャ分析

現在のシステムは以下の構造を持つ:

```
Krita Plugin (Client)          Blender Addon (Server)
├── operations.py              ├── rpc_service.py (BlenderService)
│   └── _run_async()           │   ├── ping()
│       └── GRPCError処理      │   ├── push_structure()
├── rpc_client.py              │   └── save_all_images()
│   └── BlenderRPCClient       ├── layer_sync.py
└── ui.py                      │   ├── _check_ucupaint_enabled()
                               │   └── create_layers()
                               └── ucupaint_api.py
```

**既存のエラーハンドリング:**
- `rpc_service.py`: 各サービスメソッド内で`try-except`を使用し、`ErrorInfo`をレスポンスに含める
- `operations.py`: `_run_async()`内でGRPCErrorをキャッチし、ステータスに応じたメッセージを表示
- `layer_sync.py`: `LayerSyncError`カスタム例外を定義し、Ucupaint無効時にエラーを返す

**問題点:**
- 一部のエラーケースでgRPC例外が適切にキャッチされず、レスポンスが返らない
- エラー情報が不十分で、クライアント側での原因特定が困難
- タイムアウトハンドリングが一貫性に欠ける
- ログ出力が統一されておらず、エラー追跡が困難

### 高Level Architecture

```mermaid
graph TB
    subgraph "Krita Client"
        UI[ui.py]
        OPS[operations.py]
        RPC_CLIENT[rpc_client.py]
    end

    subgraph "Blender Server"
        RPC_SERVICE[rpc_service.py]
        ERROR_HANDLER[error_handler.py]
        LAYER_SYNC[layer_sync.py]
        UCUPAINT[ucupaint_api.py]
    end

    UI --> OPS
    OPS --> RPC_CLIENT
    RPC_CLIENT -->|gRPC Request| RPC_SERVICE
    RPC_SERVICE --> ERROR_HANDLER
    RPC_SERVICE --> LAYER_SYNC
    LAYER_SYNC --> UCUPAINT
    ERROR_HANDLER -->|Format Error| RPC_SERVICE
    RPC_SERVICE -->|gRPC Response| RPC_CLIENT
    RPC_CLIENT --> OPS
    OPS -->|Display Error| UI
```

### Technology Alignment

本機能は既存の技術スタックに完全に準拠する:

- **gRPC通信**: grpclib + betterproto（既存）
- **エラーハンドリング**: Python標準の例外処理 + gRPC Status Codes
- **ログ出力**: Python標準のloggingモジュール（既存のlogger使用）
- **タイムアウト制御**: asyncio + grpclibのdeadline機能

**新規依存関係**: なし（既存のライブラリのみ使用）

### Key Design Decisions

#### 1. エラーハンドリングデコレータパターンの採用

**Decision:** サービスメソッドをデコレータでラップし、統一的なエラーハンドリングを実装する。

**Context:** 現在の`rpc_service.py`では各メソッド内で個別に`try-except`を記述しており、エラーハンドリングロジックが重複している。

**Alternatives:**
- **個別のtry-except**: 各メソッドで独立してエラー処理を実装（現状）
- **ベースクラスでの統一処理**: BlenderBase継承時に共通処理を実装
- **デコレータパターン**: メソッドをデコレータでラップして統一処理

**Selected Approach:** デコレータパターン

各サービスメソッドに`@handle_grpc_errors`デコレータを適用し、例外を適切なgRPCエラーに変換する。

```python
@handle_grpc_errors
async def push_structure(self, request: PushStructureRequest) -> PushStructureResponse:
    # ビジネスロジック
    pass
```

**Rationale:**
- 既存コードへの影響が最小限（デコレータを追加するのみ）
- エラーハンドリングロジックの重複を排除
- 各メソッドのビジネスロジックが明確になる
- 新規メソッド追加時も一貫したエラーハンドリングを強制できる

**Trade-offs:**
- 利点: コードの重複削減、保守性向上、一貫性の確保
- 欠点: デコレータの動作を理解する必要がある、デバッグ時にスタックトレースが深くなる

#### 2. gRPC Status Codeマッピング戦略

**Decision:** Python例外の種類に基づいて適切なgRPC Status Codeに変換するマッピング関数を実装する。

**Context:** 現在のシステムでは例外が発生した場合、一律で`ErrorInfo`に変換されているが、gRPC Status Codeは明示的に設定されていない。クライアント側で適切なエラー処理を行うには、エラーの種類に応じた適切なステータスコードが必要。

**Alternatives:**
- **手動マッピング**: 各例外キャッチ箇所で個別にステータスコードを指定
- **例外クラス拡張**: カスタム例外にステータスコード属性を持たせる
- **マッピング辞書**: 例外タイプとステータスコードの対応表を作成

**Selected Approach:** マッピング関数 + カスタム例外クラス

```python
def map_exception_to_grpc_status(exc: Exception) -> tuple[Status, str]:
    if isinstance(exc, FileNotFoundError):
        return Status.NOT_FOUND, f"ファイルが見つかりません: {exc}"
    elif isinstance(exc, LayerSyncError):
        if "Ucupaint" in str(exc):
            return Status.FAILED_PRECONDITION, str(exc)
    elif isinstance(exc, ValueError):
        return Status.INVALID_ARGUMENT, f"不正な引数: {exc}"
    elif isinstance(exc, asyncio.TimeoutError):
        return Status.DEADLINE_EXCEEDED, f"処理がタイムアウトしました: {exc}"
    else:
        return Status.UNKNOWN, f"予期しないエラー: {exc}"
```

**Rationale:**
- 例外の種類に応じて適切なgRPCステータスコードを自動的に選択
- 既存の例外クラス（LayerSyncError等）を活用
- クライアント側でステータスコードに基づいた条件分岐が可能

**Trade-offs:**
- 利点: 一貫性のあるステータスコード返却、クライアント側の処理が明確
- 欠点: マッピング関数のメンテナンスが必要、新しい例外タイプの追加時に更新が必要

#### 3. タイムアウト管理の階層化

**Decision:** 操作の種類に応じて異なるタイムアウト値を適用し、asyncio.wait_forでタイムアウトを強制する。

**Context:** 現在、タイムアウトはKrita側の`_run_async()`でリクエストごとに指定されているが、Blender側では長時間実行される処理（画像読み込み、Ucupaint API呼び出し）がタイムアウトせずに無期限に実行される可能性がある。

**Alternatives:**
- **グローバルタイムアウト**: すべての操作に同じタイムアウト値を適用
- **操作別タイムアウト**: 操作の種類に応じて異なるタイムアウト値を設定（選択）
- **タイムアウトなし**: タイムアウトを設定せず、クライアント側のみで制御

**Selected Approach:** 操作別タイムアウト + asyncio.wait_for

```python
TIMEOUTS = {
    "file_io": 10.0,
    "ucupaint_api": 30.0,
    "default": 5.0,
}

async def load_image_with_timeout(filepath: str) -> Image:
    return await asyncio.wait_for(
        load_image(filepath),
        timeout=TIMEOUTS["file_io"]
    )
```

**Rationale:**
- 操作の複雑さに応じて適切なタイムアウト値を設定
- 長時間実行される可能性のある処理を明示的にタイムアウト
- クライアント側とサーバー側の両方でタイムアウトを管理

**Trade-offs:**
- 利点: きめ細かいタイムアウト制御、無期限待機の防止
- 欠点: タイムアウト値の調整が必要、処理時間が予測しにくい操作では調整が困難

## System Flows

### エラーハンドリングフロー

```mermaid
sequenceDiagram
    participant K as Krita Client
    participant RPC as rpc_service.py
    participant EH as error_handler.py
    participant LS as layer_sync.py
    participant UC as ucupaint_api.py

    K->>RPC: push_structure(request)
    activate RPC

    RPC->>LS: create_layers(context, layers, directory)
    activate LS

    LS->>LS: _check_ucupaint_enabled()
    alt Ucupaint無効
        LS-->>LS: raise LayerSyncError
        LS->>EH: 例外をキャッチ
        activate EH
        EH->>EH: map_exception_to_grpc_status()
        EH-->>RPC: Status.FAILED_PRECONDITION + メッセージ
        deactivate EH
        RPC-->>K: gRPC Error Response
    else Ucupaint有効
        LS->>UC: API呼び出し
        alt ファイルエラー
            UC-->>LS: FileNotFoundError
            LS->>EH: 例外をキャッチ
            activate EH
            EH->>EH: map_exception_to_grpc_status()
            EH-->>RPC: Status.NOT_FOUND + メッセージ
            deactivate EH
            RPC-->>K: gRPC Error Response
        else タイムアウト
            UC-->>LS: asyncio.TimeoutError
            LS->>EH: 例外をキャッチ
            activate EH
            EH->>EH: map_exception_to_grpc_status()
            EH-->>RPC: Status.DEADLINE_EXCEEDED + メッセージ
            deactivate EH
            RPC-->>K: gRPC Error Response
        else 成功
            UC-->>LS: 成功
            LS-->>RPC: (success_count, errors)
            deactivate LS
            RPC-->>K: PushStructureResponse
        end
    end
    deactivate RPC
```

### クライアント側エラー表示フロー

```mermaid
flowchart TD
    A[operations._run_async実行] --> B{例外発生?}
    B -->|No| C[on_success実行]
    B -->|Yes| D{GRPCError?}
    D -->|Yes| E[e.statusを確認]
    D -->|No| F[一般例外処理]

    E --> G{Status種別}
    G -->|DEADLINE_EXCEEDED| H[タイムアウトメッセージ表示]
    G -->|UNAVAILABLE| I[接続失敗メッセージ表示]
    G -->|FAILED_PRECONDITION| J[前提条件エラーメッセージ表示]
    G -->|NOT_FOUND| K[ファイル未検出メッセージ表示]
    G -->|その他| L[汎用エラーメッセージ表示]

    H --> M[self.log呼び出し]
    I --> M
    J --> M
    K --> M
    L --> M
    F --> M
    C --> M
```

## Requirements Traceability

| 要件 | 要件概要 | コンポーネント | インターフェース | フロー |
|------|---------|--------------|----------------|--------|
| 1.1 | Python例外をUNKNOWNで返却 | error_handler.py | map_exception_to_grpc_status() | エラーハンドリングフロー |
| 1.2 | bpy例外をINTERNALで返却 | error_handler.py | map_exception_to_grpc_status() | エラーハンドリングフロー |
| 1.3 | Ucupaint無効をFAILED_PRECONDITIONで返却 | layer_sync.py + error_handler.py | _check_ucupaint_enabled() | エラーハンドリングフロー |
| 1.4 | ファイル未検出をNOT_FOUNDで返却 | error_handler.py | map_exception_to_grpc_status() | エラーハンドリングフロー |
| 1.5 | 不正パラメータをINVALID_ARGUMENTで返却 | error_handler.py | map_exception_to_grpc_status() | エラーハンドリングフロー |
| 2.1 | 例外メッセージを含める | error_handler.py | format_error_message() | エラーハンドリングフロー |
| 2.2 | デバッグ時にスタックトレース含める | error_handler.py | format_error_details() | エラーハンドリングフロー |
| 2.3 | bpy操作名を含める | error_handler.py | format_error_message() | エラーハンドリングフロー |
| 2.4 | ファイルパスを含める | error_handler.py | format_error_message() | エラーハンドリングフロー |
| 3.1 | 実行時間超過をDEADLINE_EXCEEDEDで返却 | error_handler.py | handle_grpc_errors() | エラーハンドリングフロー |
| 3.2 | 実行時間と制限時間を含める | error_handler.py | format_timeout_message() | エラーハンドリングフロー |
| 3.3 | ファイルI/Oタイムアウト適用 | layer_sync.py | load_image_with_timeout() | エラーハンドリングフロー |
| 3.4 | Ucupaint APIタイムアウト適用 | layer_sync.py | create_layers() | エラーハンドリングフロー |
| 4.1-4.5 | クライアント側エラー表示 | operations.py | _run_async() | クライアント側エラー表示フロー |
| 5.1-5.4 | ロギングとモニタリング | error_handler.py | log_error() | エラーハンドリングフロー |

## Components and Interfaces

### Blenderサーバー側コンポーネント

#### error_handler.py（新規）

**Responsibility & Boundaries**
- **Primary Responsibility**: Blender gRPCサービス内で発生する例外を適切なgRPCエラーレスポンスに変換する
- **Domain Boundary**: エラーハンドリング層（横断的関心事）
- **Data Ownership**: エラー情報のフォーマットとログ出力
- **Transaction Boundary**: エラー処理はトランザクション外（読み取り専用）

**Dependencies**
- **Inbound**: rpc_service.py, layer_sync.py
- **Outbound**: Python標準logging, grpclib.Status
- **External**: なし

**Contract Definition**

```python
# デコレータ
def handle_grpc_errors(func: Callable) -> Callable:
    """gRPCサービスメソッドのエラーハンドリングデコレータ

    Preconditions:
        - funcは非同期関数である
        - funcは適切な型ヒントを持つ

    Postconditions:
        - すべての例外が適切なgRPCエラーに変換される
        - エラーログが出力される

    Invariants:
        - レスポンスは必ず返却される（例外は伝播しない）
    """
    pass

# 例外マッピング
def map_exception_to_grpc_status(exc: Exception) -> tuple[Status, str]:
    """Python例外をgRPC Status Codeにマッピング

    Preconditions:
        - excは有効なExceptionインスタンスである

    Postconditions:
        - 適切なStatus Codeとメッセージが返される

    Returns:
        (Status, error_message)
    """
    pass

# エラーメッセージフォーマット
def format_error_message(
    exc: Exception,
    context: dict[str, Any]
) -> str:
    """エラーメッセージをフォーマット

    Preconditions:
        - excは有効なExceptionインスタンスである
        - contextは必要な情報を含む

    Postconditions:
        - ユーザーフレンドリーなエラーメッセージが生成される

    Returns:
        フォーマット済みエラーメッセージ
    """
    pass

# エラー詳細情報フォーマット
def format_error_details(
    exc: Exception,
    include_stacktrace: bool = False
) -> str:
    """エラー詳細情報をフォーマット

    Preconditions:
        - excは有効なExceptionインスタンスである

    Postconditions:
        - デバッグ用詳細情報が生成される

    Returns:
        フォーマット済み詳細情報
    """
    pass

# タイムアウトメッセージ
def format_timeout_message(
    operation: str,
    elapsed_time: float,
    timeout: float
) -> str:
    """タイムアウトメッセージをフォーマット

    Returns:
        タイムアウトメッセージ
    """
    pass

# ロギング
def log_error(
    method_name: str,
    status: Status,
    message: str,
    details: str = ""
) -> None:
    """エラーログを出力

    Preconditions:
        - loggerが初期化されている

    Postconditions:
        - エラーログがBlenderコンソールに出力される

    Invariants:
        - ログレベルはERROR以上
    """
    pass
```

#### rpc_service.py（既存、変更）

**Responsibility & Boundaries**
- **Primary Responsibility**: gRPCサービスメソッドの実装とリクエスト処理
- **Domain Boundary**: gRPCサービス層
- **Data Ownership**: なし（ドメインロジックはlayer_syncに委譲）
- **Transaction Boundary**: なし（Blender操作はメインスレッドで実行）

**Dependencies**
- **Inbound**: rpc_client.py（Krita側）
- **Outbound**: layer_sync.py, error_handler.py（新規）
- **External**: betterproto生成スタブ

**Integration Strategy**
- **Modification Approach**: 各サービスメソッドに`@handle_grpc_errors`デコレータを追加
- **Backward Compatibility**: レスポンス形式は変更しない（既存の`ErrorInfo`を使用）
- **Migration Path**: 段階的にデコレータを適用（既存のtry-exceptも一時的に残す）

**Contract Definition**

```python
class BlenderService(BlenderBase):
    @handle_grpc_errors
    async def ping(self, request: PingRequest) -> PingResponse:
        """Pingリクエストを処理

        Preconditions: なし
        Postconditions: タイムスタンプを含むレスポンスを返す
        Errors: 通常発生しない
        """
        pass

    @handle_grpc_errors
    async def push_structure(
        self,
        request: PushStructureRequest
    ) -> PushStructureResponse:
        """レイヤー構造を受信してucupaintに同期

        Preconditions:
            - requestにレイヤー構造とディレクトリが含まれる

        Postconditions:
            - レイヤーがucupaintに作成される
            - 成功/失敗が返される

        Errors:
            - LayerSyncError: Ucupaint無効 → FAILED_PRECONDITION
            - FileNotFoundError: 画像ファイル未検出 → NOT_FOUND
            - ValueError: 不正なパラメータ → INVALID_ARGUMENT
            - TimeoutError: タイムアウト → DEADLINE_EXCEEDED
            - Exception: その他エラー → UNKNOWN/INTERNAL
        """
        pass
```

#### layer_sync.py（既存、変更）

**Responsibility & Boundaries**
- **Primary Responsibility**: レイヤー構造の平坦化とucupaintへの同期
- **Domain Boundary**: レイヤー同期ドメイン
- **Data Ownership**: レイヤー構造データの変換
- **Transaction Boundary**: Blenderメインスレッドでの実行

**Dependencies**
- **Inbound**: rpc_service.py
- **Outbound**: ucupaint_api.py, bpy（Blender API）
- **External**: なし

**Integration Strategy**
- **Modification Approach**: タイムアウト処理を追加、既存のエラー処理は維持
- **Backward Compatibility**: 関数シグネチャは変更しない
- **Migration Path**: 新しいタイムアウト処理を段階的に追加

**Contract Definition**

```python
# タイムアウト付き画像読み込み（新規）
async def load_image_with_timeout(
    filepath: str,
    timeout: float = 10.0
) -> Image:
    """タイムアウト付きで画像を読み込む

    Preconditions:
        - filepathが有効なパス文字列である

    Postconditions:
        - 成功時: bpy.types.Imageインスタンスが返される
        - タイムアウト時: asyncio.TimeoutErrorが発生

    Errors:
        - FileNotFoundError: ファイルが存在しない
        - asyncio.TimeoutError: タイムアウト超過
    """
    pass

# 既存関数（変更）
def create_layers(
    context: Context,
    layers: list[Layer],
    directory: str
) -> tuple[int, list[ErrorInfo]]:
    """平坦化されたレイヤー構造からucupaintのレイヤー構造を構築

    Preconditions:
        - contextが有効なBlenderコンテキストである
        - layersが平坦化済みである
        - directoryが有効なパス文字列である

    Postconditions:
        - レイヤーがucupaintに作成される
        - 成功数とエラーリストが返される

    Errors:
        - LayerSyncError: Ucupaint無効
        - FileNotFoundError: 画像ファイル未検出
        - Exception: その他エラー

    Integration:
        - タイムアウト処理を追加
        - 既存のエラー処理は維持
    """
    pass
```

### Kritaクライアント側コンポーネント

#### operations.py（既存、変更）

**Responsibility & Boundaries**
- **Primary Responsibility**: gRPCクライアント操作とエラー表示
- **Domain Boundary**: クライアント側操作層
- **Data Ownership**: UI状態とエラーメッセージ
- **Transaction Boundary**: なし

**Dependencies**
- **Inbound**: ui.py
- **Outbound**: rpc_client.py, layer.py
- **External**: grpclib

**Integration Strategy**
- **Modification Approach**: `_run_async()`のエラー処理を拡張
- **Backward Compatibility**: 既存の処理を維持
- **Migration Path**: 新しいステータスコードハンドリングを追加

**Contract Definition**

```python
# 既存メソッド（変更）
def _run_async(
    self,
    async_func: Callable,
    *args,
    on_success: Optional[Callable] = None,
    on_error: Optional[Callable] = None,
    request_type: Optional[str] = None
) -> None:
    """非同期関数を同期的に実行（エラーハンドリング強化版）

    Preconditions:
        - async_funcが有効な非同期関数である

    Postconditions:
        - 成功時: on_successが呼ばれる
        - エラー時: 適切なエラーメッセージが表示される

    Integration:
        - 新しいgRPC Status Codeに対応したエラーメッセージを追加
        - FAILED_PRECONDITION, INVALID_ARGUMENTなどを処理
    """
    pass
```

**Error Handling Table:**

| Status Code | エラーメッセージ | ユーザー対処方法 |
|------------|----------------|----------------|
| DEADLINE_EXCEEDED | タイムアウト（{timeout}秒超過） | タイムアウト値を増やす |
| UNAVAILABLE | 接続失敗 ({host}:{port}) | Blenderサーバーを起動 |
| FAILED_PRECONDITION | Ucupaintアドオンが有効化されていません | Ucupaintを有効化 |
| NOT_FOUND | 指定されたファイルが見つかりません | ファイルパスを確認 |
| INVALID_ARGUMENT | 不正な引数です | 入力値を確認 |
| UNKNOWN | 予期しないエラーが発生しました | ログを確認 |

## Error Handling

### Error Strategy

本システムでは、以下の3層でエラーハンドリングを実施する:

1. **Blender Server層**: Python例外をgRPC Status Codeに変換
2. **gRPC通信層**: grpclibの機能でネットワークエラーをハンドリング
3. **Krita Client層**: gRPC Status Codeをユーザーフレンドリーなメッセージに変換

### Error Categories and Responses

#### User Errors（4xx相当）

| エラータイプ | gRPC Status | 発生条件 | レスポンス | リカバリ |
|------------|------------|---------|----------|---------|
| 不正な引数 | INVALID_ARGUMENT | リクエストパラメータが不正 | エラーメッセージを表示 | ユーザーが入力を修正 |
| ファイル未検出 | NOT_FOUND | 画像ファイルが存在しない | ファイルパスを表示 | ファイルを確認・配置 |
| 前提条件エラー | FAILED_PRECONDITION | Ucupaintアドオンが無効 | アドオン有効化を促す | アドオンを有効化 |

#### System Errors（5xx相当）

| エラータイプ | gRPC Status | 発生条件 | レスポンス | リカバリ |
|------------|------------|---------|----------|---------|
| 内部エラー | INTERNAL | Blender API呼び出し失敗 | エラー詳細を表示 | 再試行またはログ確認 |
| タイムアウト | DEADLINE_EXCEEDED | 処理時間超過 | タイムアウト値を表示 | タイムアウト値を増やす |
| サービス利用不可 | UNAVAILABLE | サーバー接続失敗 | 接続先を表示 | サーバーを起動 |
| 不明なエラー | UNKNOWN | 予期しない例外 | 例外メッセージを表示 | ログを確認してバグ報告 |

#### Business Logic Errors（422相当）

| エラータイプ | gRPC Status | 発生条件 | レスポンス | リカバリ |
|------------|------------|---------|----------|---------|
| レイヤー同期エラー | INTERNAL | Ucupaint API呼び出し失敗 | エラー詳細を表示 | 再試行またはデータ確認 |

### エラー処理フロー図

```mermaid
flowchart TD
    A[例外発生] --> B{例外タイプ判定}
    B -->|FileNotFoundError| C[Status.NOT_FOUND]
    B -->|ValueError| D[Status.INVALID_ARGUMENT]
    B -->|LayerSyncError + Ucupaint| E[Status.FAILED_PRECONDITION]
    B -->|asyncio.TimeoutError| F[Status.DEADLINE_EXCEEDED]
    B -->|bpy例外| G[Status.INTERNAL]
    B -->|その他| H[Status.UNKNOWN]

    C --> I[format_error_message]
    D --> I
    E --> I
    F --> J[format_timeout_message]
    G --> I
    H --> I

    I --> K[log_error]
    J --> K
    K --> L[gRPC Error Response返却]
```

### Monitoring

#### ログ出力仕様

**ログレベル:**
- **ERROR**: エラー発生時
- **WARNING**: 警告（Ucupaint無効など）
- **INFO**: 通常の処理完了
- **DEBUG**: デバッグモード時の詳細情報

**ログフォーマット:**
```
[タイムスタンプ] [レベル] [gRPCメソッド名] [ステータスコード] エラーメッセージ
詳細情報（オプション）
スタックトレース（デバッグモード時）
```

**例:**
```
[2025-10-11 13:30:45] [ERROR] [push_structure] [FAILED_PRECONDITION] Ucupaintアドオンが有効化されていません
Details: Layer sync failed at _check_ucupaint_enabled()
```

**ログ出力先:**
- Blender: システムコンソール（Windowsの場合: Window > Toggle System Console）
- Krita: Docker UIのログエリア

## Testing Strategy

### Unit Tests

#### Blender Server側
1. **error_handler.py**: 例外マッピング関数のテスト
   - 各例外タイプが正しいStatus Codeにマッピングされることを検証
   - エラーメッセージフォーマットの正確性を検証
2. **rpc_service.py**: デコレータ動作テスト
   - デコレータが正しく例外をキャッチすることを検証
   - レスポンスが必ず返却されることを検証
3. **layer_sync.py**: タイムアウト処理テスト
   - `load_image_with_timeout()`が指定時間でタイムアウトすることを検証
   - タイムアウト時に適切な例外が発生することを検証

#### Krita Client側
1. **operations.py**: エラーメッセージ表示テスト
   - 各Status Codeに対して適切なメッセージが表示されることを検証
   - `_run_async()`のエラーハンドリングロジックを検証

### Integration Tests

1. **Ucupaint無効時のエラー処理**: Ucupaintアドオンを無効化した状態でレイヤー構造を送信し、FAILED_PRECONDITIONが返ることを検証
2. **ファイル未検出時のエラー処理**: 存在しない画像ファイルパスを指定してリクエストを送信し、NOT_FOUNDが返ることを検証
3. **タイムアウト処理**: 長時間実行される処理をシミュレートし、DEADLINE_EXCEEDEDが返ることを検証
4. **接続エラー処理**: Blenderサーバーを停止した状態でリクエストを送信し、UNAVAILABLEが返ることを検証

### E2E Tests

1. **正常系フロー**: レイヤー構造を正常に送信し、ucupaintにレイヤーが作成されることを確認
2. **エラーリカバリフロー**: エラー発生後、ユーザーが対処（Ucupaint有効化等）してリトライし、成功することを確認
3. **タイムアウトリカバリフロー**: タイムアウト発生後、タイムアウト値を増やしてリトライし、成功することを確認

### Performance/Load Tests

1. **大量レイヤー処理**: 100個以上のレイヤーを含む構造を送信し、タイムアウトせずに処理されることを確認
2. **大容量画像処理**: 10MB以上の画像ファイルを含むレイヤーを送信し、適切にタイムアウトが適用されることを確認
3. **連続リクエスト処理**: 連続して複数のリクエストを送信し、各リクエストで適切にエラーハンドリングが動作することを確認

## Security Considerations

### 情報漏洩の防止

**問題**: エラーメッセージに機密情報（ファイルパス、スタックトレース）が含まれる可能性がある。

**対策**:
- 本番環境ではスタックトレースをメタデータに含めない（デバッグモード時のみ）
- ファイルパスは相対パスまたはファイル名のみを表示
- エラーメッセージに機密情報が含まれないようサニタイズ

### DoS攻撃の防止

**問題**: 大量のリクエストやタイムアウトを引き起こすリクエストによる攻撃。

**対策**:
- タイムアウトを適切に設定し、長時間実行される処理を中断
- リクエストサイズの制限（grpclibのデフォルト設定を使用）

### 入力検証

**問題**: 不正なパラメータによるエラーや予期しない動作。

**対策**:
- リクエストパラメータのバリデーション（Protocol Buffersの型安全性を活用）
- ファイルパスのサニタイズ（パストラバーサル攻撃の防止）
- レイヤー数の上限設定（過度なメモリ消費の防止）

## Performance & Scalability

### パフォーマンス目標

- **Ping応答時間**: 100ms以内
- **レイヤー構造送信**: 10レイヤーあたり1秒以内
- **画像読み込みタイムアウト**: 10秒（デフォルト）
- **Ucupaint API呼び出しタイムアウト**: 30秒（デフォルト）

### スケーラビリティ

本システムは単一のBlenderインスタンスと単一のKritaインスタンス間の通信を想定しており、現時点ではスケーラビリティは考慮しない。将来的に複数のクライアントに対応する場合は、以下を検討:

- gRPCサーバーのマルチスレッド化
- リクエストキューイング
- レート制限

### 最適化戦略

- **エラーハンドリングのオーバーヘッド最小化**: デコレータパターンにより、エラー処理のオーバーヘッドを最小限に抑える
- **ログ出力の最適化**: 本番環境ではINFOレベル以上のみ出力
- **タイムアウト値の調整**: 運用実績に基づいて適切なタイムアウト値を設定
