#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""ImageIOのユニットテスト"""

import os
import tempfile
import subprocess
import numpy as np
from numpy.typing import NDArray
import pytest
import OpenImageIO as oiio
from integration_services.image_io import ImageIO


class TestImageIO:
    """ImageIOクラスのテスト"""

    def setup_method(self):
        """各テストの前処理"""
        self.temp_dir = tempfile.mkdtemp()

    def teardown_method(self):
        """各テストの後処理"""
        import shutil
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)

    def create_test_png_with_magick(self, width: int = 64, height: int = 64) -> str:
        """ImageMagickでsRGB PNGを作成"""
        png_path = os.path.join(self.temp_dir, "test.png")

        # ImageMagickで小さなグラデーション画像を作成 (RGBA)
        cmd = [
            "magick",
            "-size", f"{width}x{height}",
            "gradient:red-blue",
            "-alpha", "set",
            "-channel", "A",
            "-evaluate", "set", "100%",
            "-colorspace", "sRGB",
            png_path
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)
        assert result.returncode == 0, f"ImageMagickエラー: {result.stderr}"

        return png_path

    def read_png_pixels(self, png_path: str) -> NDArray[np.uint8]:
        """PNGファイルからピクセルデータを読み込む"""
        img = oiio.ImageBuf(png_path)
        spec = img.spec()
        width, height = spec.width, spec.height
        nchannels = spec.nchannels

        assert nchannels == 4, "RGBA画像でない"

        # RGBAで読み込み
        rgba = img.get_pixels(oiio.UINT8)
        rgba = np.array(rgba, dtype=np.uint8).reshape(height, width, 4)

        return rgba

    def test_png_to_exr_to_png_roundtrip_srgb_u8(self):
        """PNG→EXR→PNG変換でsRGB U8データが保持される"""
        # テスト用PNG作成
        original_png = self.create_test_png_with_magick(64, 64)

        # 元のピクセルデータを読み込み
        original_pixels = self.read_png_pixels(original_png)
        height, width = original_pixels.shape[:2]

        # PNG→EXR変換
        exr_path = os.path.join(self.temp_dir, "test.exr")
        ImageIO.write_image(
            exr_path,
            original_pixels.tobytes(),
            width,
            height,
            "U8",
            "sRGB"
        )

        # EXR→PNG変換
        restored_bytes = ImageIO.read_image(exr_path, "U8", "sRGB")
        restored_pixels = np.frombuffer(restored_bytes, dtype=np.uint8).reshape(height, width, 4)

        # ピクセル値の比較 (±1の誤差を許容)
        diff = np.abs(original_pixels.astype(np.int16) - restored_pixels.astype(np.int16))
        max_diff = np.max(diff)

        # 許容誤差内に収まっているか確認
        assert max_diff <= 1, f"変換前後で誤差が大きすぎます: max_diff={max_diff}"

    def test_png_to_exr_to_png_roundtrip_linear_f16(self):
        """PNG→EXR→PNG変換でLinear Rec.709 F16データが保持される"""
        # テスト用PNG作成
        original_png = self.create_test_png_with_magick(64, 64)

        # 元のピクセルデータを読み込み
        original_pixels = self.read_png_pixels(original_png)
        height, width = original_pixels.shape[:2]

        # PNG→EXR変換 (sRGBとして読み込み、Linear Rec.709に変換)
        exr_path = os.path.join(self.temp_dir, "test.exr")
        ImageIO.write_image(
            exr_path,
            original_pixels.tobytes(),
            width,
            height,
            "U8",
            "sRGB"
        )

        # EXR→F16変換 (sRGBに戻す)
        restored_bytes = ImageIO.read_image(exr_path, "F16", "sRGB")
        restored_f16 = np.frombuffer(restored_bytes, dtype=np.float16).reshape(height, width, 4)

        # F16からU8に戻して比較
        restored_u8 = np.clip(restored_f16 * 255.0, 0, 255).astype(np.uint8)

        # ピクセル値の比較 (±1の誤差を許容)
        diff = np.abs(original_pixels.astype(np.int16) - restored_u8.astype(np.int16))
        max_diff = np.max(diff)

        # 許容誤差内に収まっているか確認
        assert max_diff <= 1, f"変換前後で誤差が大きすぎます: max_diff={max_diff}"

    def test_color_depth_aliases(self):
        """color_depthのエイリアスが正しく動作する"""
        original_png = self.create_test_png_with_magick(32, 32)
        original_pixels = self.read_png_pixels(original_png)
        height, width = original_pixels.shape[:2]

        exr_path = os.path.join(self.temp_dir, "test.exr")

        # 異なるエイリアスでEXRを書き込み
        for alias in ["U8", "8BIT", "UINT8"]:
            ImageIO.write_image(
                exr_path,
                original_pixels.tobytes(),
                width,
                height,
                alias,
                "sRGB"
            )

            # 読み込みも同様にテスト
            restored_bytes = ImageIO.read_image(exr_path, alias, "sRGB")
            restored_pixels = np.frombuffer(restored_bytes, dtype=np.uint8).reshape(height, width, 4)

            diff = np.abs(original_pixels.astype(np.int16) - restored_pixels.astype(np.int16))
            max_diff = np.max(diff)
            assert max_diff <= 1, f"エイリアス '{alias}' で誤差が大きすぎます: max_diff={max_diff}"

    def test_color_profile_resolution(self):
        """color_profileの解決が正しく動作する"""
        # テスト用ピクセルデータ (32x32 赤一色)
        width, height = 32, 32
        red_pixels = np.zeros((height, width, 4), dtype=np.uint8)
        red_pixels[:, :, 2] = 255  # B (BGRA形式なので2がR)
        red_pixels[:, :, 3] = 255  # A

        exr_path = os.path.join(self.temp_dir, "test.exr")

        # 異なるcolor_profileで書き込み
        for profile in ["sRGB", "Linear Rec.709", "Rec.2020", "Display P3"]:
            try:
                ImageIO.write_image(
                    exr_path,
                    red_pixels.tobytes(),
                    width,
                    height,
                    "U8",
                    profile
                )

                # 読み込みテスト
                restored_bytes = ImageIO.read_image(exr_path, "U8", profile)
                assert restored_bytes is not None
                assert len(restored_bytes) == width * height * 4
            except Exception as e:
                pytest.fail(f"color_profile '{profile}' で失敗: {e}")
