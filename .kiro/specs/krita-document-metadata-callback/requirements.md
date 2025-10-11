# Requirements Document

## Introduction

Kritaプラグインは現在、プラグイン初期化時（`BLTExtension.__init__()`）にメタデータを読み込んでいますが、この時点ではドキュメントがまだ開かれていない可能性があります。この機能では、ドキュメントが実際に開かれたタイミングでメタデータを読み込むように変更し、正しいタイミングでの設定復元を実現します。

Kritaプラグインは、接続設定（ホスト・ポート）、保存ディレクトリ、タイムアウト設定をドキュメントのメタデータに保存しています。これらの設定をドキュメント開封時に自動的に復元することで、ユーザーは各ドキュメントごとの設定を再入力する必要がなくなります。

## Requirements

### Requirement 1: ドキュメント開封イベント検知
**Objective:** As a プラグイン開発者, I want ドキュメントが開かれたタイミングを検知する, so that 正しいタイミングでメタデータを読み込める

#### Acceptance Criteria

1. WHEN Kritaアプリケーションでドキュメントが開かれる THEN BLTExtension SHALL ドキュメント開封イベントを検知する
2. WHEN 新規ドキュメントが作成される THEN BLTExtension SHALL 新規作成イベントを検知する
3. WHEN 既存のドキュメントがファイルから読み込まれる THEN BLTExtension SHALL ファイル読み込みイベントを検知する
4. WHERE ドキュメントが既に開かれている状態でKritaを起動した THE BLTExtension SHALL 起動時の既存ドキュメントを検知する

### Requirement 2: メタデータ読み込みタイミングの変更
**Objective:** As a プラグイン開発者, I want プラグイン初期化時ではなくドキュメント開封時にメタデータを読み込む, so that ドキュメントが確実に利用可能な状態でメタデータにアクセスできる

#### Acceptance Criteria

1. WHEN ドキュメント開封イベントが発生する THEN Operations SHALL 該当ドキュメントのメタデータから保存ディレクトリを読み込む
2. WHEN ドキュメント開封イベントが発生する THEN Operations SHALL 該当ドキュメントのメタデータからタイムアウト設定を読み込む
3. IF ドキュメントにメタデータが保存されていない THEN Operations SHALL デフォルト値を使用する
4. WHEN プラグイン初期化時（`BLTExtension.__init__`） THEN BLTExtension SHALL メタデータ読み込み処理を実行しない

### Requirement 3: UI値の自動更新
**Objective:** As a ユーザー, I want ドキュメントを開いたときにUI上の設定値が自動的に復元される, so that 以前の作業設定をそのまま使用できる

#### Acceptance Criteria

1. WHEN ドキュメント開封時にメタデータから保存ディレクトリが読み込まれる THEN Operations SHALL UIの保存ディレクトリフィールドを更新する
2. WHEN ドキュメント開封時にメタデータからタイムアウト設定が読み込まれる THEN Operations SHALL UIのタイムアウト設定フィールドを更新する
3. IF メタデータが存在しない AND ドキュメントにファイルパスが保存されている THEN Operations SHALL ファイルパスから推定したデフォルトディレクトリをUIに設定する
4. WHEN UI値が自動更新される THEN Operations SHALL 成功ログを出力する

### Requirement 4: 既存機能との互換性
**Objective:** As a プラグイン開発者, I want 既存のメタデータ保存・読み込み機能を維持する, so that 現在の設定保存機能が正常に動作し続ける

#### Acceptance Criteria

1. WHEN ユーザーが保存ディレクトリを変更する THEN Operations SHALL 変更された値をドキュメントのメタデータに保存する
2. WHEN ユーザーがタイムアウト設定を変更する THEN Operations SHALL 変更された値をドキュメントのメタデータに保存する
3. WHEN メタデータ読み込みが失敗する THEN Operations SHALL エラーログを出力し、デフォルト値を使用する
4. WHERE 既存の`load_directory_from_metadata`メソッド THE Operations SHALL メソッドの動作を維持する（呼び出しタイミングのみ変更）

### Requirement 5: エラーハンドリング
**Objective:** As a ユーザー, I want メタデータ読み込みが失敗してもプラグインが正常に動作する, so that エラー発生時でも作業を継続できる

#### Acceptance Criteria

1. IF ドキュメント開封イベント検知に失敗する THEN BLTExtension SHALL エラーを記録し、プラグインの動作を継続する
2. IF メタデータ読み込みに失敗する THEN Operations SHALL 警告ログを出力し、デフォルト値を使用する
3. IF Kritaインスタンスが取得できない THEN Operations SHALL 警告ログを出力し、処理をスキップする
4. IF アクティブなドキュメントが存在しない THEN Operations SHALL 警告ログを出力し、処理をスキップする
