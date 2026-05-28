# 技術設計書

## 概要

本機能は、Blenderで編集・保存された画像をKritaに読み込む機能を提供する。`SaveAllImages` RPCでBlenderに画像保存を指示し、ファイルシステムの更新時刻ベースで変更されたレイヤーのみを読み込むことで、効率的な双方向テクスチャ編集ワークフローを実現する。

**ユーザー**: Kritaでテクスチャ編集を行い、Blenderでucupaintによるペイント作業を行う3Dアーティスト。Blenderで編集したレイヤーをKritaに反映し、さらに編集を続ける。

**影響**: 既存の`action_load_images`スタブを実装し、`Operations`クラスに新しいメソッドを追加する。`LayerManager.import_layer_from_path`は既存のまま利用し、メタデータ管理パターンを拡張する。

### ゴール

- UIボタンクリックでBlenderから画像を読み込む操作を完成させる
- ファイル更新時刻ベースの差分判定により、変更されたレイヤーのみを読み込む
- タイムアウト設定、エラーハンドリング、ログ出力を実装し、既存のPingとPushStructure操作と一貫性のある動作を提供する

### 非ゴール

- Blender側の`SaveAllImages` RPC実装の変更（既存実装をそのまま利用）
- レイヤー構造の変更検出（ファイルの存在有無のみ確認）
- リアルタイム同期やファイル監視機能

## アーキテクチャ

### 既存アーキテクチャ分析

既存のKritaプラグインは以下のパターンで構成されている:

- **Operations**: 非同期RPC呼び出しを管理し、`_run_async`ヘルパーでasyncio処理をQt UIループに統合
- **LayerManager**: レイヤーのインポート/エクスポート、OpenEXR変換、Krita APIとの橋渡し
- **BlenderRPCClient**: `BlenderStub`を継承し、都度接続パターンでgRPC通信を実行
- **メタデータ永続化**: `doc.setAnnotation(key, json.dumps(data))`でドキュメントに設定を保存

本機能はこれらの既存パターンを維持し、`Operations.action_load_images`の実装と、新しい非同期メソッド`_save_and_load_images_impl`を追加する。

### ハイレベルアーキテクチャ

```mermaid
graph TB
    A[BLTDocker UI] -->|クリック| B[Operations.action_load_images]
    B --> C[Operations._save_and_load_images_impl]
    C --> D[BlenderRPCClient.save_all_images]
    D --> E[Blender gRPCサーバー]
    E -->|success: true| C
    C --> F[ファイル収集・差分判定]
    F --> G[LayerManager.import_layer_from_path]
    G --> H[Kritaビューポート更新]
    B --> I[Kritaメタデータ]
    I -->|blt_last_export読込| F
    G -->|blt_last_import保存| I
```

### 技術整合性

**既存パターンの保持**:
- 非同期RPC呼び出しパターン（`_run_async`ヘルパー）
- メタデータ管理パターン（JSON形式でアノテーション保存）
- タイムアウト管理パターン（`DEFAULT_TIMEOUTS`辞書、`get_timeout`メソッド）
- エラーハンドリングパターン（gRPCエラーのStatus判定、ログ出力）

**新規コンポーネント**:
- `_save_and_load_images_impl`: SaveAllImages RPC呼び出し→ファイル収集→差分判定→レイヤー読み込みの一連の処理
- メタデータキー: `blt_last_export`（レイヤーID→更新時刻マッピング）、`blt_last_import`（読み込み時刻）

**技術スタック整合性**: grpclib、asyncio、PyQt5、OpenEXRなど既存ライブラリのみ使用

**ステアリング準拠**: structure.mdの非同期パターン、tech.mdのgRPC通信、product.mdのメタデータ永続化に準拠

### 主要技術決定

#### 決定1: ファイル更新時刻ベースの差分判定

**決定**: `os.path.getmtime()`で取得したファイル更新時刻を、Kritaドキュメントメタデータに保存した最終エクスポート時刻と比較し、差分を判定する。

**コンテキスト**: 大量のレイヤーがある場合、すべてを毎回読み込むとパフォーマンスが低下する。変更されたレイヤーのみを読み込む必要がある。

**代替案**:
1. レイヤー構造をメタデータに保存し、Blender側から変更されたレイヤーIDリストを取得
2. ファイルハッシュ（MD5/SHA256）で変更検出
3. Blender側で`SavedImageInfo`メッセージにタイムスタンプを含める

