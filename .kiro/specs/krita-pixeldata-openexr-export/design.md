# Technical Design Document

## Overview

このfeatureは、Kritaプラグインの画像書き出し処理を`layer.save()`から`pixelData()` APIへ移行し、保存形式をPNGからOpenEXRに変更する。現在の実装では`layer.save()`で一時PNGファイルに書き出し、ImageMagickで後処理を行っているが、新実装では`pixelData()`でメモリ上のピクセルデータを直接取得し、PythonのOpenEXRライブラリでファイルに書き込む。これにより、処理効率の向上とプロフェッショナル品質のテクスチャワークフローが実現される。

**Purpose**: NPRワークフローにおいて、高精度な色情報とダイナミックレンジを保持したテクスチャ転送を実現し、ファイルI/Oオーバーヘッドを削減する。

**Users**: 3Dアーティスト、テクスチャアーティスト、NPR制作者がKrita-Blender間でレイヤーベースのテクスチャペイントワークフローを活用する。

**Impact**: 既存の`export_layer_to_path()`および`import_layer_from_path()`メソッドの内部実装を変更する。外部から見たAPIシグネチャは維持されるため、呼び出し側（`operations.py`の`action_push_structure()`など）への影響は最小限である。

### Goals

- `pixelData()`を使用したメモリベースのピクセルデータ取得
- OpenEXR形式での画像保存（ドキュメントのビット深度と色空間を保持）
- 既存APIシグネチャの維持
- エラーハンドリングとログ出力の継続

### Non-Goals

- Blender側のOpenEXR対応（別featureで対応）
- レイヤー構造の変更やメタデータフォーマットの変更

## Architecture

### Existing Architecture Analysis

**現在のアーキテクチャ:**
- `LayerManager.export_layer_to_path()`は`layer.save()`を使用してPNG形式で一時ファイルに書き出し
- `LayerManager.import_layer_from_path()`は`openDocument()`で一時ドキュメントを開き、`pixelData()`/`setPixelData()`を使用してピクセルデータを転送
- エクスポート後、`extend_exported_layer_to_canvas_async()`でImageMagickを使用してキャンバスサイズに拡張
- インポート時、`crop_canvas_to_layer_bounds()`でImageMagickを使用してクロップ処理

**保持すべきパターン:**
- `LayerManager`クラスによるレイヤー操作のカプセル化
- `_log()`メソッドによるログ出力
- メソッドシグネチャ（`export_layer_to_path(layer_id: str, export_path: str) -> Optional[bool]`）
- `Optional[bool]`の戻り値パターン（`True`=成功、`False`=失敗、`None`=スキップ）

**統合ポイント:**
- `operations.py`の`action_push_structure()`から呼び出される
- ファイル名パターン（`{layer_id}.exr`）への変更が必要

### High-Level Architecture

```mermaid
graph TB
    A[operations.action_push_structure] --> B[LayerManager.export_layer_to_path]
    B --> C{レイヤー境界チェック}
    C -->|empty| D[スキップ None]
    C -->|有効| E[pixelData取得]
    E --> F[OpenEXRWriter]
    F --> G{書き込み成功?}
    G -->|Yes| H[True]
    G -->|No| I[False]

    J[operations.action_load_images] --> K[LayerManager.import_layer_from_path]
    K --> L[OpenEXRReader]
    L --> M[setPixelData適用]
    M --> N{適用成功?}
    N -->|Yes| O[True]
    N -->|No| P[False]
```

**Architecture Integration:**
- 既存パターン保持: `LayerManager`クラスのメソッドとして実装、既存のログ出力とエラーハンドリングパターンを踏襲
- 新規コンポーネント: OpenEXRライブラリへの依存を追加（`pyproject.toml`に記載）
- Technology alignment: Krita Python API + NumPy + OpenEXRライブラリの組み合わせ
- Steering compliance: 既存のファイル構造（`Krita/BlenderLayerTransfer/layer.py`）を維持し、最小限の変更で機能を実現

### Technology Alignment

**既存技術スタックとの整合:**
- Krita Python API（既存）
- PyQt5（既存、QByteArrayの使用）
- asyncio（既存、ただし今回のfeatureでは同期処理）
- OpenEXRライブラリ（新規追加）
- NumPy（新規追加、OpenEXRライブラリの依存関係）

**新規依存関係:**
- `OpenEXR >= 3.2.0` - OpenEXR形式の読み書き
- `numpy >= 1.24.0` - ピクセルデータの配列操作

**既存パターンとの整合:**
- `LayerManager`クラスのメソッドとして実装
- `_log()`を使用したログ出力
- `try-except`によるエラーハンドリング
- `Optional[bool]`の戻り値パターン

### Key Design Decisions

#### Decision 1: pixelData()での全ドキュメントサイズ取得

**Decision**: `pixelData(0, 0, doc.width(), doc.height())`で常にドキュメント全体のピクセルデータを取得する

**Context**: 現在の実装では`layer.save()`が自動的にレイヤーのバウンディングボックスのみを保存し、その後ImageMagickでキャンバスサイズに拡張している。

