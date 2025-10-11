# 実装タスク

## 1. Protocol Buffersスキーマの変更

- [x] 1. Protocol Buffersスキーマからカスタムエラー定義を削除する
- [x] 1.1 ErrorInfo message定義を削除
  - layer_types.protoからErrorInfo messageブロック全体を削除
  - ErrorInfoの3つのフィールド（code, message, details）を含む定義を完全に削除
  - _Requirements: 1.1_

- [x] 1.2 レスポンスメッセージからerrorsフィールドを削除
  - blender.protoのPushStructureResponseから`repeated ErrorInfo errors`フィールドを削除
  - blender.protoのSaveAllImagesResponseから`repeated ErrorInfo errors`フィールドを削除
  - 両レスポンスは`bool success`フィールドのみを保持
  - _Requirements: 1.2, 1.3, 4.1, 4.2_

- [x] 1.3 Protocol Buffersスタブを再生成
  - `uv run python API/generate_stubs.py`を実行してスタブを再生成
  - 生成されたコードにErrorInfoクラスが含まれないことを確認
  - インポートエラーが発生しないことを確認
  - _Requirements: 1.4_

## 2. Blender側のエラーハンドリング改修

- [x] 2. BlenderサービスレイヤーでgRPC標準エラー機構を使用する
- [x] 2.1 レイヤー同期ロジックをリファクタリング
  - layer_sync.pyからErrorInfoのインポートを削除
  - create_layers()関数の戻り値型を`tuple[int, list[ErrorInfo]]`から`None`に変更
  - エラー発生時にErrorInfoインスタンスを生成する代わりに、即座に例外をraise
  - 最初のエラーで処理を中断し、部分成功状態を許容しない
  - エラーログを出力してから例外をraise
  - 成功カウント変数（success_count）を削除
  - _Requirements: 2.1, 2.2, 5.1, 5.2, 6.3_

- [x] 2.2 gRPCサービスメソッドを簡略化
  - rpc_service.pyのpush_structure()メソッドからsuccess_count変数を削除
  - layer_sync.create_layers()の戻り値を受け取らないように変更
  - レスポンス生成時にerrorsフィールドの代入を削除
  - PushStructureResponseは`success=True`のみを返す
  - エラー時は@handle_grpc_errorsデコレータが自動的にGRPCErrorに変換
  - save_all_images()メソッドも同様にerrorsフィールド処理を削除
  - _Requirements: 2.1-2.6, 4.3, 4.4, 5.1, 5.2_

## 3. Krita側のエラーハンドリング改修

- [x] 3. Kritaクライアントでレスポンス処理を簡略化する
- [x] 3.1 レスポンス処理コードからErrorInfo処理を削除
  - operations.pyからErrorInfoのインポートを削除
  - handle_success()コールバックのシグネチャを`Tuple[bool, List[ErrorInfo]]`から`bool`に変更
  - handle_success()内のerrorsフィールド処理ロジックを削除（forループとエラーログ出力）
  - successフラグのみを処理するようにシンプル化
  - _Requirements: 3.7, 4.3, 5.3, 5.4_

- [x] 3.2 GRPCErrorハンドリングが正しく機能することを確認
  - operations.pyの_run_async()メソッドで既存のGRPCErrorキャッチロジックを確認
  - 各Status Code（FAILED_PRECONDITION, INVALID_ARGUMENT, NOT_FOUND, DEADLINE_EXCEEDED, UNAVAILABLE, INTERNAL）に対するエラーメッセージ表示が実装されていることを確認
  - GRPCError.messageが適切にログ表示に含まれることを確認
  - 変更不要の場合はこのタスクを完了としてマーク
  - _Requirements: 3.1-3.7, 5.5, 5.6, 6.6_

## 4. テストの実装と既存機能の動作確認

- [ ] 4. 改修後の動作を検証するテストを実装する
- [ ] 4.1 Blender側の単体テストを更新
  - test_layer_sync.pyでcreate_layers()の戻り値型変更に対応
  - 全レイヤー作成成功時にNoneが返ることをテスト
  - エラー時に即座に例外がraiseされることをテスト
  - 部分成功状態が発生しないことをテスト
  - _Requirements: 6.2, 6.3_

- [ ] 4.2 Krita側の単体テストを更新
  - test_operations.pyでhandle_success()のシグネチャ変更に対応
  - successフラグのみを処理することをテスト
  - GRPCError例外ハンドリングが正しく動作することをテスト
  - _Requirements: 6.1, 6.6_

- [ ] 4.3 統合テストを実行して動作確認
  - Ping正常系: 接続確認とタイムスタンプ取得が成功することを確認
  - PushStructure正常系: 全レイヤーがBlenderに作成されsuccess=trueが返ることを確認
  - PushStructure異常系（Ucupaint無効）: FAILED_PRECONDITIONエラーが伝播し、レイヤーが1つも作成されないことを確認
  - PushStructure異常系（無効なパス）: INVALID_ARGUMENTエラーが伝播し、処理が即座に中断されることを確認
  - PushStructure異常系（ファイル不在）: NOT_FOUNDエラーが伝播し、エラー発生レイヤー以降が処理されないことを確認
  - _Requirements: 6.1-6.5_

- [ ] 4.4 E2Eテストで実際のUIを通じた動作確認
  - Kritaでレイヤー作成 → PushStructure → Blenderで全レイヤーが正しく作成されることを確認
  - Ucupaint無効状態でPushStructure → Krita UIに適切なエラーメッセージが表示されることを確認
  - Blenderサーバー停止状態でPing → Krita UIに接続失敗メッセージが表示されることを確認
  - _Requirements: 6.6_
