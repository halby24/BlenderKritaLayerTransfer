# 技術設計書: gRPC標準エラー機構への移行

## Overview

本機能は、BlenderとKrita間のレイヤー転送システムにおいて、カスタムエラー定義（`ErrorInfo` message）からgRPC標準エラーハンドリング機構（Status Code、GRPCError）への移行を実現する。これにより、エラーハンドリングの一貫性、gRPCツールとの互換性、コードの保守性を向上させる。

**Purpose**: Protocol Buffersスキーマからカスタムエラー定義を削除し、gRPC標準に準拠したエラーハンドリングを実装することで、システムの標準化と保守性を向上させる。

**Users**: 開発者および保守担当者がこのシステムを理解し、gRPC標準のエラーハンドリング機構を活用できるようになる。

**Impact**: 既存のカスタムエラー応答（`ErrorInfo` message）を使用したエラーハンドリングから、gRPC標準例外（`GRPCError` + Status Code）ベースのエラーハンドリングに変更する。これにより、レスポンスメッセージ構造が簡略化され、エラー情報は例外機構を通じて伝達される。

### Goals
- Protocol BuffersスキーマからErrorInfo定義を削除
- Blender側でgRPC標準Status Codeを使用したエラー応答を実装
- Krita側でGRPCError例外を適切にハンドリング
- レスポンスメッセージ構造を簡略化（successフィールドのみ）
- 既存機能の動作を保証

### Non-Goals
- 新しいエラー種別の追加
- エラーログフォーマットの変更
- Blenderアドオン以外のエラーハンドリング改修

## Architecture

### 既存アーキテクチャ分析

現在のシステムは以下のエラーハンドリング機構を持つ:

**既存実装の状況**:
- `Blender/error_handler.py`: gRPC標準エラーへの変換デコレータ（`handle_grpc_errors`）が既に実装済み
- `Blender/rpc_service.py`: 各サービスメソッドで`@handle_grpc_errors`デコレータを使用済み
- `Krita/operations.py`: GRPCError例外のキャッチとStatus Codeによる分岐処理が実装済み

**残存しているカスタムエラー機構**:
- `API/schemas/layer_types.proto`: ErrorInfo message定義が存在
- `API/schemas/blender.proto`: レスポンスメッセージに`repeated ErrorInfo errors`フィールドが存在
- `Blender/layer_sync.py`: ErrorInfoインスタンスを生成して返却
- `Krita/operations.py`: レスポンス内のerrorsフィールドを処理

### 高レベルアーキテクチャ

```mermaid
graph TB
    subgraph Krita["Krita Plugin (Client)"]
        KC[operations.py]
        KRC[rpc_client.py]
    end

    subgraph gRPC["gRPC Layer"]
        PROTO[Protocol Buffers Schema]
        STUB[Generated Stubs]
    end

    subgraph Blender["Blender Addon (Server)"]
        BRS[rpc_service.py]
        BEH[error_handler.py]
        BLS[layer_sync.py]
    end

    KC -->|gRPC Request| KRC
    KRC -->|Uses| STUB
    STUB -->|Defined by| PROTO
    BRS -->|Uses| STUB
    BRS -->|Decorated by| BEH
    BRS -->|Calls| BLS
    BEH -->|Raises GRPCError| KRC
    KRC -->|Catches GRPCError| KC
```

### アーキテクチャ統合

**既存パターンの保持**:
- デコレータパターン: `@handle_grpc_errors`による例外ハンドリング
- 非同期処理: asyncio + grpclibによる非同期gRPC通信
- レイヤー分離: RPC層（rpc_service.py）とビジネスロジック層（layer_sync.py）の分離

**新しいコンポーネントの理由**:
- 既存のerror_handler.pyが十分に機能しているため、新規コンポーネントは不要
- Protocol Buffersスキーマの変更とコードリファクタリングのみ

**技術スタック整合性**:
- grpclib + betterproto: 既存のgRPCスタック継続使用
- Python 3.13: 既存バージョン継続使用

**ステアリング準拠**:
- 簡潔な実装: 不要なカスタムエラー定義を削除
- 重複の排除: gRPC標準機構に一本化

## 技術スタック整合性

本機能は既存システムの改修であるため、現在の技術スタックを維持する。

