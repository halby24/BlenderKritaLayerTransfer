# 実装ギャップ分析: krita-layer-sync

## 分析サマリー

### 機能スコープと複雑度

本機能は、Kritaから送信されたレイヤーデータをBlenderのUcupaintアドオンに統合する機能です。既存のgRPC通信基盤とucupaint連携APIを活用し、画像読み込み・レイヤー作成・プロパティ反映のロジックを実装します。

**主要な技術的課題:**
1. 既存の`PushStructure` RPCメソッドを拡張してucupaint連携処理を追加
2. Blender Image Objectの作成と名前管理
3. Kritaのブレンドモード→ucupaintブレンドモードのマッピング
4. 透明画像のフォールバック生成
5. エラーハンドリングとステータスバー表示

### 全体的な実装アプローチ推奨

**推奨: ハイブリッドアプローチ（既存モジュール転用 + 拡張）**

既存の`layer.py`を`layer_sync.py`にリネームして拡張し、現在の`flatten_layers` → `create_layers`フローを踏襲しながら新要件（画像読み込み、プロパティ反映、エラーハンドリング）を組み込みます。`rpc_service.py`の`push_structure`メソッドからこのフローを呼び出します。

## 既存コードベースの洞察

### 関連する既存コンポーネント

| ファイル | 現在の責務 | 活用可能性 |
|---------|-----------|-----------|
| `rpc_service.py` | gRPCサービス実装、`push_structure`メソッド | ✅ 拡張ポイント - `layer_sync.py`のフローを呼び出し |
| `ucupaint_api.py` | ucupaintアドオン連携API | ✅ 再利用 - `add_layer`メソッドでレイヤー作成 |
| `layer.py` | レイヤーデータモデル、`create_layers`関数 | ✅ **転用** - `layer_sync.py`にリネーム・拡張 |
| `operators.py` | Blenderオペレーター | 🔶 参考 - ステータスバー表示(`self.report`) |
| `API/schemas/blender.proto` | Protocol Buffers定義 | ✅ 既存 - `PushStructureRequest/Response`を使用 |
| `API/gen/python/layer_transfer/__init__.py` | betterproto生成スタブ | ✅ 既存 - `LayerNode`, `BlendMode`を使用 |

### 確立されたパターンと規約

#### 1. gRPCサービスパターン
```python
# rpc_service.py
class BlenderService(BlenderBase):
    async def push_structure(self, request: PushStructureRequest) -> PushStructureResponse:
        try:
            # 処理実装
            return PushStructureResponse(success=True, errors=[])
        except Exception as e:
            return PushStructureResponse(
                success=False,
                errors=[ErrorInfo(code="ERROR_CODE", message=str(e))]
            )
```

#### 2. ucupaint連携パターン
```python
# ucupaint_api.py
ucupaint_api = UcupaintApi()
layer_index = ucupaint_api.add_layer(
    name="Layer Name",
    layer_type="IMAGE",
    source="image",
    source_data=bpy.data.images["image_name"],
    blend_mode="MIX"
)
```

#### 3. 既存のレイヤー作成パターン (layer.py)
- `flatten_layers`: 階層構造の平坦化
- `create_layers`: ucupaintレイヤー構築
- グループレイヤーと深度管理

#### 4. エラーハンドリングパターン
- `ExternalAddonError`カスタム例外使用
- try-exceptでキャッチ → `ErrorInfo`に変換
- コンソールログ出力(`print`)

### 再利用可能なユーティリティとサービス

| ユーティリティ | 場所 | 用途 |
|--------------|------|------|
| `UcupaintApi` | `ucupaint_api.py` | ucupaint連携の全操作 |
| `UcupaintApi._ensure_yp()` | `ucupaint_api.py` | ucupaintノード取得・初期化 |
| `UcupaintApi.add_layer()` | `ucupaint_api.py` | レイヤー作成（Image Object渡し対応） |
| `get_ucupaint_importer()` | `ucupaint_api.py` | シングルトンインスタンス取得 |
| `bpy.data.images.load()` | Blender API | 画像ファイル読み込み |
| `bpy.data.images.new()` | Blender API | 透明画像生成 |

