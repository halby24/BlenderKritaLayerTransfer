@echo off
setlocal enabledelayedexpansion

echo Generating...

REM バッチファイルの場所を基準にAPIディレクトリのパスを設定
set SCRIPT_DIR=%~dp0
set API_DIR=%SCRIPT_DIR%

REM 出力ディレクトリを設定（絶対パス）
set OUTPUT_DIR=%API_DIR%gen\grpc
set PROTO_DIR=%API_DIR%schemas\protobuf

echo Script directory: %SCRIPT_DIR%
echo API directory: %API_DIR%

REM 出力ディレクトリを作成
if not exist "%OUTPUT_DIR%" (
    echo Make output directory: %OUTPUT_DIR%
    mkdir "%OUTPUT_DIR%"
)

echo Output directory: %OUTPUT_DIR%
echo Proto files directory: %PROTO_DIR%

REM APIディレクトリに移動（相対パス解決のため）
pushd "%API_DIR%"

REM Pythonパッケージ用の__init__.pyを作成
echo # Generated gRPC stubs > "%OUTPUT_DIR%\__init__.py"

REM blender.protoからPythonコードを生成
echo blender.proto processing...
uv run python -m grpc_tools.protoc ^
    -I schemas\protobuf ^
    --python_betterproto_out=gen\grpc ^
    schemas\protobuf\blender.proto

if !errorlevel! neq 0 (
    echo Error: blender.proto processing failed.
    popd
    exit /b 1
)

REM 元のディレクトリに戻る
popd

pause
