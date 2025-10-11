# 技術設計書: Kritaレイヤー同期

## Overview

本機能は、Kritaから送信された複数レイヤーのデータをBlenderのUcupaintアドオンに統合し、NPRテクスチャ制作ワークフローの生産性を向上させます。

**目的**: Kritaで作成した高度な2Dペイントレイヤーを、BlenderのUcupaintレイヤーシステムに直接反映させることで、手動でのエクスポート/インポート作業を削減し、レイヤープロパティ（不透明度、ブレンドモード、可視性）を正確に再現する。

**ユーザー**: NPRアーティスト、テクスチャアーティストが、Krita上で複雑なレイヤー構造を持つテクスチャを作成し、Blenderで3Dモデルに適用する際に利用する。

**影響**: 既存のgRPC通信基盤(`PushStructure` RPCメソッド)を拡張し、既存の`layer.py`を`layer_sync.py`にリネーム・拡張することで、レイヤー同期処理を実装する。また、Blenderのメインスレッド制約に対応するため、メインスレッドディスパッチャーを導入する。

### Goals

- Kritaから送信された複数レイヤーをgRPC経由で受信し、Ucupaintレイヤーシステムに反映
- レイヤープロパティ（不透明度、ブレンドモード、可視性）を正確に再現
- 画像ファイル読み込み失敗時の透明画像フォールバック生成
- エラー情報をBlenderステータスバー/システムコンソールに表示
- 既存の`flatten_layers` → `create_layers`フローを踏襲した実装
- **gRPCサーバースレッドからBlenderメインスレッドへの安全なタスクディスパッチ**

### Non-Goals

- グループレイヤー内のレイヤー編集機能（グループレイヤーは構造のみ反映）
- Blender → Kritaへの逆方向レイヤー転送（別機能で実装予定）
- リアルタイムレイヤー同期（手動トリガーのみ）
- レイヤーマスクの完全な再現（ucupaint制約による）

## Architecture

### 既存アーキテクチャ分析

本機能は、既存のgRPC通信基盤とucupaint連携APIを活用する**拡張機能**です。以下の既存アーキテクチャパターンを尊重します:

- **gRPCサービス層**: `BlenderService`クラスの`push_structure`メソッドを拡張ポイントとして活用
- **ビジネスロジック分離**: 既存の`layer.py`を`layer_sync.py`にリネームして拡張し、レイヤー同期ロジックを集約
- **ucupaint連携抽象化**: `UcupaintApi`クラスを通じてucupaintアドオンとの連携を実施
- **エラーハンドリング**: カスタム例外 + `ErrorInfo`変換パターンを踏襲

**保持する既存パターン:**
- `flatten_layers` → `create_layers`のレイヤー構築フロー
- `UcupaintApi.add_layer()`によるレイヤー作成
- Protocol Buffers経由のgRPC通信
- 非同期処理（asyncio）

**新規パターン:**
- **メインスレッドディスパッチャー**: gRPCサーバースレッドからBlenderメインスレッドへのタスクディスパッチ

### High-Level Architecture

```mermaid
graph TB
    A[Krita Client] -->|gRPC PushStructure| B[BlenderService]
    B -->|enqueue task| C[MainThreadDispatcher]
    C -->|bpy.app.timers.register| D[Main Thread Callback]
    D -->|execute| E[layer_sync.create_layers]
    E -->|flatten| F[flatten_layers]
    E -->|loop| G[_create_paint_layer]
    G -->|load/generate| H[_load_or_create_image]
    G -->|map| I[_map_blend_mode]
    G -->|create| J[UcupaintApi.add_layer]
    J -->|interact| K[Ucupaint Addon]
    D -->|return result| C
    C -->|future.set_result| B
    B -->|gRPC response| A
```

**アーキテクチャ統合:**
- **既存パターン保持**: `flatten_layers` → `create_layers`フローを維持し、既存の深度管理・グループレイヤー処理ロジックを再利用
- **新規コンポーネント追加根拠**:
  - `MainThreadDispatcher`: Blenderメインスレッドでのbpy.context/bpy.data安全アクセスを実現
  - `_load_or_create_image()`: 画像読み込み/透明画像生成の責務を分離
  - `_map_blend_mode()`: ブレンドモードマッピングロジックを独立
  - `LayerSyncError`: レイヤー同期固有のエラー処理