**選択アプローチ**: `os.path.getmtime()`でファイル更新時刻を取得し、メタデータと比較する。ファイル収集時に`.exr`ファイルをディレクトリから直接収集し、ファイル名からレイヤーIDを抽出する。

**理由**:
- Blender側のRPC実装変更が不要（ユーザー要求: "Blender側のSaveAllImages周りはそのままでよい"）
- ファイルシステムベースの判定により、Blender側の実装に依存しない
- `os.path.getmtime()`はPython標準ライブラリで提供され、追加依存なし
- ハッシュ計算よりも高速（大量レイヤーでもスケール）

**トレードオフ**:
- 利点: Blender側変更不要、高速、シンプル
- 欠点: ファイル更新時刻がファイルシステムに依存（精度はOS/ファイルシステムによる）、手動ファイル編集を誤検知する可能性

#### 決定2: ディレクトリからの`.exr`ファイル収集

**決定**: `SaveAllImages` RPC成功後、画像ディレクトリ内の`.exr`ファイルをすべて収集し、ファイル名からレイヤーIDを抽出する。

**コンテキスト**: どのレイヤーファイルをチェックすべきかを判定する必要がある。以前のPushStructure操作で送信したレイヤー構造を使う案もあったが、ファイルシステムベースのアプローチに変更。

**代替案**:
1. PushStructure時に送信したLayerNodeリストをメモリまたはメタデータに保存し、そこからレイヤーIDリストを取得
2. Kritaドキュメントのすべてのレイヤーを走査し、各レイヤーに対応するファイルを探す

**選択アプローチ**: ディレクトリ内の`.exr`ファイルを`os.listdir()`または`glob.glob("*.exr")`で収集し、ファイル名（`{layer_id}.exr`）からレイヤーIDを抽出する。

**理由**:
- ファイルシステムを唯一の真実の情報源とし、メモリやメタデータの同期を気にする必要がない
- Blender側で削除されたレイヤーファイルを自然にスキップできる
- レイヤー構造が変更されても、ファイルが存在すれば読み込める

**トレードオフ**:
- 利点: シンプル、ファイルシステムベースで一貫性がある、レイヤー構造の変更に強い
- 欠点: ディレクトリに無関係な`.exr`ファイルがある場合に誤判定（ファイル名形式で軽減）

## システムフロー

### 画像読み込みシーケンス

```mermaid
sequenceDiagram
    participant UI as BLTDocker
    participant Ops as Operations
    participant RPC as BlenderRPCClient
    participant Blender as Blenderサーバー
    participant FS as ファイルシステム
    participant LM as LayerManager
    participant Doc as Kritaドキュメント

    UI->>Ops: action_load_images()
    Ops->>Ops: ディレクトリ検証
    Ops->>Doc: メタデータ読み込み(blt_last_export)
    Ops->>RPC: save_all_images(directory, timeout)
    RPC->>Blender: SaveAllImagesRequest
    Blender-->>RPC: SaveAllImagesResponse(success: true)
    RPC-->>Ops: success
    Ops->>FS: ディレクトリ内の.exrファイル収集
    FS-->>Ops: [{layer_id}.exr, ...]

    loop 各ファイル
        Ops->>FS: os.path.getmtime(file_path)
        FS-->>Ops: file_mtime
        alt file_mtime > last_export[layer_id]
            Ops->>LM: import_layer_from_path(layer_id, file_path)
            LM->>Doc: setPixelData()
            LM->>Doc: refreshProjection()
            Ops->>Doc: blt_last_import[layer_id] = now
            Ops->>Ops: ログ: 読み込み成功
        else file_mtime <= last_export[layer_id]
            Ops->>Ops: ログ: スキップ
        end
    end

    Ops->>UI: ログ: 画像読み込み完了
```

### エラーフロー