**Alternatives:**
1. `pixelData(bounds.x(), bounds.y(), bounds.width(), bounds.height())`でレイヤー境界のみ取得し、NumPyで拡張
2. `pixelData(0, 0, doc.width(), doc.height())`で全体を取得
3. バウンディングボックスサイズで保存し、メタデータに位置情報を埋め込む

**Selected Approach**: オプション2を選択。`pixelData(0, 0, doc.width(), doc.height())`で全ドキュメントサイズを取得し、OpenEXRに直接書き込む。

**Rationale:**
- ImageMagickによる後処理（`extend_exported_layer_to_canvas_async()`, `crop_canvas_to_layer_bounds()`）を完全に排除でき、処理フローがシンプルになる
- Blender側で常にキャンバスサイズの画像を受け取れるため、インポート処理が簡単になる
- レイヤー位置情報の管理が不要
- 外部プロセス（ImageMagick）への依存を排除し、純粋なPythonライブラリのみで完結する

**Trade-offs:**
- レイヤーサイズが小さい場合でも全ドキュメントサイズのデータを取得するため、メモリ使用量が増加する可能性がある
- 圧縮を行わないため、ファイルサイズは大きくなるが、書き込み速度が向上し、一時ファイルとしての用途に適している

#### Decision 2: OpenEXRライブラリの使用

**Decision**: PythonのOpenEXRライブラリを使用してファイルの読み書きを実装する

**Context**: Krita APIには標準でOpenEXR保存機能がないため、外部ライブラリが必要。

**Alternatives:**
1. OpenEXRライブラリ（公式Python binding）
2. OpenImageIOのPython binding
3. Krita APIの`save()`メソッドにOpenEXR形式を追加するパッチ

**Selected Approach**: OpenEXRライブラリを使用。

**Rationale:**
- 公式のPython bindingで、ドキュメントが充実している
- NumPy配列との連携がシンプル
- ZIP圧縮などの圧縮オプションが簡単に設定できる
- インストールが容易（PyPI経由）

**Trade-offs:**
- 新しい依存関係を追加する
- OpenImageIOに比べて機能は限定的だが、今回のユースケースには十分

#### Decision 3: QByteArrayからNumPy配列への変換と並列化

**Decision**: `pixelData()`で取得したQByteArrayをNumPy配列に変換し、チャンネルを分離してOpenEXRに渡す。複数レイヤーのエクスポート時は、pixelData取得後の変換・書き込み処理を並列化する。

**Context**: `pixelData()`はQByteArray形式でピクセルデータを返すが、OpenEXRライブラリはNumPy配列を要求する。また、`action_push_structure()`では複数レイヤーを順次エクスポートするため、処理時間が長くなる可能性がある。

**Alternatives:**
1. 全処理を同期的に実行
2. pixelData取得から書き込みまで全てを並列化
3. pixelData取得後の非Krita API操作のみを並列化

**Selected Approach**: オプション3を選択
1. レイヤーごとに`pixelData()`を同期的に呼び出し（Krita API制約）
2. 取得したQByteArrayデータを非同期タスクに渡す
3. 非同期タスク内で以下を並列実行:
   - QByteArrayをPythonの`bytes`に変換
   - `np.frombuffer()`でNumPy配列に変換
   - ドキュメントのビット深度とカラーモデルに基づいて適切なdtypeを選択
   - 配列を`(height, width, channels)`の形状にリシェイプ
   - OpenEXRファイルに書き込み
4. `asyncio.gather()`で全タスクを並列実行

**Rationale:**
- Krita APIはメインスレッドでの実行が必要なため、pixelData取得は同期的に実行
- NumPy変換とOpenEXR書き込みはKrita APIに依存しないため、並列化可能
- 複数レイヤーのエクスポート時に処理時間を大幅に短縮できる
- 既存の`extend_all()`パターンと同様のアプローチで実装が容易

**Trade-offs:**
- 中間的なメモリコピーが発生する
- 並列処理により一時的なメモリ使用量が増加する
- ただし、処理速度の向上により全体的なユーザー体験が改善される

## System Flows

### エクスポートフロー

```mermaid
graph TB
    A[export_layer_to_path呼び出し] --> B[レイヤーID検索]
    B --> C{レイヤー存在?}
    C -->|No| D[False返却]
    C -->|Yes| E[バウンディングボックス取得]
    E --> F{isEmpty?}
    F -->|Yes| G[None返却 スキップ]
    F -->|No| H[ドキュメント情報取得]
    H --> I[pixelData呼び出し<br/>0,0,width,height]
    I --> J[非同期タスク生成]
    J --> K[QByteArray→NumPy変換<br/>並列処理可能]
    K --> L[ビット深度判定]
    L --> M[チャンネル分離<br/>RGBA]
    M --> N[OpenEXR書き込み<br/>圧縮なし]
    N --> O{成功?}
    O -->|Yes| P[True返却]
    O -->|No| Q[False返却]
```

### インポートフロー

