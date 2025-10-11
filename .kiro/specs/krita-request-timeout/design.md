# Technical Design Document

## Overview

**目的**: この機能は、Krita側からBlenderへのgRPCリクエストにおける信頼性の高いタイムアウトとエラーハンドリングを提供し、NPRテクスチャ制作アーティストに対して安定したユーザーエクスペリエンスを実現します。

**ユーザー**: NPRテクスチャ制作アーティストは、Blenderへのリクエストがタイムアウトやエラーで失敗した際にも、UI操作を継続し、明確なフィードバックを受け取ることができます。これにより、ネットワークの一時的な問題やBlenderの処理遅延があっても、作業フローが中断されません。

**影響**: 現在の実装では、`BlenderRPCClient`および`Operations`クラスにタイムアウト設定やエラーハンドリングが不十分です。この設計により、以下の変更を行います:
- `BlenderRPCClient._unary_unary`メソッドにタイムアウトパラメータを適用
- `Operations`クラスに設定可能なタイムアウト値管理を追加
- `BLTDocker` UIにタイムアウト設定UI要素を追加
- エラーハンドリングロジックを強化してユーザーフィードバックを改善

### Goals

- Krita側のgRPCクライアントに設定可能なタイムアウト機能を実装
- タイムアウトおよびエラー発生時に詳細なログ出力とUI復帰を保証
- ユーザーがタイムアウト値をカスタマイズできるUI要素を提供
- メタデータへのタイムアウト設定の永続化

### Non-Goals

- リトライメカニズムの実装（ユーザー要求により除外）
- Blender側のタイムアウト処理（本設計はKrita側のみ対象）
- gRPCプロトコル以外の通信方式への対応

## Architecture

### 既存アーキテクチャ分析

現在の実装では、以下の構造が存在します:
- **BlenderRPCClient**: `BlenderStub`を継承し、`_unary_unary`メソッドをオーバーライドして都度接続を実現
- **Operations**: ビジネスロジックを管理し、`asyncio.run`を使用して非同期RPCメソッドを同期的に実行
- **BLTDocker**: PyQt5 UIコンポーネント、ユーザー入力とログ表示を管理

既存のドメイン境界:
- **UI層** (`ui.py`): PyQt5ウィジェット、ユーザーインタラクション
- **ビジネスロジック層** (`operations.py`): RPC呼び出しの調整、エラーハンドリング
- **通信層** (`rpc_client.py`): gRPCクライアント実装

### 高レベルアーキテクチャ

```mermaid
graph TB
    UI[BLTDocker UI] --> Operations[Operations]
    Operations --> RPCClient[BlenderRPCClient]
    RPCClient --> Channel[grpclib.Channel]
    Channel --> Blender[Blender gRPC Server]

    UI -->|タイムアウト設定| TimeoutConfig[Timeout Configuration]
    TimeoutConfig -->|メタデータ永続化| Metadata[Document Metadata]
    Operations -->|タイムアウト適用| RPCClient
    RPCClient -->|エラー検出| ErrorHandler[Error Handler]
    ErrorHandler -->|ログ出力| UI
```

**アーキテクチャ統合**:
- 既存パターン維持: UI・ビジネスロジック・通信層の分離を継続
- 新規コンポーネント理由: タイムアウト設定管理のために`TimeoutConfig`データ構造を追加（`Operations`内部で管理）
- 技術スタック整合性: 既存のgrpclib、asyncio、PyQt5を活用
- ステアリング準拠: 関心の分離、非同期処理パターンを維持

### 技術スタック整合性

本機能は既存の技術スタックを活用します:

**既存技術の利用**:
- **grpclib**: タイムアウトパラメータ（`timeout`）を`_unary_unary`メソッドに渡す
- **asyncio**: 非同期処理を継続使用し、`asyncio.TimeoutError`および`GRPCError`をキャッチ
- **PyQt5**: タイムアウト設定用のスピンボックスUIを追加