**既存技術スタックとの整合**:
- **gRPCライブラリ**: grpclib（非同期gRPCクライアント/サーバー）継続使用
- **Protocol Buffers**: betterproto（Pythonスタブ生成）継続使用
- **例外機構**: grpclib.exceptions.GRPCError標準例外を全面採用
- **Status Code**: grpclib.const.Statusを使用した標準ステータスコード

**新規依存関係**:
- なし（既存ライブラリのみで実装可能）

**既存パターンからの変更点**:
- Protocol Buffersレスポンスメッセージからカスタムerrorsフィールドを削除
- ビジネスロジック層でのErrorInfo生成を廃止し、Python標準例外をraiseする方式に変更

### 主要設計決定

#### 決定1: レスポンスメッセージからのerrorsフィールド削除

**Context**: 現在、PushStructureResponseとSaveAllImagesResponseには`repeated ErrorInfo errors`フィールドがあり、部分的な成功を表現している。gRPC標準では、エラーは例外機構で伝達されるべきである。

**Alternatives**:
1. **errorsフィールドを保持し、GRPCErrorも併用する**: カスタムフィールドとgRPC標準を併用
2. **errorsフィールドを削除し、GRPCErrorのみ使用する**: gRPC標準に完全準拠
3. **google.rpc.Statusを使用して詳細エラー情報を付与**: gRPC Rich Error Model採用

**Selected Approach**: オプション2（errorsフィールド削除、GRPCErrorのみ使用）

**Rationale**:
- gRPC標準に準拠し、ツールとの互換性が向上
- レスポンスメッセージ構造が簡潔になり、保守性向上
- 現在のerror_handler.pyが既にGRPCError変換を実装しており、追加実装不要
- 部分的な成功の表現は不要（全レイヤー作成が失敗した場合のみエラーを返す設計に変更）

**Trade-offs**:
- **獲得**: スキーマの簡潔性、gRPC標準準拠、保守性向上
- **犠牲**: 部分的な成功情報（成功数とエラーリスト）の詳細な伝達ができなくなる

#### 決定2: レイヤー作成の部分失敗時のエラーハンドリング

**Context**: 現在、`layer_sync.create_layers()`は部分的な成功を許容し、成功数とエラーリストを返している。GRPCErrorを使用する場合、部分成功の表現が困難になる。

**Alternatives**:
1. **最初のエラーで即座に失敗する**: エラー発生時点で処理を中断しGRPCErrorをraise
2. **すべてのエラーを収集してまとめてGRPCErrorをraise**: 複数エラーをメッセージ文字列に集約
3. **ログに記録し、最後に代表的なエラーをraise**: エラーをログに記録し、最後にINTERNALエラーをraise

**Selected Approach**: オプション1（最初のエラーで即座に失敗）

**Rationale**:
- 1つでもエラーが発生した時点で処理を中断し、即座にGRPCErrorをraise
- エラー発生箇所が明確になり、デバッグが容易
- 部分的な成功状態を残さず、全体の一貫性を保証
- シンプルな実装で保守性が高い

**Trade-offs**:
- **獲得**: エラー箇所の明確化、実装のシンプルさ、一貫性の保証
- **犠牲**: エラー発生後のレイヤーは処理されない（ただし部分成功状態は望ましくない）

## System Flows

### エラーハンドリングフロー

```mermaid
sequenceDiagram
    participant KC as Krita Client
    participant GC as gRPC Channel
    participant BS as Blender Service
    participant EH as error_handler
    participant LS as layer_sync

    KC->>GC: PushStructureRequest
    GC->>BS: push_structure()
    BS->>LS: create_layers()

    alt レイヤー作成失敗
        LS->>LS: レイヤー作成処理
        LS-->>LS: エラーをログ出力
        LS->>BS: raise LayerSyncError
        BS->>EH: 例外キャッチ
        EH->>EH: map_exception_to_grpc_status()
        EH->>EH: log_error()
        EH->>GC: raise GRPCError(INTERNAL)
        GC->>KC: GRPCError伝播
        KC->>KC: except GRPCError
        KC->>KC: ログ表示（エラー種別に応じた処理）
    else レイヤー作成成功
        LS->>BS: 成功
        BS->>GC: PushStructureResponse(success=True)
        GC->>KC: レスポンス受信
        KC->>KC: 成功メッセージ表示
    end
```

### Ucupaint無効化エラーのフロー