```mermaid
graph TB
    A[import_layer_from_path呼び出し] --> B[レイヤーID検索]
    B --> C{レイヤー存在?}
    C -->|No| D[False返却]
    C -->|Yes| E[非同期タスク生成]
    E --> F[OpenEXR読み込み<br/>並列処理可能]
    F --> G{成功?}
    G -->|No| H[False返却]
    G -->|Yes| I[NumPy配列取得<br/>RGBA]
    I --> J[ドキュメントビット深度取得]
    J --> K[ビット深度変換]
    K --> L[NumPy→QByteArray変換]
    L --> M[タスク完了]
    M --> N[setPixelData呼び出し<br/>同期処理]
    N --> O{成功?}
    O -->|Yes| P[refreshProjection]
    P --> Q[True返却]
    O -->|No| R[False返却]
```

## Requirements Traceability

| Requirement | Requirement Summary | Components | Interfaces | Flows |
|-------------|---------------------|------------|------------|-------|
| 1.1 | pixelData() APIの使用 | LayerManager.export_layer_to_path | Node.pixelData() | エクスポートフロー |
| 1.2 | ドキュメントサイズ全体の取得 | LayerManager.export_layer_to_path | Document.width(), height() | エクスポートフロー |
| 1.3 | メモリ上で直接処理 | LayerManager.export_layer_to_path | QByteArray, NumPy | エクスポートフロー |
| 1.4 | 空バウンディングボックスのスキップ | LayerManager.export_layer_to_path | QRect.isEmpty() | エクスポートフロー |
| 2.1 | OpenEXR形式での保存 | LayerManager.export_layer_to_path | OpenEXR.File.write() | エクスポートフロー |
| 2.2 | ビット深度の保持 | LayerManager.export_layer_to_path | Document.colorDepth() | エクスポートフロー |
| 2.3 | 色空間プロファイルの保持 | LayerManager.export_layer_to_path | Document.colorProfile() | エクスポートフロー |
| 2.4 | RGBAチャンネルの保存 | LayerManager.export_layer_to_path | OpenEXR channels dict | エクスポートフロー |
| 2.5 | 圧縮なしで高速書き込み | LayerManager.export_layer_to_path | OpenEXR.NO_COMPRESSION | エクスポートフロー |
| 3.1 | APIシグネチャの維持 | LayerManager | export_layer_to_path(layer_id, export_path) | - |
| 3.2 | action_push_structure連携 | Operations | LayerManager.export_layer_to_path | エクスポートフロー |
| 3.3 | OpenEXR読み込み対応（Krita） | LayerManager.import_layer_from_path | OpenEXR.File.read() | インポートフロー |
| 3.4 | エラーログ出力 | LayerManager._log | print() | 全フロー |
| 4.1 | .exrファイル名生成 | Operations.action_push_structure | os.path.join() | エクスポートフロー |
| 4.2 | ディレクトリ自動作成 | LayerManager.export_layer_to_path | os.makedirs() | エクスポートフロー |
| 4.3 | 既存ファイル削除 | LayerManager.export_layer_to_path | os.remove() | エクスポートフロー |
| 4.4 | ログ出力 | LayerManager._log | print() | エクスポートフロー |
| 5.1 | OpenEXR読み込み（Krita） | LayerManager.import_layer_from_path | OpenEXR.File() | インポートフロー |
| 5.2 | ビット深度変換（Krita） | LayerManager.import_layer_from_path | NumPy dtype変換 | インポートフロー |
| 5.3 | setPixelData適用（Krita） | LayerManager.import_layer_from_path | Node.setPixelData() | インポートフロー |
| 5.4 | エラー処理（Krita） | LayerManager.import_layer_from_path | try-except | インポートフロー |
| 6.1 | .pngと.exr両対応（Blender） | layer_sync._validate_image_path | Path.suffix | - |
| 6.2 | .exr読み込み（Blender） | layer_sync._load_or_create_image | bpy.data.images.load() | - |
| 6.3 | .exr拡張子検証（Blender） | layer_sync._validate_image_path | resolved.suffix | - |
| 6.4 | .exrエラー処理（Blender） | layer_sync._load_or_create_image | try-except | - |

## Components and Interfaces

### Image Export/Import Layer (Krita)

#### LayerManager.export_layer_to_path

**Responsibility & Boundaries**
- **Primary Responsibility**: レイヤーのピクセルデータをOpenEXR形式でファイルにエクスポートする
- **Domain Boundary**: Kritaレイヤー操作ドメイン
- **Data Ownership**: 一時的なピクセルデータ（NumPy配列）とエクスポートファイルパス
- **Transaction Boundary**: 単一レイヤーのエクスポート処理（ファイルI/O含む）

**Dependencies**
- **Inbound**: `Operations.action_push_structure()`
- **Outbound**: Krita API (`Node`, `Document`), OpenEXRライブラリ, NumPy
- **External**: OpenEXRライブラリ（PyPI）

**External Dependencies Investigation**

OpenEXRライブラリの調査結果:
- **公式ドキュメント**: https://openexr.com/en/latest/python.html
- **PyPI**: https://pypi.org/project/OpenEXR/ (最新バージョン: 3.3.1, 2025-10-08リリース)
- **圧縮オプション**: `NO_COMPRESSION`, `RLE_COMPRESSION`, `ZIP_COMPRESSION`, `PIZ_COMPRESSION`
- **データ型**: `uint32`, `float16`, `float32`のサポート
- **NumPy統合**: チャンネルデータを`(height, width, channels)`形状のNumPy配列で渡す
- **書き込み例（圧縮なし）**:
```python
channels = {"RGBA": rgba_array}  # shape: (height, width, 4)
header = {"compression": OpenEXR.NO_COMPRESSION, "type": OpenEXR.scanlineimage}
with OpenEXR.File(header, channels) as outfile:
    outfile.write("output.exr")
```
- **パフォーマンス**: 圧縮なしは書き込み速度が最速、一時ファイルとして使用する場合に最適

