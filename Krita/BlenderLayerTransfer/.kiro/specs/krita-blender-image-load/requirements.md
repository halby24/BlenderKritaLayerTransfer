# Requirements Document

## Introduction
Kritaプラグインに、Blenderで編集・保存された画像をKritaに読み込む機能を実装します。この機能により、BlenderのucupaintアドオンでテクスチャペイントしたレイヤーをKritaに反映し、双方向のテクスチャ編集ワークフローを実現します。

gRPCの`SaveAllImages` RPCでBlenderに画像保存を指示し、ファイルシステムの更新時刻ベースの差分判定により変更されたレイヤーのみをKritaに読み込みます。

## Requirements

### Requirement 1: 画像読み込みUI操作
**Objective:** Kritaユーザーとして、UIから「Blenderから画像を読み込み」操作を実行したい。これにより、Blenderで編集した最新の画像をKritaに反映できる。

#### Acceptance Criteria
1. WHEN ユーザーがDockerウィジェットの「Blenderから画像を読み込み」ボタンをクリックする THEN KritaプラグインはBlenderへのRPC接続を開始しなければならない
2. IF 画像ディレクトリが設定されていない THEN Kritaプラグインはエラーログとして「保存先ディレクトリが指定されていません」を表示しなければならない
3. WHEN ユーザーが画像読み込み操作を開始する THEN Kritaプラグインはログに「Blenderから画像を読み込み中...」、接続先ホスト/ポート、読み込み元ディレクトリを表示しなければならない

### Requirement 2: SaveAllImages RPC呼び出し
**Objective:** Kritaプラグイン開発者として、`SaveAllImages` RPCを通じてBlenderに画像保存を指示したい。これにより、Blenderで編集されたレイヤーをファイルシステムに保存できる。

#### Acceptance Criteria
1. WHEN Kritaプラグインが`SaveAllImages` RPCリクエストを送信する THEN BlenderサービスはすべてのucupaintレイヤーをOpenEXR形式で指定ディレクトリに上書き保存しなければならない
2. WHEN BlenderサービスがSaveAllImages処理を完了する THEN レスポンスに成功フラグ（`success: true`）を返さなければならない
3. IF BlenderサービスがSaveAllImages実行中にエラーが発生した THEN gRPC標準エラーステータス（`INTERNAL`, `FAILED_PRECONDITION`, `NOT_FOUND`など）をKritaに返さなければならない
4. WHEN Kritaプラグインが`SaveAllImages`を呼び出す THEN 設定されたタイムアウト値（デフォルト10秒）を適用しなければならない
5. IF RPCがタイムアウトする THEN Kritaプラグインは「処理がタイムアウトしました（XX秒超過）」をエラーログに出力しなければならない

### Requirement 3: ファイルシステム差分判定
**Objective:** Kritaユーザーとして、変更されていないレイヤーを無駄に読み込みたくない。これにより、大量のレイヤーがある場合でも高速に同期できる。

#### Acceptance Criteria
1. WHEN KritaがPushStructure操作でレイヤーをエクスポートする THEN 各レイヤーファイルの更新時刻を`os.path.getmtime()`で取得し、ドキュメントメタデータ`blt_last_export`に保存しなければならない
2. WHEN Kritaがドキュメントを開封する THEN `blt_last_export`メタデータからレイヤーごとの最終エクスポート時刻を読み込まなければならない
3. WHEN SaveAllImages RPCが成功する THEN Kritaプラグインは画像ディレクトリ内の`.exr`ファイルを収集しなければならない
4. WHEN `.exr`ファイルを収集する THEN 各ファイルのファイル名からレイヤーIDを抽出し、`os.path.getmtime()`で更新時刻を取得しなければならない
5. IF ファイル更新時刻がメタデータ`last_export[layer_id]`より新しい THEN Kritaプラグインはそのレイヤーを「更新あり」と判定しなければならない
6. IF ファイル更新時刻がメタデータ`last_export[layer_id]`と同じまたは古い THEN Kritaプラグインはそのレイヤーを「スキップ」と判定しログに出力しなければならない
7. IF 抽出されたレイヤーIDに対応するレイヤーがKritaドキュメントに存在しない THEN そのファイルを「スキップ」と判定しなければならない
8. WHEN Kritaがレイヤーの読み込みに成功する THEN そのレイヤーの読み込み時刻をメタデータ`blt_last_import`に記録しなければならない

