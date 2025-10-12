# Requirements Document

## Introduction

Blender Layer Transferプロジェクトにおいて、GitHub ActionsによるCI/CDパイプラインを構築し、BlenderアドオンとKritaプラグインをユーザーがすぐに利用可能な形式でGitHub Releaseとして自動出力する。現在、手動によるrelease.ymlワークフローが存在するが、以下の課題がある:

1. バージョン番号の手動更新（blender_manifest.tomlと__init__.pyの両方）
2. 既存のワークフローが非推奨のGitHub Actions（actions/create-release@v1, actions/upload-release-asset@v1）を使用
3. プラットフォーム固有の配布物が生成されていない
4. 依存関係のバンドリング処理が不足

この要件定義では、上記の課題を解決し、ユーザーがダウンロード後すぐにプラグインを利用できる配布物を自動生成するCI/CDパイプラインの構築を目指す。

## Requirements

### Requirement 1: バージョン管理の自動化

**Objective:** 開発者として、手動でのバージョン番号更新作業を排除し、タグプッシュまたは手動トリガーによって一貫したバージョン管理を実現したい。これにより、ヒューマンエラーを防止し、リリースプロセスを高速化する。

#### Acceptance Criteria

1. WHEN GitHub Actionsワークフローが `v*` 形式のタグプッシュによってトリガーされる THEN GitHub Actions Workflowは タグからバージョン番号を抽出する
2. WHEN GitHub Actionsワークフローが workflow_dispatch で手動トリガーされる THEN GitHub Actions Workflowは 入力されたバージョン番号を使用する
3. WHEN バージョン番号が決定される THEN GitHub Actions Workflowは `Blender/blender_manifest.toml` の `version` フィールドを自動更新する（現在のid: `blender_layer_transfer`）
4. WHEN バージョン番号が決定される THEN GitHub Actions Workflowは `Blender/__init__.py` の `bl_info["version"]` タプルを自動更新する
5. WHERE バージョン番号が複数箇所に存在する THE GitHub Actions Workflowは すべてのファイルで一貫したバージョン番号を保証する

### Requirement 2: Blenderアドオンの配布パッケージ生成

**Objective:** Blenderユーザーとして、ダウンロードしたZIPファイルを直接Blenderの「Add-ons > Install」機能でインストールできる形式のパッケージを取得したい。これにより、追加の手動設定なしにアドオンを使用開始できる。

#### Acceptance Criteria

1. WHEN Blenderアドオンパッケージが生成される THEN GitHub Actions Workflowは `Blender/` ディレクトリの全ファイルをZIP直下に配置する
2. WHEN Blenderアドオンパッケージが生成される THEN GitHub Actions Workflowは 不要なファイル（`*.pyc`, `__pycache__`, `.git*`, `pyproject.toml`, `uv.lock`, `pyrightconfig.json`, `package-lock.json`）を除外する
3. WHEN Blenderアドオンパッケージが生成される AND Python依存関係が必要な場合 THEN GitHub Actions Workflowは 依存ライブラリ（betterproto, grpcio等）をパッケージにバンドルする
4. WHEN Blenderアドオンパッケージが生成される THEN GitHub Actions Workflowは ファイル名を `blender_layer_transfer_blender_v{VERSION}.zip` とする
5. WHEN ユーザーがBlenderでZIPファイルをインストールする THEN Blender Addonは 追加の依存関係インストールなしに動作する

### Requirement 3: Kritaプラグインの配布パッケージ生成

**Objective:** Kritaユーザーとして、ダウンロードしたZIPファイルを解凍後、Kritaのpykritaディレクトリにコピーするだけでプラグインを使用開始できる形式のパッケージを取得したい。これには、画像変換処理に必要なImageMagick実行ファイルも含まれる。これにより、複雑なインストール手順や追加ダウンロードを回避できる。

#### Acceptance Criteria