- **技術スタック整合性**: 既存のPython 3.13、betterproto、grpclib、Blender APIを継続使用
- **ステアリング準拠**: structure.mdの関心分離原則、tech.mdの非同期処理パターンに準拠

### 技術整合性と設計決定

**既存技術スタックとの整合性:**

本機能は既存の技術スタックを完全に踏襲し、新規依存関係を導入しません:

- **通信層**: betterproto + grpclib（既存のgRPC基盤を活用）
- **Blender API**: bpy.data.images（画像読み込み/生成）、bpy.app.timers（メインスレッドコールバック）
- **ucupaint連携**: UcupaintApi（既存の抽象化レイヤー）
- **エラーハンドリング**: ExternalAddonError + ErrorInfo変換（既存パターン）
- **並行処理**: asyncio.Future（スレッド間通信）

**新規導入の正当化:**
- `bpy.app.timers.register`: Blenderメインスレッドでの処理実行に必須（Blender標準API）
- `asyncio.Future`: gRPCスレッドとメインスレッド間の結果受け渡しに使用（Python標準ライブラリ）

**既存パターンからの逸脱:**
- なし（`layer.py` → `layer_sync.py`リネームは機能拡張のための自然な進化）

**主要設計決定:**

#### 決定1: bpy.app.timers.registerによるメインスレッドディスパッチ

- **決定内容**: gRPCサーバースレッドで受信したリクエストを、`bpy.app.timers.register`を使用してBlenderメインスレッドで実行
- **文脈**: Blenderのbpy.context、bpy.data、bpy.opsはメインスレッド以外からアクセスできない制約がある
- **検討した代替案**:
  1. gRPCサーバースレッドから直接bpy.dataアクセス → スレッド安全性違反、クラッシュ
  2. bpy.app.handlers使用 → イベント駆動型で明示的な実行タイミング制御が困難
  3. bpy.app.timers.register（選択） → 明示的なコールバック実行、Future経由の結果返却が可能
- **選択アプローチ**:
  - gRPCリクエスト受信時に`MainThreadDispatcher.enqueue()`でタスクキューに追加
  - `bpy.app.timers.register(callback, first_interval=0.0)`でメインスレッドコールバックをスケジュール
  - コールバック内でタスク実行し、結果を`asyncio.Future`に設定
  - gRPCサーバースレッドは`await future`で結果を待機
- **根拠**:
  - Blender公式のメインスレッド実行方法
  - 明示的なタイミング制御が可能
  - asyncio.Futureによるスレッド間通信が標準的
  - タイマー登録/解除が容易でクリーンアップも安全
- **トレードオフ**:
  - タイマー登録のオーバーヘッドがあるが、スレッド安全性と引き換えに妥当
  - 処理完了まで非同期待機が必要だが、gRPCの非同期モデルと整合

#### 決定2: 既存`layer.py`を`layer_sync.py`にリネーム・拡張

- **決定内容**: 新規モジュール作成ではなく、既存の`layer.py`を`layer_sync.py`にリネームして機能拡張
- **文脈**: `layer.py`は既に`flatten_layers` → `create_layers`フローを実装しており、このフローに画像読み込み・プロパティ反映機能を追加する必要がある
- **検討した代替案**:
  1. `rpc_service.py`に直接実装 → メソッド肥大化、単一責任原則違反
  2. 新規`layer_sync.py`作成 → 既存の`flatten_layers`ロジックの重複
  3. 既存`layer.py`拡張（選択） → 既存フロー活用、重複回避
- **選択アプローチ**: 既存`layer.py`を`layer_sync.py`にリネームし、`_create_paint_layer()`を拡張
- **根拠**:
  - 既存の`flatten_layers` → `create_layers`フローを再利用できる
  - コードの重複を回避し、保守性を向上
  - `layer.py`の現在の責務（レイヤー構造構築）と新機能（画像読み込み・プロパティ反映）が自然に統合
- **トレードオフ**: リネームに伴う既存参照の修正が必要だが、機能的には既存フローの自然な拡張

#### 決定3: Blender Image Objectを経由したucupaint連携

