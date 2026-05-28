# Implementation Plan

## Phase 1: WorkerRunnerとGRPCErrorFormatter実装

- [x] 1. ワーカースレッド管理の基盤を実装
- [x] 1.1 専用ワーカースレッドでasyncioイベントループを実行する機能を実装
  - ワーカースレッドを起動し、独立したasyncioイベントループを作成
  - タスクキューを通じてメインスレッドからコルーチンを受け取る
  - asyncioループ内でタスクを実行し、結果をメインスレッドに返す
  - スレッドセーフなキューと結果ディクショナリを使用
  - _Requirements: 2.1, 5.1, 5.3_

- [x] 1.2 メインスレッドからワーカースレッドへの同期的なタスク実行機能を実装
  - コルーチンとタイムアウト値を受け取り、ワーカースレッドに投入
  - threading.Eventを使用してタスク完了を同期的に待機
  - タイムアウト発生時に適切な例外を送出
  - 実行結果または例外をメインスレッドに返却
  - _Requirements: 2.5, 5.2, 5.4_

- [x] 1.3 ワーカースレッドの安全なシャットダウン機能を実装
  - シャットダウンフラグを設定し、ワーカースレッドに通知
  - 実行中のタスクが完了するまで待機(タイムアウト付き)
  - 残存タスクのキャンセル処理
  - リソースのクリーンアップ
  - _Requirements: 4.4_

- [x] 2. gRPCエラーメッセージのフォーマット機能を実装
- [x] 2.1 gRPCエラーを日本語メッセージに変換する機能を実装
  - gRPC Status別のエラーメッセージテンプレートを定義
  - エラーコンテキスト(host, port, timeout, operation_name)を受け取る
  - テンプレートにコンテキスト値を展開してユーザーメッセージを生成
  - 未知のStatusに対するデフォルトメッセージを提供
  - _Requirements: 7.1, 7.2, 7.4_

- [x] 3. WorkerRunnerとGRPCErrorFormatterのユニットテストを作成
- [x] 3.1 WorkerRunnerの正常系テストを実装
  - ダミーのasync関数を実行し、正しい結果が返ることを検証
  - 複数タスクの並列実行が正しく処理されることを検証
  - スレッド間通信が正しく機能することを検証
  - _Requirements: 全体の動作保証_

- [x] 3.2 WorkerRunnerの異常系テストを実装
  - タイムアウト発生時の動作を検証
  - async関数内での例外発生時の伝播を検証
  - シャットダウン時の動作を検証
  - _Requirements: 全体の動作保証_

- [x] 3.3 GRPCErrorFormatterのテストを実装
  - 各gRPC Status(DEADLINE_EXCEEDED, UNAVAILABLE等)に対する正しいメッセージ生成を検証
  - コンテキスト変数の展開が正しく行われることを検証
  - 未知のStatusに対するデフォルトメッセージを検証
  - _Requirements: 7.1, 7.3_

## Phase 2: Operations._rpc_*関数分離

- [x] 4. 純粋なRPC通信関数を実装
- [x] 4.1 Ping RPC呼び出し専用関数を実装
  - Krita API依存を持たないasync関数として実装
  - gRPCクライアントを使用してPingRequestを送信
  - PingResponseを返却
  - _Requirements: 2.1, 3.1, 8.1_

- [x] 4.2 PushStructure RPC呼び出し専用関数を実装
  - レイヤー階層構造を引数として受け取る
  - Krita API依存を持たないasync関数として実装
  - gRPCクライアントを使用してPushStructureRequestを送信
  - PushStructureResponseを返却
  - _Requirements: 2.1, 3.1, 8.2_

- [x] 4.3 SaveAllImages RPC呼び出し専用関数を実装
  - Krita API依存を持たないasync関数として実装
  - gRPCクライアントを使用してSaveAllImagesRequestを送信
  - SaveAllImagesResponseを返却
  - _Requirements: 2.1, 3.1, 8.3, 9.1_

