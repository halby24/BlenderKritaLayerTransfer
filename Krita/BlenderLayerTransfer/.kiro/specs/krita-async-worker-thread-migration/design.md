# Technical Design: Krita非同期処理のワーカースレッド移行

## Overview

Krita側の非同期処理アーキテクチャをメインスレッドとワーカースレッドに明確に分離し、コードの保守性と安定性を向上させる。現在のコードベースは`asyncio.run()`によるメインスレッドブロッキング、qasyncio前提の未使用コードパス、Krita API呼び出しとasync処理の混在など、複数の設計上の問題を抱えている。この設計により、専用ワーカースレッドで独立したasyncioイベントループを実行し、メインスレッドはKrita API呼び出しと同期的な待機のみを担当する。

**ユーザー**: Kritaプラグイン開発者および保守担当者が、スレッド安全な非同期処理を実装する。

**影響**: 既存の`AsyncRunner`クラスを完全にリファクタリングし、`operations.py`の3つのasync関数(`_ping_impl`, `_push_structure_impl`, `_save_and_load_images_impl`)をワーカースレッド実行に移行する。qasyncio関連コードを削除し、UI操作のブロッキングを許容することでアーキテクチャを簡素化する。

### Goals
- メインスレッドとワーカースレッドの責任境界を明確化
- Krita API呼び出しをメインスレッドに制限し、スレッド安全性を保証
- qasyncio依存を削除し、独立したワーカースレッドイベントループで非同期処理を実行
- 肥大化した`_save_and_load_images_impl`(131行)を責任ごとに分離
- 既存機能の動作を完全に保持しながらアーキテクチャを改善

### Non-Goals
- UIの非ブロッキング化(プログレスバー、キャンセル機能)は将来の拡張として除外
- ストリーミングRPCへの対応は本設計の範囲外
- パフォーマンス最適化(並列度向上、キャッシング)は別仕様で対応
- 他のKritaプラグインとの統合は考慮しない

## Architecture

### Existing Architecture Analysis

**現在の問題**:
1. **メインスレッドブロッキング**: `AsyncRunner.run_async()`が`asyncio.run()`でUIをフリーズさせる
2. **未使用のイベントループ検出**: qasyncio前提の`get_running_loop()`分岐が実質デッドコード
3. **Krita API混在**: `_save_and_load_images_impl`内で`pixelData()`などのメインスレッド必須API呼び出しがasync関数内に存在
4. **責任の肥大化**: `_save_and_load_images_impl`(131行)がRPC通信・ファイル収集・差分判定・レイヤー読み込みを兼務
5. **エラーハンドリング重複**: `AsyncRunner._handle_error()`(84行)とasync関数内のtry-exceptが二重構造

**維持すべき既存パターン**:
- Protocol Buffers定義に基づくgRPC通信
- `DocumentMetadataService`によるKritaアノテーションへのメタデータ永続化
- `LayerManager`によるレイヤー階層操作とOpenEXRエクスポート
- `asyncio.to_thread() + asyncio.gather()`による並列画像エクスポート

### High-Level Architecture

```mermaid
graph TB
    subgraph MainThread["メインスレッド (Qt UI)"]
        UI[ui.py: BLTDocker]
        OPS[operations.py: Operations]
        KAPI[Krita API呼び出し]
        UI -->|ボタンクリック| OPS
        OPS -->|pixelData等| KAPI
    end

    subgraph WorkerThread["ワーカースレッド"]
        WR[WorkerRunner]
        LOOP[asyncio event loop]
        GRPC[gRPC Client]
        EXRIO[OpenEXR I/O]
        WR -->|asyncio.run| LOOP
        LOOP -->|async task| GRPC
        LOOP -->|asyncio.to_thread| EXRIO
    end

    OPS -->|submit_task: Queue| WR
    WR -->|Event.set: 結果| OPS
    OPS -->|wait: threading.Event| OPS
```

**Architecture Integration**:
- **既存パターン保持**: `LayerManager`, `DocumentMetadataService`, `BlenderRPCClient`の責任境界を維持
- **新規コンポーネント**: `WorkerRunner`(専用ワーカースレッド管理)、`GRPCErrorFormatter`(エラーメッセージ生成)
- **Technology Alignment**: grpclibの非同期APIを維持、ThreadPoolによる並列I/Oを継続
- **Steering Compliance**: structure.mdの関心の分離原則、tech.mdの非同期優先方針を遵守

### Technology Alignment

本機能は既存のKritaプラグインアーキテクチャへの改善であり、新規技術スタックは導入しない。

**既存技術の継続使用**:
- **grpclib**: 非同期gRPCクライアント(変更なし)
- **asyncio**: Pythonの標準非同期ライブラリ(使用方法を改善)
- **threading**: 標準ライブラリのスレッド管理(新規使用)
- **queue.Queue**: スレッド間通信(新規使用)
- **OpenEXR + NumPy**: 画像I/O処理(変更なし)

