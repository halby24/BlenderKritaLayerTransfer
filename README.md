# Blender Layer Transfer

> ⚠️ **実験的プロジェクト (Experimental)**: このプラグインは現在開発中であり、予期しない動作やバグが含まれる可能性があります。プロダクション環境での使用には注意してください。重要な作業を行う前には必ずバックアップを取ることをお勧めします。

BlenderとPainter間でレイヤーを双方向転送するアドオン/プラグインです。XMLRPCを使用してBlenderとPainterをリアルタイムで連携させ、レイヤー画像の転送や管理を行います。

## 機能

- **双方向レイヤー転送**: BlenderとPainter間でレイヤー画像をEXR形式で転送
- **レイヤー階層構造の転送**: グループレイヤーを含む階層構造を維持してを転送可能
- **レイヤーメタ情報の転送**: ブレンドモード、表示表示、不透明度などのメタ情報を転送可能
- **画像の更新**: 既存画像の上書き更新対応

## 必要環境

### Blender側
- Blender 4.5.0以降
- Python 3.11以降（Blender内蔵）

### Krita側
- Krita 5.0以降
- PyQt5（Krita内蔵）
- Python 3.10（Krita内蔵）

## インストール

### Blenderアドオン

1. `Blender`フォルダ全体をZIPファイルに圧縮
2. Blender > Edit > Preferences > Add-ons
3. Install... > 作成したZIPファイルを選択
4. 「Blender Layer Transfer」を有効化

### Kritaプラグイン

1. `Krita/BlenderKritaLayerTransfer`フォルダをKritaのプラグインディレクトリにコピー
   - Windows: `%APPDATA%\krita\pykrita\`
   - macOS: `~/Library/Application Support/Krita/pykrita/`
   - Linux: `~/.local/share/krita/pykrita/`
2. `Krita/BlenderKritaLayerTransfer.desktop`ファイルも同じディレクトリにコピー
3. Krita > Settings > Configure Krita > Python Plugin Manager
4. 「Blender Layer Transfer」を有効化
5. Kritaを再起動

## 使い方

### 基本的なワークフロー

1. **Blenderでサーバーを起動**
   - 3D Viewport > サイドバー(N) > Layer Transfer タブ
   - 「Server Connection」セクションで Host と Port を確認（デフォルト: localhost:9001）
   - 「Start Server」ボタンをクリック
   - ステータスが「Status: Running」に変わることを確認

2. **Kritaで接続**
   - Windows > Dockers > Blender Layer Transfer を開く
   - 「接続設定」で以下を入力
     - ホスト: localhost
     - ポート: 50051（Blenderのポート設定と合わせる）
   - 「接続確認」ボタンで接続確認

3. **画像保存ディレクトリの設定**
   - Krita側で「フォルダ設定」の画像ディレクトリを指定（一時ファイル保存用）

4. **レイヤー転送**
   - Krita側「レイヤー送受信」セクションで操作
   - 送信したいレイヤー構造を含むグループレイヤーを選択
   - 「Blenderにレイヤー構造を送信」: Kritaのレイヤーをメタデータ付きでBlenderに送信
   - 「Blenderから画像を読み込み」: Blenderで編集した画像をKritaに読み込み

### 詳細機能

#### サーバー管理（Blender側）
- サーバーの起動/停止をUIから操作
- リアルタイムステータス表示
- ホストとポート番号の設定が可能

#### 画像ディレクトリ設定（Krita側）
- 転送ファイルの一時保存先を指定
- フォルダ選択ダイアログで直感的に設定可能

#### タイムアウト設定（Krita側）
- 接続確認タイムアウト: レスポンス待機時間
- レイヤー送信タイムアウト: 大きなレイヤー構造の転送時間調整

#### ログ表示（Krita側）
- 操作結果とエラーメッセージのリアルタイム表示
- ログクリア機能でスッキリ管理

## 技術仕様

### 通信プロトコル
- gRPC
- IPv6デュアルスタック対応
- デフォルトポート: 50051

### 画像形式
- 転送形式: EXR 16bit float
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
- 一部のブレンドモードは正確に反映されない可能性があります

### 今後の改善予定
- パフォーマンスの最適化
- より多くのレイヤータイプのサポート
- バッチ処理機能の追加
- 自動同期モード

## トラブルシューティング

### 接続できない場合
1. Blenderでサーバーが起動しているか確認（Layer Transferタブで「Status: Running」）
2. ファイアウォールがポート設定の番号をブロックしていないか確認
3. Krita側で「接続確認」ボタンを試す
4. localhostの代わりに127.0.0.1を試す

### レイヤーが送受信されない
1. Blenderでサーバーが起動しているか確認
2. Krita側で「接続確認」で接続状態を確認
3. タイムアウト設定を増やしてみる

### タイムアウトエラーが出る
1. Krita側の「レイヤー送信タイムアウト (秒)」を増加させる
2. ネットワーク遅延がないか確認
3. ファイアウォールの設定を確認

### 画像保存ディレクトリ関連エラー
1. Krita側で指定したディレクトリが存在し、書き込み権限があるか確認
2. パスに日本語が含まれる場合は別のパスを試す

## 開発情報

### プロジェクト構造
```
BlenderLayerTransfer/
├── Blender/                       # Blenderアドオン
│   ├── __init__.py               # メインエントリーポイント
│   ├── blender_manifest.toml     # アドオンマニフェスト
│   ├── ui_panels.py              # UIパネル定義
│   ├── rpc_server.py             # gRPCサーバー実装
│   ├── rpc_service.py            # gRPCサービス定義
│   ├── operators.py              # Blenderオペレーター
│   ├── properties.py             # プロパティ定義
│   ├── layer_sync.py             # レイヤー同期処理
│   ├── ucupaint_api.py           # UCUPaint連携API
│   ├── error_handler.py          # エラーハンドリング
│   ├── main_thread_dispatcher.py # メインスレッドディスパッチャー
│   ├── gen/                      # gRPC生成コード
│   └── tests/                    # テストファイル
├── Krita/
│   ├── BlenderLayerTransfer/
│   │   ├── __init__.py           # メインエントリーポイント
│   │   ├── krita_adapter/        # Krita統合レイヤー
│   │   │   ├── ui.py             # UIドッカーウィジェット
│   │   │   ├── action.py         # ユーザーアクション処理
│   │   │   ├── view_model.py     # ビューモデル（UI状態管理）
│   │   │   ├── layer.py          # レイヤー操作
│   │   │   ├── doc.py            # ドキュメント操作
│   │   │   ├── model.py          # データモデル
│   │   │   └── constants.py      # 定数定義
│   │   ├── integration_services/ # gRPC通信層
│   │   │   ├── rpc_client.py     # gRPCクライアント
│   │   │   ├── image_io.py       # 画像入出力
│   │   │   ├── fs.py             # ファイルシステム操作
│   │   │   ├── worker_runner.py  # ワーカースレッド管理
│   │   │   └── error_formatter.py# エラーフォーマッター
│   │   ├── gen/                  # gRPC生成コード
│   │   ├── tests/                # テストファイル
│   │   └── __init__.py
│   ├── BlenderLayerTransfer.desktop # プラグイン設定
│   └── README.md
├── API/
│   ├── *.proto                   # gRPC定義ファイル
│   └── generate_stubs.py         # スタブ生成スクリプト
├── tests/                        # 統合テスト
└── README.md
```

### ライセンス

GNU General Public License v3.0 or later

## 作者

HALBY

## 貢献

Issues、Pull Requestsは歓迎します。バグ報告や機能提案はGitHubのIssuesページまでお願いします。