```mermaid
graph TB
    A[action_load_images] --> B{ディレクトリ設定済み?}
    B -->|No| C[エラーログ: ディレクトリ未設定]
    B -->|Yes| D[SaveAllImages RPC呼び出し]
    D --> E{RPC成功?}
    E -->|接続エラー| F[エラーログ: サーバー接続不可]
    E -->|タイムアウト| G[エラーログ: タイムアウト超過]
    E -->|gRPCエラー| H{エラータイプ判定}
    H -->|FAILED_PRECONDITION| I[エラーログ: ucupaint無効]
    H -->|その他| J[エラーログ: Blenderエラー]
    E -->|成功| K[ファイル収集・差分判定]
    K --> L{レイヤー存在?}
    L -->|No| M[スキップログ]
    L -->|Yes| N[import_layer_from_path]
    N --> O{読み込み成功?}
    O -->|No| P[エラーログ: 読み込み失敗]
    O -->|Yes| Q[成功ログ]
```

## 要件トレーサビリティ

| 要件 | 要件概要 | コンポーネント | インターフェース | フロー |
|------|---------|--------------|----------------|-------|
| 1.1 | UIボタンクリック→RPC接続開始 | Operations, BLTDocker | `action_load_images()` | 画像読み込みシーケンス |
| 1.2 | ディレクトリ未設定エラー | Operations | `action_load_images()` | エラーフロー |
| 1.3 | ログ出力（接続先、ディレクトリ） | Operations | `log()` | 画像読み込みシーケンス |
| 2.1 | SaveAllImages RPC呼び出し | Operations, BlenderRPCClient | `save_all_images()` | 画像読み込みシーケンス |
| 2.2 | success: trueレスポンス | BlenderRPCClient | `SaveAllImagesResponse` | 画像読み込みシーケンス |
| 2.3 | gRPCエラーステータス | Operations | `_save_and_load_images_impl()` | エラーフロー |
| 2.4 | タイムアウト適用 | Operations | `get_timeout("save_all_images")` | 画像読み込みシーケンス |
| 2.5 | タイムアウトエラーログ | Operations | `log()` | エラーフロー |
| 3.1 | エクスポート時にファイルmtime保存 | Operations | `_set_metadata_last_export()` | (PushStructure時) |
| 3.2 | ドキュメント開封時にメタデータ読み込み | Operations | `_get_metadata_last_export()` | 画像読み込みシーケンス |
| 3.3 | `.exr`ファイル収集 | Operations | `_collect_exr_files()` | 画像読み込みシーケンス |
| 3.4 | ファイル名からレイヤーID抽出、mtime取得 | Operations | `_collect_exr_files()` | 画像読み込みシーケンス |
| 3.5 | ファイル更新時刻が新しい→更新あり | Operations | `_save_and_load_images_impl()` | 画像読み込みシーケンス |
| 3.6 | ファイル更新時刻が同じ/古い→スキップ | Operations | `_save_and_load_images_impl()` | 画像読み込みシーケンス |
| 3.7 | レイヤーIDに対応するレイヤーなし→スキップ | Operations, LayerManager | `get_layer_by_id()` | 画像読み込みシーケンス |
| 3.8 | 読み込み成功時にblt_last_import保存 | Operations | `_set_metadata_last_import()` | 画像読み込みシーケンス |
| 4.1 | import_layer_from_path呼び出し | Operations, LayerManager | `import_layer_from_path()` | 画像読み込みシーケンス |
| 4.2 | レイヤーIDなしエラー | LayerManager | `import_layer_from_path()` | エラーフロー |
| 4.3 | ファイルなしエラー | LayerManager | `import_layer_from_path()` | エラーフロー |
| 4.4 | OpenEXR読み込み・変換 | LayerManager | `load_exr_to_qbytearray_async()` | 画像読み込みシーケンス |
| 4.5 | setPixelData適用 | LayerManager | `setPixelData()` | 画像読み込みシーケンス |
| 4.6 | refreshProjection・view_refresh | LayerManager | `refreshProjection()`, `view_refresh` | 画像読み込みシーケンス |
| 5.1 | 各レイヤー処理結果ログ | Operations | `log()` | 画像読み込みシーケンス |
| 5.2 | サマリーログ | Operations | `log()` | 画像読み込みシーケンス |
| 5.3 | 成功ログ | Operations | `log()` | 画像読み込みシーケンス |
| 5.4 | スキップログ | Operations | `log()` | 画像読み込みシーケンス |
| 5.5 | 失敗ログ | Operations | `log()` | エラーフロー |
| 6.1 | DEFAULT_TIMEOUTSにsave_all_images追加 | Operations | `DEFAULT_TIMEOUTS` | - |
| 6.2 | タイムアウト値をメタデータ保存 | Operations | `_set_metadata_timeouts()` | - |
| 6.3 | メタデータからタイムアウト読み込み | Operations | `_get_metadata_timeouts()` | - |
| 6.4 | 接続エラーログ | Operations | `log()` | エラーフロー |
| 6.5 | タイムアウトエラーログ | Operations | `log()` | エラーフロー |
| 6.6 | ucupaint無効エラーログ | Operations | `log()` | エラーフロー |