**削除する依存**:
- **qasyncio**: 未使用のため完全削除(pyproject.tomlからも除去)

**新規導入ライブラリ**: なし(標準ライブラリのみ使用)

### Key Design Decisions

#### Decision 1: ワーカースレッド内で独立したasyncioループを実行

**Context**: 現在の`AsyncRunner.run_async()`は`asyncio.run()`でメインスレッドをブロックし、UIがフリーズする。qasyncioによるQtイベントループ統合は未実装であり、複雑さのみ増加させている。

**Alternatives**:
1. **qasyncioでQtイベントループと統合**: Qtのイベントループとasyncioを統合し、非ブロッキング実行を実現
2. **threading.Threadで専用ワーカー作成**: ワーカースレッドで`asyncio.run()`を実行し、メインスレッドは`Event.wait()`で待機
3. **concurrent.futures.ThreadPoolExecutor使用**: スレッドプールにasyncタスクを投げ、`Future.result()`で待機

**Selected Approach**: **Option 2 - 専用ワーカースレッドで独立したイベントループ**

```python
class WorkerRunner:
    def __init__(self):
        self.task_queue: queue.Queue = queue.Queue()
        self.result_dict: dict[str, Any] = {}
        self.worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker_thread.start()

    def _worker_loop(self):
        # ワーカースレッド内で独立したasyncioループを作成
        asyncio.run(self._async_worker_loop())

    async def _async_worker_loop(self):
        while True:
            task_id, coro, result_event = await asyncio.to_thread(self.task_queue.get)
            try:
                result = await coro
                self.result_dict[task_id] = ("success", result)
            except Exception as e:
                self.result_dict[task_id] = ("error", e)
            finally:
                result_event.set()
```

**Rationale**:
- **シンプルさ**: qasyncio統合よりも実装が単純で、デバッグが容易
- **明確な境界**: メインスレッド(Krita API)とワーカースレッド(非同期I/O)の責任が明確
- **既存コード再利用**: `asyncio.run()`の動作を維持しつつ、別スレッドに移行するだけ
- **Qtイベントループ非依存**: Kritaの内部実装変更に影響されない

**Trade-offs**:
- **UIブロッキング**: メインスレッドは`Event.wait()`で同期的に待機するため、処理中はUIが応答しない
- **将来の拡張制約**: プログレスバーやキャンセル機能を追加する場合、追加のコールバック機構が必要
- **メリット**: アーキテクチャの複雑さを大幅に削減、qasyncio依存を排除

#### Decision 2: Krita API呼び出しを同期関数に分離

**Context**: 現在の`_save_and_load_images_impl`(131行)はasync関数内でKrita APIを呼び出しており、メインスレッド実行が必須な処理とワーカースレッド実行可能な処理の境界が不明確。

**Alternatives**:
1. **async関数内でQMetaObject.invokeMethod**: メインスレッドコールバックを明示的に呼び出す
2. **Krita API呼び出しを事前に同期実行**: async関数呼び出し前にメインスレッドで完了
3. **デコレーターで自動検出**: `@main_thread_only`デコレーターでKrita API関数を自動的にメインスレッドに委譲

**Selected Approach**: **Option 2 - 事前同期実行パターン**

```python
def action_load_images(self):
    # [フェーズ1] メインスレッドでKrita API呼び出し
    doc = self._get_active_document()
    if not doc:
        return

    last_export = self.metadata_service.get_last_export(doc)
    last_import = self.metadata_service.get_last_import(doc)
    directory = self.get_ui_value("directory", "")

    # [フェーズ2] ワーカースレッドでRPC呼び出し(Krita API非依存)
    async def rpc_call():
        return await self._rpc_save_all_images(host, port, timeout)

    response = self.worker_runner.run_and_wait(rpc_call, timeout_sec=timeout)

    # [フェーズ3] メインスレッドでレイヤー読み込み
    for layer_id, file_path in response.layers:
        self.layer_manager.import_layer_from_path(layer_id, file_path)
```

**Rationale**:
- **明示的な境界**: コードの構造自体がスレッド境界を示す
- **静的解析可能**: async関数内にKrita API呼び出しが存在しないことをコードレビューで確認可能
- **デバッグ容易性**: スタックトレースでメインスレッド/ワーカースレッドの区別が明確

**Trade-offs**:
- **コード量増加**: 1つのasync関数を3フェーズに分割するため、ボイラープレート増加
- **フェーズ間データ受け渡し**: 関数引数で明示的に渡す必要がある
- **メリット**: スレッド安全性をコンパイル時に保証、Krita APIの誤用を防止

#### Decision 3: 責任ごとの関数分離とエラーハンドリング専用クラス化

