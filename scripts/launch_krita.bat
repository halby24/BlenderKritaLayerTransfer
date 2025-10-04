@echo off
setlocal enabledelayedexpansion

:: Krita起動スクリプト
:: 環境変数を設定してKritaを起動する

:: 設定可能な環境変数
set "KRITA_PATH=%KRITA_PATH%"
set "PYTHONPATH=%~dp0..\Krita\BlenderKritaLayerTransfer;%PYTHONPATH%"
set "BLENDER_KRITA_DEBUG=%BLENDER_KRITA_DEBUG%"
set "BLENDER_KRITA_RPC_HOST=%BLENDER_KRITA_RPC_HOST%"
set "BLENDER_KRITA_RPC_PORT=%BLENDER_KRITA_RPC_PORT%"

:: Kritaパスの自動検出
if "%KRITA_PATH%"=="" (
    :: Program Filesで検索
    if exist "%ProgramFiles%\Krita (x64)\bin\krita.exe" (
        set "KRITA_PATH=%ProgramFiles%\Krita (x64)\bin\krita.exe"
    ) else if exist "%ProgramFiles%\Krita\bin\krita.exe" (
        set "KRITA_PATH=%ProgramFiles%\Krita\bin\krita.exe"
    ) else if exist "%ProgramFiles(x86)%\Krita\bin\krita.exe" (
        set "KRITA_PATH=%ProgramFiles(x86)%\Krita\bin\krita.exe"
    ) else (
        echo Kritaが見つかりません。KRITA_PATH環境変数を設定してください。
        echo 例: set KRITA_PATH=C:\Program Files\Krita (x64)\bin\krita.exe
        exit /b 1
    )
)

:: デフォルト値の設定
if "%BLENDER_KRITA_RPC_HOST%"=="" set "BLENDER_KRITA_RPC_HOST=localhost"
if "%BLENDER_KRITA_RPC_PORT%"=="" set "BLENDER_KRITA_RPC_PORT=50051"

:: 環境変数の表示
echo ====================================
echo Krita起動環境
echo ====================================
echo KRITA_PATH: %KRITA_PATH%
echo PYTHONPATH: %PYTHONPATH%
echo BLENDER_KRITA_DEBUG: %BLENDER_KRITA_DEBUG%
echo BLENDER_KRITA_RPC_HOST: %BLENDER_KRITA_RPC_HOST%
echo BLENDER_KRITA_RPC_PORT: %BLENDER_KRITA_RPC_PORT%
echo ====================================

:: Kritaを起動
echo Kritaを起動しています...
start "" "%KRITA_PATH%"

echo.
echo Kritaが起動しました。
echo プラグインが有効になっていることを確認してください。
echo.
pause