**新規依存関係**:
なし（既存ライブラリの機能を活用）

**パターンからの逸脱**:
なし（既存のUI・ビジネスロジック・通信層パターンを維持）

### 主要な設計判断

#### 判断1: タイムアウトパラメータの適用レベル

**決定**: grpclibの`timeout`パラメータを`_unary_unary`メソッドに直接渡す

**コンテキスト**: gRPCリクエストのタイムアウトを制御するために、grpclibは`timeout`（秒単位）と`deadline`（絶対時刻）の2つの方法を提供しています。`BlenderRPCClient`は都度接続方式を採用しているため、各リクエストごとにタイムアウトを設定する必要があります。

**代替案**:
1. `asyncio.wait_for`でラップしてタイムアウトを実装
2. `Deadline.from_timeout`を使用してdeadlineパラメータを渡す
3. grpclibの`timeout`パラメータを直接使用（選択）

**選択したアプローチ**: grpclibの`timeout`パラメータを`_unary_unary`メソッドに渡します。
```python
return await stub._unary_unary(
    route,
    request,
    response_type,
    timeout=timeout,  # タイムアウトを適用
    deadline=deadline,
    metadata=metadata
)
```

**理由**:
- grpclibのネイティブ機能を活用し、gRPCプロトコルレベルでのタイムアウトを実現
- `asyncio.wait_for`は追加のラッパー層を作成し、エラーハンドリングが複雑化
- `deadline`よりも`timeout`の方が直感的（相対時間指定）

**トレードオフ**:
- **獲得**: gRPCレベルでの正確なタイムアウト制御、`Status.DEADLINE_EXCEEDED`エラーの一貫性
- **犠牲**: 特になし（grpclibの標準的な使用法）

#### 判断2: タイムアウト値の管理とデフォルト設定

**決定**: リクエスト種別ごとにデフォルトタイムアウト値を定義し、ユーザーが上書き可能にする

**コンテキスト**: PingリクエストとPushStructureリクエストは処理時間が大きく異なります。Pingは軽量な接続確認（1秒未満）、PushStructureは画像エクスポートとレイヤー構造送信を含む重い処理（数秒〜数十秒）です。

**代替案**:
1. 全リクエストに単一のグローバルタイムアウト値を使用
2. リクエスト種別ごとに固定されたハードコードされたタイムアウト値
3. リクエスト種別ごとにデフォルト値を持ち、ユーザーがカスタマイズ可能（選択）

**選択したアプローチ**: `Operations`クラス内にリクエスト種別ごとのデフォルトタイムアウト値を定義します:
```python
DEFAULT_TIMEOUTS = {
    "ping": 3.0,
    "push_structure": 10.0,
}
```

ユーザーはUI経由でこれらの値を上書きできます。

**理由**:
- 各リクエストの特性に合わせた最適なタイムアウト値を設定可能
- ユーザーがネットワーク環境やBlenderの性能に応じてカスタマイズ可能
- デフォルト値により、設定不要でも適切なタイムアウトが適用される

**トレードオフ**:
- **獲得**: 柔軟性、ユーザーエクスペリエンスの向上
- **犠牲**: 設定管理の複雑性がわずかに増加（メタデータへの保存が必要）

## System Flows

### リクエスト処理フロー（タイムアウトとエラーハンドリング）