**Contract Definition**

**Service Interface**:
```python
async def export_layer_to_path_async(
    self,
    layer_id: str,
    export_path: str,
    pixel_data: bytes,
    width: int,
    height: int,
    bit_depth: str,
    color_model: str
) -> bool:
    """レイヤーのピクセルデータをOpenEXRファイルとして非同期エクスポート

    Args:
        layer_id: レイヤーの一意なID（UUID文字列）
        export_path: エクスポート先ファイルパス（.exr拡張子）
        pixel_data: pixelData()で取得したQByteArrayのbytes
        width: ドキュメント幅
        height: ドキュメント高さ
        bit_depth: ビット深度（"U8", "U16", "F16", "F32"）
        color_model: カラーモデル（"RGBA", "RGB"）

    Returns:
        True: エクスポート成功
        False: エクスポート失敗（エラーログ出力済み）

    Raises:
        Exception: 予期しないエラー（catchされてFalseを返す）
    """

def export_layer_to_path(self, layer_id: str, export_path: str) -> Optional[bool]:
    """レイヤーを指定されたパスにOpenEXRファイルとしてエクスポート（同期ラッパー）

    Args:
        layer_id: レイヤーの一意なID（UUID文字列）
        export_path: エクスポート先ファイルパス（.exr拡張子）

    Returns:
        True: エクスポート成功
        False: エクスポート失敗（エラーログ出力済み）
        None: スキップ（バウンディングボックスが空）

    Raises:
        Exception: 予期しないエラー（catchされてFalseを返す）
    """
```

- **Preconditions**:
  - `layer_id`は有効なレイヤーIDである
  - `export_path`の親ディレクトリが存在する、または作成可能である
  - Kritaにアクティブなドキュメントが存在する
- **Postconditions**:
  - 成功時、`export_path`にOpenEXRファイルが作成される
  - 失敗時、エラーログが出力される
  - スキップ時、ログが出力され、ファイルは作成されない
- **Invariants**:
  - メソッドシグネチャは変更されない
  - 戻り値パターン（`Optional[bool]`）は維持される

**State Management**:
- **State Model**: ステートレス（メソッド呼び出しごとに完結）
- **Persistence**: エクスポートファイルのみ
- **Concurrency**: 単一スレッド実行（Krita UIスレッド）

**Integration Strategy**:
- **Modification Approach**: 既存メソッドの内部実装を書き換え（`layer.save()`から`pixelData()`へ）
- **Backward Compatibility**: メソッドシグネチャと戻り値パターンを維持
- **Migration Path**: ファイル拡張子を`.png`から`.exr`に変更（呼び出し側で対応）

#### LayerManager.import_layer_from_path

**Responsibility & Boundaries**
- **Primary Responsibility**: OpenEXRファイルからピクセルデータを読み込み、Kritaレイヤーに適用する
- **Domain Boundary**: Kritaレイヤー操作ドメイン
- **Data Ownership**: 一時的なピクセルデータ（NumPy配列）とインポートファイルパス
- **Transaction Boundary**: 単一レイヤーのインポート処理（ファイルI/O含む）

**Dependencies**
- **Inbound**: `Operations.action_load_images()`（将来実装）
- **Outbound**: Krita API (`Node`, `Document`), OpenEXRライブラリ, NumPy
- **External**: OpenEXRライブラリ（PyPI）

**External Dependencies Investigation**

OpenEXRライブラリの読み込み機能:
- **読み込み例**:
```python
with OpenEXR.File("image.exr") as infile:
    header = infile.header()
    RGBA = infile.channels()["RGBA"].pixels  # shape: (height, width, 4)
```
- **ヘッダー情報**: `header['compression']`, `header['dataWindow']`などを取得可能
- **チャンネル取得**: デフォルトで`RGB`または`RGBA`チャンネルが統合される
- **データ型**: NumPy配列のdtypeで判別可能

**Contract Definition**

**Service Interface**:
```python
async def load_exr_to_qbytearray_async(
    self,
    image_path: str,
    target_bit_depth: str,
    target_color_model: str,
    width: int,
    height: int
) -> Optional[bytes]:
    """OpenEXRファイルを読み込み、QByteArray形式に変換（非同期、Krita API非依存）

    Args:
        image_path: インポート元ファイルパス（.exr拡張子）
        target_bit_depth: ターゲットビット深度（"U8", "U16", "F16", "F32"）
        target_color_model: ターゲットカラーモデル（"RGBA", "RGB"）
        width: ドキュメント幅
        height: ドキュメント高さ

    Returns:
        bytes: QByteArray形式のピクセルデータ
        None: 読み込み失敗（エラーログ出力済み）

    Raises:
        Exception: 予期しないエラー（catchされてNoneを返す）
    """

def import_layer_from_path(self, layer_id: str, image_path: str) -> bool:
    """OpenEXRファイルからレイヤーに画像データを設定

    Args:
        layer_id: レイヤーの一意なID（UUID文字列）
        image_path: インポート元ファイルパス（.exr拡張子）

    Returns:
        True: インポート成功
        False: インポート失敗（エラーログ出力済み）

    Raises:
        Exception: 予期しないエラー（catchされてFalseを返す）
    """
```