## 実装戦略オプション

### オプションA: 既存ファイル拡張アプローチ

**アプローチ**: `rpc_service.py`の`push_structure`メソッドを直接拡張し、ucupaint連携処理を追加

**該当ファイル:**
- `Blender/rpc_service.py` - `push_structure`メソッド内にロジック追加

**利点:**
- ファイル数が増えない
- 既存のgRPCハンドラー構造をそのまま活用
- デプロイ・テストが簡単

**欠点:**
- `push_structure`メソッドが肥大化（100行超の可能性）
- 単一責任原則違反（RPC処理 + ビジネスロジック）
- テスタビリティが低下
- 将来的な機能追加時に保守困難

**複雑度**: M（中）
**理由**: ロジック追加自体は中程度だが、メソッド肥大化による保守性低下リスク

---

### オプションB: 新規モジュール作成アプローチ

**アプローチ**: ucupaint連携処理を新規モジュール`layer_sync.py`に分離し、`rpc_service.py`から呼び出す

**新規作成ファイル:**
- `Blender/layer_sync.py` - レイヤー同期ビジネスロジック

**修正ファイル:**
- `Blender/rpc_service.py` - `layer_sync.py`のモジュールを呼び出すように修正

**利点:**
- 関心の分離が明確（RPC層 ⇔ ビジネスロジック層）
- 単体テストが容易
- 将来的な機能拡張に対応しやすい
- コードレビュー・デバッグが容易

**欠点:**
- ファイル数が1つ増える
- モジュール間の依存関係管理が必要
- 初期設計コストがやや高い

**複雑度**: M（中）
**理由**: 新規モジュール設計と既存コードとの統合が必要だが、明確な責任分離により保守性向上

---

### オプションC: ハイブリッドアプローチ - 既存モジュール転用（推奨）

**アプローチ**: 既存の`layer.py`を`layer_sync.py`にリネームして拡張し、現在の`flatten_layers` → `create_layers`フローに新要件を組み込む

**リネーム・拡張ファイル:**
- `Blender/layer.py` → `Blender/layer_sync.py` - 以下の機能を追加
  - 既存の`flatten_layers()`, `create_layers()`を維持
  - `_create_paint_layer()`を拡張: 画像読み込み・プロパティ設定を追加
  - `_load_or_create_image()` - 画像読み込み・透明画像生成（新規）
  - `_map_blend_mode()` - ブレンドモードマッピング（新規）
  - `LayerSyncError` - カスタム例外（新規）

**修正ファイル:**
- `Blender/rpc_service.py` - `push_structure`から`layer_sync.py`のフローを呼び出し
- `Blender/__init__.py` - インポートパスを`layer.py` → `layer_sync.py`に変更（該当箇所があれば）

**利点:**
- **既存フローの踏襲** - `flatten_layers` → `create_layers`パターンを維持
- 関心の分離とテスタビリティの両立
- `rpc_service.py`はスリムなまま（gRPC処理のみ）
- 段階的な実装が可能（既存関数に機能追加）
- ファイル数は変わらず（リネームのみ）

**欠点:**
- リネームに伴う既存参照の修正が必要
- 既存の`layer.py`を使用している箇所の影響確認

**複雑度**: M（中）
**理由**: 既存モジュールの拡張だが、リネーム影響範囲の確認と新機能追加が必要

**推奨理由:**
1. **ユーザー指示に従う** - `layer.py`を`layer_sync.py`に転用
2. 既存の`flatten_layers` → `create_layers`フローを活かせる
3. テスタビリティと保守性のバランスが最適
4. 将来の機能追加（逆方向転送等）に柔軟対応可能

## 技術調査要件

