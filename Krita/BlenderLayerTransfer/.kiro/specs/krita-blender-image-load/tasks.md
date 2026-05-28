# 実装計画

- [x] 1. タイムアウト設定の追加
  - DEFAULT_TIMEOUTSにsave_all_imagesのデフォルト値（10秒）を追加
  - _Requirements: 6.1_

- [x] 2. メタデータ管理機能の実装
- [x] 2.1 エクスポート時刻メタデータの読み書き
  - ドキュメントメタデータからblt_last_exportを読み込む機能
  - レイヤーID→ファイル更新時刻のマッピングをJSON形式で保存する機能
  - 空辞書をデフォルト値として返す安全な読み込み処理
  - _Requirements: 3.1, 3.2_

- [x] 2.2 読み込み時刻メタデータの記録
  - レイヤーごとの読み込み時刻をblt_last_importメタデータに保存する機能
  - エポック秒形式でタイムスタンプを記録
  - _Requirements: 3.8_

- [x] 3. ファイル収集と差分判定の実装
- [x] 3.1 OpenEXRファイル収集機能
  - 指定ディレクトリ内の.exrファイルをすべて収集
  - ファイル名からレイヤーIDを抽出（拡張子を除去）
  - 各ファイルの更新時刻をos.path.getmtime()で取得
  - レイヤーID、ファイルパス、更新時刻のタプルリストを返す
  - _Requirements: 3.3, 3.4_

- [x] 3.2 差分判定ロジック
  - ファイル更新時刻とメタデータの最終エクスポート時刻を比較
  - 更新時刻が新しい場合は「更新あり」と判定
  - 更新時刻が同じまたは古い場合は「スキップ」と判定
  - メタデータにエントリがない場合は「更新あり」と判定（初回エクスポート）
  - _Requirements: 3.5, 3.6_

- [x] 4. SaveAllImages RPC呼び出しの実装
- [x] 4.1 非同期RPC実装
  - BlenderRPCClient.save_all_imagesを呼び出す非同期処理
  - SaveAllImagesRequestにディレクトリパスを設定
  - タイムアウト値を適用（get_timeout("save_all_images")）
  - SaveAllImagesResponseのsuccessフラグを確認
  - _Requirements: 2.1, 2.2, 2.4_

- [x] 4.2 エラーハンドリング
  - StreamTerminatedError: 接続エラーログ「Blenderサーバーに接続できません」
  - asyncio.TimeoutError: タイムアウトエラーログ「処理がタイムアウトしました」
  - GRPCError（Status.FAILED_PRECONDITION）: ucupaint無効エラーログ
  - GRPCError（Status.NOT_FOUND）: ディレクトリなしエラーログ
  - GRPCError（Status.INTERNAL）: Blender内部エラーログ
  - _Requirements: 2.3, 2.5, 6.4, 6.5, 6.6_

- [x] 5. レイヤー読み込み処理の実装
- [x] 5.1 レイヤー存在確認とインポート
  - 差分判定で「更新あり」と判定されたレイヤーを処理
  - LayerManager.get_layer_by_idでレイヤーの存在を確認
  - レイヤーが存在しない場合はスキップ
  - レイヤーが存在する場合はLayerManager.import_layer_from_pathを呼び出し
  - _Requirements: 3.7, 4.1_

- [x] 5.2 読み込み結果のログ出力
  - 読み込み成功時: INFOレベルで「読み込み成功: {layer_name}」
  - スキップ時: INFOレベルで「スキップ: {layer_name} (変更なし)」
  - レイヤーなしスキップ時: INFOレベルで「スキップ: {layer_id} (レイヤーなし)」
  - 読み込み失敗時: ERRORレベルで「読み込み失敗: {layer_name} - {error_message}」
  - _Requirements: 5.1, 5.3, 5.4, 5.5_

- [x] 5.3 読み込み結果の集計
  - 成功カウント、スキップカウント、失敗カウントを記録
  - 全レイヤー処理完了後にサマリーログを出力「画像読み込み完了: 成功 X個, スキップ Y個, 失敗 Z個」
  - _Requirements: 5.2_

- [x] 6. action_load_imagesの実装
- [x] 6.1 UI操作ハンドラの実装
  - directoryの検証（空文字列チェック）
  - host/port取得
  - 開始ログ出力（接続先、ディレクトリ）
  - _run_asyncヘルパーで_save_and_load_images_implを呼び出し
  - _Requirements: 1.1, 1.2, 1.3_

- [x] 6.2 メイン処理フローの統合
  - メタデータからblt_last_exportを読み込み
  - SaveAllImages RPCを呼び出し
  - ファイル収集と差分判定を実行
  - レイヤー読み込み処理をループで実行
  - 読み込み成功時にblt_last_importを更新
  - 結果サマリーを出力
  - _Requirements: 全要件の統合_

- [ ] 7. 統合テストとエンドツーエンド検証
- [ ] 7.1 正常系テスト
  - PushStructure→Blenderペイント→SaveAllImages→LoadImages→全レイヤー読み込み確認
  - 一部レイヤー変更→差分読み込み確認（変更レイヤーのみ読み込み）
  - 変更なし→全レイヤースキップ確認
  - _Requirements: 全要件の正常系_

- [ ] 7.2 エラーケーステスト
  - ディレクトリ未設定エラー
  - Blenderサーバー停止時の接続エラー
  - タイムアウト発生（大量レイヤー、タイムアウト値を小さく設定）
  - ucupaintアドオン無効エラー
  - レイヤーなしスキップ
  - OpenEXRファイル読み込み失敗
  - _Requirements: 全エラーハンドリング要件_