- **Preconditions**:
  - `layer_id`は有効なレイヤーIDである
  - `image_path`は存在する有効なOpenEXRファイルである
  - Kritaにアクティブなドキュメントが存在する
- **Postconditions**:
  - 成功時、レイヤーのピクセルデータが更新される
  - 失敗時、エラーログが出力される
  - ビューポートが更新される（`refreshProjection()`）
- **Invariants**:
  - メソッドシグネチャは変更されない
  - 戻り値パターン（`bool`）は維持される

**State Management**:
- **State Model**: ステートレス（メソッド呼び出しごとに完結）
- **Persistence**: Kritaレイヤーのピクセルデータのみ
- **Concurrency**: 単一スレッド実行（Krita UIスレッド）

**Integration Strategy**:
- **Modification Approach**: 既存メソッドの内部実装を書き換え（`openDocument()`でのPNG読み込みからOpenEXR読み込みへ）、非同期読み込みメソッドを追加
- **Backward Compatibility**: メソッドシグネチャを維持
- **Migration Path**: PNG/OpenEXR両対応を考慮する必要はない（全面移行）

**Parallel Loading Pattern**:
```python
# 将来的な複数レイヤーインポート時の並列化パターン
load_tasks = []
for layer_id, image_path in layer_image_pairs:
    task = layer_manager.load_exr_to_qbytearray_async(
        image_path,
        doc.colorDepth(), doc.colorModel(),
        doc.width(), doc.height()
    )
    load_tasks.append((layer_id, task))

# 並列読み込み
results = asyncio.run(asyncio.gather(*[task for _, task in load_tasks]))

# 順次setPixelData適用（Krita API制約）
for (layer_id, _), pixel_data in zip(load_tasks, results):
    if pixel_data:
        layer = layer_manager.get_layer_by_id(layer_id)
        layer.setPixelData(pixel_data, 0, 0, doc.width(), doc.height())
```

#### Operations.action_push_structure

**Responsibility & Boundaries**
- **Primary Responsibility**: レイヤー構造を収集し、各レイヤーをエクスポートして、Blenderに送信する
- **Domain Boundary**: Krita-Blender統合ドメイン
- **Data Ownership**: レイヤー構造メタデータとエクスポートファイルパス
- **Transaction Boundary**: レイヤー構造全体の送信処理

**Dependencies**
- **Inbound**: UI（ボタンクリック）
- **Outbound**: `LayerManager.export_layer_to_path()`, `BlenderRPCClient`
- **External**: なし

**Contract Definition**

**Integration Changes**:
```python
# 変更前: 同期エクスポート + ImageMagick非同期拡張
for node in image_nodes:
    layer_id = node.uniqueId().toString()
    export_path = os.path.join(directory, f"{layer_id}.png")
    result = layer_manager.export_layer_to_path(layer_id, export_path)
    if result is True:
        exported_layers.append((node, export_path))

async def extend_all():
    tasks = [
        layer_manager.extend_exported_layer_to_canvas_async(node, export_path)
        for node, export_path in exported_layers
    ]
    return await asyncio.gather(*tasks)

results = asyncio.run(extend_all())

# 変更後: pixelData取得 + 非同期エクスポート（並列）
export_tasks = []
for node in image_nodes:
    layer_id = node.uniqueId().toString()
    export_path = os.path.join(directory, f"{layer_id}.exr")

    # Krita APIで同期的にpixelData取得
    bounds = node.bounds()
    if bounds.isEmpty():
        continue

    doc = layer_manager.get_active_document()
    pixel_data = node.pixelData(0, 0, doc.width(), doc.height())

    # 非同期タスクを作成（Krita API非依存）
    task = layer_manager.export_layer_to_path_async(
        layer_id, export_path, bytes(pixel_data),
        doc.width(), doc.height(),
        doc.colorDepth(), doc.colorModel()
    )
    export_tasks.append(task)

# 並列実行
results = asyncio.run(asyncio.gather(*export_tasks))
```

**State Management**:
- **State Model**: ステートレス（メソッド呼び出しごとに完結）
- **Persistence**: エクスポートファイルのみ
- **Concurrency**: 単一スレッド実行（Krita UIスレッド）

### Image Loading Layer (Blender)

#### layer_sync._validate_image_path

**Responsibility & Boundaries**
- **Primary Responsibility**: 画像ファイルパスの妥当性を検証し、.pngと.exr両方の拡張子を許容する
- **Domain Boundary**: Blenderレイヤー同期ドメイン
- **Data Ownership**: ファイルパス検証結果
- **Transaction Boundary**: 単一ファイルパスの検証

**Dependencies**
- **Inbound**: `layer_sync._load_or_create_image()`
- **Outbound**: `pathlib.Path`
- **External**: なし

**Contract Definition**