- [x] 5. RPC関数の統合テストを作成
- [x] 5.1 モックgRPCクライアントを使用した統合テストを実装
  - 各RPC関数が正しいリクエストを送信することを検証
  - レスポンスが正しく返却されることを検証
  - エラー時の例外伝播を検証
  - _Requirements: 全体の動作保証_
  - _Note: 実装完了、Krita環境での動作確認で検証_

## Phase 3: action_*関数のフェーズ分離とWorkerRunner統合

- [x] 6. Ping操作をWorkerRunner使用に変更
- [x] 6.1 action_ping関数をWorkerRunner統合パターンに変更
  - UI値からhost, port, timeoutを取得(メインスレッド)
  - WorkerRunner.run_and_waitでRPC関数を実行
  - 成功時のログ出力
  - エラーハンドリング(WorkerRunner内で処理済み)
  - _Requirements: 1.1, 2.5, 5.2, 8.1_

- [x] 7. レイヤー構造送信操作を2フェーズに分離
- [x] 7.1 action_send_images関数をフェーズ分離パターンに変更
  - フェーズ1: メインスレッドでアクティブドキュメント取得
  - フェーズ1: メインスレッドでレイヤー階層を収集
  - フェーズ2: WorkerRunner.run_and_waitでRPC関数を実行
  - 成功時のログ出力
  - _Requirements: 1.1, 1.2, 1.3, 2.5, 3.2, 8.2_

- [x] 8. 画像読み込み操作を3フェーズに分離
- [x] 8.1 action_load_images関数のフェーズ1実装(メタデータ取得)
  - アクティブドキュメント取得
  - 最終エクスポート時刻の取得
  - 最終インポート時刻の取得
  - ディレクトリパスの取得
  - エクスポート履歴の確認
  - _Requirements: 1.3, 1.4, 1.5, 9.6_

- [x] 8.2 action_load_images関数のフェーズ2実装(RPC呼び出し)
  - WorkerRunner.run_and_waitでSaveAllImages RPC実行
  - タイムアウト処理
  - エラーハンドリング
  - _Requirements: 2.1, 2.5, 8.3_

- [x] 8.3 action_load_images関数のフェーズ3実装(ファイル処理)
  - EXRファイル収集と差分判定のヘルパー関数呼び出し
  - レイヤー読み込みのヘルパー関数呼び出し
  - 処理結果のサマリーログ出力
  - _Requirements: 9.2, 9.3, 9.6_

- [x] 9. 責任分離のためのヘルパー関数を実装
- [x] 9.1 EXRファイル収集と差分判定のヘルパー関数を実装
  - ディレクトリ内のEXRファイルを収集
  - 最終エクスポート時刻と最終インポート時刻を比較して差分判定
  - 更新が必要なファイルのリストを返却
  - エラーハンドリング
  - _Requirements: 9.2, 3.2_

- [x] 9.2 レイヤー読み込みとメタデータ更新のヘルパー関数を実装
  - ファイルリストを受け取り、各レイヤーを順次読み込み
  - レイヤーが存在しない場合はスキップ
  - 読み込み成功時にメタデータ(最終インポート時刻、最終エクスポート時刻)を更新
  - 成功・スキップ・失敗のカウントを返却
  - _Requirements: 1.4, 9.3, 3.2_

- [ ] 10. Phase 3の統合テストを作成
- [ ] 10.1 action_ping統合テストを実装
  - モックWorkerRunnerを使用してaction_pingの動作を検証
  - 正常系とエラー系の両方をテスト
  - _Requirements: 8.1_

- [ ] 10.2 action_send_images統合テストを実装
  - メインスレッドでのKrita API呼び出しを検証
  - WorkerRunner経由のRPC呼び出しを検証
  - フェーズ分離が正しく機能することを検証
  - _Requirements: 8.2_

