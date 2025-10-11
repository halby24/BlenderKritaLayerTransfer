# Requirements Document

## Introduction
本仕様は、Kritaから送信されたレイヤー画像データをBlenderのUcupaintアドオンに統合する機能を定義します。これにより、Kritaで作成した高度な2Dペイントレイヤーを、Ucupaintのレイヤーシステム内で直接活用できるようになり、NPRテクスチャ制作ワークフローの生産性が向上します。

## Requirements

### Requirement 1: マルチレイヤーデータ受信
**Objective:** Blenderアドオン開発者として、Kritaから送信された複数レイヤーのデータを正確に受信したい。これにより、後続の処理でレイヤー情報を活用できる。

#### Acceptance Criteria

1. WHEN Kritaクライアントがレイヤー転送リクエストを送信する THEN Blenderアドオン SHALL gRPC経由で複数レイヤーのリストを受信する
2. WHEN レイヤーリストを受信する THEN Blenderアドオン SHALL 各レイヤーのID、名前、ファイルパス、可視性、不透明度、ブレンドモードのメタデータを抽出する
3. WHILE レイヤーリストを処理する THE Blenderアドオン SHALL 各レイヤーに対して画像読み込み処理を実行する
4. IF レイヤーに画像ファイルパスが含まれる THEN Blenderアドオン SHALL 指定されたパスから画像ファイルを読み込む
5. WHEN 画像ファイル名とレイヤーIDを照合する THEN Blenderアドオン SHALL 画像ファイル名がレイヤーID値と一致することを前提として処理する
6. IF 画像ファイルパスが指定されているが対応するファイルが存在しない THEN Blenderアドオン SHALL 透明な画像を内部生成してレイヤーとして読み込む
7. IF 画像ファイルの読み込みに失敗し、かつ透明画像の生成も不可能である THEN Blenderアドオン SHALL エラーメッセージをログに出力し、該当レイヤーの処理をスキップする

### Requirement 2: Ucupaint統合
**Objective:** NPRアーティストとして、受信した複数レイヤーをUcupaintのレイヤーシステムに反映させたい。これにより、Kritaで作成したレイヤーをBlender内で即座に活用できる。

#### Acceptance Criteria

1. WHEN レイヤーリストの受信が完了する THEN Blenderアドオン SHALL Ucupaintアドオンが有効化されているか確認する
2. IF Ucupaintアドオンが有効でない THEN Blenderアドオン SHALL 警告メッセージを表示し、処理を中断する
3. WHEN Ucupaintアドオンが有効である THEN Blenderアドオン SHALL アクティブオブジェクトに対してucupaint_api経由で各レイヤーを作成または更新する
4. WHILE レイヤーリストを処理する THE Blenderアドオン SHALL 各Kritaレイヤー名をucupaintレイヤー名として使用する
5. WHEN レイヤー画像を設定する THEN Blenderアドオン SHALL 受信した画像データをucupaintレイヤーのテクスチャとして割り当てる
6. IF 同名のucupaintレイヤーが既に存在する THEN Blenderアドオン SHALL 既存レイヤーの画像を上書き更新する

### Requirement 3: レイヤープロパティの反映
**Objective:** NPRアーティストとして、Kritaで設定したレイヤープロパティ(不透明度、ブレンドモード等)をUcupaintに反映させたい。これにより、Kritaでの表現をBlenderで再現できる。

#### Acceptance Criteria

1. WHILE レイヤーリストを処理する THE Blenderアドオン SHALL 各レイヤーの不透明度値をucupaintレイヤーの不透明度に設定する
2. IF Kritaのブレンドモードがucupaintでサポートされている THEN Blenderアドオン SHALL 対応するブレンドモードを設定する
3. IF Kritaのブレンドモードがucupaintでサポートされていない THEN Blenderアドオン SHALL 代替として"Normal"ブレンドモードを使用し、警告ログを出力する
4. WHEN レイヤーの可視性フラグがfalseである THEN Blenderアドオン SHALL ucupaintレイヤーを非表示状態に設定する

### Requirement 4: エラーハンドリングとフィードバック
**Objective:** NPRアーティストとして、複数レイヤー反映処理の結果を明確に把握したい。これにより、問題発生時に適切な対処ができる。

#### Acceptance Criteria