### 外部依存関係分析

**既存依存関係（利用可能）:**
- `betterproto` - Protocol Buffers実装（既存）
- `grpclib` - gRPCランタイム（既存）
- `bpy` - Blender Python API（既存）
- `bl_ext.blender_org.ucupaint` - ucupaintアドオン（既存）

**新規依存関係:**
- なし（既存依存関係のみで実装可能）

### 知識ギャップ評価

| 技術領域 | 知識レベル | 調査必要性 | 調査内容 |
|---------|-----------|-----------|---------|
| Blender Image API | 🟢 既知 | 低 | `bpy.data.images.load()`, `bpy.data.images.new()`の基本使用は既知 |
| ucupaint Operator API | 🟢 既知 | 低 | `UcupaintApi.add_layer()`でImage Object渡しが既に実装済み |
| Kritaブレンドモード | 🟡 部分的 | 中 | ucupaintでサポートされるブレンドモードの完全なマッピングテーブル作成が必要 |
| 透明画像生成 | 🟡 部分的 | 中 | `bpy.data.images.new()`で透明画像を生成する際の適切なサイズ・フォーマット指定 |
| Blenderステータスバー | 🟢 既知 | 低 | Operatorの`self.report()`使用は既知だが、RPCサービスから表示する方法の確認が必要 |

### 統合パターンの研究要件

#### 1. Blenderステータスバー表示（RPC文脈から）
**課題**: gRPCサービス（非Operator文脈）からBlenderステータスバーに表示する方法

**調査内容:**
- Operator外からの`self.report()`相当機能
- `bpy.context.window_manager`経由での表示方法
- システムコンソールへのログ出力で代替する場合の実装

**推奨アプローチ:**
- システムコンソール(`print`)をメイン表示手段として使用
- 将来的にOperator経由でステータスバー表示を実装（オプション）

#### 2. ucupaintブレンドモードマッピング
**課題**: Kritaの`BlendMode`列挙型 → ucupaint `blend_type`文字列のマッピング

**調査内容:**
- ucupaintでサポートされるブレンドモードの完全リスト
- Krita BlendMode列挙値との対応関係
- サポート外ブレンドモードのフォールバック戦略

**推奨アプローチ:**
```python
BLEND_MODE_MAP = {
    BlendMode.NORMAL: "MIX",
    BlendMode.MULTIPLY: "MULTIPLY",
    # ... 他のマッピング
}

def map_blend_mode(krita_mode: BlendMode) -> str:
    return BLEND_MODE_MAP.get(krita_mode, "MIX")  # デフォルトはMIX
```

#### 3. 透明画像生成の適切なサイズ
**課題**: ファイルが存在しない場合の透明画像サイズをどう決定するか

**調査内容:**
- デフォルトサイズ（1024x1024等）の妥当性
- Protocol Buffersに画像サイズ情報を追加すべきか
- ucupaintレイヤー作成時のサイズ指定方法

**推奨アプローチ:**
- 暫定的に固定サイズ（1024x1024、RGBA）で透明画像を生成
- 将来的に`LayerNode`メッセージに`width/height`フィールドを追加検討

### パフォーマンス・セキュリティ考慮事項

#### パフォーマンス
- **複数レイヤー処理**: 100レイヤー以上の大規模ドキュメント対応を想定
- **画像読み込み**: 4K解像度画像（16MB程度）の読み込み時間
- **ブロッキング処理**: gRPC非同期処理中のBlender UIブロック回避（現状は許容）

**推奨:**
- 初期実装は同期処理で問題なし
- 将来的にプログレス表示や非同期処理を検討

#### セキュリティ
- **ファイルパス検証**: Kritaから送信されたファイルパスの妥当性確認
- **ディレクトリトラバーサル**: `../`等を含むパスの拒否
- **画像フォーマット検証**: PNGフォーマット以外の拒否