```mermaid
sequenceDiagram
    participant User
    participant UI as BLTDocker
    participant Ops as Operations
    participant Client as BlenderRPCClient
    participant Blender as Blender Server

    User->>UI: ボタンクリック（Ping/PushStructure）
    UI->>UI: ボタン無効化
    UI->>Ops: action_ping() / action_push_structure()
    Ops->>Ops: タイムアウト値取得（デフォルトまたはユーザー設定）
    Ops->>Client: RPC呼び出し（timeout指定）

    alt 正常レスポンス
        Client->>Blender: gRPCリクエスト
        Blender-->>Client: レスポンス
        Client-->>Ops: 結果
        Ops->>UI: ログ出力（SUCCESS）
        UI->>UI: ボタン有効化
    else タイムアウト
        Client->>Blender: gRPCリクエスト
        Note over Client,Blender: タイムアウト時間経過
        Client-->>Client: asyncio.TimeoutError / DEADLINE_EXCEEDED
        Client-->>Ops: 例外
        Ops->>Ops: エラー種別判定（タイムアウト）
        Ops->>UI: ログ出力（ERROR: タイムアウト）
        UI->>UI: ボタン有効化
    else 接続エラー
        Client->>Blender: 接続試行
        Blender-->>Client: Connection Refused
        Client-->>Ops: 例外（GRPCError: UNAVAILABLE）
        Ops->>Ops: エラー種別判定（接続失敗）
        Ops->>UI: ログ出力（ERROR: 接続失敗）
        UI->>UI: ボタン有効化
    else その他エラー
        Client->>Blender: gRPCリクエスト
        Blender-->>Client: エラーレスポンス
        Client-->>Ops: 例外（GRPCError）
        Ops->>Ops: エラー詳細抽出
        Ops->>UI: ログ出力（ERROR: 詳細）
        UI->>UI: ボタン有効化
    end
```

### タイムアウト設定フロー

```mermaid
sequenceDiagram
    participant User
    participant UI as BLTDocker
    participant Ops as Operations
    participant Metadata as Document Metadata

    User->>UI: タイムアウト値変更（スピンボックス）
    UI->>Ops: set_ui_value("timeout_ping", value)
    Ops->>Ops: 値検証（0 < value <= 1000）

    alt 有効な値
        Ops->>Ops: タイムアウト値更新
        Ops->>Metadata: メタデータ保存
        Metadata-->>Ops: 保存成功
        Ops->>UI: ログ出力（INFO: タイムアウト更新）
    else 無効な値
        Ops->>UI: ログ出力（ERROR: 無効な値）
        UI->>UI: エラーメッセージ表示
    end

    User->>UI: ドキュメント再読み込み
    UI->>Ops: load_timeouts_from_metadata()
    Ops->>Metadata: メタデータ読み込み
    Metadata-->>Ops: タイムアウト値
    Ops->>UI: set_ui_value("timeout_ping", value)
    UI->>UI: スピンボックス更新
```

## Requirements Traceability

| Requirement | Requirement Summary | Components | Interfaces | Flows |
|-------------|---------------------|------------|------------|-------|
| 1.1 | タイムアウト値の適用 | `BlenderRPCClient`, `Operations` | `_unary_unary(timeout=...)` | リクエスト処理フロー |
| 1.2 | タイムアウトエラー検出とキャンセル | `BlenderRPCClient` | `GRPCError`キャッチ | リクエスト処理フロー |
| 1.3 | リクエスト種別ごとのタイムアウト値 | `Operations` | `DEFAULT_TIMEOUTS` dict | タイムアウト設定フロー |
| 1.4 | gprclibタイムアウトエラーキャッチ | `Operations._run_async` | `try-except GRPCError` | リクエスト処理フロー |
| 2.1-2.5 | エラー処理とログ出力 | `Operations`, `BLTDocker` | `log(message, level)` | リクエスト処理フロー |
| 3.1-3.6 | UI操作復帰とフィードバック | `BLTDocker`, `Operations` | ボタン有効化/無効化 | リクエスト処理フロー |
| 4.1-4.5 | 設定可能なタイムアウト値 | `BLTDocker`, `Operations` | タイムアウトスピンボックス | タイムアウト設定フロー |

## Components and Interfaces

### 通信層

#### BlenderRPCClient

**責任と境界**
- **主要責任**: Blender gRPCサーバーへのクライアント接続を管理し、タイムアウト付きのRPC呼び出しを実行する
- **ドメイン境界**: 通信層、gRPCプロトコル処理
- **データ所有権**: なし（ステートレスクライアント）
- **トランザクション境界**: 各RPCリクエストは独立したトランザクション

