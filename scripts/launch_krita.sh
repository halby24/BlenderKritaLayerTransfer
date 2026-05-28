#!/bin/bash

# Krita起動スクリプト
# 環境変数を設定してKritaを起動する

# 設定可能な環境変数
export PYTHONPATH="$(dirname "$0")/../Krita/BlenderKritaLayerTransfer:$PYTHONPATH"

# デフォルト値の設定
: ${BLENDER_KRITA_RPC_HOST:="localhost"}
: ${BLENDER_KRITA_RPC_PORT:="50051"}

# Kritaパスの自動検出
if [ -z "$KRITA_PATH" ]; then
    # 一般的なパスで検索
    if command -v krita >/dev/null 2>&1; then
        KRITA_PATH="krita"
    elif [ -f "/usr/bin/krita" ]; then
        KRITA_PATH="/usr/bin/krita"
    elif [ -f "/usr/local/bin/krita" ]; then
        KRITA_PATH="/usr/local/bin/krita"
    elif [ -f "/opt/krita/bin/krita" ]; then
        KRITA_PATH="/opt/krita/bin/krita"
    elif [ -f "$HOME/Applications/krita.appimage" ]; then
        KRITA_PATH="$HOME/Applications/krita.appimage"
    else
        echo "Kritaが見つかりません。KRITA_PATH環境変数を設定してください。"
        echo "例: export KRITA_PATH=/usr/bin/krita"
        exit 1
    fi
fi

# 環境変数の表示
echo "===================================="
echo "Krita起動環境"
echo "===================================="
echo "KRITA_PATH: $KRITA_PATH"
echo "PYTHONPATH: $PYTHONPATH"
echo "BLENDER_KRITA_DEBUG: $BLENDER_KRITA_DEBUG"
echo "BLENDER_KRITA_RPC_HOST: $BLENDER_KRITA_RPC_HOST"
echo "BLENDER_KRITA_RPC_PORT: $BLENDER_KRITA_RPC_PORT"
echo "===================================="

# Kritaを起動
echo "Kritaを起動しています..."
"$KRITA_PATH" &

echo ""
echo "Kritaが起動しました。"
echo "プラグインが有効になっていることを確認してください。"
echo ""