**推奨:**
```python
def validate_image_path(filepath: str, base_directory: str) -> bool:
    resolved = Path(filepath).resolve()
    base = Path(base_directory).resolve()
    return resolved.is_relative_to(base) and resolved.suffix.lower() == '.png'
```

## 設計フェーズへの推奨事項

### 推奨実装アプローチ

**オプションC（既存モジュール転用アプローチ）を推奨**

理由:
1. **ユーザー要求に対応** - `layer.py`を`layer_sync.py`に転用して既存フローを踏襲
2. 既存の`flatten_layers` → `create_layers`パターンを活かせる
3. テスタビリティと保守性のバランスが最適
4. 段階的実装が可能（既存関数に機能追加 → 統合）
5. 将来の機能拡張（逆方向転送、プログレス表示等）に柔軟対応

### 重要なアーキテクチャ決定事項

#### 1. モジュール責任分離
- **`rpc_service.py`**: gRPCリクエスト/レスポンス処理のみ
- **`layer_sync.py`**: レイヤー同期ビジネスロジック（`layer.py`からリネーム・拡張）
  - `flatten_layers()`: 階層構造の平坦化（既存維持）
  - `create_layers()`: ucupaintレイヤー構築（既存拡張）
  - `_create_paint_layer()`: ペイントレイヤー作成（既存拡張 - 画像読み込み追加）
  - `_load_or_create_image()`: 画像読み込み・透明画像生成（新規追加）
  - `_map_blend_mode()`: ブレンドモードマッピング（新規追加）
- **`ucupaint_api.py`**: ucupaintアドオン連携（既存）

#### 2. エラーハンドリング戦略
- カスタム例外`LayerSyncError`を定義
- 個別レイヤー処理失敗時は記録して継続
- 最終的に成功数/失敗数をレスポンスに含める

#### 3. 画像名管理戦略
- Blender Imageの名前はKritaレイヤー名を使用
- 重複時は`bpy.data.images.get()`で既存画像を更新
- レイヤーIDとImageの対応付けは不要（ユーザー指示による変更）

#### 4. ブレンドモードマッピング
- マッピングテーブルを定数として定義
- サポート外モードは"MIX"にフォールバック + 警告ログ

### 設計中に更なる調査が必要な領域

#### 1. ucupaintブレンドモード完全リスト
**調査方法:**
- ucupaintソースコード(`C:/Users/halby/AppData/.../ucupaint/`)を直接確認
- `bpy.ops.wm.y_new_layer`のパラメータ定義を調査
- 実験的に各ブレンドモードを試して動作確認

#### 2. Blender Image名の衝突処理
**調査方法:**
- 同名のBlender Imageが既に存在する場合の挙動確認
- `bpy.data.images.get()`と`bpy.data.images.load()`の重複処理確認
- ucupaint内部での画像名衝突時の挙動確認

#### 3. ステータスバー表示の代替手段
**調査方法:**
- `bpy.context.window_manager.popup_menu()`等のUI表示方法
- システムコンソール + UIパネルでのログ表示
- 将来的にOperatorラッパー経由での表示実装

### 潜在的リスクと設計での対処

| リスク | 影響度 | 対処方針 |
|-------|-------|---------|
| ucupaintブレンドモード非対応 | 中 | マッピングテーブル + フォールバック戦略 |
| 大量レイヤー処理のパフォーマンス低下 | 低 | 初期実装は同期処理、将来的に非同期化検討 |
| 画像ファイル読み込み失敗 | 中 | 透明画像生成フォールバック + エラーログ |
| Blender Image名の衝突 | 低 | 既存画像の更新で対応 |
| ステータスバー表示の技術的制約 | 低 | システムコンソール表示で代替 |

## 次のフェーズ

設計フェーズに進むために以下を実行:

```
/kiro:spec-design krita-layer-sync
```

または、要件を自動承認して設計フェーズに直接進む:

```
/kiro:spec-design krita-layer-sync -y
```
