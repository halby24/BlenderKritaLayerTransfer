# Technical Design Document

## Overview

この機能は、Kritaプラグインのメタデータ読み込みタイミングを、プラグイン初期化時からドキュメント開封時に変更します。現在の実装では`BLTExtension.__init__()`内でメタデータ読み込みを試みていますが、この時点ではドキュメントが開かれていない可能性があり、メタデータへのアクセスが失敗します。

**Purpose**: ドキュメントが実際に開かれたタイミングでメタデータを読み込むことで、保存ディレクトリやタイムアウト設定などのドキュメント固有の設定を確実に復元し、ユーザーが各ドキュメントごとに設定を再入力する手間を省きます。

**Users**: Kritaプラグインを使用してBlenderとレイヤーを連携する全ユーザーが、ドキュメントを開くたびに自動的に設定が復元される恩恵を受けます。

**Impact**: 既存の`BLTExtension.__init__()`からメタデータ読み込み処理を削除し、Kritaのドキュメントイベント通知システム（Notifier）を利用してドキュメント開封時に読み込むように変更します。

### Goals

- Kritaのドキュメント開封イベント（`imageCreated`, `viewCreated`）を検知する
- ドキュメント開封時に保存ディレクトリとタイムアウト設定をメタデータから自動的に読み込む
- 既存のメタデータ保存・読み込みロジックを維持しながら、呼び出しタイミングのみを変更する
- エラーが発生してもプラグインの動作を継続し、デフォルト値で動作する

### Non-Goals

- メタデータの保存形式やスキーマの変更（既存の`blt_save_directory`と`blt_timeout_settings`を継続使用）
- ドキュメント切り替え時の設定保存/復元（今回はドキュメント開封時のみ対応）
- UI初期化時の値設定処理の変更（`setup_operations()`内の既存処理を維持）

## Architecture

### Existing Architecture Analysis

現在のKritaプラグインは以下の構造を持ちます：

- **BLTExtension**: プラグインのエントリーポイント。`__init__()`で初期化処理を実行
- **BLTDocker**: PyQt5ベースのUIウィジェット。`setup_operations()`で`Operations`と連携
- **Operations**: ビジネスロジックを担当。メタデータの読み込み・保存処理を含む

**現在のメタデータ読み込みフロー**:
1. `BLTDocker.__init__()` → `setup_operations()` → `operations.load_timeouts_from_metadata()`
2. この時点でドキュメントが開かれていない場合、メタデータ読み込みは失敗する

**既存の技術スタック**:
- Krita Python API（Extension, Notifier, Document）
- PyQt5（Signal/Slotメカニズム）
- 既存の`Operations`クラスのメタデータ処理メソッド

### High-Level Architecture

```mermaid
graph TB
    A[Krita Application] -->|ドキュメント開封| B[Notifier]
    B -->|imageCreated/viewCreated| C[BLTExtension]
    C -->|メタデータ読み込み要求| D[Operations]
    D -->|UIコールバック| E[BLTDocker UI]
    D -->|メタデータ取得| F[Document Metadata]
```

**Architecture Integration**:
- **既存パターン維持**: `Operations`クラスのメタデータ読み込みメソッド（`load_directory_from_metadata`, `load_timeouts_from_metadata`）をそのまま使用
- **新規コンポーネント**: `BLTExtension`にNotifierイベントハンドラを追加
- **技術スタック整合性**: Krita標準のNotifier APIを使用し、PyQt5のSignal/Slotパターンと統合
- **Steering準拠**: 関心の分離（UI/ビジネスロジック/イベントハンドリング）を維持

### Technology Alignment

この機能は既存のKrita Python APIとPyQt5スタックを使用します。

**新規依存関係**:
- `Krita.instance().notifier()`: ドキュメントイベント通知システム（Krita標準API）

**既存依存関係の継続使用**:
- `Operations.load_directory_from_metadata()`: メタデータからディレクトリ読み込み
- `Operations.load_timeouts_from_metadata()`: メタデータからタイムアウト設定読み込み
- `Operations.set_ui_value()`: UI値更新メカニズム

**設計パターン整合性**:
- Observer パターン（Notifier/Signal による通知）
- Delegation パターン（BLTExtension → Operations への処理委譲）