- **決定内容**: ucupaintのファイルパス直接渡し機能を使用せず、Blender Image Objectをプラグイン内で作成してucupaintに渡す
- **文脈**: ucupaintは画像をファイルパスまたはBlender Image Objectで受け取れるが、逆方向転送や名前管理の要件がある
- **検討した代替案**:
  1. ファイルパス直接渡し → 逆方向転送時の画像特定が困難
  2. Image Object経由（選択） → 名前管理が容易、逆方向転送対応
- **選択アプローチ**: `bpy.data.images.load()`でImage Objectを作成し、`UcupaintApi.add_layer(source="image")`で渡す
- **根拠**:
  - Blender Imageの名前がucupaintレイヤー名として表示される
  - 逆方向転送時にImage Objectを上書き保存すれば、Krita側がIDで読み込める
  - 画像の重複管理が`bpy.data.images`レベルで可能
- **トレードオフ**: Image Object生成のオーバーヘッドがあるが、名前管理と逆方向転送対応のメリットが大きい

#### 決定4: 透明画像フォールバック生成

- **決定内容**: 画像ファイルが存在しない場合、1024x1024の透明画像を`bpy.data.images.new()`で生成
- **文脈**: Kritaがレイヤーメタデータを送信したが、対応する画像ファイルが存在しない可能性がある
- **検討した代替案**:
  1. エラーとして処理をスキップ → レイヤー構造が不完全になる
  2. 透明画像生成（選択） → レイヤー構造を維持、後で画像を差し替え可能
  3. Protocol Buffersに画像サイズ情報を追加 → 仕様変更の影響範囲が大きい
- **選択アプローチ**: 固定サイズ（1024x1024、RGBA）の透明画像を生成し、レイヤー名はKrita側の名前を使用
- **根拠**:
  - レイヤー構造の完全性を保持
  - ユーザーが後で画像を差し替え可能
  - Protocol Buffersの仕様変更不要
- **トレードオフ**: 固定サイズのため実際の画像サイズと異なる可能性があるが、暫定対応として妥当

## System Flows

### レイヤー同期処理フロー（メインスレッドディスパッチ含む）

```mermaid
sequenceDiagram
    participant K as Krita Client
    participant G as gRPC Server Thread
    participant D as MainThreadDispatcher
    participant M as Blender Main Thread
    participant S as layer_sync
    participant U as UcupaintApi

    K->>G: PushStructureRequest
    G->>D: enqueue(task, future)
    D->>D: bpy.app.timers.register(callback)
    G->>G: await future

    Note over D,M: Timer fires on Main Thread
    M->>D: timer callback
    D->>S: create_layers(context, layers, directory)
    S->>S: flatten_layers()

    loop 各レイヤー
        S->>S: _create_paint_layer()
        S->>S: _load_or_create_image()
        S->>S: _map_blend_mode()
        S->>U: add_layer()
        U-->>S: layer_index
    end

    S-->>D: (success_count, errors)
    D->>D: future.set_result(response)

    G->>G: future resolved
    G-->>K: PushStructureResponse
```

### エラーハンドリングフロー

```mermaid
flowchart TD
    A[gRPCリクエスト受信] --> B[タスクキュー追加]
    B --> C[タイマー登録]
    C --> D[メインスレッド実行待機]
    D --> E{タスク実行}

    E --> F{Ucupaint有効?}
    F -->|No| G[エラー: UCUPAINT_DISABLED]
    F -->|Yes| H[レイヤーループ開始]

    H --> I{画像ファイル存在?}
    I -->|Yes| J[bpy.data.images.load]
    I -->|No| K[透明画像生成]

    J --> L{読み込み成功?}
    L -->|Yes| M[ブレンドモード変換]
    L -->|No| K

    K --> N{生成成功?}
    N -->|Yes| M
    N -->|No| O[エラー記録・スキップ]

    M --> P[ucupaintレイヤー作成]
    P --> Q{作成成功?}
    Q -->|Yes| R[成功カウント++]
    Q -->|No| S[エラー記録]

    R --> T{次のレイヤー?}
    S --> T
    O --> T

    T -->|Yes| H
    T -->|No| U[結果をFutureに設定]
    G --> U

    U --> V[gRPCレスポンス返却]
```

## Requirements Traceability