**Context**: `_save_and_load_images_impl`(131行)はRPC通信、ファイル収集、差分判定、レイヤー読み込みを兼務。`AsyncRunner._handle_error()`(84行)は`request_type`による分岐が複雑。

**Alternatives**:
1. **単一クラスで責任分離**: `operations.py`内でメソッド分割のみ実施
2. **新規サービスクラス作成**: `ImageSyncService`, `LayerImportService`など専用クラスに分離
3. **Strategyパターン**: 操作種別ごとにStrategy実装を分離

**Selected Approach**: **Option 1 - メソッド分割 + GRPCErrorFormatterクラス化**

```python
# operations.py内
async def _rpc_save_all_images(self, host: str, port: int, timeout: float) -> SaveAllImagesResponse:
    """RPC通信のみを担当"""
    client = self._get_client()
    return await asyncio.wait_for(client.save_all_images(request), timeout=timeout)

def _collect_and_filter_exr_files(self, directory: str, last_export: dict, last_import: dict) -> list[tuple]:
    """ファイル収集と差分判定のみを担当"""
    exr_files = self._collect_exr_files(directory)
    return [(layer_id, path, mtime) for layer_id, path, mtime in exr_files
            if self._determine_update_status(layer_id, mtime, last_export, last_import)]

def _import_layers_from_files(self, layer_files: list[tuple]) -> tuple[int, int, int]:
    """レイヤー読み込みとメタデータ更新のみを担当"""
    success, skip, fail = 0, 0, 0
    for layer_id, file_path, file_mtime in layer_files:
        # 読み込みロジック...
    return success, skip, fail

# 新規クラス: error_formatter.py
class GRPCErrorFormatter:
    @staticmethod
    def format(error: GRPCError, context: dict[str, Any]) -> str:
        templates = {
            Status.DEADLINE_EXCEEDED: "処理がタイムアウトしました（{timeout}秒超過）",
            Status.UNAVAILABLE: "Blenderサーバーに接続できません ({host}:{port})",
            # ...
        }
        template = templates.get(error.status, "予期しないエラーが発生しました: {message}")
        return template.format(**context, message=error.message)
```

**Rationale**:
- **段階的リファクタリング**: 既存の`operations.py`を維持しつつメソッド抽出のみで対応
- **テスタビリティ**: 各メソッドが単一責任を持つため、ユニットテスト作成が容易
- **エラー処理の再利用**: `GRPCErrorFormatter`を他の操作でも利用可能

**Trade-offs**:
- **operations.pyの肥大化継続**: 新規クラス作成ではないため、ファイルサイズは大きいまま
- **ドメイン境界不明瞭**: サービス層の分離はされないため、将来的なリファクタリング余地あり
- **メリット**: 最小変更で責任分離を実現、既存コードの大幅な書き換え不要

## System Flows

### Sequence Diagram: ワーカースレッドでのRPC実行フロー

```mermaid
sequenceDiagram
    participant UI as ui.py<br/>(Main Thread)
    participant OPS as operations.py<br/>(Main Thread)
    participant WR as WorkerRunner<br/>(Main Thread)
    participant WT as WorkerThread<br/>(Worker Thread)
    participant GRPC as gRPC Client<br/>(Worker Thread)

    UI->>OPS: on_ping_clicked()
    OPS->>OPS: host = get_ui_value("host")
    OPS->>WR: run_and_wait(coro=_rpc_ping(...), timeout=3.0)
    WR->>WR: task_id = uuid4()
    WR->>WR: event = threading.Event()
    WR->>WT: task_queue.put((task_id, coro, event))

    Note over WT: asyncio event loop内
    WT->>WT: task_id, coro, event = await to_thread(queue.get)
    WT->>GRPC: result = await coro
    GRPC-->>WT: PingResponse
    WT->>WT: result_dict[task_id] = ("success", result)
    WT->>WR: event.set()

    WR->>WR: event.wait(timeout)
    WR->>WR: status, value = result_dict.pop(task_id)
    WR-->>OPS: return value
    OPS->>UI: log("Ping成功", "SUCCESS")
```

### Process Flow: SaveAndLoadImagesの3フェーズ実行

```mermaid
flowchart TD
    Start([action_load_images])

    subgraph Phase1["フェーズ1: メインスレッド<br/>Krita API呼び出し"]
        GetDoc[_get_active_document]
        GetMeta[metadata_service.get_last_export/import]
        GetUI[get_ui_value: directory, host, port]
    end

    subgraph Phase2["フェーズ2: ワーカースレッド<br/>RPC通信"]
        SubmitTask[worker_runner.run_and_wait]
        RPCCall[_rpc_save_all_images]
        Wait[Event.wait]
    end

    subgraph Phase3["フェーズ3: メインスレッド<br/>レイヤー読み込み"]
        CollectFiles[_collect_and_filter_exr_files]
        ImportLayers[_import_layers_from_files]
        UpdateMeta[metadata_service.set_last_import]
    end

    Start --> GetDoc
    GetDoc --> GetMeta
    GetMeta --> GetUI
    GetUI --> SubmitTask
    SubmitTask --> RPCCall
    RPCCall --> Wait
    Wait --> CollectFiles
    CollectFiles --> ImportLayers
    ImportLayers --> UpdateMeta
    UpdateMeta --> End([完了ログ出力])

    GetDoc -->|doc == None| ErrorEnd([エラーログ])
    Wait -->|timeout or error| ErrorEnd
```

