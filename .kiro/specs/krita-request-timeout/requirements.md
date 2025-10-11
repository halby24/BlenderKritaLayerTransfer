# Requirements Document

## Introduction

Krita側からBlenderへのgRPCリクエストにおいて、Blender側のエラーやレスポンスタイムアウトが発生した際に、Krita UIが適切にエラーハンドリングを行い、ユーザーがUI操作を継続できるようにします。現在の実装では、エラーやタイムアウトが発生した際のハンドリングが不十分であり、UIがフリーズしたりユーザーにフィードバックが提供されない状態です。この要件により、信頼性の高い非同期通信とユーザーエクスペリエンスの向上を実現します。

## Requirements

### Requirement 1: タイムアウト設定と検出

**Objective:** NPRテクスチャ制作アーティストとして、BlenderへのリクエストがタイムアウトしたときにKrita側で適切に検出し、UI操作を復帰させたい。これにより、長時間の待機やUIフリーズを防ぎ、作業を継続できる。

#### Acceptance Criteria

1. WHEN Krita側がBlenderにgRPCリクエストを送信する THEN Kritaクライアントは設定可能なタイムアウト値（デフォルト5秒）を適用しなければならない
2. WHEN gRPCリクエストがタイムアウト時間内にレスポンスを受信できない THEN Kritaクライアントはタイムアウトエラーを検出してリクエストをキャンセルしなければならない
3. WHERE PingリクエストとPushStructureリクエスト THE Kritaクライアントは個別にタイムアウト値を設定できなければならない（例: Ping=3秒、PushStructure=10秒）
4. WHEN タイムアウトが発生した THEN Kritaクライアントはgprclibのタイムアウトエラーを適切にキャッチしなければならない

### Requirement 2: エラー処理とログ出力

**Objective:** NPRテクスチャ制作アーティストとして、BlenderへのリクエストがエラーになったときにKrita側で詳細なエラー情報を確認し、問題の原因を特定したい。これにより、トラブルシューティングが容易になる。

#### Acceptance Criteria

1. WHEN Blender側でエラーが発生してエラーレスポンスを返す THEN Kritaクライアントはエラー情報（エラーコード、メッセージ、スタックトレース）を取得して表示しなければならない
2. WHEN タイムアウトエラーが発生した THEN Kritaクライアントはログに「タイムアウト」メッセージとリクエストの種類（Ping/PushStructure等）を記録しなければならない
3. WHEN 接続エラー（Connection Refused等）が発生した THEN Kritaクライアントはログに「接続失敗」メッセージとホスト・ポート情報を記録しなければならない
4. WHEN 任意のgRPCエラーが発生した THEN Kritaクライアントはログレベル「ERROR」でエラー詳細を出力し、UIログエリアに表示しなければならない
5. IF デバッグモードが有効である THEN Kritaクライアントはエラー発生時にスタックトレースを含む詳細なログを出力しなければならない

### Requirement 3: UI操作の復帰とフィードバック

**Objective:** NPRテクスチャ制作アーティストとして、BlenderへのリクエストがエラーやタイムアウトになったときにKrita UIが操作可能な状態に復帰し、明確なフィードバックを受け取りたい。これにより、エラー後も作業を継続できる。

#### Acceptance Criteria

1. WHEN gRPCリクエストがタイムアウトまたはエラーで失敗する THEN Krita Docker UIはボタンやUI要素を操作可能な状態に復帰しなければならない
2. WHEN リクエストが失敗した THEN Krita Docker UIはログエリアにエラーメッセージを赤色または「ERROR」レベルで表示しなければならない
3. WHEN Pingリクエストがタイムアウトした THEN Krita Docker UIは「Ping失敗: タイムアウト（3秒超過）」等の具体的なメッセージを表示しなければならない
4. WHEN PushStructureリクエストがタイムアウトした THEN Krita Docker UIは「レイヤー構造送信失敗: タイムアウト（10秒超過）」等の具体的なメッセージを表示しなければならない
5. WHILE リクエスト処理中 THE Krita Docker UIはボタンを無効化または「送信中...」等のフィードバックを表示しなければならない
6. WHEN リクエスト処理が完了またはエラー終了した THEN Krita Docker UIはボタンを有効化して次の操作を受け付けなければならない

### Requirement 4: 設定可能なタイムアウト値

**Objective:** NPRテクスチャ制作アーティストとして、ネットワーク環境やBlenderの処理速度に応じてタイムアウト値をカスタマイズしたい。これにより、異なる環境でも最適なUXを実現できる。

#### Acceptance Criteria

1. WHERE Krita Docker UI THE ユーザーはタイムアウト値（秒単位）を設定できるUI要素（スピンボックスまたはテキストフィールド）にアクセスできなければならない
2. WHEN ユーザーがタイムアウト値を変更する THEN Kritaクライアントは次のリクエストから新しいタイムアウト値を適用しなければならない
3. IF タイムアウト値が未設定である THEN Kritaクライアントはデフォルト値（Ping=3秒、PushStructure=10秒）を使用しなければならない
4. WHEN ユーザーがタイムアウト値を変更する THEN Kritaは設定値をドキュメントメタデータに保存してドキュメント再読み込み時に復元しなければならない
5. WHEN ユーザーが無効なタイムアウト値（0以下または1000秒超過）を入力する THEN Krita Docker UIはエラーメッセージを表示して有効な値への修正を促さなければならない
