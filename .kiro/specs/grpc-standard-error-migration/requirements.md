# Requirements Document

## Introduction

BlenderとKrita間のレイヤー転送システムにおいて、現在カスタムエラー定義（`ErrorInfo` message）を使用している。gRPCは標準的なエラーハンドリング機構（Status Code、Error Details）を提供しており、これに準拠することでエラーハンドリングの一貫性、ツールとの互換性、保守性が向上する。

本仕様は、Protocol BuffersスキーマからカスタムErrorInfo定義を削除し、プログラム全体でgRPC標準エラー機構に準拠するよう改修することを目的とする。

## Requirements

### Requirement 1: Protocol Buffersスキーマからのカスタムエラー定義削除
**Objective:** 開発者として、Protocol BuffersスキーマがgRPC標準に準拠することで、スキーマの保守性とツールとの互換性を確保したい

#### Acceptance Criteria
1. WHEN Protocol Buffersスキーマを検証する THEN layer_transfer SHALL NOT contain ErrorInfo message definition
2. WHEN Protocol Buffersスキーマを検証する THEN PushStructureResponse SHALL NOT contain repeated ErrorInfo errors field
3. WHEN Protocol Buffersスキーマを検証する THEN SaveAllImagesResponse SHALL NOT contain repeated ErrorInfo errors field
4. WHEN Protocol Buffersスタブを生成する THEN generated code SHALL NOT include ErrorInfo class

### Requirement 2: Blender側gRPCサービスでの標準エラー応答
**Objective:** サーバー側開発者として、エラー発生時にgRPC標準Status Codeとメタデータを使用して詳細情報を返すことで、クライアント側のエラーハンドリングを統一したい

#### Acceptance Criteria
1. WHEN Ucupaintアドオンが無効化されている THEN Blender Service SHALL raise GRPCError with status FAILED_PRECONDITION
2. WHEN レイヤー作成処理が失敗する THEN Blender Service SHALL raise GRPCError with status INTERNAL
3. WHEN 画像ファイルパスが無効である THEN Blender Service SHALL raise GRPCError with status INVALID_ARGUMENT
4. WHEN 画像ファイルが存在しない THEN Blender Service SHALL raise GRPCError with status NOT_FOUND
5. WHEN タイムアウトが発生する THEN Blender Service SHALL raise GRPCError with status DEADLINE_EXCEEDED
6. WHEN エラーが発生する AND 詳細情報がある THEN Blender Service SHALL include error details in GRPCError message field

### Requirement 3: Krita側gRPCクライアントでの標準エラー受信
**Objective:** クライアント側開発者として、gRPC標準例外（GRPCError）をキャッチし、Status Codeに応じた適切なエラーメッセージをユーザーに表示したい

#### Acceptance Criteria
1. WHEN GRPCError with status FAILED_PRECONDITION is received THEN Krita Client SHALL display message indicating Ucupaint addon is disabled
2. WHEN GRPCError with status INVALID_ARGUMENT is received THEN Krita Client SHALL display message indicating invalid argument
3. WHEN GRPCError with status NOT_FOUND is received THEN Krita Client SHALL display message indicating file not found
4. WHEN GRPCError with status DEADLINE_EXCEEDED is received THEN Krita Client SHALL display message indicating timeout occurred
5. WHEN GRPCError with status UNAVAILABLE is received THEN Krita Client SHALL display message indicating connection failed
6. WHEN GRPCError with status INTERNAL is received THEN Krita Client SHALL display message indicating internal server error
7. WHEN GRPCError contains error message THEN Krita Client SHALL include the message in the displayed error

### Requirement 4: レスポンスメッセージの簡略化
**Objective:** 開発者として、エラーハンドリングを例外機構に委ねることで、レスポンスメッセージ構造をシンプルにして保守性を向上したい

#### Acceptance Criteria
1. WHEN PushStructureResponse is defined THEN the response SHALL contain only success field of type bool
2. WHEN SaveAllImagesResponse is defined THEN the response SHALL contain only success field of type bool
3. WHEN response success field is true AND no exception is raised THEN the operation SHALL be considered successful
4. WHEN response success field is false OR exception is raised THEN the operation SHALL be considered failed

### Requirement 5: エラーハンドリングコードのリファクタリング
**Objective:** 開発者として、既存のErrorInfo処理コードをgRPC標準例外処理に置き換えることで、コードの一貫性と可読性を向上したい

#### Acceptance Criteria
1. WHEN Blender service code is reviewed THEN the code SHALL NOT import ErrorInfo from layer_transfer
2. WHEN Blender service code is reviewed THEN the code SHALL NOT create ErrorInfo instances
3. WHEN Krita client code is reviewed THEN the code SHALL NOT import ErrorInfo from layer_transfer
4. WHEN Krita client code is reviewed THEN the code SHALL NOT handle ErrorInfo in response processing
5. WHEN error handling logic is implemented THEN the code SHALL use try-except blocks to catch GRPCError
6. WHEN error handling logic is implemented THEN the code SHALL check GRPCError.status to determine error type

### Requirement 6: 既存機能の動作保証
**Objective:** ユーザーとして、エラーハンドリング機構の変更後も既存の機能が正常に動作することを確認したい

#### Acceptance Criteria
1. WHEN Ping request is sent AND server is available THEN the response SHALL be received successfully
2. WHEN PushStructure request is sent AND all layers are valid THEN all layers SHALL be created in Blender
3. WHEN PushStructure request is sent AND some layers fail THEN successful layers SHALL be created AND error SHALL be raised for failed layers
4. WHEN PushStructure request is sent AND Ucupaint is disabled THEN FAILED_PRECONDITION error SHALL be raised
5. WHEN PushStructure request is sent AND invalid file path is provided THEN INVALID_ARGUMENT error SHALL be raised
6. WHEN error occurs during operation THEN user-friendly error message SHALL be displayed in Krita UI