## Requirements Traceability

| Requirement | 実現コンポーネント | インターフェース | フロー |
|-------------|------------------|----------------|--------|
| 1.1-1.5 Krita API保証 | `operations.py`の各action関数 | `_get_active_document()`, `metadata_service.get_*(doc)` | Phase1: メインスレッド呼び出し |
| 2.1 gRPC通信 | `WorkerRunner`, `operations._rpc_*` | `run_and_wait(coro)`, `await client.ping()` | Sequence: ワーカースレッドRPC実行 |
| 2.2-2.3 OpenEXR I/O | `LayerManager` (既存) | `export_layer_to_path()`, `import_layer_from_path()` | `asyncio.to_thread` (既存パターン維持) |
| 2.5 メインスレッド待機 | `WorkerRunner.run_and_wait` | `threading.Event.wait(timeout)` | Sequence: event.wait() |
| 3.1-3.3 asyncスコープ最小化 | `operations._rpc_*`関数分離 | async関数からKrita API呼び出し除去 | Process Flow: フェーズ分離 |
| 4.1-4.4 スレッドプール管理 | `WorkerRunner` | `__init__`, `shutdown()` | ワーカースレッド生成・終了 |
| 5.1-5.5 イベントループ分離 | `WorkerRunner._worker_loop` | `asyncio.run(_async_worker_loop)` | Sequence: ワーカースレッドループ |
| 6.1-6.4 境界明確化 | 関数命名規則 | `_rpc_*` (ワーカー), `action_*` (メイン) | コード構造で境界を表現 |
| 7.1-7.4 エラーハンドリング分離 | `GRPCErrorFormatter` | `format(error, context)` | `WorkerRunner`からフォーマット呼び出し |
| 9.1-9.6 責任分離 | メソッド抽出 | `_rpc_*`, `_collect_*`, `_import_*` | Process Flow: 3フェーズ |

## Components and Interfaces

### Core Layer

#### WorkerRunner

**Responsibility & Boundaries**
- **Primary Responsibility**: 専用ワーカースレッドで独立したasyncioイベントループを実行し、メインスレッドからのasyncタスク実行を管理
- **Domain Boundary**: 非同期処理実行層(メインスレッドとasyncio処理の橋渡し)
- **Data Ownership**: タスクキュー、結果ディクショナリ、ワーカースレッドライフサイクル
- **Transaction Boundary**: 単一タスク実行単位(タスク投入→結果受取)

**Dependencies**
- **Inbound**: `Operations`クラスの各action関数から呼び出される
- **Outbound**: なし(標準ライブラリのみ使用)
- **External**: `asyncio`, `threading`, `queue`, `uuid`

**Contract Definition**

```python
class WorkerRunner:
    """専用ワーカースレッドでasync処理を実行するクラス"""

    def __init__(self, logger: Callable[[str, str], None], error_formatter: GRPCErrorFormatter):
        """
        Args:
            logger: ログ出力用コールバック
            error_formatter: gRPCエラーフォーマッター
        """
        pass

    def run_and_wait(
        self,
        coro: Coroutine[Any, Any, T],
        timeout_sec: float,
        operation_name: str
    ) -> T:
        """非同期関数をワーカースレッドで実行し、結果を同期的に待機

        Args:
            coro: 実行する非同期関数(コルーチン)
            timeout_sec: タイムアウト時間(秒)
            operation_name: 操作名(ログ・エラーメッセージ用)

        Returns:
            非同期関数の実行結果

        Raises:
            TimeoutError: タイムアウト時
            GRPCError: gRPC通信エラー時
            Exception: その他のエラー時

        Preconditions:
            - ワーカースレッドが起動済み
            - coroはKrita API呼び出しを含まない

        Postconditions:
            - メインスレッドはEvent.wait()でブロック
            - ワーカースレッドで非同期関数が完了
            - 結果がメインスレッドに返却される
        """
        pass

    def shutdown(self, timeout_sec: float = 5.0):
        """ワーカースレッドを安全にシャットダウン

        Args:
            timeout_sec: シャットダウン待機のタイムアウト

        Preconditions:
            - 実行中のタスクがすべて完了していることが望ましい

        Postconditions:
            - ワーカースレッドが終了
            - 残存タスクはキャンセルされる
        """
        pass
```