## コンポーネントとインターフェース

### Operations（拡張）

#### 責任と境界

**主要責任**: Krita-Blender間のRPC操作を管理し、非同期処理をQt UIループに統合する。メタデータの読み書き、タイムアウト管理、エラーハンドリングを担当。

**ドメイン境界**: Krita UI層とgRPC通信層の橋渡し。LayerManagerとBlenderRPCClientに依存。

**データ所有権**: UI値（host, port, directory）、タイムアウト設定、メタデータ（ドキュメントアノテーションとして永続化）

#### 依存関係

**インバウンド**: BLTDocker（UIボタンクリック）

**アウトバウンド**: BlenderRPCClient（gRPC通信）、LayerManager（レイヤーインポート）、Kritaドキュメント（メタデータ読み書き）

**外部**: grpclib（gRPCクライアントライブラリ）、asyncio（非同期処理）

#### 契約定義

**サービスインターフェース**:

```python
class Operations:
    # 既存メソッド
    def action_ping(self) -> None: ...
    def action_push_structure(self) -> None: ...
    def get_timeout(self, operation_name: str) -> float: ...
    def set_timeout(self, operation_name: str, timeout: float) -> None: ...

    # 新規メソッド
    def action_load_images(self) -> None:
        """画像読み込みアクション（UIボタンから呼び出し）

        事前条件:
        - directoryが設定済み
        - Kritaドキュメントがアクティブ

        事後条件:
        - SaveAllImages RPC呼び出し完了
        - 変更されたレイヤーがKritaに読み込まれている
        - メタデータblt_last_importが更新されている

        エラー:
        - ディレクトリ未設定: ERRORログ
        - RPC接続エラー: ERRORログ
        - タイムアウト: ERRORログ
        - gRPCエラー: ERRORログ（エラータイプ別）
        """

    async def _save_and_load_images_impl(
        self,
        directory: str,
        timeout: float
    ) -> bool:
        """SaveAllImages RPC呼び出し→ファイル収集→差分判定→レイヤー読み込み

        Args:
            directory: 画像ディレクトリパス
            timeout: タイムアウト値（秒）

        Returns:
            成功時True、失敗時False

        事前条件:
        - directoryが存在するディレクトリパス
        - Kritaドキュメントがアクティブ

        事後条件:
        - Blender側のucupaintレイヤーがOpenEXR形式で保存されている
        - 変更されたレイヤーがKritaに読み込まれている
        - 読み込み結果がログ出力されている

        エラー:
        - StreamTerminatedError: 接続エラー
        - asyncio.TimeoutError: タイムアウト
        - GRPCError: Blender側エラー（Status別処理）
        """

    def _collect_exr_files(self, directory: str) -> list[tuple[str, str, float]]:
        """ディレクトリ内の.exrファイルを収集

        Args:
            directory: 画像ディレクトリパス

        Returns:
            (layer_id, file_path, file_mtime)のリスト

        事前条件:
        - directoryが存在するディレクトリパス

        事後条件:
        - .exrファイルのリストが返される
        """

    def _get_metadata_last_export(
        self,
        doc: Document
    ) -> dict[str, float]:
        """メタデータからレイヤー別最終エクスポート時刻を取得

        Args:
            doc: Kritaドキュメント

        Returns:
            {layer_id: mtime}の辞書

        事前条件:
        - docがアクティブなドキュメント

        事後条件:
        - blt_last_exportメタデータが読み込まれている（存在しない場合は空辞書）
        """

    def _set_metadata_last_export(
        self,
        doc: Document,
        last_export: dict[str, float]
    ) -> None:
        """メタデータにレイヤー別最終エクスポート時刻を保存

        Args:
            doc: Kritaドキュメント
            last_export: {layer_id: mtime}の辞書

        事前条件:
        - docがアクティブなドキュメント

        事後条件:
        - blt_last_exportメタデータが保存されている
        """

    def _set_metadata_last_import(
        self,
        doc: Document,
        layer_id: str,
        import_time: float
    ) -> None:
        """メタデータにレイヤー別読み込み時刻を記録

        Args:
            doc: Kritaドキュメント
            layer_id: レイヤーID
            import_time: 読み込み時刻（エポック秒）

        事前条件:
        - docがアクティブなドキュメント

        事後条件:
        - blt_last_import[layer_id]メタデータが保存されている
        """
```