**依存関係**
- **インバウンド**: `Operations`クラスが`BlenderRPCClient`を利用
- **アウトバウンド**: `grpclib.client.Channel`, `BlenderStub`（生成されたスタブ）
- **外部**: `grpclib`ライブラリ（gRPC通信）

**契約定義**

**サービスインターフェース**:
```python
class BlenderRPCClient(BlenderStub):
    def __init__(self, host: str = "localhost", port: int = 50051):
        """
        Args:
            host: ホスト名
            port: ポート番号
        """
        pass

    async def _unary_unary(
        self,
        route: str,
        request: Any,
        response_type: type,
        *,
        timeout: Optional[float] = None,
        deadline: Optional["Deadline"] = None,
        metadata: Optional["MetadataLike"] = None
    ) -> Any:
        """Unary-Unary RPCメソッド（タイムアウト対応版）

        Args:
            route: RPCメソッドのルート
            request: リクエストメッセージ
            response_type: レスポンスの型
            timeout: タイムアウト（秒）
            deadline: デッドライン（絶対時刻）
            metadata: リクエストメタデータ

        Returns:
            レスポンスメッセージ

        Raises:
            GRPCError: タイムアウト（Status.DEADLINE_EXCEEDED）、接続エラー（Status.UNAVAILABLE）、その他gRPCエラー
        """
        pass
```

- **事前条件**: `host`と`port`が有効なBlender gRPCサーバーを指している
- **事後条件**: 成功時にレスポンスメッセージを返す、失敗時に`GRPCError`を発生
- **不変条件**: ステートレスクライアント、各リクエストは独立

**エラー型**:
- `GRPCError` with `Status.DEADLINE_EXCEEDED`: タイムアウト
- `GRPCError` with `Status.UNAVAILABLE`: 接続失敗
- `GRPCError`: その他のgRPCエラー

**統合戦略**:
- **変更アプローチ**: 既存の`_unary_unary`メソッドを拡張（タイムアウトパラメータを適用）
- **下位互換性**: `timeout=None`はデフォルトでタイムアウトなし（既存の動作を維持）
- **移行パス**: 既存のRPC呼び出しは変更不要、新規にタイムアウト指定を追加

### ビジネスロジック層

#### Operations

**責任と境界**
- **主要責任**: Krita-Blender間のビジネスロジックを調整し、タイムアウト設定管理、エラーハンドリング、ログ出力を行う
- **ドメイン境界**: ビジネスロジック層、UIとRPCクライアント間の調整
- **データ所有権**: UI値（ホスト、ポート、ディレクトリ、タイムアウト値）、タイムアウト設定
- **トランザクション境界**: 各アクション（Ping、PushStructure等）は独立したトランザクション

**依存関係**
- **インバウンド**: `BLTDocker` UIが`Operations`のアクションメソッドを呼び出す
- **アウトバウンド**: `BlenderRPCClient`, `LayerManager`, `asyncio`
- **外部**: Kritaドキュメントメタデータ（設定の永続化）

**契約定義**

