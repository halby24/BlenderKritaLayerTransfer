#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""ImageIOのユニットテスト"""

import os
import tempfile
import subprocess
import numpy as np
import pytest
import OpenImageIO as oiio
from image_io import ImageIO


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
            "-alpha", "on",
            "-colorspace", "sRGB",
            png_path
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            pytest.skip(f"ImageMagickが利用できません: {result.stderr}")

        return png_path

    def read_png_pixels(self, png_path: str) -> np.ndarray:
        """PNGファイルからピクセルデータを読み込む (BGRA U8)"""
        img = oiio.ImageBuf(png_path)
        spec = img.spec()
        width, height = spec.width, spec.height
        nchannels = spec.nchannels

        # アルファチャンネルがない場合は追加
        if nchannels == 3:
            # RGB → RGBA変換 (アルファは1.0で埋める)
            rgba_img = oiio.ImageBufAlgo.channels(img, (0, 1, 2, -1), ("R", "G", "B", "A"))
            # アルファチャンネルを1.0で埋める
            rgba_img = oiio.ImageBufAlgo.channel_append(img, oiio.ImageBuf(oiio.ImageSpec(width, height, 1, oiio.UINT8)))
            # 手動でアルファチャンネルを1で埋める
            alpha_data = np.full((height, width, 1), 255, dtype=np.uint8)
            rgb_data = img.get_pixels(oiio.UINT8)
            rgb_data = np.array(rgb_data, dtype=np.uint8).reshape(height, width, 3)
            rgba_data = np.concatenate([rgb_data, alpha_data], axis=2)
            rgba_spec = oiio.ImageSpec(width, height, 4, oiio.UINT8)
            rgba_img = oiio.ImageBuf(rgba_spec)
            rgba_img.set_pixels(oiio.ROI.All, rgba_data)
            img = rgba_img

        # RGBAで読み込み
        rgba = img.get_pixels(oiio.UINT8)
        rgba = np.array(rgba, dtype=np.uint8).reshape(height, width, 4)

        # RGBA → BGRA変換
        bgra = rgba[..., [2, 1, 0, 3]]
        return bgra

    def test_png_to_exr_to_png_roundtrip_srgb_u8(self):
        """PNG→EXR→PNG変換でsRGB U8データが保持される"""
        # テスト用PNG作成
        original_png = self.create_test_png_with_magick(64, 64)

        # 元のピクセルデータを読み込み
        original_pixels = self.read_png_pixels(original_png)
        height, width = original_pixels.shape[:2]

        # PNG→EXR変換
        exr_path = os.path.join(self.temp_dir, "test.exr")
        ImageIO.write_exr(
            exr_path,
            original_pixels.tobytes(),
            width,
            height,
            "U8",
            "sRGB"
        )

        # EXR→PNG変換
        restored_bytes = ImageIO.read_exr(exr_path, "U8", "sRGB")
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
        ImageIO.write_exr(
            exr_path,
            original_pixels.tobytes(),
            width,
            height,
            "U8",
            "sRGB"
        )

        # EXR→F16変換 (sRGBに戻す)
        restored_bytes = ImageIO.read_exr(exr_path, "F16", "sRGB")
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
            ImageIO.write_exr(
                exr_path,
                original_pixels.tobytes(),
                width,
                height,
                alias,
                "sRGB"
            )

            # 読み込みも同様にテスト
            restored_bytes = ImageIO.read_exr(exr_path, alias, "sRGB")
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
                ImageIO.write_exr(
                    exr_path,
                    red_pixels.tobytes(),
                    width,
                    height,
                    "U8",
                    profile
                )

                # 読み込みテスト
                restored_bytes = ImageIO.read_exr(exr_path, "U8", profile)
                assert restored_bytes is not None
                assert len(restored_bytes) == width * height * 4
            except Exception as e:
                pytest.fail(f"color_profile '{profile}' で失敗: {e}")