**不変条件**:
- `DEFAULT_TIMEOUTS`に`save_all_images`キーが存在する（デフォルト10秒）
- メタデータはJSON形式でドキュメントアノテーションに保存される
- タイムアウト値は常に正の浮動小数点数

#### 統合戦略

**変更アプローチ**: `action_load_images`のスタブを実装で置き換え、新しいメソッドを追加する。既存のPing/PushStructure実装パターンを踏襲。

**後方互換性**: 既存メソッドに変更なし。新しいメタデータキー（`blt_last_export`, `blt_last_import`）を追加するが、既存ドキュメントでは空辞書として扱う。

**移行パス**: なし（新機能追加）

### BlenderRPCClient（拡張）

#### 責任と境界

**主要責任**: BlenderStubを継承し、gRPC通信を都度接続パターンで実行する。

**ドメイン境界**: gRPC通信層。Protocol Buffersメッセージのシリアライゼーション/デシリアライゼーションを担当。

**データ所有権**: なし（ステートレス）

#### 依存関係

**インバウンド**: Operations

**アウトバウンド**: grpclibのChannel、BlenderStub

**外部**: grpclib（Python非同期gRPCライブラリ）

#### 契約定義

**APIコントラクト**:

| メソッド | リクエスト | レスポンス | エラー |
|---------|-----------|-----------|--------|
| save_all_images | SaveAllImagesRequest(directory: str) | SaveAllImagesResponse(success: bool) | INTERNAL, FAILED_PRECONDITION, NOT_FOUND, DEADLINE_EXCEEDED |

**SaveAllImagesRequest**:
```python
@dataclass
class SaveAllImagesRequest:
    directory: str  # 保存先ディレクトリパス
```

**SaveAllImagesResponse**:
```python
@dataclass
class SaveAllImagesResponse:
    success: bool  # 成功フラグ
```

**エラーステータス**:
- `INTERNAL`: Blender内部エラー（ucupaint API呼び出し失敗など）
- `FAILED_PRECONDITION`: ucupaintアドオンが無効
- `NOT_FOUND`: ディレクトリが存在しない
- `DEADLINE_EXCEEDED`: タイムアウト

#### 統合戦略

**変更アプローチ**: 既存の`_unary_unary`メソッドを使用し、`save_all_images`メソッドは親クラス`BlenderStub`から継承される。変更不要。

### LayerManager（再利用）

#### 責任と境界

**主要責任**: Kritaレイヤー操作とOpenEXR画像変換を管理する。

**ドメイン境界**: Krita APIとOpenEXRライブラリの橋渡し。

**データ所有権**: なし（Kritaドキュメント内のレイヤーデータを操作）

#### 依存関係

**インバウンド**: Operations

**アウトバウンド**: Krita API（Document, Node）、OpenEXR、Imath

**外部**: OpenEXR（画像ライブラリ）、Imath（数学ライブラリ）

#### 契約定義

**サービスインターフェース**（既存メソッド）:

```python
class LayerManager:
    def import_layer_from_path(
        self,
        layer_id: str,
        image_path: str
    ) -> bool:
        """OpenEXRファイルからレイヤーに画像データを設定

        Args:
            layer_id: レイヤーID
            image_path: OpenEXRファイルパス

        Returns:
            成功時True、失敗時False

        事前条件:
        - layer_idに対応するレイヤーがKritaドキュメントに存在
        - image_pathが存在するOpenEXRファイル

        事後条件:
        - レイヤーの画像データが更新されている
        - ビューポートが更新されている（refreshProjection, view_refresh）

        エラー:
        - レイヤーIDなし: ERRORログ、False返却
        - ファイルなし: ERRORログ、False返却
        - OpenEXR読み込みエラー: ERRORログ、False返却
        """

    def get_layer_by_id(self, layer_id: str) -> Node | None:
        """レイヤーIDでレイヤーを取得

        Args:
            layer_id: レイヤーID

        Returns:
            レイヤーNode、存在しない場合None

        事前条件:
        - Kritaドキュメントがアクティブ

        事後条件:
        - レイヤーNodeまたはNoneが返される
        """
```