**Service Interface**:
```python
def _validate_image_path(filepath: str, base_directory: str) -> bool:
    """画像ファイルパスの妥当性を検証

    Args:
        filepath: 検証対象のファイルパス
        base_directory: 許可されたベースディレクトリ

    Returns:
        bool: パスが妥当な場合True（.pngまたは.exr）
    """
```

**Modification**:
```python
# 変更前: PNGのみ許可
if resolved.suffix.lower() != '.png':
    print(f"❌ サポート外のフォーマット: {resolved.suffix} (PNGのみサポート)")
    return False

# 変更後: PNGとEXR両方を許可
if resolved.suffix.lower() not in ['.png', '.exr']:
    print(f"❌ サポート外のフォーマット: {resolved.suffix} (.png/.exrのみサポート)")
    return False
```

#### layer_sync._load_or_create_image

**Responsibility & Boundaries**
- **Primary Responsibility**: .pngまたは.exr形式の画像ファイルを読み込み、失敗時は透明画像を生成する
- **Domain Boundary**: Blenderレイヤー同期ドメイン
- **Data Ownership**: Blender Image Object
- **Transaction Boundary**: 単一画像の読み込みまたは生成

**Dependencies**
- **Inbound**: `layer_sync._create_paint_layer()`
- **Outbound**: `bpy.data.images.load()`, `bpy.data.images.new()`, `_validate_image_path()`
- **External**: Blender Python API

**Contract Definition**

**Service Interface**:
```python
def _load_or_create_image(filepath: str, layer_name: str, base_directory: str) -> Image:
    """画像ファイルを読み込むか、透明画像を生成

    Args:
        filepath: 画像ファイルパス（.pngまたは.exr）
        layer_name: レイヤー名（Image Objectの名前として使用）
        base_directory: ベースディレクトリ（パス検証用）

    Returns:
        Blender Image Object

    Raises:
        LayerSyncError: 画像読み込みと透明画像生成の両方が失敗
    """
```

**Integration Notes**:
- `bpy.data.images.load()`はOpenEXR形式を自動的にサポート
- 既存の実装を変更する必要はなく、`_validate_image_path()`のみ修正

#### layer_sync._create_paint_layer

**Modification**:
```python
# 変更前: .pngファイルパスを構築
filepath = f"{directory}/{layer.original_id}.png"

# 変更後: .exrファイルパスを構築（.pngもフォールバック対応）
filepath = f"{directory}/{layer.original_id}.exr"
# フォールバック: .exrが存在しない場合は.pngを試行
if not Path(filepath).exists():
    fallback_path = f"{directory}/{layer.original_id}.png"
    if Path(fallback_path).exists():
        filepath = fallback_path
```

## Data Models

### Pixel Data Format

#### QByteArray形式（Krita API）

Krita APIの`pixelData()`が返すQByteArrayの形式:
- **バイトオーダー**: top-left起点、row-first（行優先）
- **チャンネルオーダー**: カラーモデルに依存（RGBAの場合は R, G, B, A）
- **ビット深度ごとのバイト数**:
  - 8bit: 1 byte per channel
  - 16bit: 2 bytes per channel
  - 32bit float: 4 bytes per channel

#### NumPy配列形式（中間データ）

QByteArrayからNumPy配列への変換:
```python
# 8bit RGBA の場合
dtype = np.uint8
channels = 4
pixel_data = layer.pixelData(0, 0, width, height)
np_array = np.frombuffer(bytes(pixel_data), dtype=dtype)
np_array = np_array.reshape((height, width, channels))

# 16bit RGBA の場合
dtype = np.uint16

# 32bit float RGBA の場合
dtype = np.float32
```

#### OpenEXR形式（ファイル保存）

OpenEXRライブラリへの渡し方:
```python
# RGBAチャンネルを統合して渡す
channels = {"RGBA": np_array}  # shape: (height, width, 4)

# または個別チャンネルとして渡す
channels = {
    "R": np_array[:, :, 0],
    "G": np_array[:, :, 1],
    "B": np_array[:, :, 2],
    "A": np_array[:, :, 3]
}
```

### Bit Depth Mapping

Kritaのビット深度からNumPy dtypeへのマッピング:

| Krita colorDepth() | NumPy dtype | OpenEXR型 | 説明 |
|--------------------|-------------|-----------|------|
| "U8" | np.uint8 | uint32 | 8bit整数 |
| "U16" | np.uint16 | uint32 | 16bit整数 |
| "F16" | np.float16 | float16 | 16bit float（half） |
| "F32" | np.float32 | float32 | 32bit float |

### Color Model Support

対応するKritaカラーモデル:
- **RGBA**: 4チャンネル（Red, Green, Blue, Alpha）
- **RGB**: 3チャンネル（アルファなし）- 要件では対象外だが、将来対応可能

色空間プロファイルの保持:
- Kritaの`Document.colorProfile()`で取得した色空間名をOpenEXRのメタデータに保存
- 実装注意: OpenEXRライブラリのバージョンによってメタデータAPIが異なる可能性あり（実装フェーズで確認）

## Error Handling

### Error Strategy