### Key Design Decisions

#### Decision 1: Notifier Signal の選択（imageCreated vs viewCreated）

**Context**: Kritaは複数のドキュメントイベントシグナルを提供しています。ドキュメントが開かれたタイミングを検知するために、どのシグナルを使用するかを決定する必要があります。

**Alternatives**:
1. **imageCreated**: 新規画像作成時またはファイル読み込み時に発火
2. **viewCreated**: 新しいビューが作成されたときに発火（タブ切り替え、ウィンドウ分割など）
3. **windowCreated**: メインウィンドウが作成されたときに発火

**Selected Approach**: **imageCreated と viewCreated の両方を使用**

- `imageCreated`: 新規ドキュメント作成時・既存ファイル読み込み時に発火
- `viewCreated`: 既に開かれているドキュメントのビュー作成時（Krita起動時に既存ドキュメントが開かれている場合など）にも発火

**Rationale**:
- `imageCreated`のみではKrita起動時に既に開かれているドキュメントを検知できない可能性がある
- `viewCreated`を併用することで、全てのドキュメント開封パターンをカバーできる
- 両シグナルが同一ドキュメントで連続発火する可能性があるが、メタデータ読み込み処理は冪等性があるため問題ない

**Trade-offs**:
- **利点**: 全てのドキュメント開封シナリオを確実に検知できる
- **欠点**: 同一ドキュメントで2回メタデータ読み込みが発生する可能性（パフォーマンス影響は軽微）

#### Decision 2: メタデータ読み込み処理の配置

**Context**: メタデータ読み込み処理を`BLTExtension`と`Operations`のどちらに配置するか、または新しいコンポーネントを作成するか決定する必要があります。

**Alternatives**:
1. `BLTExtension`内に直接実装（イベントハンドラ内で完結）
2. `Operations`に委譲（既存のメソッドを再利用）
3. 新しい`DocumentManager`クラスを作成（責務分離）

**Selected Approach**: **Operations への委譲（既存メソッド再利用）**

```python
# BLTExtension
def on_document_opened(self, document):
    docker = self.get_docker_instance()
    if docker and docker.operations:
        docker.operations.load_directory_from_metadata()
        docker.operations.load_timeouts_from_metadata()
```

**Rationale**:
- `Operations`クラスは既にメタデータ読み込みロジックを持っており、再利用により重複コードを回避
- UIコールバック機構（`set_ui_value`, `set_ui_setter`）が`Operations`に実装されているため、UI更新が自然に処理される
- 関心の分離を維持：`BLTExtension`はイベント検知のみ、`Operations`はビジネスロジック

**Trade-offs**:
- **利点**: コード重複なし、既存テスト済みロジックを活用、変更範囲が最小
- **欠点**: `BLTExtension`が`BLTDocker`インスタンスへの参照を保持する必要がある

#### Decision 3: Docker インスタンスへのアクセス方法

**Context**: `BLTExtension`から`BLTDocker`のインスタンスにアクセスし、`Operations`を取得する必要があります。

**Alternatives**:
1. グローバル変数でDockerインスタンスを保持
2. `BLTExtension`にインスタンス変数として保持
3. `Operations`インスタンスをグローバルシングルトンとして管理

**Selected Approach**: **BLTExtension にインスタンス変数として保持**

```python
class BLTExtension(Extension):
    def __init__(self, parent):
        super().__init__(parent)
        self._docker_instance = None

    def set_docker_instance(self, docker):
        self._docker_instance = docker
```

**Rationale**:
- グローバル変数を避け、カプセル化を維持
- `BLTDocker`の初期化時に`Extension`インスタンスへの参照を設定することで、相互参照を確立
- テストやデバッグが容易

**Trade-offs**:
- **利点**: カプセル化維持、テスト容易性
- **欠点**: `BLTDocker`と`BLTExtension`間に軽度の結合が発生

## System Flows

### ドキュメント開封時のメタデータ読み込みフロー

