#!/usr/bin/env python3
"""gRPCスタブ生成スクリプト

Python と TypeScript の両方に対応したgRPCコード生成
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import List, Optional


def get_api_directory() -> Path:
    """APIディレクトリのパスを取得"""
    return Path(__file__).parent.absolute()


def generate_python_stubs(api_dir: Path, proto_dir: Path, output_dir: Path) -> bool:
    """Pythonスタブを生成する

    Args:
        api_dir: APIディレクトリのパス
        proto_dir: protoファイルディレクトリのパス
        output_dir: 出力ディレクトリのパス

    Returns:
        bool: 成功した場合True
    """
    print("blender.proto processing for Python...")

    # 出力ディレクトリを作成
    output_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        "uv", "run", "python", "-m", "grpc_tools.protoc",
        f"-I={proto_dir}",
        # f"--python_out={output_dir}",
        # f"--pyi_out={output_dir}",
        # f"--grpc_python_out={output_dir}",
        # f"--python_betterproto_opt=pydantic_dataclasses",
        f"--python_betterproto_out={output_dir}",
        "blender.proto"
    ]

    try:
        result = subprocess.run(cmd, cwd=api_dir, check=True, capture_output=True, text=True)
        print(f"Python stubs generated successfully to {output_dir}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error: Python stub generation failed: {e}")
        print(f"stdout: {e.stdout}")
        print(f"stderr: {e.stderr}")
        return False


def generate_typescript_stubs(api_dir: Path, proto_dir: Path, output_dir: Path) -> bool:
    """TypeScriptスタブを生成する

    Args:
        api_dir: APIディレクトリのパス
        proto_dir: protoファイルディレクトリのパス
        output_dir: 出力ディレクトリのパス

    Returns:
        bool: 成功した場合True
    """
    print("blender.proto processing for TypeScript...")

    # 出力ディレクトリを作成
    output_dir.mkdir(parents=True, exist_ok=True)

    # TypeScript用のprotocコマンド（将来実装予定）
    # TODO: grpc-tools や protoc-gen-ts などのTypeScript対応ツールを使用
    cmd = [
        "protoc",
        f"--proto_path={proto_dir}",
        f"--ts_out={output_dir}",
        f"--grpc_out={output_dir}",
        "blender.proto"
    ]

    try:
        result = subprocess.run(cmd, cwd=api_dir, check=True, capture_output=True, text=True)
        print(f"TypeScript stubs generated successfully to {output_dir}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error: TypeScript stub generation failed: {e}")
        print(f"stdout: {e.stdout}")
        print(f"stderr: {e.stderr}")
        return False
    except FileNotFoundError:
        print("Warning: protoc not found. TypeScript generation skipped.")
        return False


def generate_stubs(languages: Optional[List[str]] = None) -> bool:
    """指定された言語のスタブを生成する

    Args:
        languages: 生成する言語のリスト。Noneの場合はPythonのみ

    Returns:
        bool: すべて成功した場合True
    """
    if languages is None:
        languages = ["python"]

    api_dir = get_api_directory()
    proto_dir = api_dir / "schemas"
    project_root = api_dir.parent

    print(f"Script directory: {api_dir}")
    print(f"Proto files directory: {proto_dir}")

    success = True

    for language in languages:
        if language.lower() == "python":
            # BlenderとKrita/BlenderLayerTransferの両方にgen配下に生成
            blender_output = project_root / "Blender" / "gen"
            krita_output = project_root / "Krita" / "BlenderLayerTransfer" / "gen"

            print(f"Output directory (Python - Blender): {blender_output}")
            if not generate_python_stubs(api_dir, proto_dir, blender_output):
                success = False

            print(f"Output directory (Python - Krita): {krita_output}")
            if not generate_python_stubs(api_dir, proto_dir, krita_output):
                success = False

        elif language.lower() == "typescript":
            output_dir = api_dir / "gen" / "typescript"
            print(f"Output directory (TypeScript): {output_dir}")
            if not generate_typescript_stubs(api_dir, proto_dir, output_dir):
                success = False

        else:
            print(f"Error: Unsupported language: {language}")
            success = False

    return success


def main() -> None:
    """メイン関数"""
    if len(sys.argv) > 1:
        languages = [arg.lower() for arg in sys.argv[1:]]
    else:
        languages = ["python"]  # デフォルトはPythonのみ

    print(f"Generating stubs for: {', '.join(languages)}")

    if generate_stubs(languages):
        print("All stub generation completed successfully.")
    else:
        print("Some stub generation failed.")
        sys.exit(1)


if __name__ == "__main__":
    main()