| 要件 | 要件概要 | コンポーネント | インターフェース | フロー |
|------|---------|--------------|--------------|-------|
| 1.1-1.7 | マルチレイヤーデータ受信 | `BlenderService.push_structure`, `layer_sync.create_layers` | `PushStructureRequest` → `PushStructureResponse` | レイヤー同期処理フロー |
| 2.1-2.6 | Ucupaint統合 | `layer_sync.create_layers`, `UcupaintApi` | `UcupaintApi.add_layer()` | レイヤー同期処理フロー |
| 3.1-3.4 | レイヤープロパティ反映 | `layer_sync._map_blend_mode`, `layer_sync._create_paint_layer` | `_map_blend_mode()`, `UcupaintApi.add_layer(blend_mode, opacity)` | レイヤー同期処理フロー |
| 4.1-4.7 | エラーハンドリング | `layer_sync.LayerSyncError`, `BlenderService` | `ErrorInfo`, システムコンソール | エラーハンドリングフロー |
| 5.1-5.8 | 画像データ管理 | `layer_sync._load_or_create_image`, `bpy.data.images` | `bpy.data.images.load()`, `bpy.data.images.new()` | レイヤー同期処理フロー |
| 6.1-6.8 | メインスレッド処理 | `MainThreadDispatcher`, `bpy.app.timers` | `enqueue()`, `bpy.app.timers.register()` | レイヤー同期処理フロー |

## Components and Interfaces

### gRPCサービス層

#### BlenderService (既存拡張)

**責任と境界**
- **主要責任**: gRPCリクエストを受信し、`MainThreadDispatcher`経由でメインスレッド処理を実行、レスポンスを返却
- **ドメイン境界**: gRPC通信層（プロトコル変換のみ、ビジネスロジックは含まない）
- **データ所有権**: なし（リクエスト/レスポンスの変換のみ）

**依存関係**
- **インバウンド**: Kritaクライアント（gRPC経由）
- **アウトバウンド**: `MainThreadDispatcher.enqueue()`, `layer_transfer.ErrorInfo`
- **外部**: betterproto, grpclib

**サービスインターフェース**

```python
class BlenderService(BlenderBase):
    async def push_structure(
        self,
        request: PushStructureRequest
    ) -> PushStructureResponse:
        """レイヤー構造をKritaから受信し、メインスレッドで処理を実行

        Args:
            request.structure: List[LayerNode] (レイヤー構造)
            request.directory: str (画像ディレクトリパス)

        Returns:
            PushStructureResponse:
                - success: bool (全体成功/失敗)
                - errors: List[ErrorInfo] (エラー詳細)

        Note:
            gRPCサーバースレッドで実行されるため、bpy.contextへの直接アクセス禁止
            すべてのBlender API呼び出しはMainThreadDispatcher経由で実行
        """
```

**前提条件**: gRPCサーバーが起動済み、Kritaクライアントが認証済み、MainThreadDispatcherが初期化済み
**事後条件**: ucupaintレイヤーが作成され、エラー情報が記録される
**不変条件**: gRPCスレッドからbpy.context/bpy.dataに直接アクセスしない

**統合戦略**
- **変更アプローチ**: `push_structure`メソッド内で`MainThreadDispatcher.enqueue()`を呼び出し、結果をawaitで待機
- **後方互換性**: 既存の`PushStructureRequest/Response`構造を維持
- **移行パス**: なし（新機能追加のみ）

### メインスレッドディスパッチャー層

#### MainThreadDispatcher (新規)

**責任と境界**
- **主要責任**: gRPCサーバースレッドからのタスクをキューに積み、`bpy.app.timers.register`でメインスレッド実行をスケジュール
- **ドメイン境界**: スレッド間通信層（gRPCスレッド ⇔ Blenderメインスレッド）
- **データ所有権**: タスクキューとFutureオブジェクト
- **トランザクション境界**: 個別タスク実行（タスク間の依存関係なし）

**依存関係**
- **インバウンド**: `BlenderService`（gRPCスレッド）
- **アウトバウンド**: `layer_sync.create_layers()`（メインスレッド）
- **外部**: Blender API (`bpy.app.timers`), Python標準ライブラリ (`asyncio`, `queue`, `threading`)