**不変条件**:
- `import_layer_from_path`はレイヤーの画像データのみを更新し、レイヤープロパティ（名前、不透明度など）は変更しない
- OpenEXRファイルのカラー深度とカラープロファイルはKritaドキュメントの設定に変換される

#### 統合戦略

**変更アプローチ**: 既存実装をそのまま利用。変更不要。

## データモデル

### ドメインモデル

#### メタデータエンティティ

**blt_last_export**:
- **目的**: レイヤー別の最終エクスポート時刻を保存
- **構造**: `{layer_id: file_mtime}`
- **型**: `dict[str, float]`（JSON形式でドキュメントアノテーションに保存）
- **ライフサイクル**: PushStructure時に作成・更新、LoadImages時に読み込み

**blt_last_import**:
- **目的**: レイヤー別の読み込み時刻を記録
- **構造**: `{layer_id: import_time}`
- **型**: `dict[str, float]`（JSON形式でドキュメントアノテーションに保存）
- **ライフサイクル**: LoadImages時に作成・更新

**blt_timeout_settings**（既存）:
- **目的**: 操作別タイムアウト値を保存
- **構造**: `{operation_name: timeout_seconds}`
- **型**: `dict[str, float]`
- **拡張**: `"save_all_images"`キーを追加（デフォルト10.0秒）

#### ビジネスルールと不変条件

**メタデータの整合性**:
- `blt_last_export`のキーはレイヤーID（UUID文字列）
- ファイル更新時刻（`file_mtime`）は`os.path.getmtime()`の返り値（エポック秒）
- `blt_last_import`の値は`time.time()`の返り値（エポック秒）

**差分判定ルール**:
- `file_mtime > last_export[layer_id]`: 更新あり（読み込み）
- `file_mtime <= last_export[layer_id]`: スキップ
- `layer_id not in last_export`: 初回エクスポート扱い（読み込み）
- レイヤーIDに対応するレイヤーなし: スキップ

### 論理データモデル

#### エンティティ関係

```mermaid
erDiagram
    DOCUMENT ||--o{ LAYER : contains
    DOCUMENT ||--|| METADATA : has
    METADATA ||--o{ LAST_EXPORT : stores
    METADATA ||--|| TIMEOUT_SETTINGS : stores
    LAYER ||--o| EXR_FILE : corresponds_to
    LAST_EXPORT ||--|| LAYER : references

    DOCUMENT {
        string filePath
        string colorDepth
        string colorProfile
    }

    LAYER {
        string uniqueId PK
        string name
        string type
    }

    METADATA {
        json blt_last_export
        json blt_last_import
        json blt_timeout_settings
    }

    LAST_EXPORT {
        string layer_id FK
        float file_mtime
    }

    EXR_FILE {
        string file_path
        string layer_id FK
        float file_mtime
    }

    TIMEOUT_SETTINGS {
        string operation_name PK
        float timeout_seconds
    }
```

**属性と型**:
- `LAST_EXPORT.layer_id`: レイヤーID（UUID文字列）
- `LAST_EXPORT.file_mtime`: ファイル更新時刻（エポック秒、float）
- `EXR_FILE.file_path`: OpenEXRファイルパス（絶対パス）
- `EXR_FILE.layer_id`: ファイル名から抽出されたレイヤーID
- `EXR_FILE.file_mtime`: `os.path.getmtime()`の返り値

**参照整合性ルール**:
- `LAST_EXPORT.layer_id`は`LAYER.uniqueId`を参照（外部キー制約なし、スキップで対応）
- `EXR_FILE.layer_id`は`LAYER.uniqueId`を参照（外部キー制約なし、スキップで対応）

### 物理データモデル

#### Kritaドキュメントアノテーション

**ストレージ**: Kritaドキュメント内のアノテーション（`.kra`ファイルに埋め込み）

**アクセスパターン**: `doc.annotation(key)` / `doc.setAnnotation(key, QByteArray(json.dumps(data).encode()))`

**スキーマ**:

**blt_last_export**:
```json
{
  "{layer_id_1}": 1234567890.123,
  "{layer_id_2}": 1234567891.456,
  ...
}
```

