# Requirements Document

## Introduction
Kritaからのリクエストで実行した処理がBlender上でエラーになった際、エラーレスポンスが確実に返却されるようにするエラーハンドリング機能。現状では一部のエラーケースでレスポンスが返らない、またはタイムアウトが発生する問題があり、Krita側で適切なエラー処理ができない。本機能により、すべてのエラーケースで適切なgRPCエラーレスポンスを返却し、クライアント側での堅牢なエラーハンドリングを実現する。

## Requirements

### Requirement 1: gRPCエラーレスポンス保証
**Objective:** Blender gRPCサービス開発者として、すべてのエラーケースで適切なgRPCステータスコードとエラーメッセージを返却したい。これにより、Kritaクライアントが常に適切なエラー処理を実行できる。

#### Acceptance Criteria
1. WHEN BlenderサービスメソッドでPython例外が発生した THEN gRPCサービス SHALL 例外をキャッチしてgRPC StatusCode.UNKNOWNで返却する
2. WHEN Blender API (bpy) が例外を発生させた THEN gRPCサービス SHALL 例外をキャッチしてgRPC StatusCode.INTERNALで返却する
3. WHEN Ucupaint APIが利用不可能だった THEN gRPCサービス SHALL StatusCode.FAILEDPRECONDITIONで返却する
4. WHEN レイヤー画像ファイルが存在しない THEN gRPCサービス SHALL StatusCode.NOT_FOUNDで返却する
5. WHEN 不正なリクエストパラメータを受信した THEN gRPCサービス SHALL StatusCode.INVALID_ARGUMENTで返却する

### Requirement 2: エラー情報の詳細化
**Objective:** Kritaプラグイン開発者として、エラーの原因を特定できる詳細な情報を取得したい。これにより、ユーザーに有用なエラーメッセージを表示し、デバッグを容易にする。

#### Acceptance Criteria
1. WHEN エラーレスポンスを返却する THEN gRPCサービス SHALL エラーメッセージにPython例外のメッセージを含める
2. WHEN エラーレスポンスを返却する AND デバッグモードが有効である THEN gRPCサービス SHALL スタックトレースをメタデータに含める
3. WHEN Blender API呼び出しでエラーが発生した THEN gRPCサービス SHALL エラーメッセージに失敗したbpy操作の名前を含める
4. WHEN ファイル操作でエラーが発生した THEN gRPCサービス SHALL エラーメッセージに対象ファイルパスを含める

### Requirement 3: タイムアウトハンドリング
**Objective:** システム管理者として、長時間実行される処理が適切にタイムアウトされることを保証したい。これにより、Kritaクライアントが無期限に待機する状況を防ぐ。

#### Acceptance Criteria
1. WHEN gRPCサービスメソッドの実行時間が設定値を超えた THEN gRPCサービス SHALL 処理を中断してStatusCode.DEADLINE_EXCEEDEDで返却する
2. WHEN タイムアウトが発生した THEN gRPCサービス SHALL エラーメッセージに実行時間と制限時間を含める
3. WHERE 画像読み込み処理を実行する THE gRPCサービス SHALL ファイルI/Oタイムアウト（10秒）を適用する
4. WHERE Ucupaint API呼び出しを実行する THE gRPCサービス SHALL API呼び出しタイムアウト（30秒）を適用する

### Requirement 4: クライアント側エラー処理
**Objective:** Kritaプラグインユーザーとして、エラー発生時に何が問題なのかを理解できるメッセージを見たい。これにより、適切な対処を実行できる。

#### Acceptance Criteria
1. WHEN KritaクライアントがgRPCエラーレスポンスを受信した THEN Kritaプラグイン SHALL エラーメッセージをDocker UIに表示する
2. WHEN StatusCode.FAILED_PRECONDITIONを受信した THEN Kritaプラグイン SHALL "Ucupaintアドオンが有効化されていません"というメッセージを表示する
3. WHEN StatusCode.NOT_FOUNDを受信した THEN Kritaプラグイン SHALL "指定されたファイルが見つかりません"というメッセージを表示する
4. WHEN StatusCode.DEADLINE_EXCEEDEDを受信した THEN Kritaプラグイン SHALL "処理がタイムアウトしました"というメッセージを表示する
5. WHEN StatusCode.UNAVAILABLEを受信した THEN Kritaプラグイン SHALL "Blenderサーバーに接続できません"というメッセージを表示する

### Requirement 5: ロギングとモニタリング
**Objective:** システム管理者として、エラー発生状況を追跡できるログを取得したい。これにより、問題のパターンを特定し、システムの安定性を向上させる。

#### Acceptance Criteria
1. WHEN エラーが発生した THEN gRPCサービス SHALL エラー詳細をBlenderコンソールにログ出力する
2. WHEN エラーログを出力する THEN gRPCサービス SHALL タイムスタンプ、gRPCメソッド名、ステータスコード、エラーメッセージを含める
3. WHERE 本番環境で実行する THE gRPCサービス SHALL INFOレベル以上のログのみを出力する
4. WHERE デバッグモードで実行する THE gRPCサービス SHALL DEBUGレベルを含むすべてのログを出力する