**サービスインターフェース**

```python
from typing import Callable, Any
from queue import Queue
from threading import Lock
import asyncio

class MainThreadDispatcher:
    """gRPCスレッドからBlenderメインスレッドへのタスクディスパッチャー"""

    def __init__(self):
        """ディスパッチャーを初期化

        - タスクキュー（thread-safe）を作成
        - ロックオブジェクトを初期化
        """
        self._task_queue: Queue[tuple[Callable, asyncio.Future]] = Queue()
        self._lock: Lock = Lock()
        self._is_running: bool = False

    def start(self):
        """ディスパッチャーを開始

        - bpy.app.timers.registerでタイマーコールバックを登録
        - 0.01秒間隔でキューをポーリング
        """

    def stop(self):
        """ディスパッチャーを停止

        - タイマー登録を解除
        - キューに残ったタスクをキャンセル
        """

    async def enqueue(
        self,
        task: Callable[[], Any]
    ) -> Any:
        """タスクをキューに追加し、結果を待機

        Args:
            task: メインスレッドで実行する関数（引数なし）

        Returns:
            タスクの実行結果

        Raises:
            Exception: タスク実行中に発生した例外

        Note:
            - gRPCスレッドから呼び出される
            - タスクはメインスレッドで実行される
            - 結果が返るまで非同期待機
        """

    def _process_queue(self) -> float | None:
        """メインスレッドでキューからタスクを取り出して実行

        Returns:
            float: 次回実行までの間隔（秒）
            None: タイマー登録を解除

        Note:
            - bpy.app.timers経由でメインスレッドから呼び出される
            - タスク実行結果をFutureに設定
            - エラー発生時は例外をFutureに設定
        """
```

**前提条件**:
- Blenderアドオンが有効化されている
- `bpy.app.timers`が利用可能

**事後条件**:
- タスクがメインスレッドで実行される
- 実行結果がFutureに設定される
- エラー発生時も適切にFutureに例外が設定される

**不変条件**:
- タスクキューはthread-safeに管理される
- メインスレッド以外からbpy API呼び出しは行われない
- Futureは常に結果または例外で完了する

**状態管理**
- **状態モデル**:
  - `STOPPED`: ディスパッチャー停止中
  - `RUNNING`: タイマー登録済み、キューをポーリング中
- **永続化**: なし（メモリ上のキューのみ）
- **並行性**: Lock + asyncio.Future でスレッドセーフ

**統合戦略**
- **初期化**: アドオン`register()`時に`MainThreadDispatcher.start()`を呼び出し
- **クリーンアップ**: アドオン`unregister()`時に`MainThreadDispatcher.stop()`を呼び出し
- **使用パターン**:
  ```python
  # gRPCスレッド内
  result = await main_thread_dispatcher.enqueue(
      lambda: layer_sync.create_layers(context, layers, directory)
  )
  ```

### レイヤー同期ビジネスロジック層

#### layer_sync (layer.pyからリネーム・拡張)

**責任と境界**
- **主要責任**: レイヤー階層構造の平坦化、画像読み込み、ucupaintレイヤー作成、プロパティ反映
- **ドメイン境界**: レイヤー同期ドメイン（gRPC層とucupaint層の中間）
- **データ所有権**: レイヤー処理中の一時データ（処理完了後は破棄）
- **トランザクション境界**: 個別レイヤー作成（失敗しても他のレイヤーは継続）

**依存関係**
- **インバウンド**: `MainThreadDispatcher`（メインスレッド経由）
- **アウトバウンド**: `UcupaintApi`, `bpy.data.images`, `layer_transfer.LayerNode`
- **外部**: Blender API (bpy), betterproto生成型

**サービスインターフェース**