1. WHEN Kritaプラグインパッケージが生成される THEN GitHub Actions Workflowは `pykrita/` ディレクトリ構造を作成する
2. WHEN Kritaプラグインパッケージが生成される THEN GitHub Actions Workflowは `Krita/BlenderLayerTransfer/` フォルダを `pykrita/` 直下にコピーする
3. WHEN Kritaプラグインパッケージが生成される THEN GitHub Actions Workflowは `Krita/BlenderLayerTransfer.desktop` ファイルを `pykrita/` 直下にコピーする
4. WHEN Kritaプラグインパッケージが生成される AND `Krita/Manual.html` が存在する THEN GitHub Actions Workflowは Manual.htmlを `pykrita/BlenderLayerTransfer/` にコピーする
5. WHEN Kritaプラグインパッケージが生成される THEN GitHub Actions Workflowは ImageMagick実行ファイルを外部から取得して `pykrita/BlenderLayerTransfer/bin/` に配置する
6. WHEN ImageMagickバイナリが取得される THEN GitHub Actions Workflowは プラットフォーム（Windows, macOS, Linux）に応じた適切なImageMagickバイナリをダウンロードする
7. WHEN Kritaプラグインパッケージが生成される AND Python依存関係が必要な場合 THEN GitHub Actions Workflowは 依存ライブラリ（betterproto, grpcio等）をパッケージにバンドルする
8. WHEN Kritaプラグインパッケージが生成される THEN GitHub Actions Workflowは 不要なファイル（`*.pyc`, `__pycache__`, `.git*`, `*test*.py`）を除外する
9. WHEN Kritaプラグインパッケージが生成される THEN GitHub Actions Workflowは ファイル名を `blender_layer_transfer_krita_v{VERSION}.zip` とする

### Requirement 4: GitHub Releaseの自動作成

**Objective:** プロジェクトメンテナーとして、タグプッシュまたは手動トリガーによって自動的にGitHub Releaseが作成され、全てのパッケージがアップロードされる状態を実現したい。これにより、リリースプロセスを標準化し、手動操作を最小化する。

#### Acceptance Criteria

1. WHEN GitHub Actionsワークフローが完了する THEN GitHub Actions Workflowは 指定されたバージョン番号で新しいGitHub Releaseを作成する
2. WHEN GitHub Releaseが作成される THEN GitHub Actions Workflowは Blenderアドオンパッケージをリリースアセットとしてアップロードする
3. WHEN GitHub Releaseが作成される THEN GitHub Actions Workflowは Kritaプラグインパッケージをリリースアセットとしてアップロードする
4. WHEN GitHub Releaseが作成される THEN GitHub Actions Workflowは リリースノートにインストール手順と各パッケージの説明を含める
5. WHEN GitHub Releaseが作成される THEN GitHub Actions Workflowは 非推奨のGitHub Actions（actions/create-release@v1, actions/upload-release-asset@v1）を使用しない

### Requirement 5: クロスプラットフォーム対応

**Objective:** 全てのプラットフォーム（Windows x64, macOS ARM64, Linux x64）のユーザーとして、自分のプラットフォームに対応した配布物を取得したい。これにより、プラットフォーム固有の問題を回避できる。

#### Acceptance Criteria

1. IF `Blender/blender_manifest.toml` が `platforms = ["windows-x64", "macos-arm64", "linux-x64"]` を定義している THEN GitHub Actions Workflowは 全プラットフォームで動作可能なパッケージを生成する
2. WHEN Blenderアドオンパッケージが生成される THEN Blender Addonは Windows x64環境で動作する
3. WHEN Blenderアドオンパッケージが生成される THEN Blender Addonは macOS ARM64環境で動作する
4. WHEN Blenderアドオンパッケージが生成される THEN Blender Addonは Linux x64環境で動作する
5. WHEN Python依存関係がバンドルされる AND プラットフォーム固有のバイナリが含まれる場合 THEN GitHub Actions Workflowは プラットフォームごとに適切なバイナリをバンドルする

### Requirement 6: 依存関係の管理

**Objective:** 開発者として、プロジェクトルートのpyproject.tomlで定義されたPython依存関係（betterproto, grpcio, websockets, typing-extensions）がBlenderとKritaの両方のプラグインに適切にバンドルされ、ユーザーが追加インストールなしにプラグインを使用できる状態を実現したい。開発専用ライブラリは `[project.optional-dependencies]` の `dev` グループに分離し、ランタイムパッケージには含めない。これにより、ユーザー側の環境構築負荷を削減し、単一の依存関係定義ファイルで両プラグインを管理できる。

#### Acceptance Criteria

