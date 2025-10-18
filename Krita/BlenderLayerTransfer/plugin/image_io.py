# -*- coding: utf-8 -*-

from __future__ import annotations

import os
from enum import Enum
from functools import lru_cache
from pathlib import Path
import numpy as np
import OpenImageIO as oiio


class ColorDepth(Enum):
    U8 = "U8"
    U16 = "U16"
    F16 = "F16"
    F32 = "F32"


class ImageIO:
    LINEAR_REC709 = "lin_rec709"
    _DEPTH_ALIASES = {
        "8BIT": ColorDepth.U8,
        "UINT8": ColorDepth.U8,
        "U8": ColorDepth.U8,
        "U16": ColorDepth.U16,
        "16BIT": ColorDepth.U16,
        "UINT16": ColorDepth.U16,
        "F16": ColorDepth.F16,
        "16BITFLOAT": ColorDepth.F16,
        "HALF": ColorDepth.F16,
        "F32": ColorDepth.F32,
        "32BITFLOAT": ColorDepth.F32,
        "FLOAT": ColorDepth.F32,
    }
    _CONFIG_PATH = Path(__file__).with_name("config.ocio")

    @staticmethod
    def write_exr(
        file_path: str,
        pixel_bytes: bytes,
        width: int,
        height: int,
        color_depth: str,
        color_profile: str,
    ) -> bool:
        # file_pathのディレクトリが存在することを確認
        directory = os.path.dirname(file_path)
        assert not directory or os.path.exists(directory), f"ディレクトリが存在しません: {directory}"

        # color_depthが有効な値であることを確認
        normalized = ImageIO._DEPTH_ALIASES.get(color_depth.upper().replace(" ", "").replace("-", ""))
        assert normalized is not None, f"無効なcolor_depthです: {color_depth}"
        assert isinstance(normalized, ColorDepth), f"正規化後の値がColorDepthではありません: {normalized}"

        if normalized == ColorDepth.U8:
            arr = np.frombuffer(pixel_bytes, dtype=np.uint8).reshape(height, width, 4)
        elif normalized == ColorDepth.U16:
            arr = np.frombuffer(pixel_bytes, dtype=np.uint16).reshape(height, width, 4)
        elif normalized == ColorDepth.F16:
            arr = np.frombuffer(pixel_bytes, dtype=np.float16).reshape(height, width, 4)
        else:
            arr = np.frombuffer(pixel_bytes, dtype=np.float32).reshape(height, width, 4)

        bgra = arr.astype(np.float16, copy=False)
        if normalized in (ColorDepth.U8, ColorDepth.U16):
            bgra /= 255.0
        rgba = bgra[..., [2, 1, 0, 3]].copy()  # メモリ連続性を保証

        spec = oiio.ImageSpec(width, height, 4, oiio.HALF)
        img = oiio.ImageBuf(spec)
        img.set_pixels(oiio.ROI.All, rgba)

        # Kritaのカラープロファイルに基づいてソースカラースペースを決定
        source_space = ImageIO._resolve_doc_space(color_profile, prefer_linear=False)
        img = oiio.ImageBufAlgo.colorconvert(img, source_space, ImageIO.LINEAR_REC709)

        # ImageBufを使ってEXRを書き出し
        img.write(file_path)
        return True

    @staticmethod
    def read_exr(
        file_path: str,
        target_color_depth: str,
        color_profile: str,
    ) -> bytes | None:
        # ファイルの存在確認
        assert os.path.exists(file_path), f"ファイルが存在しません"

        # target_color_depthが有効な値であることを確認
        normalized = ImageIO._DEPTH_ALIASES.get(target_color_depth.upper().replace(" ", "").replace("-", ""))
        assert normalized is not None, f"無効なcolor_depthです: {target_color_depth}"
        assert isinstance(normalized, ColorDepth), f"正規化後の値がColorDepthではありません: {normalized}"

        # EXRファイルを読み込み (Linear Rec.709)
        inp = oiio.ImageInput.open(file_path)
        if not inp:
            raise RuntimeError("OpenImageIOでファイルを開けませんでした")

        try:
            spec = inp.spec()
            width, height = spec.width, spec.height
            img = oiio.ImageBuf(file_path)
        finally:
            inp.close()

        # Linear Rec.709 → Kritaのカラースペースに変換
        target_space = ImageIO._resolve_doc_space(color_profile, prefer_linear=False)
        img = oiio.ImageBufAlgo.colorconvert(img, ImageIO.LINEAR_REC709, target_space)

        # RGBAデータを取得
        rgba = img.get_pixels(oiio.HALF)
        rgba = np.array(rgba, dtype=np.float32).reshape(height, width, 4)

        # RGBA → BGRA変換
        bgra = rgba[..., [2, 1, 0, 3]]

        # ビット深度に応じて変換
        if normalized in (ColorDepth.U8, ColorDepth.U16):
            bgra = np.clip(bgra * 255.0, 0, 255)

        if normalized == ColorDepth.U8:
            bgra = bgra.astype(np.uint8)
        elif normalized == ColorDepth.U16:
            bgra = bgra.astype(np.uint16)
        elif normalized == ColorDepth.F16:
            bgra = bgra.astype(np.float16)
        else:
            bgra = bgra.astype(np.float32)

        return bgra.tobytes()

    @staticmethod
    def _resolve_doc_space(color_profile: str, prefer_linear: bool) -> str:
        profile = (color_profile or "").lower()
        if "acescg" in profile:
            return "ACEScg"
        if "aces" in profile:
            return "ACES2065-1" if prefer_linear else "ACEScg"
        if "p3" in profile:
            return "lin_displayp3" if prefer_linear else "srgb"
        if "2020" in profile:
            return "lin_rec2020" if prefer_linear else "srgb"
        if "xyz" in profile:
            return ImageIO.LINEAR_REC709
        if "linear" in profile and ("709" in profile or "srgb" in profile):
            return ImageIO.LINEAR_REC709
        if "srgb" in profile:
            return ImageIO.LINEAR_REC709 if prefer_linear else "sRGB"
        if "709" in profile:
            return ImageIO.LINEAR_REC709 if prefer_linear else "sRGB"
        return ImageIO.LINEAR_REC709 if prefer_linear else "sRGB"

    @classmethod
    @lru_cache(maxsize=1)
    def _get_color_config(cls):
        if cls._CONFIG_PATH.exists():
            return oiio.ColorConfig(str(cls._CONFIG_PATH))
        return oiio.ColorConfig()