```mermaid
sequenceDiagram
    participant K as Krita Application
    participant N as Notifier
    participant E as BLTExtension
    participant D as BLTDocker
    participant O as Operations
    participant M as Document Metadata

    K->>N: ドキュメント開封
    N->>E: imageCreated(document) / viewCreated(view)
    E->>E: get_docker_instance()
    E->>O: load_directory_from_metadata()
    O->>K: activeDocument()
    K-->>O: document
    O->>M: annotation("blt_save_directory")
    M-->>O: metadata
    O->>O: set_ui_value("directory", value)
    O->>D: UI setter callback
    D->>D: dir_edit.setText(value)
    O->>O: log("成功")
    E->>O: load_timeouts_from_metadata()
    O->>M: annotation("blt_timeout_settings")
    M-->>O: timeout data
    O->>O: set_ui_value("timeout_*", value)
    O->>D: UI setter callback
    D->>D: timeout_spinbox.setValue(value)
```

### プラグイン初期化フロー（変更後）

```mermaid
flowchart TB
    A[Krita起動] --> B[BLTExtension.__init__]
    B --> C[setup: Notifier接続]
    C --> D[imageCreated.connect]
    C --> E[viewCreated.connect]
    D --> F[BLTDocker作成]
    E --> F
    F --> G[setup_operations]
    G --> H{メタデータ読み込みは実行しない}
    H --> I[UI初期化完了]

    style H fill:#ffcccc
    style I fill:#ccffcc
```

## Requirements Traceability

| Requirement | Requirement Summary | Components | Interfaces | Flows |
|-------------|---------------------|------------|------------|-------|
| 1.1 | ドキュメント開封イベント検知 | BLTExtension | `Notifier.imageCreated`, `Notifier.viewCreated` | ドキュメント開封時のメタデータ読み込みフロー |
| 1.2-1.4 | 新規作成・ファイル読み込み・起動時検知 | BLTExtension | `imageCreated`, `viewCreated` シグナル | 同上 |
| 2.1-2.2 | メタデータ読み込み | Operations | `load_directory_from_metadata()`, `load_timeouts_from_metadata()` | 同上 |
| 2.3 | デフォルト値使用 | Operations | `_get_metadata_*` メソッドのエラーハンドリング | エラーハンドリングフロー |
| 2.4 | 初期化時は読み込まない | BLTExtension, BLTDocker | `setup()`, `setup_operations()` | プラグイン初期化フロー |
| 3.1-3.2 | UI値自動更新 | Operations | `set_ui_value()`, `set_ui_setter()` | ドキュメント開封時のメタデータ読み込みフロー |
| 3.3 | デフォルトディレクトリ推定 | Operations | `load_directory_from_metadata()` 内の既存ロジック | 同上 |
| 3.4 | ログ出力 | Operations | `log()` メソッド | 同上 |
| 4.1-4.2 | メタデータ保存機能維持 | Operations | `_set_metadata_directory()`, `_set_metadata_timeouts()` | メタデータ保存フロー（既存） |
| 4.3-4.4 | エラーハンドリング維持 | Operations | try-except ブロック、ログ出力 | エラーハンドリングフロー |
| 5.1-5.4 | エラーハンドリング | BLTExtension, Operations | イベントハンドラ、メタデータ読み込みメソッド | エラーハンドリングフロー |

## Components and Interfaces

### Plugin Layer

#### BLTExtension

**Responsibility & Boundaries**
- **Primary Responsibility**: プラグインのライフサイクル管理とKritaイベントの検知
- **Domain Boundary**: Kritaプラグインエントリーポイント
- **Data Ownership**: Dockerインスタンスへの参照
- **Transaction Boundary**: イベント検知のみ（ビジネスロジックは委譲）

**Dependencies**
- **Inbound**: Krita Application（プラグインシステム）
- **Outbound**: Notifier（イベント購読）、BLTDocker（Operationsへのアクセス）
- **External**: `krita.Extension`, `krita.Krita`, `krita.Notifier`

**Contract Definition**

