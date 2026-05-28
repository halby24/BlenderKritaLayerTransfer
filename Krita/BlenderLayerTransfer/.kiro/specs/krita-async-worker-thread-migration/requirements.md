# Requirements Document

## Introduction
Krita側の非同期処理アーキテクチャを改善し、専用ワーカースレッドでの実行を原則とすることでコードの保守性と安定性を向上させる。現在のコードベースではasync関数の中にKrita API呼び出しが混在しており、メインスレッド実行が必須な操作とワーカースレッドで実行可能な操作の境界が不明確である。この改善により、asyncスコープの削減、スレッド管理の簡素化、エラーハンドリングの明確化を実現する。

## Requirements

### Requirement 1: Krita API依存操作のメインスレッド実行保証
**Objective:** 開発者として、Krita APIに依存する操作が確実にメインスレッドで実行されることを保証したい。これにより、Kritaの内部APIの制約を守りながら安全にレイヤー操作を行える。

#### Acceptance Criteria
1. WHEN 開発者がKrita APIを呼び出す操作を実装するとき THEN BlenderLayerTransferシステム SHALL その操作をメインスレッドで実行する
2. IF レイヤーの`pixelData()`メソッドが呼ばれるとき THEN BlenderLayerTransferシステム SHALL メインスレッドで実行する
3. IF ドキュメントのメタデータ取得(`get_last_export`, `get_last_import`)が呼ばれるとき THEN BlenderLayerTransferシステム SHALL メインスレッドで実行する
4. IF レイヤーインポート(`import_layer_from_path`)が呼ばれるとき THEN BlenderLayerTransferシステム SHALL メインスレッドで実行する
5. IF ドキュメント取得(`_get_active_document`)が呼ばれるとき THEN BlenderLayerTransferシステム SHALL メインスレッドで実行する

### Requirement 2: 非同期操作の専用ワーカースレッド移譲
**Objective:** 開発者として、I/O処理やCPU集約的な処理をワーカースレッドに移譲したい。ワーカースレッドは独立したasyncioイベントループを持ち、メインスレッドは同期的に結果を待機する。UI操作のブロッキングは許容することでアーキテクチャを簡素化する。

#### Acceptance Criteria
1. WHEN gRPC通信が発生するとき THEN BlenderLayerTransferシステム SHALL 専用ワーカースレッドのasyncioループで実行する
2. WHEN OpenEXRファイルの書き込み処理が発生するとき THEN BlenderLayerTransferシステム SHALL 専用ワーカースレッドで実行する
3. WHEN OpenEXRファイルの読み込み処理が発生するとき THEN BlenderLayerTransferシステム SHALL 専用ワーカースレッドで実行する
4. IF `pixelData()`の結果がbytes形式に変換済みのとき THEN BlenderLayerTransferシステム SHALL その後のエクスポート処理をワーカースレッドで実行する
5. WHEN メインスレッドがワーカースレッドに処理を依頼するとき THEN BlenderLayerTransferシステム SHALL 同期的に結果を待ち、UI操作のブロッキングを許容する

### Requirement 3: asyncスコープの最小化
**Objective:** 開発者として、async関数の範囲を必要最小限に抑えたい。これにより、メインスレッド必須の処理とasync処理の境界を明確にし、デバッグを容易にする。

#### Acceptance Criteria
1. WHEN async関数が定義されるとき THEN BlenderLayerTransferシステム SHALL Krita API呼び出しを含まない
2. WHEN `_save_and_load_images_impl`が呼ばれるとき THEN BlenderLayerTransferシステム SHALL Krita API呼び出しを関数の外部で完了させる
3. IF async関数がKrita APIに依存する必要があるとき THEN BlenderLayerTransferシステム SHALL その依存を明示的なメインスレッド実行フックで処理する

### Requirement 9: 肥大化した関数の責任分離
**Objective:** 開発者として、単一の関数が複数の責任を持つことを避けたい。特に`_save_and_load_images_impl`は本来SaveAllImages RPC呼び出しのための関数だったが、現在は131行に肥大化しており、RPC通信・ファイル収集・差分判定・レイヤー読み込み・メタデータ更新・エラーハンドリングなど複数の責任を持っている。これを機能ごとに分離することで、各処理の目的を明確にし、テストとメンテナンスを容易にする。

#### Acceptance Criteria
1. WHEN SaveAllImages RPC呼び出しが実行されるとき THEN BlenderLayerTransferシステム SHALL RPC通信のみを担当する専用関数で処理する
2. WHEN ファイル収集と差分判定が実行されるとき THEN BlenderLayerTransferシステム SHALL ファイル操作のみを担当する専用関数で処理する
3. WHEN レイヤー読み込みとメタデータ更新が実行されるとき THEN BlenderLayerTransferシステム SHALL レイヤー操作のみを担当する専用関数で処理する
4. WHEN エラーが発生するとき THEN BlenderLayerTransferシステム SHALL エラーハンドリングを専用の層で処理する
5. IF 関数名と実際の処理内容が一致しないとき THEN BlenderLayerTransferシステム SHALL 関数名を実際の責任に合わせて変更する
6. WHEN `action_load_images`が呼ばれるとき THEN BlenderLayerTransferシステム SHALL メインスレッド処理とasync処理を明確に分離されたフローで実行する