**blt_last_import**:
```json
{
  "{layer_id_1}": 1234567892.789,
  "{layer_id_2}": 1234567893.012,
  ...
}
```

**blt_timeout_settings**（既存に`save_all_images`追加）:
```json
{
  "ping": 3.0,
  "push_structure": 10.0,
  "save_all_images": 10.0
}
```

**インデックス**: なし（辞書キーでルックアップ）

**パーティショニング**: なし

### データコントラクトと統合

#### gRPC SaveAllImages

**リクエストスキーマ**:
```protobuf
message SaveAllImagesRequest {
  string directory = 1;
}
```

**レスポンススキーマ**:
```protobuf
message SaveAllImagesResponse {
  bool success = 1;
}
```

**バリデーションルール**:
- `directory`: 空文字列でない、存在するディレクトリパス

**シリアライゼーション**: Protocol Buffers（betterproto）

#### ファイルシステムデータ

**ファイル命名規則**: `{layer_id}.exr`
- 例: `{12345678-1234-1234-1234-123456789abc}.exr`

**ファイル収集パターン**: `os.listdir(directory)` + `.endswith(".exr")`フィルタ

**レイヤーID抽出**: `os.path.splitext(os.path.basename(file_path))[0]`

## エラーハンドリング

### エラー戦略

既存のPing/PushStructure実装と同じパターンを踏襲する。gRPCエラーをキャッチし、エラータイプ別にログ出力する。タイムアウトは`asyncio.wait_for`で実装し、`asyncio.TimeoutError`をキャッチする。

### エラーカテゴリと対応

#### ユーザーエラー

**ディレクトリ未設定**:
- 条件: `directory`が空文字列
- 対応: ERRORログ「保存先ディレクトリが指定されていません」、処理中断
- ユーザーアクション: UIでディレクトリを設定

**レイヤーIDなし**:
- 条件: `.exr`ファイルに対応するレイヤーがKritaドキュメントに存在しない
- 対応: INFOログ「スキップ: {layer_id} (レイヤーなし)」、該当ファイルをスキップ
- ユーザーアクション: なし（Blender側で削除されたレイヤーの可能性）

#### システムエラー

**RPC接続エラー**:
- 条件: `StreamTerminatedError`（Blenderサーバーが起動していない、ネットワークエラー）
- 対応: ERRORログ「画像読み込み失敗: Blenderサーバーに接続できません ({host}:{port})」
- ユーザーアクション: Blenderサーバーを起動、ホスト/ポート設定を確認

**タイムアウト**:
- 条件: `asyncio.TimeoutError`（RPC処理が設定時間内に完了しない）
- 対応: ERRORログ「画像読み込み失敗: 処理がタイムアウトしました（{timeout}秒超過）」
- ユーザーアクション: タイムアウト値を増やす、Blender側の処理を確認

**OpenEXR読み込みエラー**:
- 条件: `OpenEXR.InputFile`でファイル読み込み失敗（ファイル破損、形式エラー）
- 対応: ERRORログ「読み込み失敗: {layer_name} - Failed to load OpenEXR file」
- ユーザーアクション: ファイルを再エクスポート、ファイル形式を確認

#### ビジネスロジックエラー

**ucupaintアドオン無効**:
- 条件: `GRPCError`でStatus.FAILED_PRECONDITION
- 対応: ERRORログ「Ucupaintアドオンが有効化されていません」
- ユーザーアクション: Blenderでucupaintアドオンを有効化

**ディレクトリなし**:
- 条件: `GRPCError`でStatus.NOT_FOUND
- 対応: ERRORログ「画像読み込み失敗: ディレクトリが見つかりません ({directory})」
- ユーザーアクション: ディレクトリを作成、パスを確認

**Blender内部エラー**:
- 条件: `GRPCError`でStatus.INTERNAL
- 対応: ERRORログ「画像読み込み失敗: Blenderでエラーが発生しました」
- ユーザーアクション: Blenderログを確認、エラー内容に応じて対処

### エラーフロー可視化