**State Management**
- **State Model**:
  - `INITIALIZING`: `__init__`実行中
  - `RUNNING`: ワーカースレッド実行中(タスク受付可能)
  - `SHUTTING_DOWN`: `shutdown()`呼び出し後
  - `STOPPED`: ワーカースレッド終了済み
- **Persistence**: 状態はメモリ内のみ(永続化不要)
- **Concurrency**: `queue.Queue`(スレッドセーフ)、`threading.Event`(タスク完了通知)

#### GRPCErrorFormatter

**Responsibility & Boundaries**
- **Primary Responsibility**: gRPCエラーをユーザーフレンドリーな日本語メッセージに変換
- **Domain Boundary**: エラーハンドリング層(表示層とビジネスロジック層の中間)
- **Data Ownership**: エラーメッセージテンプレート
- **Transaction Boundary**: 単一エラーフォーマット処理

**Dependencies**
- **Inbound**: `WorkerRunner`, `Operations`から呼び出される
- **Outbound**: なし
- **External**: `grpclib.exceptions.GRPCError`, `grpclib.const.Status`

**Contract Definition**

```python
class GRPCErrorFormatter:
    """gRPCエラーをユーザーメッセージに変換するクラス"""

    @staticmethod
    def format(error: GRPCError, context: dict[str, Any]) -> str:
        """gRPCエラーをフォーマット

        Args:
            error: gRPCエラーオブジェクト
            context: エラーコンテキスト(host, port, timeout, operation_name等)

        Returns:
            ユーザー向けエラーメッセージ(日本語)

        Preconditions:
            - contextに必要なキー(operation_name)が存在

        Postconditions:
            - Status別のテンプレートが適用されたメッセージを返す
        """
        pass
```

### Business Logic Layer

#### Operations (既存クラスのリファクタリング)

**Responsibility & Boundaries**
- **Primary Responsibility**: UI操作を受けてKrita APIとgRPC通信を調整
- **Domain Boundary**: アプリケーション層(UIとドメイン層の橋渡し)
- **Data Ownership**: UI状態(`ui_values`, `ui_setters`)
- **Transaction Boundary**: 単一ユーザー操作(Ping, PushStructure, SaveAndLoadImages)

**Dependencies**
- **Inbound**: `ui.py`の`BLTDocker`ウィジェットから呼び出し
- **Outbound**: `WorkerRunner`, `LayerManager`, `DocumentMetadataService`, `BlenderRPCClient`
- **External**: なし(内部コンポーネントのみ)

**Contract Definition**

**変更点**: async関数をKrita API呼び出し部分と純粋なRPC通信部分に分離