### Requirement 4: OpenEXR画像ファイル読み込み
**Objective:** Kritaプラグイン開発者として、OpenEXR形式の画像ファイルをKritaレイヤーに正しく適用したい。これにより、高精度な画像データを保持しながらレイヤー同期できる。

#### Acceptance Criteria
1. WHEN Kritaが更新ありと判定されたレイヤーを読み込む THEN `LayerManager.import_layer_from_path(layer_id, image_path)`を呼び出さなければならない
2. IF 指定された`layer_id`のレイヤーがKritaドキュメントに存在しない THEN エラーログ「Layer not found for ID: {layer_id}」を出力し、読み込みを失敗としなければならない
3. IF OpenEXRファイルが存在しない THEN エラーログ「Image file not found: {image_path}」を出力し、読み込みを失敗としなければならない
4. WHEN OpenEXRファイルが正常に読み込まれる THEN ピクセルデータをKritaのカラー深度とカラープロファイルに変換しなければならない
5. WHEN ピクセルデータがレイヤーに適用される THEN `layer.setPixelData()`を使用してレイヤー画像を更新しなければならない
6. WHEN レイヤー画像が更新される THEN `doc.refreshProjection()`と`view_refresh`アクションでKritaビューポートを更新しなければならない

### Requirement 5: 画像読み込み結果の集計とログ出力
**Objective:** Kritaユーザーとして、画像読み込み操作の結果を確認したい。これにより、どのレイヤーが更新され、どのレイヤーがスキップされたかを把握できる。

#### Acceptance Criteria
1. WHEN Kritaが複数レイヤーの読み込みを処理する THEN 各レイヤーの処理結果（成功/スキップ/失敗）をログに出力しなければならない
2. WHEN 全レイヤーの読み込み処理が完了する THEN 「画像読み込み完了: 成功 X個, スキップ Y個, 失敗 Z個」というサマリーログを出力しなければならない
3. IF レイヤーの読み込みに成功する THEN 「  読み込み成功: {layer_name}」を`INFO`レベルでログ出力しなければならない
4. IF レイヤーがスキップされる THEN 「  スキップ: {layer_name} (変更なし)」を`INFO`レベルでログ出力しなければならない
5. IF レイヤーの読み込みに失敗する THEN 「  読み込み失敗: {layer_name} - {error_message}」を`ERROR`レベルでログ出力しなければならない

### Requirement 6: タイムアウト設定とエラーハンドリング
**Objective:** Kritaユーザーとして、画像読み込み操作のタイムアウトを設定したい。これにより、大量のレイヤーを読み込む際に適切なタイムアウト値を指定できる。

#### Acceptance Criteria
1. WHEN Kritaプラグインが初期化される THEN `Operations.DEFAULT_TIMEOUTS`に`save_all_images`のデフォルトタイムアウト値（10秒）を追加しなければならない
2. WHEN ユーザーがUIでタイムアウト値を変更する THEN 新しいタイムアウト値をドキュメントメタデータ`blt_timeout_settings`に保存しなければならない
3. WHEN Kritaがドキュメントを開封する THEN メタデータからタイムアウト設定を読み込み、UI SpinBoxに反映しなければならない
4. IF SaveAllImages RPCが接続エラーで失敗する THEN 「画像読み込み失敗: Blenderサーバーに接続できません ({host}:{port})」をエラーログに出力しなければならない
5. IF SaveAllImages RPCがタイムアウトする THEN 「画像読み込み失敗: 処理がタイムアウトしました（{timeout}秒超過）」をエラーログに出力しなければならない
6. IF Blenderがucupaintアドオン無効エラーを返す THEN 「Ucupaintアドオンが有効化されていません」をエラーログに出力しなければならない