### Requirement 4: スレッドプール管理の明確化
**Objective:** 開発者として、並列処理のためのスレッドプール戦略を明確に定義したい。これにより、リソース消費を制御し、予測可能なパフォーマンスを実現する。

#### Acceptance Criteria
1. WHEN システムが起動するとき THEN BlenderLayerTransferシステム SHALL 専用のスレッドプールを初期化する
2. WHEN 複数のレイヤーエクスポートが並列実行されるとき THEN BlenderLayerTransferシステム SHALL スレッドプールの最大同時実行数を制限する
3. IF スレッドプールが飽和状態のとき THEN BlenderLayerTransferシステム SHALL 新しいタスクをキューに追加して待機させる
4. WHEN システムが終了するとき THEN BlenderLayerTransferシステム SHALL スレッドプールを適切にシャットダウンする

### Requirement 5: イベントループの完全分離
**Objective:** 開発者として、メインスレッド(Qt)とワーカースレッドのイベントループを完全に分離したい。qasyncioによるQtイベントループとasyncioの統合は複雑さを増すため、ワーカースレッドで独立したasyncioイベントループを使用する。メインスレッドはasyncを使用せず、ワーカースレッドの完了を同期的に待つことでUI操作のブロッキングを許容する。

#### Acceptance Criteria
1. WHEN ワーカースレッドが起動するとき THEN BlenderLayerTransferシステム SHALL そのスレッド内で独立したasyncioイベントループを作成する
2. WHEN メインスレッドから非同期操作を開始するとき THEN BlenderLayerTransferシステム SHALL ワーカースレッドにタスクを送信し、同期的に結果を待つ
3. WHEN async関数が実行されるとき THEN BlenderLayerTransferシステム SHALL ワーカースレッドのイベントループ内でのみ実行する
4. WHEN メインスレッドがワーカースレッドを待機するとき THEN BlenderLayerTransferシステム SHALL UI操作のブロッキングを許容する
5. IF qasyncioまたはQtイベントループ統合が存在するとき THEN BlenderLayerTransferシステム SHALL それを削除する

### Requirement 6: メインスレッド/ワーカースレッド境界の明確化
**Objective:** 開発者として、どの処理がどのスレッドで実行されるかをコードから明確に判断したい。これにより、スレッドセーフティの問題を早期に発見できる。

#### Acceptance Criteria
1. WHEN メインスレッド実行が必要な関数が定義されるとき THEN BlenderLayerTransferシステム SHALL 関数名またはデコレーターでその要件を明示する
2. WHEN ワーカースレッド実行可能な関数が定義されるとき THEN BlenderLayerTransferシステム SHALL Krita API依存を持たないことを保証する
3. IF 関数がメインスレッドとワーカースレッドの両方で使用されるとき THEN BlenderLayerTransferシステム SHALL その関数を2つに分離する
4. WHEN `export_layer_to_path`のような関数が定義されるとき THEN BlenderLayerTransferシステム SHALL 公開メソッド(Krita API依存)と内部メソッド(Krita API非依存)を明確に分離する

### Requirement 7: エラーハンドリングの責任分離
**Objective:** 開発者として、gRPCエラー処理をフォーマット層と表示層に分離したい。これにより、エラーメッセージの生成ロジックを再利用可能にし、テストを容易にする。

#### Acceptance Criteria
1. WHEN gRPCエラーが発生するとき THEN BlenderLayerTransferシステム SHALL エラー情報をフォーマット専用クラスで処理する
2. WHEN エラーメッセージが生成されるとき THEN BlenderLayerTransferシステム SHALL `request_type`による分岐を使用しない
3. IF タイムアウトエラーが発生するとき THEN BlenderLayerTransferシステム SHALL 操作コンテキストからタイムアウト値を取得する
4. WHEN ユーザーにエラーを表示するとき THEN BlenderLayerTransferシステム SHALL フォーマット済みメッセージをUI層で受け取る

### Requirement 8: 既存機能の動作保証
**Objective:** ユーザーとして、アーキテクチャ改善後も既存の機能が正常に動作し続けることを期待する。リファクタリングは内部実装の変更であり、外部動作に影響を与えない。

#### Acceptance Criteria
1. WHEN Ping操作が実行されるとき THEN BlenderLayerTransferシステム SHALL 改善前と同じ結果を返す
2. WHEN PushStructure操作が実行されるとき THEN BlenderLayerTransferシステム SHALL 改善前と同じレイヤー構造をBlenderに送信する
3. WHEN SaveAndLoadImages操作が実行されるとき THEN BlenderLayerTransferシステム SHALL 改善前と同じ画像データを転送する
4. IF タイムアウト設定が存在するとき THEN BlenderLayerTransferシステム SHALL 改善前と同じタイムアウト動作を維持する
5. WHEN エラーが発生するとき THEN BlenderLayerTransferシステム SHALL 改善前と同等のエラーメッセージをユーザーに表示する