既存のエラーハンドリングパターンを踏襲:
- `try-except`ブロックで例外をキャッチ
- `_log()`メソッドでエラーログを出力
- 戻り値（`False`）でエラーを呼び出し側に伝播
- ユーザーへのフィードバックは呼び出し側（`Operations`）で実施

### Error Categories and Responses

**User Errors**:
- **レイヤーが見つからない**: `layer_id`が無効 → `ERROR: Layer not found for ID: {layer_id}` → `False`返却
- **ファイルパスが無効**: `export_path`が書き込み不可 → `ERROR: Failed to create directory` → `False`返却
- **ファイルが存在しない**: `image_path`が見つからない → `ERROR: Image file not found` → `False`返却

**System Errors**:
- **pixelData()失敗**: Krita APIエラー → `ERROR: Failed to get pixel data` → `False`返却
- **OpenEXR書き込み失敗**: ライブラリエラー → `ERROR: Failed to write OpenEXR file` → `False`返却
- **OpenEXR読み込み失敗**: ファイル破損など → `ERROR: Failed to read OpenEXR file` → `False`返却
- **NumPy変換失敗**: メモリ不足など → `ERROR: Failed to convert pixel data` → `False`返却

**Business Logic Errors**:
- **空のバウンディングボックス**: レイヤーにコンテンツがない → `SKIP: Layer has no content (empty bounds)` → `None`返却

### Monitoring

- **ログ出力**: 全ての主要ステップで`_log()`を使用してログを出力
- **ファイルサイズ確認**: エクスポート完了後、`os.path.getsize()`でファイルサイズを確認してログに出力
- **エラートレース**: `except`ブロックで詳細なエラーメッセージを記録
- **将来的な改善**: エラーカウンターやメトリクスの追加（別featureで対応）

## Testing Strategy

### Unit Tests

1. **pixelData()取得テスト**: モックレイヤーから`pixelData()`を呼び出し、QByteArrayが返されることを確認
2. **QByteArray→NumPy変換テスト**: 各ビット深度（8bit, 16bit, 32bit float）でQByteArrayをNumPy配列に変換し、形状とdtypeが正しいことを確認
3. **OpenEXR書き込みテスト**: NumPy配列からOpenEXRファイルを作成し、ファイルが存在することを確認
4. **OpenEXR読み込みテスト**: OpenEXRファイルを読み込み、NumPy配列が正しく取得できることを確認
5. **NumPy→QByteArray変換テスト**: 各ビット深度でNumPy配列をQByteArrayに変換し、データが正しいことを確認
6. **空バウンディングボックステスト**: `isEmpty()`が`True`のレイヤーに対して`export_layer_to_path()`を呼び出し、`None`が返されることを確認

### Integration Tests

1. **エクスポート統合テスト**: 実際のKritaドキュメントでレイヤーをエクスポートし、OpenEXRファイルが正しく作成されることを確認
2. **インポート統合テスト**: OpenEXRファイルをKritaレイヤーにインポートし、ピクセルデータが正しく適用されることを確認
3. **ビット深度変換テスト**: 異なるビット深度のドキュメントでエクスポート/インポートを実施し、データ変換が正しいことを確認
4. **action_push_structure統合テスト**: `Operations.action_push_structure()`から`export_layer_to_path()`を呼び出し、複数レイヤーのエクスポートが正しく動作することを確認
5. **エラーハンドリング統合テスト**: 無効なレイヤーID、存在しないファイルパスなどでエラーが正しくハンドリングされることを確認

### E2E Tests

1. **Krita→Blender転送テスト**: Kritaでレイヤーをエクスポートし、Blenderにインポートして、画像が正しく表示されることを確認
2. **Blender→Krita転送テスト**: BlenderからエクスポートしたOpenEXRファイルをKritaにインポートし、画像が正しく表示されることを確認
3. **ビット深度保持テスト**: 32bit floatドキュメントでエクスポート/インポートを実施し、ダイナミックレンジが保持されることを確認
4. **複数レイヤー転送テスト**: 複数のレイヤーを含むグループをエクスポートし、全てのレイヤーが正しくエクスポートされることを確認
5. **色空間保持テスト**: 特定の色空間プロファイルを持つドキュメントでエクスポート/インポートを実施し、色空間が保持されることを確認

### Performance Tests

1. **エクスポート並列化効果テスト**: 1, 5, 10レイヤーでエクスポート時間を計測し、並列化による処理時間短縮を確認
2. **インポート並列化効果テスト**: 複数レイヤーのインポート時に非同期読み込みの効果を確認（将来実装）
3. **メモリ使用量テスト**: 複数レイヤーの並列エクスポート/インポート時のピークメモリ使用量を計測
4. **大容量ドキュメントテスト**: 4K (3840x2160) ドキュメントでエクスポート/インポートが正常に動作することを確認
5. **同期vs非同期比較**: 旧実装（同期エクスポート + ImageMagick拡張）と新実装（並列エクスポート）の処理時間を比較

## Performance & Scalability

### Target Metrics

- **エクスポート速度**: 1920x1080ドキュメントで10レイヤーを5秒以内にエクスポート
- **メモリ使用量**: ピーク時でもドキュメントサイズの3倍以内（並列処理時）
- **並列処理効率**: レイヤー数が増えるほど処理時間の増加が線形以下