1. WHEN 全レイヤーの反映処理が成功する THEN Blenderアドオン SHALL 成功メッセージとレイヤー数をBlenderのステータスバーに表示する
2. WHILE レイヤーリストを処理する THE Blenderアドオン SHALL 各レイヤーの処理結果(成功/失敗)を記録する
3. WHEN 全レイヤーの処理が完了する THEN Blenderアドオン SHALL 処理結果のサマリー(成功数/失敗数)をBlenderのステータスバーに簡潔に表示する
4. IF 一部のレイヤー処理が失敗する THEN Blenderアドオン SHALL 成功したレイヤーは反映したまま、失敗数をステータスバーに表示し、詳細をシステムコンソールに出力する
5. IF Ucupaintアドオンとの連携中にエラーが発生する THEN Blenderアドオン SHALL エラー内容をキャッチし、ユーザーに分かりやすいメッセージに変換してステータスバーに表示する
6. WHEN 画像ファイルのフォーマットが不正である THEN Blenderアドオン SHALL サポートされているフォーマット(PNG)を案内するエラーメッセージをステータスバーに表示する
7. WHEN ステータスメッセージを表示する THEN Blenderアドオン SHALL 専用のエラーハンドリングUIを作成せず、Blender標準のステータスバー表示機能を使用する

### Requirement 5: 画像データ管理
**Objective:** Blenderアドオン開発者として、複数レイヤーの画像データを適切に管理したい。これにより、ucupaintレイヤー構造を正しく構築できる。

#### Acceptance Criteria

1. WHILE レイヤーリストを処理する THE Blenderアドオン SHALL ファイルパスからBlender Image Objectを作成する
2. WHEN Blender Image Objectを作成する THEN Blenderアドオン SHALL ucupaintのファイルパス直接渡し機能を使用せず、プラグイン内でImage Objectを生成する
3. WHEN Blender Imageに名前を設定する THEN Blenderアドオン SHALL 元のKritaレイヤー名にできるだけ近い名前を付ける
4. IF 同名の画像データブロックが既に存在する THEN Blenderアドオン SHALL 既存データブロックを再利用または更新する
5. WHEN 画像データをucupaintに渡す THEN Blenderアドオン SHALL 作成したBlender Image Objectを直接渡す
6. WHEN ucupaintレイヤー構造の構築が完了する THEN Blenderアドオン SHALL 受信したレイヤーメタデータ(ID、名前等)を破棄する
7. WHERE 逆方向転送が必要な場合 THE Blenderアドオン SHALL Blender Image Objectを上書き保存し、Krita側が保存時のIDをもとに画像を読み込む方式を採用する
8. WHERE 一時ファイルがKrita側で作成されている THE Blenderアドオン SHALL ファイル読み込み後も元ファイルを削除しない(Krita側が管理)

### Requirement 6: メインスレッド処理
**Objective:** Blenderアドオン開発者として、gRPCサーバーから受信した処理をBlenderのメインスレッドで安全に実行したい。これにより、bpy.contextやbpy.dataへのアクセスエラーを回避できる。

#### Acceptance Criteria

1. WHEN gRPCリクエストを受信する THEN Blenderアドオン SHALL リクエスト処理をメインスレッドディスパッチャーに投げる
2. WHEN メインスレッドディスパッチャーを実装する THEN Blenderアドオン SHALL bpy.app.timers.registerを使用してメインスレッドでのコールバック実行を実現する
3. WHILE gRPCサーバースレッドで処理する THE Blenderアドオン SHALL bpy.context、bpy.data、bpy.opsなどのBlender内部データに直接アクセスしない
4. WHEN メインスレッドディスパッチャーがタスクを受け取る THEN Blenderアドオン SHALL キューに積まれたタスクをメインスレッドで順次実行する
5. WHEN タスク実行が完了する THEN Blenderアドオン SHALL 実行結果をgRPCサーバースレッドに返す
6. IF タスク実行中にエラーが発生する THEN Blenderアドオン SHALL エラー情報をキャッチし、gRPCレスポンスとして返却する
7. WHEN ディスパッチャーを初期化する THEN Blenderアドオン SHALL タスクキューとコールバック関数を準備する
8. WHEN アドオンを無効化する THEN Blenderアドオン SHALL ディスパッチャーのタイマーを停止し、リソースをクリーンアップする
