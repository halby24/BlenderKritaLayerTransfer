# SaveAllImages ベース実装計画

## Krita 側メタデータ
- `Krita/BlenderLayerTransfer/operations.py` のエクスポートループで、各レイヤーの最終エクスポート時刻を `datetime.now()` で記録し、`doc.setAnnotation("blt_last_export", json.dumps({...}))` などでドキュメントメタデータに保存する。
- `load_directory_from_metadata()` と同様の仕組みで `last_export` 情報を読み出し・更新するユーティリティを追加する。

## action_load_images の実装
- `Operations.action_load_images` で以下を行う:
  1. ディレクトリ／接続先を検証し、`_run_async(..., request_type="save_all_images")` で RPC を呼び出す。
  2. 受信した `SavedImageInfo` 毎に、`saved_at_epoch_ms` とメタデータ `last_export[layer_id]` を比較し、保存時刻が新しい場合のみ `LayerManager.import_layer_from_path` で読み込み。
  3. 成功・スキップ・失敗をログへ出力し、成功時はメタデータに `last_import[layer_id]` を更新する。
- `_run_async` のエラーハンドリングに `request_type == "save_all_images"` を追加し、タイムアウトや接続断のメッセージを最適化する。

## UI / 設定
- 必要に応じて `Operations.DEFAULT_TIMEOUTS` に `save_images` を追加し、`ui.py` のタイムアウト設定グリッドに対応スピンボックスを1行追加する。
- ログメッセージや UI 表示に保存時刻を含め、ユーザーが差分判定を把握しやすくする。

## 検証とドキュメント
- 手動テスト: 未変更時のスキップ、変更後の反映、ディレクトリ未設定やパーミッションエラーなどを確認する。
- README などに「Krita 側で最後のエクスポート日時を保持し、Blender が上書き保存したファイルの保存日時と比較して更新を判定する」旨を追記する。