```mermaid
sequenceDiagram
    participant KC as Krita Client
    participant GC as gRPC Channel
    participant BS as Blender Service
    participant EH as error_handler
    participant LS as layer_sync

    KC->>GC: PushStructureRequest
    GC->>BS: push_structure()
    BS->>LS: create_layers()
    LS->>LS: _check_ucupaint_enabled()

    alt Ucupaint無効
        LS->>BS: raise LayerSyncError("Ucupaintが無効")
        BS->>EH: 例外キャッチ
        EH->>EH: map_exception_to_grpc_status()
        Note over EH: LayerSyncError + "Ucupaint"<br/>→ FAILED_PRECONDITION
        EH->>GC: raise GRPCError(FAILED_PRECONDITION)
        GC->>KC: GRPCError伝播
        KC->>KC: except GRPCError
        KC->>KC: status == FAILED_PRECONDITION
        KC->>KC: ログ表示<br/>"Ucupaintが無効化されています"
    else Ucupaint有効
        LS->>BS: レイヤー作成処理継続
    end
```

## Requirements Traceability

| Requirement | 要件サマリー | 実現方法 | 関連コンポーネント |
|-------------|-------------|----------|-------------------|
| 1.1 | ErrorInfo定義の削除 | layer_types.protoから削除 | API/schemas/layer_types.proto |
| 1.2 | PushStructureResponseからerrorsフィールド削除 | blender.protoのフィールド削除 | API/schemas/blender.proto |
| 1.3 | SaveAllImagesResponseからerrorsフィールド削除 | blender.protoのフィールド削除 | API/schemas/blender.proto |
| 1.4 | 生成コードにErrorInfoクラスが含まれない | スタブ再生成により自動削除 | API/gen/python/ |
| 2.1-2.6 | Blender側でgRPC標準Status Code使用 | error_handler.pyで既に実装済み | Blender/error_handler.py |
| 3.1-3.7 | Krita側でGRPCError受信処理 | operations.pyで既に実装済み | Krita/operations.py |
| 4.1-4.2 | レスポンスメッセージ簡略化 | errorsフィールドを削除しsuccessのみ残す | API/schemas/blender.proto |
| 5.1-5.2 | BlenderコードからErrorInfo削除 | layer_sync.pyのErrorInfo生成を削除 | Blender/layer_sync.py |
| 5.3-5.4 | KritaコードからErrorInfo処理削除 | operations.pyのエラーリスト処理を削除 | Krita/operations.py |
| 5.5-5.6 | GRPCError例外処理実装 | 既に実装済み（変更不要） | 両コンポーネント |
| 6.1-6.6 | 既存機能の動作保証 | 手動テスト + 既存の動作確認 | 全コンポーネント |

## Components and Interfaces

### API層

#### Protocol Buffersスキーマ

**Responsibility & Boundaries**
- **Primary Responsibility**: gRPCサービスとメッセージの定義
- **Domain Boundary**: gRPC通信インターフェース定義
- **Data Ownership**: メッセージ構造の定義

**Dependencies**
- **Inbound**: betterprotoコンパイラ（スタブ生成）
- **Outbound**: なし
- **External**: Protocol Buffers仕様

**Contract Definition**

変更前:
```protobuf
message PushStructureResponse {
  bool success = 1;
  repeated ErrorInfo errors = 2;
}

message SaveAllImagesResponse {
  bool success = 1;
  repeated ErrorInfo errors = 2;
}

message ErrorInfo {
  string code = 1;
  string message = 2;
  string details = 3;
}
```

変更後:
```protobuf
message PushStructureResponse {
  bool success = 1;
}

message SaveAllImagesResponse {
  bool success = 1;
}

// ErrorInfo定義を完全削除
```

**Integration Strategy**:
- **Modification Approach**: 既存スキーマファイルからフィールドと定義を削除
- **Backward Compatibility**: 破壊的変更（クライアント・サーバー同時更新必須）
- **Migration Path**: スキーマ変更 → スタブ再生成 → コード修正 → テスト

### Blenderサービス層

#### layer_sync.py

**Responsibility & Boundaries**
- **Primary Responsibility**: レイヤー構造の同期処理
- **Domain Boundary**: レイヤー作成ビジネスロジック
- **Data Ownership**: レイヤーデータ構造、画像ファイルパス