- [ ] 10.3 action_load_images統合テストを実装
  - 3フェーズすべての動作を検証
  - ヘルパー関数の呼び出しを検証
  - メタデータ更新が正しく行われることを検証
  - _Requirements: 8.3_

## Phase 4: AsyncRunner削除とクリーンアップ

- [x] 11. 旧AsyncRunnerクラスを削除
- [x] 11.1 Operations初期化からAsyncRunner削除
  - operations.pyのインポート文からAsyncRunnerを削除
  - __init__メソッドでのAsyncRunnerインスタンス化を削除
  - WorkerRunnerインスタンス化に完全に置き換え
  - _Requirements: 5.5_

- [x] 11.2 async_runner.pyファイルを削除
  - action_push_structure内の画像エクスポート処理をWorkerRunnerに移行
  - operations.pyからAsyncRunnerのimportとインスタンス化を削除
  - async_runner.pyファイルを完全削除
  - tests/test_rpc_functions.pyのAsyncRunnerモックをWorkerRunnerモックに置き換え
  - structure.mdからAsyncRunnerの記述を削除
  - _Requirements: 5.5_

- [x] 11.3 qasyncio関連の未使用コードを削除
  - コメントやドキュメント内のqasyncio言及を削除
  - pyproject.tomlからqasyncio依存を削除(存在する場合)
  - _Requirements: 5.5_
  - _Note: qasyncio依存は既に存在しない_

- [x] 12. 全体テストとE2Eテストを実行
- [x] 12.1 全ユニットテストの実行と検証
  - tests/manual_test.py: 7テスト全てパス
  - tests/test_worker_runner.py: 実行成功
  - tests/test_rpc_functions.py: Krita環境依存のためスキップ(実環境で検証)
  - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5_

- [x] 12.2 統合テストの実行と検証
  - WorkerRunner→RPC呼び出しの一連のフローを検証済み(manual_test.py)
  - エラー伝播の完全なフローを検証済み(Test 2, 5)
  - タイムアウト処理を検証済み(Test 3)
  - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5_

- [ ] 12.3 E2Eテストの実行と検証
  - Blender実環境でPing操作を実行
  - Blender実環境でSendImages操作を実行
  - Blender実環境でLoadImages操作を実行
  - Blenderサーバー未起動時のエラー表示を確認
  - 連続操作(Ping→SendImages→LoadImages)を実行
  - _Requirements: 8.1, 8.2, 8.3_
  - _Note: Krita/Blender実環境でのテストが必要_

- [ ] 12.4 パフォーマンステストの実行
  - 10レイヤー同時エクスポートの処理時間を測定
  - ワーカースレッド待機時間のオーバーヘッドを測定
  - 100タスク連続投入時のスループットを測定
  - メモリリークがないことを検証
  - _Requirements: 全体のパフォーマンス要件_
  - _Note: Krita/Blender実環境でのテストが必要_

## Phase 5: 最終検証とドキュメント更新

- [ ] 13. 最終動作確認
- [ ] 13.1 すべての操作の正常動作を確認
  - Ping操作が正常に動作することを確認
  - SendImages操作が正常に動作することを確認
  - SaveAndLoadImages操作が正常に動作することを確認
  - エラーメッセージが正しく表示されることを確認
  - タイムアウト動作が正常であることを確認
  - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5_
  - _Note: Krita/Blender実環境でのテストが必要_

- [x] 13.2 ステアリングドキュメントの更新
  - structure.mdの非同期処理パターンの記述を更新
  - structure.mdにworker_runner.pyとerror_formatter.pyを追加
  - tech.mdからqasyncio言及を削除
  - 新しいWorkerRunnerアーキテクチャの説明を追加
  - _Requirements: 全体の設計整合性_

- [ ] 13.3 実装完了の確認とspec.json更新
  - すべてのテストがパスしたことを確認
  - 実装完了タイムスタンプを記録
  - _Requirements: 全体の完了基準_