```python
# 既存関数（維持）
def flatten_layers(layers: List[LayerNode]) -> List[Layer]:
    """LayerNodeの階層構造を平坦化し、深度情報を付加"""
    pass

# 既存関数（拡張）
def create_layers(
    context: Context,
    layers: List[Layer],
    directory: str
) -> Tuple[int, List[ErrorInfo]]:
    """平坦化されたレイヤーからucupaintレイヤー構造を構築

    Args:
        context: Blenderコンテキスト（メインスレッド）
        layers: 平坦化されたレイヤーリスト
        directory: 画像ファイルディレクトリパス

    Returns:
        (成功数, エラーリスト)

    Note:
        メインスレッドから呼び出される必要がある
    """
    pass

# 既存関数（拡張）
def _create_paint_layer(
    ucupaint_api: UcupaintApi,
    context: Context,
    layer: Layer,
    directory: str
) -> int:
    """ペイントレイヤーを作成（画像読み込み・プロパティ設定）

    Raises:
        LayerSyncError: 画像読み込み/レイヤー作成失敗時
    """
    pass

# 新規関数
def _load_or_create_image(
    filepath: str,
    layer_name: str,
    base_directory: str
) -> bpy.types.Image:
    """画像ファイルを読み込むか、透明画像を生成

    Raises:
        LayerSyncError: 画像読み込みと透明画像生成の両方が失敗
    """
    pass

# 新規関数
def _map_blend_mode(krita_blend_mode: BlendMode) -> str:
    """Kritaブレンドモード → ucupaintブレンドモード変換"""
    pass

# 新規関数
def _check_ucupaint_enabled() -> bool:
    """Ucupaintアドオンが有効化されているか確認

    Raises:
        LayerSyncError: Ucupaintアドオンが無効の場合
    """
    pass

# 新規例外
class LayerSyncError(Exception):
    """レイヤー同期処理固有のエラー"""
    pass
```

**前提条件**:
- メインスレッドから呼び出される
- Ucupaintアドオンが有効化されている
- アクティブオブジェクトが存在し、ucupaint対応マテリアルを持つ

**事後条件**:
- 成功したレイヤーはucupaintに反映される
- 失敗したレイヤーはエラーリストに記録される
- レイヤーメタデータは処理完了後に破棄される

**不変条件**:
- 個別レイヤー失敗時も処理は継続される
- レイヤーの深度順序は維持される

**状態管理**
- **状態モデル**: ステートレス（各呼び出しで完結）
- **永続化**: なし（ucupaintアドオン内で管理）
- **並行性**: 単一スレッド処理（Blenderメインスレッドのみ）

### Ucupaint連携層

#### UcupaintApi (既存)

**責任と境界**
- **主要責任**: ucupaintアドオンとの連携抽象化
- **ドメイン境界**: ucupaintアドオンAPI（Blenderオペレーター経由）
- **データ所有権**: なし（ucupaintアドオン内で管理）

**依存関係**
- **インバウンド**: `layer_sync`モジュール
- **アウトバウンド**: `bpy.ops.wm.y_new_layer`, `bl_ext.blender_org.ucupaint`
- **外部**: Ucupaintアドオン（Blender Extension）

**サービスインターフェース**

```python
class UcupaintApi:
    def add_layer(
        self,
        name: str,
        layer_type: str = "IMAGE",
        source: str | bpy.types.Image | None = None,
        source_data: Any = None,
        blend_mode: str = "MIX",
        **options
    ) -> Optional[int]:
        """ucupaintレイヤーを作成

        Args:
            name: レイヤー名
            layer_type: レイヤータイプ（"IMAGE", "GROUP"等）
            source: データソース種別（"image", "file", "solid"）
            source_data: ソースデータ（Image Object, ファイルパス等）
            blend_mode: ブレンドモード文字列
            **options: width, height, opacity等の追加オプション

        Returns:
            レイヤーインデックス or None（失敗時）

        Note:
            メインスレッドから呼び出される必要がある
        """
        pass
```

**前提条件**: ucupaintアドオンが有効、アクティブオブジェクトがucupaint対応
**事後条件**: ucupaintレイヤーが作成され、インデックスが返却される
**不変条件**: ucupaint内部状態の一貫性を保持

## Data Models

### Domain Model

#### Layer (既存拡張)

```python
@dataclass
class Layer:
    id: str                  # 内部管理用ID（順序番号）
    original_id: str         # Kritaレイヤー元ID（画像ファイル名と一致）
    name: str                # レイヤー名
    layer_type: LayerType    # レイヤータイプ（PAINT, GROUP）
    depth: int               # 階層深度
    opacity: float           # 不透明度（0.0-1.0）
    blend_mode: BlendMode    # ブレンドモード
    visible: bool            # 可視性
```