**Service Interface**:
```python
class BLTExtension(Extension):
    def __init__(self, parent: Optional[QObject]) -> None:
        """プラグイン初期化

        Preconditions: Kritaアプリケーションが起動済み
        Postconditions: Notifierシグナルに接続済み
        """

    def setup(self) -> None:
        """プラグイン設定

        Preconditions: __init__が完了済み
        Postconditions: imageCreated/viewCreatedシグナルに接続済み
        Invariants: Notifier接続は1回のみ実行
        """

    def set_docker_instance(self, docker: BLTDocker) -> None:
        """Dockerインスタンスを設定

        Preconditions: dockerが有効なBLTDockerインスタンス
        Postconditions: _docker_instanceに参照が保存される
        """

    def on_image_created(self, document: Document) -> None:
        """新規画像作成時のイベントハンドラ

        Preconditions: Notifierから呼び出される
        Postconditions: メタデータ読み込みが試行される
        """

    def on_view_created(self, view: View) -> None:
        """新規ビュー作成時のイベントハンドラ

        Preconditions: Notifierから呼び出される
        Postconditions: メタデータ読み込みが試行される
        """
```

**State Management**:
- **State Model**: 初期化前 → Notifier接続済み → Dockerインスタンス設定済み
- **Persistence**: なし（メモリ上のインスタンス変数のみ）
- **Concurrency**: Kritaメインスレッドでのみ動作（スレッドセーフ考慮不要）

**Integration Strategy**:
- **Modification Approach**: 既存の`BLTExtension`に`setup()`メソッドとイベントハンドラを追加
- **Backward Compatibility**: `__init__()`の既存処理を維持
- **Migration Path**: 段階的に実装（Notifier接続 → イベントハンドラ → Docker参照設定）

### Business Logic Layer

#### Operations

**Responsibility & Boundaries**
- **Primary Responsibility**: ビジネスロジックとメタデータ管理
- **Domain Boundary**: Krita-Blender連携の操作処理
- **Data Ownership**: UI値、メタデータ読み込み/保存ロジック
- **Transaction Boundary**: 個別メソッド単位（メタデータ読み込み、UI値設定）

**Dependencies**
- **Inbound**: BLTExtension（イベントハンドラから呼び出し）、BLTDocker（UI操作から呼び出し）
- **Outbound**: Document API（メタデータアクセス）、UI Setters（UI更新）
- **External**: `krita.Krita`, `krita.Document`, `PyQt5.QtCore.QByteArray`

**Contract Definition**

**Service Interface**:
```python
class Operations:
    def load_directory_from_metadata(self) -> None:
        """メタデータから保存ディレクトリを読み込む

        Preconditions: Kritaインスタンスが取得可能
        Postconditions:
          - 成功時: UI値とログ出力が更新される
          - 失敗時: 警告ログが出力され、デフォルト値が使用される
        Invariants: UI値は必ず有効な文字列（空文字列含む）
        """

    def load_timeouts_from_metadata(self) -> None:
        """メタデータからタイムアウト設定を読み込む

        Preconditions: Kritaインスタンスが取得可能
        Postconditions:
          - 成功時: 各タイムアウトUI値が更新される
          - 失敗時: デフォルトタイムアウト値が維持される
        Invariants: タイムアウト値は常に正の数値
        """

    def _get_metadata_directory(self, doc: Document) -> Optional[str]:
        """ドキュメントから保存ディレクトリを取得（内部実装）

        Preconditions: docが有効なDocumentインスタンス
        Postconditions: メタデータが存在する場合は文字列、存在しない場合はNone
        """

    def _get_metadata_timeouts(self, doc: Document) -> Dict[str, float]:
        """ドキュメントからタイムアウト設定を取得（内部実装）

        Preconditions: docが有効なDocumentインスタンス
        Postconditions: タイムアウト辞書（空辞書を含む）を返す
        """
```

**Integration Strategy**:
- **Modification Approach**: 既存メソッドを再利用（変更なし）
- **Backward Compatibility**: 既存の呼び出し元（UIボタンクリック）も継続動作
- **Migration Path**: 呼び出しタイミングの追加のみ（BLTDockerからの呼び出しに加え、BLTExtensionからも呼び出す）

### UI Layer

#### BLTDocker

**Responsibility & Boundaries**
- **Primary Responsibility**: UIウィジェット管理とユーザー操作処理
- **Domain Boundary**: ユーザーインターフェース
- **Data Ownership**: UIコンポーネント（QLineEdit, QSpinBox等）
- **Transaction Boundary**: UI操作単位（ボタンクリック、テキスト変更）