**Dependencies**
- **Inbound**: rpc_service.py（create_layers呼び出し）
- **Outbound**: ucupaint_api.py（Ucupaintアドオン連携）
- **External**: bpy（Blender Python API）、ファイルシステム

**Contract Definition**

変更前:
```python
def create_layers(
    context: Context,
    layers: list[Layer],
    directory: str
) -> tuple[int, list[ErrorInfo]]:
    """レイヤー作成処理

    Returns:
        (成功数, エラーリスト)
    """
```

変更後:
```python
def create_layers(
    context: Context,
    layers: list[Layer],
    directory: str
) -> None:
    """レイヤー作成処理

    Returns:
        None（すべて成功時）

    Raises:
        LayerSyncError: レイヤー作成失敗時（最初のエラーで即座にraise）
        FileNotFoundError: 画像ファイル不在時
        ValueError: 無効なファイルパス時
    """
```

**State Management**:
- 最初のエラーで即座に例外をraise（処理中断）
- エラーはログに記録してから例外をraise
- 部分成功状態は許容しない（全レイヤー作成成功または全体失敗）

**Integration Strategy**:
- **Modification Approach**: 戻り値の型を変更、ErrorInfoの生成を削除
- **Backward Compatibility**: 破壊的変更（rpc_service.pyの呼び出し側も修正必須）
- **Migration Path**: 戻り値型変更 → ErrorInfo生成削除 → 例外raise追加

#### rpc_service.py

**Responsibility & Boundaries**
- **Primary Responsibility**: gRPCサービスメソッドの実装
- **Domain Boundary**: gRPCレイヤーとビジネスロジックの橋渡し
- **Data Ownership**: なし（データ変換のみ）

**Dependencies**
- **Inbound**: gRPCクライアント（Krita）
- **Outbound**: layer_sync.py、error_handler.py
- **External**: betterproto生成スタブ

**Contract Definition**

変更前:
```python
@handle_grpc_errors
async def push_structure(
    self,
    push_structure_request: PushStructureRequest
) -> PushStructureResponse:
    success_count, errors = layer_sync.create_layers(...)
    return PushStructureResponse(
        success=(success_count > 0),
        errors=errors
    )
```

変更後:
```python
@handle_grpc_errors
async def push_structure(
    self,
    push_structure_request: PushStructureRequest
) -> PushStructureResponse:
    layer_sync.create_layers(...)
    return PushStructureResponse(success=True)
    # エラー時はlayer_sync内で例外が即座にraiseされ、
    # @handle_grpc_errorsデコレータがGRPCErrorに変換
```

**Integration Strategy**:
- **Modification Approach**: レスポンス生成コードを簡略化
- **Backward Compatibility**: スキーマ変更に依存
- **Migration Path**: errorsフィールド削除 → 戻り値簡略化

### Kritaクライアント層

#### operations.py

**Responsibility & Boundaries**
- **Primary Responsibility**: Krita側のビジネスロジックとgRPC通信
- **Domain Boundary**: UI操作とgRPC通信の橋渡し
- **Data Ownership**: UI状態、設定値

**Dependencies**
- **Inbound**: ui.py（UIイベント）
- **Outbound**: rpc_client.py（gRPC通信）
- **External**: Krita API、PyQt5

**Contract Definition**

変更前:
```python
def handle_success(result: Tuple[bool, List[ErrorInfo]]):
    success, errors = result
    if success:
        self.log("レイヤー構造の送信に成功しました", "SUCCESS")
    else:
        self.log("レイヤー構造の送信に失敗しました", "ERROR")
        for error in errors:
            self.log(f"  - {error.code}: {error.message}", "ERROR")
```

変更後:
```python
def handle_success(success: bool):
    # success=Trueの場合のみこのコールバックが呼ばれる
    self.log("レイヤー構造の送信に成功しました", "SUCCESS")
    # エラーはGRPCError例外として_run_asyncのon_errorで処理される
```

**Integration Strategy**:
- **Modification Approach**: レスポンスのerrorsフィールド処理を削除
- **Backward Compatibility**: スキーマ変更に依存
- **Migration Path**: ErrorInfoインポート削除 → エラー処理コード削除

## Data Models

本改修では既存のデータモデルは維持され、Protocol Buffersメッセージの構造のみ簡略化される。

### 変更されるメッセージ構造