### Scaling Approaches

**並列化戦略（エクスポート）:**
- pixelData取得: 同期的に実行（Krita API制約）
- NumPy変換とOpenEXR書き込み: 非同期並列実行
- `asyncio.gather()`で全レイヤーを並列処理

**並列化戦略（インポート）:**
- OpenEXR読み込み: 非同期並列実行（Krita API非依存）
- NumPy配列変換とビット深度変換: 非同期並列実行
- setPixelData呼び出し: 同期的に実行（Krita API制約）

**メモリ最適化:**
- QByteArrayからbytesへの変換を各タスク内で実行
- NumPy配列は各タスクのスコープ内で完結
- ファイル書き込み/読み込み後は即座にメモリ解放

**ボトルネック分析:**
- pixelData取得: Krita APIの制約により並列化不可、順次実行
- setPixelData呼び出し: Krita APIの制約により並列化不可、順次実行
- NumPy変換: CPUバウンド、並列化により高速化
- OpenEXR書き込み/読み込み: I/Oバウンド、並列化により高速化

### Optimization Techniques

- **圧縮なしで保存**: `NO_COMPRESSION`を使用して書き込み速度を最大化（一時ファイル用途のため）
- **NumPy frombuffer**: メモリコピーを最小化
- **非同期I/O**: 複数ファイルの書き込みを並列化
- **メモリプーリング**: 将来的な改善（現時点では実装しない）

**圧縮なしを選択する理由:**
- エクスポートされたファイルはBlenderに転送される一時ファイル
- 書き込み速度を優先し、ユーザー体験を向上
- ファイルサイズよりも処理速度が重要

## Migration Strategy

### 移行フェーズ

```mermaid
graph TB
    A[Phase 1: 実装] --> B[Phase 2: テスト]
    B --> C[Phase 3: クリーンアップ]
    C --> D[Phase 4: リリース]

    A1[layer.pyの修正] --> A
    A2[operations.pyの修正] --> A
    A3[依存関係追加] --> A

    B1[単体テスト] --> B
    B2[統合テスト] --> B
    B3[E2Eテスト] --> B

    C1[ImageMagick関連コード削除] --> C
    C2[context.py修正] --> C

    D1[ドキュメント更新] --> D
    D2[リリースノート] --> D
```

**Phase 1: 実装（1-2日）**
1. `pyproject.toml`にOpenEXRとNumPyの依存関係を追加（Kritaプラグイン側）
2. `Krita/BlenderLayerTransfer/layer.py`に`export_layer_to_path_async()`を実装（非同期、Krita API非依存）
3. `Krita/BlenderLayerTransfer/layer.py`に`load_exr_to_qbytearray_async()`を実装（非同期、Krita API非依存）
4. `Krita/BlenderLayerTransfer/layer.py`の`export_layer_to_path()`を同期ラッパーとして維持
5. `Krita/BlenderLayerTransfer/layer.py`の`import_layer_from_path()`を修正:
   - `load_exr_to_qbytearray_async()`で非同期読み込み
   - `setPixelData()`を同期的に呼び出し
6. `Krita/BlenderLayerTransfer/operations.py`の`action_push_structure()`を修正:
   - pixelData取得を同期的に実行
   - `export_layer_to_path_async()`を並列実行
   - `.exr`拡張子に変更
7. `Blender/layer_sync.py`の`_validate_image_path()`を修正:
   - `.exr`拡張子を許容リストに追加
8. `Blender/layer_sync.py`の`_create_paint_layer()`を修正:
   - `.exr`ファイルパスを優先、`.png`をフォールバック

**Phase 2: テスト（1日）**
1. 単体テストを作成・実行
2. 統合テストを実行
3. E2Eテストを実行
4. バグ修正

**Phase 3: ImageMagick依存排除（0.5日）**
1. `layer.py`から以下のメソッドを削除:
   - `extend_exported_layer_to_canvas_async()`
   - `extend_layer_to_canvas_size_async()`
   - `crop_canvas_to_layer_bounds_async()`
   - `_run_imagemagick_command_async()`
2. `operations.py`から旧`extend_all()`の非同期処理を削除（既に新実装で置き換え済み）
3. `context.py`から`image_magic_path`設定を削除
4. 削除したメソッドへの参照がないことを確認
5. パフォーマンステストを実行し、並列化の効果を確認

**Phase 4: リリース（0.5日）**
1. ドキュメント更新（README.md）
2. リリースノート作成（ImageMagick依存排除を明記）
3. コミット・プッシュ

**Process**:
- 各フェーズは順次実行
- フェーズ2で問題が見つかった場合はフェーズ1に戻る
- フェーズ3はフェーズ2完了後のクリーンアップ作業
- フェーズ4の完了後、ユーザーはプラグインを更新してOpenEXR形式を使用開始

**Rollback Triggers**:
- OpenEXRライブラリのインストールに失敗した場合
- pixelData()が期待通りに動作しない場合
- NumPy変換で予期しないエラーが発生した場合

**Validation Checkpoints**:
- フェーズ1完了後: コードレビュー
- フェーズ2完了後: テスト結果レビュー
- フェーズ3完了後: ドキュメントレビュー