**サービスインターフェース**:
```python
class Operations:
    DEFAULT_TIMEOUTS: Dict[str, float] = {
        "ping": 3.0,
        "push_structure": 10.0,
    }

    def __init__(self):
        """初期化

        Postconditions:
            - ui_values, ui_setters が初期化される
            - log コールバックがデフォルト実装に設定される
        """
        pass

    def get_timeout(self, request_type: str) -> float:
        """タイムアウト値を取得

        Args:
            request_type: リクエスト種別（"ping", "push_structure"）

        Returns:
            タイムアウト値（秒）

        Postconditions:
            - ユーザー設定値が存在する場合はそれを返す
            - 存在しない場合はDEFAULT_TIMEOUTSから返す
        """
        pass

    def set_timeout(self, request_type: str, timeout: float) -> bool:
        """タイムアウト値を設定

        Args:
            request_type: リクエスト種別
            timeout: タイムアウト値（秒）

        Returns:
            設定が成功したかどうか

        Preconditions:
            - 0 < timeout <= 1000

        Postconditions:
            - 有効な値の場合、ui_valuesに保存される
            - メタデータに永続化される
        """
        pass

    def load_timeouts_from_metadata(self) -> None:
        """メタデータからタイムアウト値を読み込む

        Postconditions:
            - メタデータが存在する場合、タイムアウト値がui_valuesに設定される
            - UIが更新される（set_ui_value経由）
        """
        pass

    def _run_async(
        self,
        async_func: Callable[[Unpack[Ts]], Coroutine[Any, Any, T]],
        *args: Unpack[Ts],
        on_success: Optional[Callable[[T], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None
    ) -> None:
        """非同期関数を同期的に実行（エラーハンドリング強化版）

        Args:
            async_func: 実行する非同期関数
            args: 関数の引数
            on_success: 成功時のコールバック
            on_error: エラー時のコールバック

        Postconditions:
            - 成功時: on_success が呼ばれる、またはデフォルトのログ出力
            - エラー時: on_error が呼ばれる、またはデフォルトのエラーログ出力
            - GRPCError はエラー種別に応じて詳細なログ出力
        """
        pass

    def action_ping(self) -> None:
        """Pingアクション（タイムアウト対応版）

        Postconditions:
            - タイムアウト値を取得してRPC呼び出し
            - 成功時: "Ping成功" ログ
            - タイムアウト時: "Ping失敗: タイムアウト（X秒超過）" ログ
            - 接続エラー時: "Ping失敗: 接続失敗 (host:port)" ログ
        """
        pass

    def action_push_structure(self) -> None:
        """レイヤー構造送信アクション（タイムアウト対応版）

        Postconditions:
            - タイムアウト値を取得してRPC呼び出し
            - 成功時: "レイヤー構造の送信に成功しました" ログ
            - タイムアウト時: "レイヤー構造送信失敗: タイムアウト（X秒超過）" ログ
            - 接続エラー時: "レイヤー構造送信失敗: 接続失敗 (host:port)" ログ
        """
        pass
```

- **事前条件**: UI値（host, port, directory）が設定されている
- **事後条件**: RPC呼び出しが完了し、結果がログに出力される
- **不変条件**: タイムアウト値は常に0より大きく1000以下

**エラーハンドリング戦略**:
```python
try:
    result = await client.ping(PingRequest(), timeout=timeout)
except GRPCError as e:
    if e.status == Status.DEADLINE_EXCEEDED:
        self.log(f"Ping失敗: タイムアウト（{timeout}秒超過）", "ERROR")
    elif e.status == Status.UNAVAILABLE:
        self.log(f"Ping失敗: 接続失敗 ({host}:{port})", "ERROR")
    else:
        self.log(f"Ping失敗: {e.message} (Status: {e.status})", "ERROR")
```

**統合戦略**:
- **変更アプローチ**: 既存の`Operations`クラスを拡張（タイムアウト管理メソッドを追加、`_run_async`のエラーハンドリングを強化）
- **下位互換性**: 既存のアクションメソッドは動作を維持、新規にタイムアウト対応を追加
- **移行パス**: 段階的にタイムアウト対応を追加、既存コードは影響を受けない

### UI層

#### BLTDocker

**責任と境界**
- **主要責任**: ユーザーインターフェースを提供し、タイムアウト設定UI要素を管理し、ログ表示を行う
- **ドメイン境界**: UI層、PyQt5ウィジェット
- **データ所有権**: UI要素の状態（テキストフィールド、スピンボックスの値）
- **トランザクション境界**: ユーザー操作ごとに独立

**依存関係**
- **インバウンド**: ユーザーがUIを操作
- **アウトバウンド**: `Operations`クラスへのアクション呼び出し
- **外部**: PyQt5（QWidget, QSpinBox, QTextEdit等）