**PushStructureResponse**:
```protobuf
// 変更前
message PushStructureResponse {
  bool success = 1;                     // 送信結果
  repeated ErrorInfo errors = 2;        // エラー情報
}

// 変更後
message PushStructureResponse {
  bool success = 1;                     // 送信結果
}
```

**SaveAllImagesResponse**:
```protobuf
// 変更前
message SaveAllImagesResponse {
  bool success = 1;               // 保存結果
  repeated ErrorInfo errors = 2;   // エラー情報
}

// 変更後
message SaveAllImagesResponse {
  bool success = 1;               // 保存結果
}
```

**削除されるメッセージ**:
```protobuf
// 完全削除
message ErrorInfo {
  string code = 1;      // エラーコード
  string message = 2;   // エラーメッセージ
  string details = 3;   // 詳細情報（JSON形式）
}
```

### データ整合性

- **Transaction Boundaries**: レスポンスメッセージは単一の成功/失敗を表現
- **Consistency Model**: エラー情報は例外機構を通じて伝達され、ログに記録される
- **Temporal Aspects**: 変更なし

## Error Handling

### エラー戦略

gRPC標準Status Codeを使用した例外ベースのエラーハンドリング。すべてのエラーはGRPCError例外として伝達され、クライアント側でStatus Codeに基づいて適切なメッセージを表示する。

**エラー発生時の動作**:
- レイヤー作成処理中に1つでもエラーが発生した場合、即座に処理を中断
- エラーをログに記録してから例外をraise
- 部分成功状態は許容せず、全体を失敗として扱う

### エラーカテゴリと応答

#### ユーザーエラー（4xx相当）

| エラー種別 | Status Code | 発生条件 | 応答 |
|-----------|-------------|---------|------|
| 無効な引数 | INVALID_ARGUMENT | 画像ファイルパスが無効 | "不正な引数です: [詳細]" |
| ファイル未検出 | NOT_FOUND | 画像ファイルが存在しない | "指定されたファイルが見つかりません: [詳細]" |
| 前提条件エラー | FAILED_PRECONDITION | Ucupaintアドオン無効 | "Ucupaintアドオンが有効化されていません" |

#### システムエラー（5xx相当）

| エラー種別 | Status Code | 発生条件 | 応答 |
|-----------|-------------|---------|------|
| 内部エラー | INTERNAL | レイヤー作成失敗、Blender API呼び出しエラー | "予期しないエラーが発生しました: [詳細]" |
| タイムアウト | DEADLINE_EXCEEDED | 処理時間超過 | "処理がタイムアウトしました: [詳細]" |
| 接続不可 | UNAVAILABLE | サーバー接続失敗 | "Blenderサーバーに接続できません (host:port)" |
| 不明なエラー | UNKNOWN | その他の例外 | "予期しないエラー: [詳細]" |

### エラーハンドリングフロー

```mermaid
flowchart TB
    Start[エラー発生] --> CheckType{例外の種別}

    CheckType -->|FileNotFoundError| NotFound[NOT_FOUND]
    CheckType -->|ValueError| InvalidArg[INVALID_ARGUMENT]
    CheckType -->|TimeoutError| Timeout[DEADLINE_EXCEEDED]
    CheckType -->|LayerSyncError + Ucupaint| Precondition[FAILED_PRECONDITION]
    CheckType -->|LayerSyncError| Internal[INTERNAL]
    CheckType -->|その他| Unknown[UNKNOWN]

    NotFound --> Log[ログ出力]
    InvalidArg --> Log
    Timeout --> Log
    Precondition --> Log
    Internal --> Log
    Unknown --> Log

    Log --> Raise[GRPCError raise]
    Raise --> Client[クライアント受信]
    Client --> Display[エラーメッセージ表示]
```

### モニタリング

- **エラートラッキング**: Blenderコンソールとloggerによるログ出力
- **ログフォーマット**: `[timestamp] [ERROR] [method_name] [Status] message`
- **デバッグモード**: `BLENDER_DEBUG=1`環境変数でスタックトレース出力

## Testing Strategy

### Unit Tests

**Blender側**:
- `test_error_handler.py`: 既存テストを維持（ErrorInfo関連を削除）
  - `map_exception_to_grpc_status()`: 各例外タイプのマッピング確認
  - `handle_grpc_errors`: デコレータの動作確認
