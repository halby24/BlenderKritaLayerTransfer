# Krita起動スクリプト (PowerShell)
# 環境変数を設定してKritaを起動する

param(
    [string]$KritaPath = $env:KRITA_PATH,
    [string]$Host = "localhost",
    [int]$Port = 50051,
    [switch]$Debug
)

# スクリプトのディレクトリを取得
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = Split-Path -Parent $scriptDir

# 環境変数の設定
$env:PYTHONPATH = "$projectRoot\Krita\BlenderKritaLayerTransfer;$env:PYTHONPATH"
$env:BLENDER_KRITA_RPC_HOST = $Host
$env:BLENDER_KRITA_RPC_PORT = $Port

if ($Debug) {
    $env:BLENDER_KRITA_DEBUG = "1"
}

# .envファイルの読み込み（存在する場合）
$envFile = Join-Path $projectRoot ".env"
if (Test-Path $envFile) {
    Write-Host ".envファイルを読み込んでいます..." -ForegroundColor Green
    Get-Content $envFile | ForEach-Object {
        if ($_ -match "^\s*([^#][^=]+)=(.*)$") {
            $name = $matches[1].Trim()
            $value = $matches[2].Trim()
            [Environment]::SetEnvironmentVariable($name, $value, "Process")
            Write-Host "  $name = $value"
        }
    }
}

# Kritaパスの自動検出
if (-not $KritaPath) {
    $searchPaths = @(
        "${env:ProgramFiles}\Krita (x64)\bin\krita.exe",
        "${env:ProgramFiles}\Krita\bin\krita.exe",
        "${env:ProgramFiles(x86)}\Krita\bin\krita.exe",
        "${env:LOCALAPPDATA}\Krita\bin\krita.exe"
    )
    
    foreach ($path in $searchPaths) {
        if (Test-Path $path) {
            $KritaPath = $path
            break
        }
    }
    
    if (-not $KritaPath) {
        Write-Host "エラー: Kritaが見つかりません。" -ForegroundColor Red
        Write-Host "以下のいずれかの方法で指定してください:" -ForegroundColor Yellow
        Write-Host "  1. -KritaPath パラメータを使用: .\launch_krita.ps1 -KritaPath 'C:\Path\To\krita.exe'"
        Write-Host "  2. 環境変数を設定: `$env:KRITA_PATH = 'C:\Path\To\krita.exe'"
        exit 1
    }
}

# 環境変数の表示
Write-Host ""
Write-Host "====================================" -ForegroundColor Cyan
Write-Host "Krita起動環境" -ForegroundColor Cyan
Write-Host "====================================" -ForegroundColor Cyan
Write-Host "KRITA_PATH: $KritaPath" -ForegroundColor White
Write-Host "PYTHONPATH: $env:PYTHONPATH" -ForegroundColor White
Write-Host "BLENDER_KRITA_DEBUG: $env:BLENDER_KRITA_DEBUG" -ForegroundColor White
Write-Host "BLENDER_KRITA_RPC_HOST: $env:BLENDER_KRITA_RPC_HOST" -ForegroundColor White
Write-Host "BLENDER_KRITA_RPC_PORT: $env:BLENDER_KRITA_RPC_PORT" -ForegroundColor White
Write-Host "====================================" -ForegroundColor Cyan
Write-Host ""

# Kritaを起動
Write-Host "Kritaを起動しています..." -ForegroundColor Green
Start-Process -FilePath $KritaPath

Write-Host ""
Write-Host "Kritaが起動しました。" -ForegroundColor Green
Write-Host "プラグインが有効になっていることを確認してください。" -ForegroundColor Yellow
Write-Host ""
Write-Host "終了するには任意のキーを押してください..." -ForegroundColor Gray
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")