**契約定義**

**UI契約**:
```python
class BLTDocker(DockWidget):
    def setup_ui(self) -> None:
        """UIを設定

        Postconditions:
            - タイムアウト設定グループが追加される
            - Pingタイムアウトスピンボックス（1-1000秒、デフォルト3秒）
            - PushStructureタイムアウトスピンボックス（1-1000秒、デフォルト10秒）
        """
        pass

    def on_timeout_ping_changed(self, value: int) -> None:
        """Pingタイムアウト値変更時の処理

        Args:
            value: タイムアウト値（秒）

        Postconditions:
            - Operations.set_timeout("ping", value) が呼ばれる
            - 値が検証される（1 <= value <= 1000）
        """
        pass

    def on_timeout_push_structure_changed(self, value: int) -> None:
        """PushStructureタイムアウト値変更時の処理

        Args:
            value: タイムアウト値（秒）

        Postconditions:
            - Operations.set_timeout("push_structure", value) が呼ばれる
            - 値が検証される（1 <= value <= 1000）
        """
        pass

    def add_log(self, message: str, level: str = "INFO") -> None:
        """ログメッセージを追加

        Args:
            message: ログメッセージ
            level: ログレベル（INFO, ERROR, SUCCESS, WARNING）

        Postconditions:
            - ログがカラーコード付きでlog_textに追加される
            - ERRORレベルは赤色、SUCCESSは緑色、WARNINGはオレンジ色
        """
        pass
```

**UI要素追加**:
```python
# タイムアウト設定グループ
timeout_group = QGroupBox("タイムアウト設定")
timeout_layout = QGridLayout()

# Pingタイムアウト
timeout_layout.addWidget(QLabel("接続確認タイムアウト (秒):"), 0, 0)
self.timeout_ping_spinbox = QSpinBox()
self.timeout_ping_spinbox.setRange(1, 1000)
self.timeout_ping_spinbox.setValue(3)
self.timeout_ping_spinbox.valueChanged.connect(self.on_timeout_ping_changed)
timeout_layout.addWidget(self.timeout_ping_spinbox, 0, 1)

# PushStructureタイムアウト
timeout_layout.addWidget(QLabel("レイヤー送信タイムアウト (秒):"), 1, 0)
self.timeout_push_structure_spinbox = QSpinBox()
self.timeout_push_structure_spinbox.setRange(1, 1000)
self.timeout_push_structure_spinbox.setValue(10)
self.timeout_push_structure_spinbox.valueChanged.connect(self.on_timeout_push_structure_changed)
timeout_layout.addWidget(self.timeout_push_structure_spinbox, 1, 1)

timeout_group.setLayout(timeout_layout)
layout.addWidget(timeout_group)
```

**統合戦略**:
- **変更アプローチ**: 既存の`setup_ui`メソッドに新規UIグループを追加
- **下位互換性**: 既存のUI要素は影響を受けない
- **移行パス**: 新規UI要素を追加、既存のイベントハンドラーは変更不要

## Data Models

### タイムアウト設定データモデル

**ドメインモデル**:
- **TimeoutSettings**: タイムアウト設定を表す値オブジェクト
  - `ping_timeout: float`: Pingリクエストのタイムアウト（秒）
  - `push_structure_timeout: float`: PushStructureリクエストのタイムアウト（秒）

**ビジネスルールと不変条件**:
- タイムアウト値は1秒以上1000秒以下でなければならない
- デフォルト値: Ping=3秒、PushStructure=10秒

### データ契約と統合

**メタデータスキーマ**:
```json
{
  "blt_timeout_settings": {
    "ping": 3.0,
    "push_structure": 10.0
  }
}
```

**永続化戦略**:
- Kritaドキュメントメタデータに保存（`QByteArray`としてJSON文字列をエンコード）
- ドキュメント読み込み時に自動復元

## Error Handling

### エラー戦略

本機能では、gRPCエラーをキャッチし、エラー種別に応じて詳細なログ出力とUI復帰を行います。

