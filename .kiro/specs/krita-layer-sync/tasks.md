# 実装計画: Kritaレイヤー同期

## 実装タスク

- [x] 1. メインスレッドディスパッチャーの基盤を構築
- [x] 1.1 MainThreadDispatcherクラスの基本構造を実装
  - タスクキュー管理機能を実装（Queue[tuple[Callable, asyncio.Future]]）
  - スレッドロック機構を実装（threading.Lock）
  - 実行状態フラグを管理（is_running）
  - start()メソッドでbpy.app.timers.registerによるタイマー登録を実装
  - stop()メソッドでタイマー解除とキューのクリーンアップを実装
  - _Requirements: 6.2, 6.7, 6.8_

- [x] 1.2 タスクエンキュー機能を実装
  - enqueue()メソッドを実装してタスクとFutureをキューに追加
  - asyncio.Futureを使用した結果の待機機構を実装
  - キューへのタスク追加をスレッドセーフに処理
  - タスク実行結果をFuture経由でgRPCスレッドに返却
  - _Requirements: 6.1, 6.5_

- [x] 1.3 メインスレッドでのタスク実行機構を実装
  - _process_queue()コールバック関数を実装
  - キューからタスクを取り出してメインスレッドで順次実行
  - タスク実行結果をFuture.set_result()で設定
  - タスク実行時のエラーをFuture.set_exception()でキャッチ
  - 次回のタイマー実行タイミングを返却（0.01秒間隔）
  - _Requirements: 6.4, 6.6_

- [x] 2. アドオンライフサイクルへのディスパッチャー統合
- [x] 2.1 アドオン初期化時のディスパッチャー起動処理を実装
  - register()関数でMainThreadDispatcherインスタンスを生成
  - ディスパッチャーのstart()を呼び出してタイマー登録
  - グローバル変数またはシングルトンパターンでインスタンスを管理
  - _Requirements: 6.7_

- [x] 2.2 アドオン無効化時のクリーンアップ処理を実装
  - unregister()関数でディスパッチャーのstop()を呼び出し
  - 残存タスクのキャンセル処理を実装
  - タイマー登録を確実に解除してリソースリークを防止
  - _Requirements: 6.8_

- [x] 3. gRPCサービスとディスパッチャーの統合
- [x] 3.1 BlenderService.push_structure()でディスパッチャーを使用
  - gRPCリクエスト受信時にディスパッチャーのenqueue()を呼び出し
  - bpy.context、bpy.data、bpy.opsへの直接アクセスを削除
  - レイヤー作成処理をラムダ関数でラップしてタスク化
  - await dispatcher.enqueue()で結果を待機してレスポンスを返却
  - _Requirements: 6.1, 6.3, 6.5_

- [x] 3.2 タスク内でのコンテキストアクセスを実装
  - ラムダ関数内でbpy.contextを安全にアクセス
  - layer_sync.create_layers()をメインスレッドで実行
  - 実行結果（success_count, errors）をタスクの戻り値として返却
  - _Requirements: 6.3, 6.4_

- [x] 4. 画像読み込みとレイヤー作成機能の実装
- [x] 4.1 画像ファイル検証機能を実装
  - _validate_image_path()関数でディレクトリトラバーサル攻撃を検出
  - PNGフォーマットのみを許可する検証ロジックを実装
  - ベースディレクトリ配下のファイルのみアクセス可能にする
  - _Requirements: 1.4, 5.1_

- [x] 4.2 画像読み込みとフォールバック機能を実装
  - _load_or_create_image()関数で画像ファイルからの読み込みを実装
  - ファイルが存在しない場合に1024x1024のRGBA透明画像を生成
  - 既存画像データブロックの再利用機能を実装（bpy.data.images.get()）
  - 画像読み込みと透明画像生成の両方が失敗した場合にLayerSyncErrorを発生
  - _Requirements: 1.4, 1.5, 1.6, 5.1, 5.2, 5.4_

- [x] 4.3 ブレンドモード変換機能を実装
  - _map_blend_mode()関数でKritaブレンドモードからucupaintブレンドモードへの変換
  - サポート対象ブレンドモードのマッピングテーブルを定義
  - サポート外のブレンドモードは"MIX"にフォールバック
  - サポート外ブレンドモード使用時に警告ログを出力
  - _Requirements: 3.2, 3.3_

- [x] 5. レイヤー構造の平坦化と作成処理
- [x] 5.1 レイヤー階層構造の平坦化機能を実装
  - flatten_layers()関数でLayerNode階層構造を平坦化
  - 各階層で順序を反転してLayerリストに変換
  - レイヤーID、名前、タイプ、深度、不透明度、ブレンドモード、可視性を抽出
  - _Requirements: 1.2, 1.3_