```python
class Operations:
    """Krita-Blender間の操作を管理"""

    def __init__(self):
        self.worker_runner = WorkerRunner(self._log, GRPCErrorFormatter())
        # ... 既存の初期化

    # --- Public Action Methods (メインスレッド実行) ---

    def action_ping(self):
        """Ping操作(UI→gRPC→結果表示)"""
        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)
        timeout = self.get_timeout("ping")

        try:
            response = self.worker_runner.run_and_wait(
                self._rpc_ping(host, port),
                timeout_sec=timeout,
                operation_name="ping"
            )
            self.log(f"Ping成功: {response.message}", "SUCCESS")
        except Exception as e:
            # エラーログはWorkerRunner内で出力済み
            pass

    def action_send_images(self):
        """レイヤー構造送信操作

        フェーズ1: メインスレッドでKrita API呼び出し
        フェーズ2: ワーカースレッドでRPC呼び出し
        """
        # [フェーズ1] メインスレッド: Krita API
        doc = self._get_active_document()
        if not doc:
            return

        root_node = doc.rootNode()
        layers = self.layer_manager.collect_layers(root_node)

        # [フェーズ2] ワーカースレッド: RPC
        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)
        timeout = self.get_timeout("push_structure")

        try:
            response = self.worker_runner.run_and_wait(
                self._rpc_push_structure(layers, host, port),
                timeout_sec=timeout,
                operation_name="push_structure"
            )
            self.log(f"レイヤー構造送信成功", "SUCCESS")
        except Exception:
            pass

    def action_load_images(self):
        """画像読み込み操作

        フェーズ1: メインスレッド: Krita API(メタデータ取得)
        フェーズ2: ワーカースレッド: RPC(SaveAllImages)
        フェーズ3: メインスレッド: ファイル収集→レイヤー読み込み
        """
        # [フェーズ1] メインスレッド: メタデータ取得
        doc = self._get_active_document()
        if not doc:
            return

        last_export = self.metadata_service.get_last_export(doc)
        if not last_export:
            self.log("レイヤーがエクスポートされた形跡がありません", "ERROR")
            return

        last_import = self.metadata_service.get_last_import(doc)
        directory = self.get_ui_value("directory", "")

        # [フェーズ2] ワーカースレッド: RPC
        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)
        timeout = self.get_timeout("save_all_images")

        try:
            response = self.worker_runner.run_and_wait(
                self._rpc_save_all_images(host, port),
                timeout_sec=timeout,
                operation_name="save_all_images"
            )
        except Exception:
            return

        # [フェーズ3] メインスレッド: ファイル処理
        exr_files = self._collect_and_filter_exr_files(directory, last_export, last_import)
        if not exr_files:
            self.log("読み込み可能なファイルが見つかりませんでした", "WARNING")
            return

        success, skip, fail = self._import_layers_from_files(doc, exr_files, last_export)
        self.log(
            f"画像読み込み完了: 成功 {success}個, スキップ {skip}個, 失敗 {fail}個",
            "INFO"
        )

    # --- Private RPC Methods (ワーカースレッド実行) ---

    async def _rpc_ping(self, host: str, port: int) -> PingResponse:
        """Ping RPC呼び出し(Krita API非依存)"""
        client = self._get_client()
        return await client.ping(PingRequest())

    async def _rpc_push_structure(
        self,
        layers: list[LayerNode],
        host: str,
        port: int
    ) -> PushStructureResponse:
        """PushStructure RPC呼び出し(Krita API非依存)"""
        client = self._get_client()
        request = PushStructureRequest(layers=layers)
        return await client.push_structure(request)

    async def _rpc_save_all_images(self, host: str, port: int) -> SaveAllImagesResponse:
        """SaveAllImages RPC呼び出し(Krita API非依存)"""
        client = self._get_client()
        return await client.save_all_images(SaveAllImagesRequest())

    # --- Private Helper Methods (メインスレッド実行) ---

    def _collect_and_filter_exr_files(
        self,
        directory: str,
        last_export: dict[str, float],
        last_import: dict[str, float]
    ) -> list[tuple[str, str, float]]:
        """EXRファイル収集と差分判定

        Returns:
            list of (layer_id, file_path, file_mtime)
        """
        exr_files = self._collect_exr_files(directory)
        filtered = []
        for layer_id, file_path, file_mtime in exr_files:
            try:
                needs_update = self._determine_update_status(
                    layer_id, file_mtime, last_export, last_import
                )
                if needs_update:
                    filtered.append((layer_id, file_path, file_mtime))
            except ValueError as e:
                self.log(str(e), "ERROR")
                return []
        return filtered

    def _import_layers_from_files(
        self,
        doc: Document,
        layer_files: list[tuple[str, str, float]],
        last_export: dict[str, float]
    ) -> tuple[int, int, int]:
        """レイヤー読み込みとメタデータ更新

        Returns:
            (success_count, skip_count, fail_count)
        """
        success, skip, fail = 0, 0, 0
        import time

        for layer_id, file_path, file_mtime in layer_files:
            layer = self.layer_manager.get_layer_by_id(layer_id)
            if not layer:
                self.log(f"  スキップ: {layer_id} (レイヤーなし)", "INFO")
                skip += 1
                continue

            try:
                self.layer_manager.import_layer_from_path(layer_id, file_path)
                self.log(f"  読み込み成功: {layer.name()}", "INFO")
                success += 1

                # メタデータ更新
                import_time = time.time()
                self.metadata_service.set_last_import(doc, layer_id, import_time)
                last_export[layer_id] = file_mtime
            except Exception as e:
                self.log(f"  読み込み失敗: {layer.name()} - {str(e)}", "ERROR")
                fail += 1

        return success, skip, fail
```

**Preconditions**:
- `WorkerRunner`が初期化済み
- UIから`host`, `port`, `directory`が設定済み

**Postconditions**:
- メインスレッドはワーカー完了まで`Event.wait()`でブロック
- Krita API呼び出しはメインスレッドでのみ実行
- エラーログはすべて`self.log()`経由で出力

**Invariants**:
- async関数(`_rpc_*`)内にKrita API呼び出しが存在しない
- action関数はメインスレッドでのみ実行される

## Data Models

本機能はアーキテクチャリファクタリングであり、新規データモデルは導入しない。既存のデータ構造を維持する。

### 既存データモデル(変更なし)

**LayerNode** (Protocol Buffers定義):
- レイヤー階層構造を表現(id, name, layer_type, children等)
- `operations.py`と`layer.py`で使用

**DocumentMetadata** (Kritaアノテーション):
- `blt_connection_directory`: 画像ディレクトリパス
- `blt_timeouts`: 操作別タイムアウト設定
- `blt_last_export`: レイヤー別最終エクスポート時刻
- `blt_last_import`: レイヤー別最終インポート時刻

### 新規データ構造(内部実装のみ)

**WorkerTaskTuple** (内部使用):
```python
WorkerTaskTuple = tuple[str, Coroutine[Any, Any, T], threading.Event]
# (task_id, coroutine, result_event)
```

