# Blender Layer Transfer

> ⚠️ **実験的プロジェクト (Experimental)**: このプラグインは現在開発中であり、予期しない動作やバグが含まれる可能性があります。プロダクション環境での使用には注意してください。重要な作業を行う前には必ずバックアップを取ることをお勧めします。

BlenderとPainter間でレイヤーを双方向転送するアドオン/プラグインです。XMLRPCを使用してBlenderとPainterをリアルタイムで連携させ、レイヤー画像の転送や管理を行います。

## 機能

- **双方向レイヤー転送**: BlenderとPainter間でレイヤー画像をPNG形式で転送
- **レイヤー管理**: Painterのレイヤー一覧取得、表示/非表示切り替え、不透明度調整
- **リアルタイム同期**: XMLRPCサーバーによる即座の通信
- **画像の更新**: 既存画像の上書き更新対応
- **レイヤー階層表示**: グループレイヤーを含む階層構造の表示

## 必要環境

### Blender側
- Blender 4.5.0以降
- Python 3.11以降（Blender内蔵）

### Krita側
- Krita 5.0以降
- PyQt5（Krita内蔵）
- Python 3.x（Krita内蔵）

## インストール

### Blenderアドオン

1. `Blender`フォルダ全体をZIPファイルに圧縮
2. Blender > Edit > Preferences > Add-ons
3. Install... > 作成したZIPファイルを選択
4. 「Blender Krita Layer Transfer」を有効化

### Kritaプラグイン

1. `Krita/BlenderKritaLayerTransfer`フォルダをKritaのプラグインディレクトリにコピー
   - Windows: `%APPDATA%\krita\pykrita\`
   - macOS: `~/Library/Application Support/Krita/pykrita/`
   - Linux: `~/.local/share/krita/pykrita/`
2. `Krita/BlenderKritaLayerTransfer.desktop`ファイルも同じディレクトリにコピー
3. Krita > Settings > Configure Krita > Python Plugin Manager
4. 「Blender Krita Layer Transfer」を有効化
5. Kritaを再起動

## 使い方

### 基本的なワークフロー

1. **Kritaでサーバーを起動**
   - Settings > Dockers > Blender Krita Layer Transfer を開く
   - 「サーバー起動」ボタンをクリック
   - デフォルトポート: 9001

2. **Blenderで接続**
   - 3D Viewport > サイドバー(N) > Krita Transfer タブ
   - Host: localhost, Port: 9001 を設定
   - 「Test Connection」で接続確認

3. **画像保存ディレクトリの設定**
   - Blender側で「Export Directory」を設定（一時ファイル保存用）

4. **レイヤー転送**
   - 「Load Layers from Krita」でレイヤー一覧を取得
   - レイヤーを選択
   - 「Krita → Blender」: Kritaのレイヤーを画像としてBlenderにインポート
   - 「Blender → Krita」: Blenderで編集した画像をKritaのレイヤーに反映

### 詳細機能

#### レイヤー操作
- レイヤーの表示/非表示切り替え
- 不透明度の調整
- レイヤー情報の表示（サイズ、タイプ、ID等）

#### 画像プレビュー
- 「Preview Image」でTexture Paintワークスペースに自動切り替え
- Image Editorで選択したレイヤーの画像を表示

#### デバッグモード
- Blender > Preferences > Add-ons > Blender Krita Layer Transfer
- 「Debug Mode」を有効化で詳細な接続情報を表示

## 技術仕様

### 通信プロトコル
- XMLRPC over HTTP
- IPv6デュアルスタック対応
- デフォルトポート: 9001

### 画像形式
- 転送形式: PNG（アルファチャンネル対応）
- アルファモード: Straight Alpha

### API機能

#### 基本メソッド
- `ping()`: 接続確認
- `get_server_info()`: サーバー情報取得

#### レイヤー操作
- `get_layers()`: 全レイヤー情報取得
- `get_layer_info(layer_id)`: 特定レイヤーの詳細情報
- `set_layer_visible(layer_id, visible)`: 表示/非表示設定
- `set_layer_opacity(layer_id, opacity)`: 不透明度設定
- `create_layer(name, type)`: 新規レイヤー作成
- `delete_layer(layer_id)`: レイヤー削除
- `rename_layer(layer_id, new_name)`: レイヤー名変更

#### 画像転送
- `get_layer_image(layer_id)`: レイヤー画像取得
- `export_layer_to_path(layer_id, path)`: 指定パスへエクスポート
- `set_layer_image(layer_id, path)`: レイヤーに画像設定

#### ドキュメント操作
- `get_document_info()`: ドキュメント情報取得
- `save_document(path)`: ドキュメント保存
- `export_document(path, format)`: ドキュメントエクスポート

## 既知の問題と制限事項

### 現在の制限
- 大きな画像（4K以上）の転送は時間がかかる場合があります
- グループレイヤーの内容は直接編集できません
- 一部のブレンドモードは正確に反映されない可能性があります
- 同時に複数のKritaドキュメントを開いている場合、アクティブなドキュメントのみが操作対象となります

### 今後の改善予定
- パフォーマンスの最適化
- より多くのレイヤータイプのサポート
- バッチ処理機能の追加
- 自動同期モード

## トラブルシューティング

### 接続できない場合
1. Kritaでサーバーが起動しているか確認
2. ファイアウォールがポート9001をブロックしていないか確認
3. localhostの代わりに127.0.0.1を試す

### レイヤーが表示されない
1. Kritaでドキュメントが開いているか確認
2. 「Load Layers from Krita」を再実行

### 画像が更新されない
1. Blenderで画像をリロード（Image > Reload）
2. 画像保存ディレクトリの権限を確認

## 開発情報

### プロジェクト構造
```
BlenderKritaLayerTransfer/
├── Blender/                    # Blenderアドオン
│   ├── __init__.py            # メインエントリーポイント
│   ├── blender_manifest.toml  # アドオンマニフェスト
│   ├── krita_xmlrpc_client.py # XMLRPCクライアント
│   ├── layer_operators.py     # レイヤー操作オペレーター
│   └── ui_panels.py           # UIパネル定義
├── Krita/                      # Kritaプラグイン
│   ├── BlenderKritaLayerTransfer/
│   │   ├── __init__.py
│   │   ├── blender_krita_layer_transfer.py  # メインプラグイン
│   │   └── krita_layer_manager.py           # レイヤー管理
│   └── BlenderKritaLayerTransfer.desktop    # プラグイン設定
└── README.md
```

### ライセンス

GNU General Public License v3.0 or later

## 作者

HALBY

## 貢献

Issues、Pull Requestsは歓迎します。バグ報告や機能提案はGitHubのIssuesページまでお願いします。