**Dependencies**
- **Inbound**: BLTExtension（Dockerインスタンス設定）、ユーザー操作
- **Outbound**: Operations（ビジネスロジック呼び出し）
- **External**: `PyQt5.QtWidgets`, `krita.DockWidget`

**Contract Definition**

**Service Interface**:
```python
class BLTDocker(DockWidget):
    def __init__(self) -> None:
        """Docker初期化

        Preconditions: Kritaが起動済み
        Postconditions: UI構築完了、Operationsインスタンス作成済み
        """

    def setup_operations(self) -> None:
        """Operations設定

        Preconditions: self.operationsが作成済み
        Postconditions: UI setterコールバックが登録される
        Invariants: メタデータ読み込みは実行されない（変更後）
        """
```

**Integration Strategy**:
- **Modification Approach**: `setup_operations()`から`load_timeouts_from_metadata()`呼び出しを削除
- **Backward Compatibility**: 既存のUI setter登録とログ出力接続を維持
- **Migration Path**:
  1. BLTExtensionインスタンスへの参照を追加
  2. `extension.set_docker_instance(self)`を呼び出し
  3. `setup_operations()`からメタデータ読み込み処理を削除

## Data Models

この機能では新しいデータモデルを導入せず、既存のドキュメントメタデータスキーマを継続使用します。

### Existing Metadata Schema

**blt_save_directory**（保存ディレクトリ）:
```json
{
  "directory": "/path/to/layers"
}
```

**blt_timeout_settings**（タイムアウト設定）:
```json
{
  "ping": 3.0,
  "push_structure": 10.0
}
```

### Data Contracts & Integration

**メタデータアクセスAPI**:
- **読み込み**: `Document.annotation(key: str) -> QByteArray`
- **書き込み**: `Document.setAnnotation(key: str, description: str, data: QByteArray) -> None`
- **シリアライゼーション**: JSON形式（UTF-8エンコード）

**バージョニング**: 現在のスキーマを継続使用（変更なし）

## Error Handling

### Error Strategy

エラーハンドリングは既存の`Operations`クラスのパターンを維持します。全てのエラーはログ出力され、プラグインの動作は継続されます。

### Error Categories and Responses

**User Errors**（該当なし）: この機能にはユーザー入力がありません

**System Errors**:
- **Kritaインスタンス取得失敗**: `Operations.load_directory_from_metadata()`内で検知 → 警告ログ出力 → 処理スキップ
- **ドキュメント未取得**: 同上 → 警告ログ出力 → 処理スキップ
- **メタデータ取得失敗**: `_get_metadata_*`メソッド内で検知 → `None`または空辞書を返す → デフォルト値使用

**Business Logic Errors**:
- **Dockerインスタンス未設定**: `BLTExtension.on_*_created()`内で検知 → 処理スキップ（ログ出力なし、通常の初期化フロー）
- **Operationsインスタンス未作成**: 同上 → 処理スキップ

### エラーハンドリングフロー

```mermaid
flowchart TB
    A[イベント発火] --> B{Dockerインスタンス取得}
    B -->|失敗| C[処理スキップ]
    B -->|成功| D{Operationsインスタンス取得}
    D -->|失敗| C
    D -->|成功| E[load_directory_from_metadata]
    E --> F{Kritaインスタンス取得}
    F -->|失敗| G[警告ログ出力]
    F -->|成功| H{アクティブドキュメント取得}
    H -->|失敗| G
    H -->|成功| I{メタデータ取得}
    I -->|失敗| J[デフォルト値使用]
    I -->|成功| K[UI値更新]
    K --> L[成功ログ出力]
    G --> M[処理継続]
    J --> M
    L --> M
    C --> M
```

### Monitoring

既存のログ出力メカニズムを継続使用します：

- **成功**: `INFO`レベルログ（"ドキュメントからディレクトリを読み込み"）
- **警告**: `WARNING`レベルログ（"Kritaインスタンスが取得できません"、"アクティブなドキュメントがありません"）
- **エラー**: `ERROR`レベルログ（メタデータ取得失敗時）

## Testing Strategy

### Unit Tests

