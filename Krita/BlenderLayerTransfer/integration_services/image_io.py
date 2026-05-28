# -*- coding: utf-8 -*-

from __future__ import annotations

import os
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Any
import numpy as np
from numpy.typing import NDArray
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
    def write_image(
        file_path: str,
        pixel_bytes: bytes,
        width: int,
        height: int,
        color_depth: str,
        color_profile: str,
    ) -> bool:
        file_path += ".png"
        # file_pathのディレクトリが存在することを確認
        directory = os.path.dirname(file_path)
        assert not directory or os.path.exists(directory), f"ディレクトリが存在しません: {directory}"

        # BGRA->RGBA, 16bitに変換
        oiio_type, np_type = ImageIO._color_depth_to_types(color_depth)
        arr = np.frombuffer(pixel_bytes, dtype=np_type).reshape((height, width, 4))

        # 16bit PNGとして出力
        spec = oiio.ImageSpec(width, height, 4, oiio_type)
        spec.attribute("png:bitdepth", 16)
        # カラープロファイル名を正規化してメタデータに保存
        normalized_profile = ImageIO._create_color_profile_name(color_profile)
        spec.attribute("ColorSpace", normalized_profile)
        spec.attribute("oiio:UnassociatedAlpha", 1)

        img = oiio.ImageBuf(spec)
        img.set_pixels(oiio.ROI.All, arr)
        img = oiio.ImageBufAlgo.channels(img, (2, 1, 0, 3), newchannelnames=("R", "G", "B", "A"))

        img.write(file_path)
        return True

    @staticmethod
    def read_image(
        file_path: str,
        target_color_depth: str,
    ) -> bytes:
        # ファイルの存在確認
        assert os.path.exists(file_path), f"ファイルが存在しません"
        oiio_type, _ = ImageIO._color_depth_to_types(target_color_depth)

        # PNGファイルを読み込み
        config = oiio.ImageSpec()
        config.attribute("oiio:UnassociatedAlpha", 1)
        inp = oiio.ImageInput.open(file_path)
        if not inp:
            raise RuntimeError("OpenImageIOでファイルを開けませんでした")
        try:
            img = oiio.ImageBuf(file_path, 0, 0, config)
        finally:
            inp.close()

        # RGBA->BGRA
        img = oiio.ImageBufAlgo.channels(img, (2, 1, 0, 3), newchannelnames=("B", "G", "R", "A"))

        np_array = img.get_pixels(oiio_type)
        assert np_array is not None, "np_arrayがNoneです"
        return np_array.tobytes()

    @staticmethod
    def _get_rgb_roi():
        rgb_roi = oiio.ROI()
        rgb_roi.chbegin = 0
        rgb_roi.chend = 2
        return rgb_roi

    @staticmethod
    def _create_color_profile_name(color_profile: str) -> str:
        """Kritaのcolor profile名を一般的なカラープロファイル名に変換

        Args:
            color_profile: Kritaから取得したcolor profile名

        Returns:
            一般的なカラープロファイル名 (sRGB, Display P3, Rec.2020, ACEScg など)
        """
        profile = (color_profile or "").lower()

        if "acescg" in profile:
            return "ACEScg"
        if "aces" in profile:
            return "ACES2065-1"
        if "display" in profile and "p3" in profile:
            return "Display P3"
        if "p3" in profile:
            return "Display P3"
        if "2020" in profile or "rec2020" in profile or "rec.2020" in profile:
            return "Rec.2020"
        if "709" in profile or "rec709" in profile or "rec.709" in profile:
            return "Rec.709"
        if "srgb" in profile or "sRGB" in color_profile:
            return "sRGB"
        if "adobe" in profile and "rgb" in profile:
            return "Adobe RGB"
        if "prophoto" in profile:
            return "ProPhoto RGB"

        # デフォルトはsRGB
        return "sRGB"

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

    @staticmethod
    def _color_depth_to_types(color_depth_str: str):
        # target_color_depthが有効な値であることを確認
        depth = ImageIO._DEPTH_ALIASES.get(color_depth_str.upper().replace(" ", "").replace("-", ""))
        assert depth is not None, f"無効なcolor_depthです: {color_depth_str}"
        assert isinstance(depth, ColorDepth), f"正規化後の値がColorDepthではありません: {depth}"

        if depth == ColorDepth.U8:
            return (oiio.UINT8, np.uint8)
        elif depth == ColorDepth.U16:
            return (oiio.UINT16, np.uint16)
        elif depth == ColorDepth.F16:
            return (oiio.HALF, np.float16)
        else:
            return (oiio.FLOAT, np.float32)

    @classmethod
    @lru_cache(maxsize=1)
    def _get_color_config(cls):
        if cls._CONFIG_PATH.exists():
            return oiio.ColorConfig(str(cls._CONFIG_PATH))
        return oiio.ColorConfig()