```mermaid
flowchart TD
    A[action_load_images] --> B{ディレクトリ設定済み?}
    B -->|No| C[ERRORログ: ディレクトリ未設定]
    C --> END1[処理中断]

    B -->|Yes| D[SaveAllImages RPC]
    D --> E{RPC成功?}

    E -->|StreamTerminatedError| F[ERRORログ: サーバー接続不可]
    F --> END2[処理中断]

    E -->|asyncio.TimeoutError| G[ERRORログ: タイムアウト超過]
    G --> END3[処理中断]

    E -->|GRPCError| H{Status判定}
    H -->|FAILED_PRECONDITION| I[ERRORログ: ucupaint無効]
    H -->|NOT_FOUND| J[ERRORログ: ディレクトリなし]
    H -->|INTERNAL| K[ERRORログ: Blenderエラー]
    I --> END4[処理中断]
    J --> END4
    K --> END4

    E -->|成功| L[ファイル収集]
    L --> M{各ファイル処理}

    M --> N{レイヤー存在?}
    N -->|No| O[INFOログ: スキップ]
    O --> M

    N -->|Yes| P{ファイル更新時刻判定}
    P -->|file_mtime <= last_export| Q[INFOログ: スキップ 変更なし]
    Q --> M

    P -->|file_mtime > last_export| R[import_layer_from_path]
    R --> S{読み込み成功?}

    S -->|No| T[ERRORログ: 読み込み失敗]
    T --> M

    S -->|Yes| U[INFOログ: 読み込み成功]
    U --> V[メタデータ更新]
    V --> M

    M -->|全ファイル処理完了| W[INFOログ: サマリー]
    W --> END5[処理完了]
```

### モニタリング

**ログレベル**:
- `INFO`: 通常動作（読み込み開始、成功、スキップ、サマリー）
- `WARNING`: 軽微な問題（メタデータ読み込み失敗、デフォルト値使用）
- `ERROR`: エラー（RPC失敗、ファイル読み込み失敗、ディレクトリ未設定）
- `SUCCESS`: 成功（SaveAllImages成功）

**ログ出力先**: Krita Dockerログウィジェット、標準出力（Kritaコンソール）

**健全性チェック**: なし（操作ごとに手動実行）

## テスト戦略

### ユニットテスト

1. **Operations._collect_exr_files**: ディレクトリ内の`.exr`ファイル収集、レイヤーID抽出、mtime取得
2. **Operations._get_metadata_last_export**: メタデータ読み込み、JSON解析、空辞書デフォルト
3. **Operations._set_metadata_last_export**: メタデータ書き込み、JSON直列化
4. **Operations._set_metadata_last_import**: レイヤーID別読み込み時刻記録
5. **LayerManager.import_layer_from_path**: OpenEXR読み込み、ピクセルデータ適用、ビューポート更新（既存テスト）

### 統合テスト

1. **SaveAllImages RPC呼び出し**: BlenderRPCClient→Blenderサーバー、success: trueレスポンス確認
2. **ファイル収集→差分判定**: `.exr`ファイル収集→mtime取得→last_exportと比較→更新ありレイヤーリスト作成
3. **差分判定→レイヤー読み込み**: 更新ありレイヤーのみimport_layer_from_path呼び出し、スキップレイヤー確認
4. **メタデータ更新フロー**: PushStructure→エクスポート→blt_last_export保存→LoadImages→blt_last_import保存
5. **エラーハンドリングフロー**: RPC接続エラー、タイムアウト、gRPCエラー（Status別）、レイヤーIDなし、ファイルなし

### E2Eテスト

1. **初回読み込み**: PushStructure→Blenderでペイント→SaveAllImages→LoadImages→全レイヤー読み込み確認
2. **差分読み込み**: PushStructure→Blenderでペイント（一部レイヤー）→SaveAllImages→LoadImages→変更レイヤーのみ読み込み確認
3. **スキップ動作**: PushStructure→SaveAllImages（Blender側で変更なし）→LoadImages→全レイヤースキップ確認
4. **タイムアウト設定**: タイムアウト値変更→メタデータ保存→ドキュメント再読み込み→タイムアウト値反映確認
5. **エラーリカバリー**: Blenderサーバー停止→LoadImages→接続エラーログ確認→サーバー起動→LoadImages成功

### パフォーマンステスト

1. **大量レイヤー（100レイヤー）**: ファイル収集・差分判定・読み込み時間測定（目標: 10秒以内）
2. **大量ファイル（1000ファイル）**: ディレクトリ内ファイル収集時間測定（目標: 1秒以内）
3. **高頻度読み込み**: 連続10回LoadImages実行、メモリリーク確認
4. **大容量OpenEXR（4K解像度）**: 読み込み時間測定、メモリ使用量確認