1. **BLTExtension.setup()**: Notifierシグナル接続が正しく実行されることを確認
2. **BLTExtension.on_image_created()**: Dockerインスタンスが設定されている場合、メタデータ読み込みが呼ばれることを確認
3. **BLTExtension.on_view_created()**: 同上
4. **Operations.load_directory_from_metadata()**: メタデータが存在する場合、UI値が更新されることを確認
5. **Operations.load_timeouts_from_metadata()**: タイムアウト値がUI値に反映されることを確認

### Integration Tests

1. **ドキュメント新規作成フロー**: 新規ドキュメント作成時にデフォルト値が設定されることを確認
2. **既存ファイル読み込みフロー**: メタデータを含むファイルを開いた際に設定が復元されることを確認
3. **Krita起動時の既存ドキュメントフロー**: Krita起動時に既に開かれているドキュメントのメタデータが読み込まれることを確認
4. **メタデータなしドキュメントフロー**: メタデータが存在しないドキュメントでもエラーが発生しないことを確認
5. **Dockerインスタンス未設定フロー**: Dockerが初期化される前にイベントが発火してもクラッシュしないことを確認

### E2E Tests

1. **設定保存→ドキュメント再読み込み**: ディレクトリとタイムアウトを設定し、ドキュメントを保存・再読み込みして設定が復元されることを確認
2. **複数ドキュメント切り替え**: 異なる設定を持つ複数ドキュメント間で切り替え、それぞれの設定が維持されることを確認（将来対応予定）
3. **エラー耐性**: メタデータ破損時にプラグインが動作し続けることを確認

## Migration Strategy

### Phase 1: Notifier接続の実装

1. `BLTExtension.setup()`メソッドを実装
2. Notifierインスタンスを取得
3. `imageCreated`と`viewCreated`シグナルに接続
4. 空のイベントハンドラを実装（ログ出力のみ）

**Validation**: Kritaを起動し、ドキュメント作成/読み込み時にログ出力を確認

### Phase 2: Docker参照の設定

1. `BLTExtension`に`_docker_instance`インスタンス変数を追加
2. `set_docker_instance()`メソッドを実装
3. `BLTDocker.__init__()`内でExtensionインスタンスを取得し、`set_docker_instance(self)`を呼び出す
4. `get_docker_instance()`メソッドを実装

**Validation**: イベントハンドラ内でDockerインスタンスが正しく取得できることを確認

### Phase 3: メタデータ読み込み呼び出し

1. `on_image_created()`と`on_view_created()`内でメタデータ読み込みを呼び出す
2. `BLTDocker.setup_operations()`から`load_timeouts_from_metadata()`呼び出しを削除

**Validation**: ドキュメント開封時にUI値が自動的に更新されることを確認

### Phase 4: テストと検証

1. 各種シナリオ（新規作成、ファイル読み込み、起動時既存ドキュメント）をテスト
2. エラーハンドリングを検証（メタデータなし、Krita/ドキュメント取得失敗）
3. パフォーマンスを確認（メタデータ読み込みのオーバーヘッド）

**Validation**: 全てのE2Eテストシナリオが成功

### Rollback Strategy

各フェーズで問題が発生した場合：
- **Phase 1**: Notifier接続コードを削除
- **Phase 2**: Docker参照設定コードを削除
- **Phase 3**: `setup_operations()`内の`load_timeouts_from_metadata()`呼び出しを復元
- **Phase 4**: 全変更をロールバック

**Rollback Trigger**:
- ドキュメント開封時にクラッシュが発生
- メタデータ読み込みが全く動作しない
- UI値が更新されない

### Migration Flow

```mermaid
flowchart TB
    A[Phase 1: Notifier接続] --> B{ログ出力確認}
    B -->|OK| C[Phase 2: Docker参照設定]
    B -->|NG| D[Rollback]
    C --> E{インスタンス取得確認}
    E -->|OK| F[Phase 3: メタデータ読み込み]
    E -->|NG| D
    F --> G{UI値更新確認}
    G -->|OK| H[Phase 4: テスト検証]
    G -->|NG| D
    H --> I{全テスト成功}
    I -->|OK| J[完了]
    I -->|NG| D
```