1. WHEN 依存関係リストがプロジェクトルートの `pyproject.toml` から取得される THEN GitHub Actions Workflowは `[project.dependencies]` セクションのみを読み取る
2. WHEN 依存関係リストが取得される THEN GitHub Actions Workflowは `[project.optional-dependencies]` の `dev` グループ（blender-stubs, fake-bpy-module, pyqt5-stubs, debugpy, pytest, mypy-protobuf, grpcio-tools）を自動的に除外する
3. WHEN Blenderアドオンパッケージが生成される THEN GitHub Actions Workflowは `uv pip install --target` を使用してランタイム依存関係（betterproto, grpcio, websockets, typing-extensions）を `Blender/libs/` ディレクトリにインストールする
4. WHEN Kritaプラグインパッケージが生成される THEN GitHub Actions Workflowは `uv pip install --target` を使用してランタイム依存関係を `Krita/BlenderLayerTransfer/libs/` ディレクトリにインストールする
5. WHEN Blenderアドオンが `__init__.py` で初期化される THEN Blender Addonは `libs/` ディレクトリを `sys.path` の先頭に追加する
6. WHEN Kritaプラグインが `__init__.py` で初期化される THEN Krita Pluginは `libs/` ディレクトリを `sys.path` の先頭に追加する
7. IF 依存関係がプラットフォーム固有のバイナリを含む THEN GitHub Actions Workflowは プラットフォームごとに適切なバイナリをバンドルする
8. WHEN 依存関係がバンドルされる THEN GitHub Actions Workflowは `*.pyc`, `__pycache__`, `*.dist-info` の不要なファイルを削除してパッケージサイズを最適化する

### Requirement 7: ワークフロー設定の透明性とメンテナンス性

**Objective:** 開発者として、GitHub Actionsワークフローの設定が明確で理解しやすく、将来的な変更が容易な状態を維持したい。これにより、チームメンバーや貢献者がワークフローを改善できる。

#### Acceptance Criteria

1. WHEN GitHub Actionsワークフローが定義される THEN GitHub Actions Workflowは 各ステップに明確なコメントと説明を含める
2. WHEN GitHub Actionsワークフローが定義される THEN GitHub Actions Workflowは 再利用可能なステップを関数化またはアクションとして分離する
3. WHEN GitHub Actionsワークフローが定義される THEN GitHub Actions Workflowは 最新の推奨GitHub Actions（actions/create-release@v1の代替としてsoftprops/action-gh-release等）を使用する
4. WHEN GitHub Actionsワークフローが定義される THEN GitHub Actions Workflowは バージョン番号、除外ファイルパターン等の設定を環境変数または明確な変数として定義する
5. WHERE ワークフロー設定が変更される必要がある場合 THE GitHub Actions Workflowは 単一の設定箇所を変更するだけで全体に反映される構造を持つ

### Requirement 8: テストとバリデーション

**Objective:** 開発者として、生成されたパッケージがBlenderとKritaで実際にインストール可能であることを自動的に検証したい。これにより、ユーザーに不完全なパッケージが配布されることを防止する。

#### Acceptance Criteria

1. WHEN Blenderアドオンパッケージが生成される THEN GitHub Actions Workflowは パッケージの構造が正しいことを検証する（ZIP内にblender_manifest.tomlと__init__.pyが存在）
2. WHEN Kritaプラグインパッケージが生成される THEN GitHub Actions Workflowは パッケージの構造が正しいことを検証する（pykrita/BlenderLayerTransfer.desktopが存在）
3. WHEN パッケージが生成される THEN GitHub Actions Workflowは 除外すべきファイル（*.pyc, __pycache__等）が含まれていないことを確認する
4. IF CI/CD環境でBlenderが利用可能な場合 THEN GitHub Actions Workflowは 生成されたアドオンをBlenderにインストールして基本的なロードテストを実行する
5. WHEN ワークフローが失敗する THEN GitHub Actions Workflowは 明確なエラーメッセージとログを出力する

### Requirement 9: ドキュメンテーション

**Objective:** ユーザーと開発者として、リリースされたパッケージのインストール方法、変更履歴、使用方法を容易に理解したい。これにより、ユーザーサポートの負荷を軽減し、採用を促進する。

#### Acceptance Criteria

1. WHEN GitHub Releaseが作成される THEN GitHub Releaseノートは 各パッケージの用途と対象ユーザーを説明する
2. WHEN GitHub Releaseが作成される THEN GitHub Releaseノートは Blenderアドオンの具体的なインストール手順を含める
3. WHEN GitHub Releaseが作成される THEN GitHub Releaseノートは Kritaプラグインの具体的なインストール手順を含める
4. WHEN GitHub Releaseが作成される THEN GitHub Releaseノートは READMEへのリンクを含める
5. WHEN GitHub Releaseが作成される AND 変更履歴が利用可能な場合 THEN GitHub Releaseノートは 変更履歴またはコミット履歴へのリンクを含める
6. WHEN 新しいリリースが作成される THEN プロジェクトのREADMEは 最新リリースへのダウンロードリンクを含める