### エラーカテゴリとレスポンス

**ユーザーエラー（入力検証）**:
- **無効なタイムアウト値** (0以下または1000秒超過): UIでエラーメッセージを表示し、有効な値への修正を促す

**システムエラー（gRPC）**:
- **タイムアウト** (`Status.DEADLINE_EXCEEDED`): 「タイムアウト（X秒超過）」ログ、UI復帰
- **接続失敗** (`Status.UNAVAILABLE`): 「接続失敗 (host:port)」ログ、UI復帰
- **その他gRPCエラー**: エラーコードとメッセージをログ出力、UI復帰

**エラーハンドリングフロー**:
```mermaid
graph TB
    Start[RPC呼び出し] --> Try{Try}
    Try -->|成功| Success[結果返却]
    Try -->|GRPCError| ErrorCheck{エラー種別判定}

    ErrorCheck -->|DEADLINE_EXCEEDED| Timeout[タイムアウトログ出力]
    ErrorCheck -->|UNAVAILABLE| ConnFail[接続失敗ログ出力]
    ErrorCheck -->|その他| OtherError[エラー詳細ログ出力]

    Timeout --> UIRestore[UI復帰]
    ConnFail --> UIRestore
    OtherError --> UIRestore

    UIRestore --> End[処理完了]
    Success --> End
```

### モニタリング

**ログ出力**:
- 全てのRPC呼び出しの開始時にINFOレベルでログ出力
- タイムアウト発生時にERRORレベルでログ出力（リクエスト種別、タイムアウト時間を含む）
- 接続エラー発生時にERRORレベルでログ出力（ホスト、ポート情報を含む）
- デバッグモードが有効な場合、スタックトレースを含む詳細ログを出力

**ヘルスモニタリング**:
- 本機能ではヘルスチェック機能は実装しない（既存のPing機能を活用）

## Testing Strategy

### Unit Tests

1. **BlenderRPCClient.\_unary\_unary**:
   - タイムアウトパラメータが正しく渡されることを確認
   - `GRPCError`が適切に発生することを確認（モックサーバー使用）

2. **Operations.get\_timeout**:
   - ユーザー設定値が存在する場合、その値を返すことを確認
   - ユーザー設定値が存在しない場合、デフォルト値を返すことを確認

3. **Operations.set\_timeout**:
   - 有効な値の場合、設定が成功することを確認
   - 無効な値（0以下、1000超過）の場合、設定が失敗することを確認

4. **Operations.\_run\_async（エラーハンドリング）**:
   - タイムアウトエラーが発生した場合、適切なログが出力されることを確認
   - 接続エラーが発生した場合、適切なログが出力されることを確認

### Integration Tests

1. **Krita⇔Blenderタイムアウト統合テスト**:
   - Blenderサーバーが応答しない場合、タイムアウトが正しく検出されることを確認
   - タイムアウト後にUIが復帰することを確認

2. **メタデータ永続化テスト**:
   - タイムアウト設定がメタデータに保存されることを確認
   - ドキュメント再読み込み後、タイムアウト設定が復元されることを確認

3. **エラーハンドリング統合テスト**:
   - Blenderサーバーが停止している場合、接続エラーが正しく検出されることを確認
   - エラーログが正しく出力され、UIが復帰することを確認

### UI Tests

1. **タイムアウトスピンボックス**:
   - ユーザーがタイムアウト値を変更した場合、Operations.set\_timeoutが呼ばれることを確認
   - 無効な値を入力した場合、エラーメッセージが表示されることを確認

2. **ボタン有効化/無効化**:
   - リクエスト処理中、ボタンが無効化されることを確認（未実装の場合は実装）
   - 処理完了後、ボタンが有効化されることを確認

3. **ログ表示**:
   - タイムアウトエラー発生時、赤色のERRORログが表示されることを確認
   - 成功時、緑色のSUCCESSログが表示されることを確認