- `test_layer_sync.py`: 戻り値型の変更に対応
  - `create_layers()`: 全レイヤー作成成功時にNoneを返すことを確認
  - エラー時に即座に例外raiseすることを確認
  - 部分成功状態が発生しないことを確認

**Krita側**:
- `test_operations.py`: レスポンス処理の変更に対応
  - `handle_success()`: successフラグのみの処理を確認
  - GRPCError例外ハンドリングの確認

### Integration Tests

- **PushStructure正常系**: レイヤー構造送信 → Blenderでレイヤー作成 → success=true
- **PushStructure異常系（Ucupaint無効）**: FAILED_PRECONDITION例外の伝播確認、レイヤーが1つも作成されないことを確認
- **PushStructure異常系（無効なパス）**: INVALID_ARGUMENT例外の伝播確認、処理が即座に中断されることを確認
- **PushStructure異常系（ファイル不在）**: NOT_FOUND例外の伝播確認、エラー発生レイヤー以降が処理されないことを確認
- **Ping正常系**: 接続確認 → タイムスタンプ取得

### E2E Tests

- **レイヤー転送フロー（正常）**: Kritaでレイヤー作成 → PushStructure → Blenderで確認
- **エラーメッセージ表示（Ucupaint無効）**: Ucupaint無効状態でPushStructure → UI上でエラーメッセージ確認
- **エラーメッセージ表示（接続失敗）**: Blenderサーバー停止状態でPing → UI上でエラーメッセージ確認

## Migration Strategy

### 移行フェーズ

```mermaid
flowchart TB
    Phase1[Phase 1: スキーマ変更] --> Phase2[Phase 2: スタブ再生成]
    Phase2 --> Phase3[Phase 3: Blenderコード修正]
    Phase3 --> Phase4[Phase 4: Kritaコード修正]
    Phase4 --> Phase5[Phase 5: テスト]
    Phase5 --> Phase6[Phase 6: デプロイ]

    Phase1 --> Rollback1{ロールバック判定}
    Phase2 --> Rollback2{ロールバック判定}
    Phase3 --> Rollback3{ロールバック判定}
    Phase4 --> Rollback4{ロールバック判定}
    Phase5 --> Rollback5{ロールバック判定}

    Rollback1 -->|失敗| Revert[スキーマ復元]
    Rollback2 -->|失敗| Revert
    Rollback3 -->|失敗| Revert
    Rollback4 -->|失敗| Revert
    Rollback5 -->|失敗| Revert
```

### フェーズ詳細

**Phase 1: スキーマ変更**
- `API/schemas/layer_types.proto`: ErrorInfo定義削除
- `API/schemas/blender.proto`: errorsフィールド削除
- **検証**: protoファイルの構文チェック

**Phase 2: スタブ再生成**
- `uv run python API/generate_stubs.py`実行
- 生成されたスタブにErrorInfoクラスが含まれないことを確認
- **検証**: インポートエラーが発生しないことを確認

**Phase 3: Blenderコード修正**
- `Blender/layer_sync.py`: ErrorInfoインポート削除、戻り値型を`None`に変更、エラー時即座にraise、成功カウント削除
- `Blender/rpc_service.py`: errorsフィールド処理削除、success_count変数削除
- **検証**: 単体テスト実行

**Phase 4: Kritaコード修正**
- `Krita/operations.py`: ErrorInfoインポート削除、errorsフィールド処理削除
- **検証**: 単体テスト実行

**Phase 5: テスト**
- 統合テスト実行（Blender + Krita連携）
- E2Eテスト実行（実際のUI操作）
- **検証**: すべてのテストケースがパス

**Phase 6: デプロイ**
- Blenderアドオン更新
- Kritaプラグイン更新
- **検証**: 本番環境でのスモークテスト

### ロールバックトリガー

- スキーマ構文エラー
- スタブ生成失敗
- 単体テストの失敗
- 統合テストの失敗
- 本番環境での致命的エラー

### 検証チェックポイント

- [ ] Protocol Buffersスキーマ構文が正しい
- [ ] スタブにErrorInfoクラスが含まれない
- [ ] Blender側でGRPCErrorが正しくraiseされる
- [ ] Krita側でGRPCErrorが正しくキャッチされる
- [ ] すべてのエラー種別で適切なStatus Codeが使用される
- [ ] 既存の正常系機能が動作する
