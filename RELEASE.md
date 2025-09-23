# リリース手順

## 自動リリース（GitHub Actions）

### タグを使用したリリース
```bash
# バージョンタグを作成してプッシュ
git tag v1.0.0
git push origin v1.0.0
```

### 手動トリガー
1. GitHubリポジトリの「Actions」タブへ移動
2. 「Create Release」ワークフローを選択
3. 「Run workflow」をクリック
4. バージョン番号を入力（例: 1.0.0）
5. 「Run workflow」ボタンをクリック

## ローカルビルド

### Windows
```cmd
scripts\build_release.bat 1.0.0
```

### Linux/macOS
```bash
chmod +x scripts/build_release.sh
./scripts/build_release.sh 1.0.0
```

## リリースパッケージの内容

### 1. Blender用パッケージ (`blender_krita_layer_transfer_blender_vX.X.X.zip`)
Blenderアドオンのみを含むパッケージ。Blenderユーザー向け。

**インストール方法:**
1. Blender > Edit > Preferences > Add-ons
2. Install... > ZIPファイルを選択
3. 「Blender Krita Layer Transfer」を有効化

### 2. Krita用パッケージ (`blender_krita_layer_transfer_krita_vX.X.X.zip`)
Kritaプラグインのみを含むパッケージ。Kritaユーザー向け。

**インストール方法:**
1. ZIPファイルを解凍
2. `pykrita`フォルダの中身をKritaのプラグインディレクトリにコピー
   - Windows: `%APPDATA%\krita\pykrita\`
   - macOS: `~/Library/Application Support/Krita/pykrita/`
   - Linux: `~/.local/share/krita/pykrita/`
3. Krita > Settings > Configure Krita > Python Plugin Manager
4. 「Blender Krita Layer Transfer」を有効化

### 3. 完全パッケージ (`blender_krita_layer_transfer_complete_vX.X.X.zip`)
両方のプラグイン、README、ライセンスを含む完全パッケージ。

## バージョン管理

バージョン番号は以下の場所で管理されています：

- `Blender/blender_manifest.toml` - `version`フィールド
- `Blender/__init__.py` - `bl_info`の`"version"`フィールド
- GitHub Actionsでリリース時に自動更新

## テストワークフロー

プルリクエストやmainブランチへのプッシュ時に自動的にテストが実行されます：
- ファイル構造の検証
- Python構文チェック
- パッケージ作成テスト

## リリースノート記載項目

1. **新機能** - 追加された新しい機能
2. **改善** - 既存機能の改善
3. **バグ修正** - 修正されたバグ
4. **既知の問題** - 既知の問題や制限事項
5. **破壊的変更** - 後方互換性のない変更（ある場合）