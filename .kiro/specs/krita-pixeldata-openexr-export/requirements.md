# Requirements Document

## Introduction
このfeatureは、Kritaプラグインの画像書き出し処理を改善し、`pixelData()` APIを使用した直接ピクセルデータ取得と、OpenEXR形式での保存を実現する。現在のファイルベースの一時書き出し（PNG）からメモリベースの高品質書き出し（OpenEXR）へ移行することで、処理効率の向上とプロフェッショナル品質のテクスチャワークフローを実現する。

## Requirements

### Requirement 1: pixelData() APIへの移行
**Objective:** Kritaプラグイン開発者として、`pixelData()` APIを使用してメモリベースで画像データを取得し、一時ファイルを介さない効率的な画像転送を実現したい。これにより、ファイルI/Oのオーバーヘッドを削減し、処理速度を向上させる。

#### Acceptance Criteria
1. WHEN レイヤー画像をエクスポートする処理が実行される THEN Kritaプラグイン SHALL `pixelData()` APIを使用してレイヤーのピクセルデータを直接取得する
2. WHEN `pixelData()`でピクセルデータを取得する THEN Kritaプラグイン SHALL `pixelData(0, 0, width, height)`の形式でドキュメントサイズ全体（`doc.width()`, `doc.height()`）を指定して画像を取得する
3. WHEN `pixelData()`からピクセルデータを取得した THEN Kritaプラグイン SHALL 一時PNGファイルへの書き込みプロセスをスキップし、メモリ上でデータを直接処理する
4. WHEN レイヤーのバウンディングボックスが空（isEmpty()がTrue） THEN Kritaプラグイン SHALL 該当レイヤーのエクスポート処理をスキップする

### Requirement 2: OpenEXR形式での画像保存
**Objective:** 3Dアーティストとして、OpenEXR形式で画像を保存し、Kritaドキュメントのビット深度と色空間設定を保持したプロフェッショナル品質のテクスチャ転送を実現したい。これにより、NPRワークフローでの色精度とダイナミックレンジを保持する。

#### Acceptance Criteria
1. WHEN 画像データを保存する処理が実行される THEN Kritaプラグイン SHALL OpenEXR (.exr) 形式でファイルを保存する
2. WHEN OpenEXR形式で保存する THEN Kritaプラグイン SHALL アクティブドキュメントのビット深度設定（8bit/16bit/32bit float）を取得し、その設定に従ってピクセルデータを保存する
3. WHEN OpenEXR形式で保存する THEN Kritaプラグイン SHALL アクティブドキュメントの色空間プロファイルを取得し、保持する
4. WHEN OpenEXR形式で保存する THEN Kritaプラグイン SHALL RGBAチャンネルを全て保存する
5. WHEN OpenEXR形式で保存する THEN Kritaプラグイン SHALL 圧縮を行わず（NO_COMPRESSION）、書き込み速度を優先する

### Requirement 3: 既存API互換性の維持
**Objective:** プラグイン利用者として、新しい書き出し方式の導入後も既存のレイヤー構造送信、インポート、および他の機能が正常に動作することを期待する。これにより、機能追加による影響範囲を最小化する。

#### Acceptance Criteria
1. WHEN 新しい書き出し処理が実装される THEN Kritaプラグイン SHALL `export_layer_to_path()` メソッドのシグネチャを変更しない
2. WHEN レイヤー構造送信処理（`action_push_structure()`）が実行される THEN Kritaプラグイン SHALL 新しい書き出し処理を使用してレイヤー画像をエクスポートする
3. WHEN レイヤーインポート処理（`import_layer_from_path()`）が実行される THEN Kritaプラグイン SHALL OpenEXR形式の画像ファイルを読み込むことができる
4. WHEN エクスポート処理でエラーが発生した THEN Kritaプラグイン SHALL エラーログを出力し、該当レイヤーの処理を失敗として扱う

### Requirement 4: エクスポートディレクトリの管理
**Objective:** プラグイン利用者として、エクスポートされたOpenEXRファイルが指定されたディレクトリに適切に保存されることを期待する。これにより、従来のPNG形式と同じファイル管理パターンを維持する。

#### Acceptance Criteria
1. WHEN レイヤーをエクスポートする THEN Kritaプラグイン SHALL ファイル名を `{layer_id}.exr` 形式で生成する
2. WHEN エクスポート先ディレクトリが存在しない THEN Kritaプラグイン SHALL ディレクトリを自動的に作成する
3. WHEN 同名のファイルが既に存在する THEN Kritaプラグイン SHALL 既存ファイルを削除してから新しいファイルを保存する
4. WHERE エクスポート処理が完了した THE Kritaプラグイン SHALL ファイルサイズとパスをログに出力する

### Requirement 5: OpenEXR読み込みサポート（Krita）
**Objective:** プラグイン利用者として、BlenderからエクスポートされたOpenEXR形式の画像をKritaレイヤーにインポートできることを期待する。これにより、双方向のテクスチャ転送をOpenEXR形式で統一する。

#### Acceptance Criteria
1. WHEN OpenEXR形式の画像をインポートする THEN Kritaプラグイン SHALL `openDocument()` または適切なAPIを使用してOpenEXRファイルを読み込む
2. WHEN OpenEXRファイルから画像を読み込む THEN Kritaプラグイン SHALL アクティブドキュメントのビット深度設定に合わせてピクセルデータをKritaレイヤーに変換する
3. WHEN OpenEXRファイルからピクセルデータを取得した THEN Kritaプラグイン SHALL `setPixelData()` を使用してターゲットレイヤーに適用する
4. IF OpenEXRファイルの読み込みに失敗した THEN Kritaプラグイン SHALL エラーメッセージをログに出力し、処理を中断する

### Requirement 6: OpenEXR読み込みサポート（Blender）
**Objective:** Blenderアドオン開発者として、Kritaからエクスポートされた.exr形式の画像ファイルをucupaintレイヤーに読み込めることを期待する。これにより、OpenEXR形式での統一されたワークフローを実現する。

#### Acceptance Criteria
1. WHEN レイヤー画像を読み込む処理が実行される THEN Blenderアドオン SHALL `.png`と`.exr`の両方の拡張子を許容する
2. WHEN `.exr`ファイルが存在する THEN Blenderアドオン SHALL `bpy.data.images.load()`でOpenEXRファイルを読み込む
3. WHEN ファイルパス検証を実行する THEN Blenderアドオン SHALL `.exr`拡張子をサポート対象に含める
4. WHEN `.exr`ファイルの読み込みに失敗した THEN Blenderアドオン SHALL エラーログを出力し、透明画像生成にフォールバックする