**WorkerResultTuple** (内部使用):
```python
WorkerResultTuple = tuple[Literal["success", "error"], Any]
# ("success", result) or ("error", exception)
```

## Error Handling

### Error Strategy

**3層エラーハンドリング**:
1. **ワーカースレッド層**: `WorkerRunner._async_worker_loop()`で例外キャッチ→`result_dict`に記録
2. **フォーマット層**: `GRPCErrorFormatter.format()`でユーザーメッセージ生成
3. **表示層**: `Operations`の各action関数でログ出力

### Error Categories and Responses

#### User Errors (gRPC Status 4xx相当)

| エラー種別 | gRPC Status | フォーマット後メッセージ | Recovery |
|-----------|-------------|----------------------|----------|
| 接続失敗 | `UNAVAILABLE` | `Blenderサーバーに接続できません ({host}:{port})` | host/port設定確認を促すログ |
| タイムアウト | `DEADLINE_EXCEEDED` | `処理がタイムアウトしました（{timeout}秒超過）` | タイムアウト値増加を提案 |
| 前提条件違反 | `FAILED_PRECONDITION` | `Ucupaintアドオンが有効化されていません` | Blender側の設定確認を促す |
| ファイル未検出 | `NOT_FOUND` | `指定されたファイルが見つかりません` | ディレクトリパス確認を促す |

#### System Errors (gRPC Status 5xx相当)

| エラー種別 | gRPC Status | フォーマット後メッセージ | Recovery |
|-----------|-------------|----------------------|----------|
| 内部エラー | `INTERNAL` | `予期しないエラーが発生しました: {message}` | スタックトレースをログ出力 |
| 不明なエラー | その他 | `予期しないエラーが発生しました (Status: {status})` | デバッグ情報出力 |

#### Business Logic Errors (アプリケーション層)

| エラー種別 | 発生箇所 | メッセージ | Recovery |
|-----------|---------|----------|----------|
| ドキュメント未選択 | `_get_active_document()` | `アクティブなドキュメントがありません` | ドキュメント開封を促す |
| エクスポート履歴なし | `action_load_images()` | `レイヤーがエクスポートされた形跡がありません` | PushStructure実行を促す |
| 読み込みファイルなし | `action_load_images()` | `読み込み可能なファイルが見つかりませんでした` | ディレクトリ確認を促す |

### Error Flow Diagram

```mermaid
flowchart TD
    Start([WorkerRunner.run_and_wait])
    Submit[task_queue.put]
    Wait[event.wait timeout]
    CheckResult{result_dict<br/>status?}

    Success[return value]
    Error[GRPCError<br/>or Exception]

    Format[GRPCErrorFormatter.format]
    Log[self.log error, 'ERROR']
    Raise[raise exception]

    Start --> Submit
    Submit --> Wait
    Wait -->|timeout| TimeoutError[TimeoutError発生]
    Wait -->|event.set| CheckResult

    CheckResult -->|success| Success
    CheckResult -->|error| Error

    Error --> Format
    Format --> Log
    Log --> Raise

    TimeoutError --> Format
```

### Monitoring

**ログ出力レベル**:
- **ERROR**: gRPCエラー、Krita APIエラー、タイムアウト
- **WARNING**: ファイル未検出、スキップされたレイヤー
- **INFO**: 操作成功、処理進捗(レイヤー読み込み数等)
- **SUCCESS**: Ping成功、レイヤー構造送信成功

**デバッグ情報**:
- gRPCエラー発生時に自動的にスタックトレースを出力(`_handle_error`内)
- ワーカースレッドの例外はすべて`result_dict`に記録され、メインスレッドで処理

## Testing Strategy

### Unit Tests

1. **WorkerRunner.run_and_wait**: 正常系(成功)、異常系(タイムアウト、gRPCエラー)、エッジケース(同時複数タスク)
2. **GRPCErrorFormatter.format**: 各gRPC Statusに対する正しいメッセージ生成
3. **Operations._collect_and_filter_exr_files**: 差分判定ロジックの正確性
4. **Operations._import_layers_from_files**: レイヤー読み込み成功・失敗・スキップのカウント
5. **WorkerRunner.shutdown**: ワーカースレッドの安全な終了

### Integration Tests

1. **action_ping → WorkerRunner → RPC**: メインスレッド→ワーカー→gRPC呼び出しの一連のフロー
2. **action_send_images**: Krita API(collect_layers)→RPC(push_structure)の統合
3. **action_load_images**: 3フェーズ(メタデータ取得→RPC→ファイル読み込み)の統合
4. **エラー伝播**: gRPCエラー→WorkerRunner→Operations→ログ出力の完全なフロー
5. **タイムアウト処理**: 長時間RPC呼び出しのタイムアウト動作確認

### E2E Tests