#### LayerNode (Protocol Buffers定義、既存)

```python
@dataclass
class LayerNode(betterproto.Message):
    id: str                           # レイヤーID
    name: str                         # レイヤー名
    layer_type: LayerType             # レイヤータイプ（PAINT, GROUP, FILL）
    visible: bool                     # 可視性
    opacity: float                    # 不透明度（0.0-1.0）
    blend_mode: BlendMode             # ブレンドモード（列挙型）
    children: List[LayerNode]         # 子レイヤー（再帰構造）
    mask: Optional[LayerMask]         # レイヤーマスク
```

### ブレンドモードマッピング

| Krita BlendMode | ucupaint blend_type | サポート状況 |
|-----------------|---------------------|-------------|
| NORMAL | MIX | ✅ サポート |
| MULTIPLY | MULTIPLY | ✅ サポート |
| SCREEN | SCREEN | ✅ サポート |
| OVERLAY | OVERLAY | ✅ サポート |
| ADD | ADD | ✅ サポート |
| SUBTRACT | SUBTRACT | ✅ サポート |
| DARKEN | DARKEN | ✅ サポート |
| LIGHTEN | LIGHTEN | ✅ サポート |
| COLOR_DODGE | COLOR_DODGE | ✅ サポート |
| COLOR_BURN | COLOR_BURN | ✅ サポート |
| SOFT_LIGHT | SOFT_LIGHT | ✅ サポート |
| HARD_LIGHT | HARD_LIGHT | ✅ サポート |
| DIFFERENCE | DIFFERENCE | ✅ サポート |
| その他 | MIX (フォールバック) | ⚠️ 警告ログ出力 |

### Data Contracts

**PushStructureRequest (gRPC)**

```protobuf
message PushStructureRequest {
  repeated LayerNode structure = 1;  // レイヤー構造
  string directory = 2;              // 画像ディレクトリパス
}
```

**PushStructureResponse (gRPC)**

```protobuf
message PushStructureResponse {
  bool success = 1;                  // 全体成功/失敗
  repeated ErrorInfo errors = 2;     // エラー詳細リスト
}
```

**ErrorInfo (gRPC)**

```protobuf
message ErrorInfo {
  string code = 1;        // エラーコード
  string message = 2;     // エラーメッセージ
  string details = 3;     // 詳細情報
}
```

## Error Handling

### エラー戦略

レイヤー同期処理では、個別レイヤーの失敗が全体処理をブロックしないよう、**部分的成功戦略**を採用します。各レイヤー処理でエラーが発生した場合でも、エラーを記録して次のレイヤー処理を継続します。

### エラーカテゴリと対応

**ユーザーエラー（想定内）**:
- **Ucupaintアドオン未有効化** → 警告メッセージ表示、処理中断、ユーザーにアドオン有効化を案内
- **画像ファイル不在** → 透明画像生成、警告ログ出力、レイヤー作成継続
- **サポート外ブレンドモード** → MIXモードにフォールバック、警告ログ出力

**システムエラー（想定外）**:
- **画像読み込み失敗（ファイル破損等）** → 透明画像生成試行、失敗時はレイヤースキップ、エラーログ
- **ucupaintレイヤー作成失敗** → エラー記録、次のレイヤー処理継続
- **メモリ不足** → LayerSyncError発生、全体処理中断、エラーレスポンス返却
- **メインスレッドタスク実行エラー** → Future経由でエラー伝播、gRPCレスポンスにエラー情報設定

**ビジネスロジックエラー**:
- **アクティブオブジェクト不在** → 警告メッセージ、処理中断
- **ucupaint非対応マテリアル** → 警告メッセージ、処理中断

### エラーコード定義

| エラーコード | 説明 | 対応 |
|------------|------|------|
| `UCUPAINT_DISABLED` | Ucupaintアドオンが無効 | 警告表示、処理中断 |
| `NO_ACTIVE_OBJECT` | アクティブオブジェクト不在 | 警告表示、処理中断 |
| `IMAGE_LOAD_FAILED` | 画像読み込み失敗 | 透明画像生成 → 失敗時スキップ |
| `LAYER_CREATE_FAILED` | レイヤー作成失敗 | エラー記録、次のレイヤー継続 |
| `UNSUPPORTED_BLEND_MODE` | サポート外ブレンドモード | MIXモード使用、警告ログ |
| `MAIN_THREAD_TASK_FAILED` | メインスレッドタスク実行失敗 | エラーログ、gRPCエラー返却 |
| `INTERNAL_ERROR` | 内部エラー | エラーログ、処理中断 |