- [x] 5.2 Ucupaint有効化チェック機能を実装
  - _check_ucupaint_enabled()関数でUcupaintアドオンの有効化を確認
  - ImportErrorをキャッチしてLayerSyncErrorを発生
  - 警告メッセージをログ出力
  - _Requirements: 2.1, 2.2_

- [x] 5.3 レイヤー作成とプロパティ反映機能を実装
  - create_layers()関数で平坦化されたレイヤーリストからucupaintレイヤーを作成
  - 各レイヤーの処理結果（成功/失敗）を記録
  - _create_paint_layer()と_create_group_layer()を呼び出してレイヤー作成
  - グループレイヤーの深度管理とUcupaintApi.move_layer()による階層構造構築
  - 成功数とエラーリストを返却
  - _Requirements: 2.3, 2.4, 2.5, 2.6, 3.1, 4.2, 4.4_

- [x] 5.4 ペイントレイヤー作成処理を実装
  - _create_paint_layer()関数で画像読み込み、ブレンドモード変換、レイヤー作成を統合
  - レイヤーIDからファイルパスを構築
  - _load_or_create_image()で画像を取得
  - _map_blend_mode()でブレンドモードを変換
  - UcupaintApi.add_layer()でレイヤーを作成し、画像、ブレンドモード、不透明度、可視性を設定
  - _Requirements: 2.5, 3.1, 3.4, 5.2, 5.3, 5.5_

- [x] 5.5 グループレイヤー作成処理を実装
  - _create_group_layer()関数でUcupaintApiを使用してグループレイヤーを作成
  - レイヤー名を設定
  - _Requirements: 2.3, 2.4_

- [x] 6. エラーハンドリングとフィードバック機能
- [x] 6.1 エラー情報の記録と変換機能を実装
  - LayerSyncErrorをキャッチしてErrorInfoオブジェクトを生成
  - エラーコード（IMAGE_LOAD_FAILED, LAYER_CREATE_FAILED, UCUPAINT_DISABLED, MAIN_THREAD_TASK_FAILED等）を設定
  - エラーメッセージをユーザーに分かりやすい形に変換
  - 詳細情報（レイヤー名、ファイルパス等）をdetailsフィールドに含める
  - _Requirements: 1.7, 4.5, 4.6, 6.6_

- [x] 6.2 ログ出力機能を実装
  - 成功時、警告時、エラー時にシステムコンソールにログ出力
  - 処理完了時に成功数と失敗数のサマリーをログ出力
  - ディスパッチャーのタスク実行状況をログ出力
  - _Requirements: 1.7, 3.3, 4.2, 4.3, 4.4_

- [x] 6.3 ステータスバー表示機能の準備
  - 現状はシステムコンソールログ出力のみで対応
  - 将来的なOperator経由ステータスバー表示のための設計コメントを追加
  - _Requirements: 4.1, 4.3, 4.7_

- [ ] 7. 統合テストと動作検証
- [ ] 7.1 MainThreadDispatcherの単体テストを実装
  - タスクエンキューと実行のテスト
  - 複数タスクの順次実行テスト
  - エラー発生時のFuture.set_exception()動作テスト
  - start()/stop()のタイマー登録/解除テスト
  - _Requirements: 6.1-6.8_

- [ ] 7.2 画像読み込み機能の単体テストを実装
  - _load_or_create_image()のファイル存在/不在時の動作確認
  - 透明画像生成のテスト
  - 既存画像データブロック再利用のテスト
  - _validate_image_path()のパス検証テスト
  - _Requirements: 1.4, 1.5, 1.6, 5.1, 5.2, 5.4_

- [ ] 7.3 ブレンドモード変換の単体テストを実装
  - _map_blend_mode()の全ブレンドモードマッピング確認
  - サポート外ブレンドモードのフォールバックテスト
  - _Requirements: 3.2, 3.3_

- [ ] 7.4 レイヤー作成処理の統合テストを実装
  - BlenderService.push_structure()からlayer_syncまでのEnd-to-Endテスト
  - Ucupaint有効/無効時の動作確認
  - 複数レイヤー（グループ含む）の同期処理テスト
  - エラーレスポンスの正確性検証
  - メインスレッドディスパッチャー経由の実行確認
  - _Requirements: 全要件_

- [ ] 7.5 E2Eテストを実施
  - 実際のKritaクライアントからgRPCリクエストを送信
  - Blender UIでucupaintレイヤーを確認
  - ブレンドモード・不透明度・可視性の正確性を目視確認
  - エラー時のシステムコンソール出力を確認
  - メインスレッドとgRPCスレッド間の通信を確認
  - _Requirements: 全要件_

- [ ] 7.6 パフォーマンステストを実施
  - 100レイヤー同時処理時の処理時間測定
  - 4K画像（16MB）読み込み時のメモリ使用量確認
  - 大量レイヤー処理時のBlender UI応答性確認
  - メインスレッドディスパッチャーのオーバーヘッド測定
  - _Requirements: パフォーマンス要件_