1. **Ping操作**: UI→Blenderサーバー→応答→ログ表示の完全フロー
2. **レイヤー構造送信**: Kritaレイヤー作成→PushStructure→Blender ucupaint反映
3. **画像読み込み**: Blenderで画像保存→SaveAllImages RPC→Kritaレイヤー更新
4. **エラーシナリオ**: Blenderサーバー未起動時のエラー表示
5. **複数操作連続実行**: Ping→PushStructure→LoadImagesの連続実行で状態不整合なし

### Performance Tests

1. **並列画像エクスポート**: 10レイヤー同時エクスポートの処理時間
2. **ワーカースレッド待機時間**: `Event.wait()`のオーバーヘッド測定
3. **タスクキュー処理**: 100タスク連続投入時のスループット
4. **メモリ使用量**: 長時間実行時のメモリリーク検証

## Migration Strategy

### Phase 1: WorkerRunnerとGRPCErrorFormatter実装

**対象ファイル**:
- 新規作成: `worker_runner.py`, `error_formatter.py`

**作業内容**:
1. `WorkerRunner`クラス実装(ワーカースレッド起動、タスク実行、結果待機)
2. `GRPCErrorFormatter`クラス実装(エラーメッセージテンプレート定義)
3. ユニットテスト作成(モックgRPC呼び出しで動作確認)

**検証**:
- `WorkerRunner.run_and_wait()`でダミーasync関数を実行し、正常終了を確認
- タイムアウト、例外ケースの動作確認

```mermaid
flowchart LR
    Start([Phase 1開始])
    Create[worker_runner.py<br/>error_formatter.py作成]
    Test[ユニットテスト実装]
    Verify[動作検証]
    End([Phase 1完了])

    Start --> Create
    Create --> Test
    Test --> Verify
    Verify --> End
```

### Phase 2: Operations._rpc_*関数分離

**対象ファイル**:
- 変更: `operations.py`

**作業内容**:
1. 既存の`_ping_impl`, `_push_structure_impl`, `_save_and_load_images_impl`をコピー
2. 新規`_rpc_ping`, `_rpc_push_structure`, `_rpc_save_all_images`関数作成(Krita API呼び出し除去)
3. 統合テスト作成(モックBlenderRPCClient使用)

**検証**:
- `_rpc_*`関数内にKrita API呼び出しが存在しないことをコードレビュー
- モックRPCクライアントで各関数の動作確認

**ロールバック条件**: 新規関数がRPC呼び出しに失敗する場合、Phase 1まで戻す

### Phase 3: action_*関数のフェーズ分離とWorkerRunner統合

**対象ファイル**:
- 変更: `operations.py`

**作業内容**:
1. `action_ping`を`WorkerRunner.run_and_wait`使用に変更
2. `action_send_images`をフェーズ1(Krita API)→フェーズ2(RPC)に分離
3. `action_load_images`をフェーズ1→フェーズ2→フェーズ3に分離
4. `_collect_and_filter_exr_files`, `_import_layers_from_files`ヘルパー関数作成

**検証**:
- 既存の統合テストがすべてパス
- Blender実環境でPing→SendImages→LoadImagesの連続実行成功

**ロールバック条件**: action関数の動作に不具合がある場合、Phase 2まで戻す

```mermaid
flowchart LR
    Start([Phase 3開始])
    Ping[action_ping変更]
    Push[action_send_images変更]
    Load[action_load_images変更]
    Helper[ヘルパー関数抽出]
    Test[統合テスト実行]
    E2E[E2Eテスト実行]
    End([Phase 3完了])

    Start --> Ping
    Ping --> Push
    Push --> Load
    Load --> Helper
    Helper --> Test
    Test --> E2E
    E2E --> End
```

### Phase 4: AsyncRunner削除とクリーンアップ

**対象ファイル**:
- 削除: `async_runner.py`
- 変更: `operations.py`(AsyncRunnerインポート削除)

**作業内容**:
1. `AsyncRunner`への依存をすべて`WorkerRunner`に置き換え
2. `async_runner.py`削除
3. 未使用のqasyncio関連コメント削除
4. 全テスト再実行

**検証**:
- プロジェクト全体で`AsyncRunner`への参照が存在しないことを確認(`grep -r "AsyncRunner"`)
- すべてのテストがパス

**ロールバック条件**: 削除後にビルドエラーや実行時エラーが発生する場合、Phase 3まで戻す

**最終検証チェックリスト**:
- [ ] Ping操作が正常動作
- [ ] SendImages操作が正常動作
- [ ] SaveAndLoadImages操作が正常動作
- [ ] エラーメッセージが正しく表示される
- [ ] タイムアウト動作が正常
- [ ] ユニットテスト100%パス
- [ ] 統合テスト100%パス
- [ ] E2Eテスト100%パス
- [ ] パフォーマンステスト基準クリア
- [ ] コードレビュー完了