### モニタリング

**ログ出力**:
- **成功**: `print(f"✅ レイヤー '{layer_name}' 作成成功")` → システムコンソール
- **警告**: `print(f"⚠️ {警告内容}")` → システムコンソール
- **エラー**: `print(f"❌ {エラー内容}")` → システムコンソール

**ステータスバー表示**（将来的にOperator経由で実装予定）:
- 現状はシステムコンソール表示のみ
- 将来: `self.report({'INFO'}, f"レイヤー同期完了: 成功 {success_count}, 失敗 {fail_count}")`

**健全性監視**:
- 処理成功数/失敗数のカウント
- `PushStructureResponse`のエラーリストに全エラー情報を含める
- Kritaクライアント側でエラー詳細を表示

## Testing Strategy

### 単体テスト

- `_load_or_create_image()`: ファイル存在/不在時の動作確認、透明画像生成テスト
- `_map_blend_mode()`: 全ブレンドモード列挙値のマッピング確認、フォールバック動作
- `_create_paint_layer()`: モックUcupaintApiを使用したレイヤー作成テスト
- `flatten_layers()`: 階層構造の平坦化ロジック検証（既存テスト維持）
- `LayerSyncError`: カスタム例外の発生・キャッチテスト
- `MainThreadDispatcher.enqueue()`: タスクキュー動作、Future結果設定
- `MainThreadDispatcher._process_queue()`: タイマーコールバック実行、例外ハンドリング

### 統合テスト

- `BlenderService.push_structure()` → `MainThreadDispatcher` → `layer_sync.create_layers()`: End-to-Endフロー
- メインスレッドディスパッチャー経由のbpy.context/bpy.dataアクセス
- ucupaint有効/無効時の動作確認
- 複数レイヤー（グループ含む）の同期処理
- エラーレスポンスの正確性検証
- 画像ファイル不在時の透明画像生成フロー

### E2Eテスト

- Kritaクライアントからの実際のgRPCリクエスト送信
- Blender UIでのucupaintレイヤー確認
- ブレンドモード・不透明度・可視性の正確性確認
- エラー時のシステムコンソール出力確認
- メインスレッドディスパッチャー経由の非同期処理完了確認

### パフォーマンステスト

- 100レイヤー同時処理時の処理時間測定
- 4K画像（16MB）読み込み時のメモリ使用量
- 大量レイヤー処理時のBlender UI応答性確認
- メインスレッドディスパッチャーのオーバーヘッド測定

## Security Considerations

### ファイルパス検証

**脅威**: Kritaクライアントから送信されたファイルパスが、ディレクトリトラバーサル攻撃（`../../../sensitive_file`）を含む可能性

**対策**:
```python
def _validate_image_path(filepath: str, base_directory: str) -> bool:
    """画像ファイルパスの妥当性を検証

    Args:
        filepath: 検証対象のファイルパス
        base_directory: 許可されたベースディレクトリ

    Returns:
        bool: パスが妥当な場合True
    """
    resolved = Path(filepath).resolve()
    base = Path(base_directory).resolve()

    # ベースディレクトリ配下かチェック
    if not resolved.is_relative_to(base):
        return False

    # PNGフォーマットのみ許可
    if resolved.suffix.lower() != '.png':
        return False

    return True
```

### データ検証

**入力検証**:
- レイヤー名: 最大長制限（255文字）、特殊文字サニタイズ
- 不透明度: 0.0-1.0範囲チェック
- ブレンドモード: 列挙型範囲チェック

**画像検証**:
- ファイルサイズ制限（100MB）
- 画像フォーマット検証（PNG署名チェック）
- 解像度制限（16384x16384）

### 認証・認可

**現状**: gRPCサーバーはlocalhostのみリッスン、認証なし

**将来的な考慮事項**:
- TLS/mTLS導入によるgRPC通信の暗号化
- APIキーベースの認証
- レート制限（DDoS対策）
