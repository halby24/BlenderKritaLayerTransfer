"""Kritaレイヤー構造のPydanticデータモデル"""
from typing import Optional, List, Any, Dict
from enum import Enum
from pydantic import BaseModel, Field, ConfigDict


class LayerType(str, Enum):
    """レイヤータイプ"""
    PAINT = "paint"
    GROUP = "group"
    FILL = "fill"


class BlendMode(str, Enum):
    """ブレンドモード"""
    NORMAL = "normal"
    MULTIPLY = "multiply"
    SCREEN = "screen"
    OVERLAY = "overlay"
    SOFT_LIGHT = "soft_light"
    HARD_LIGHT = "hard_light"
    COLOR_DODGE = "color_dodge"
    COLOR_BURN = "color_burn"
    DARKEN = "darken"
    LIGHTEN = "lighten"
    ADD = "add"
    SUBTRACT = "subtract"
    DIFFERENCE = "difference"
    EXCLUSION = "exclusion"
    HUE = "hue"
    SATURATION = "saturation"
    COLOR = "color"
    LUMINOSITY = "luminosity"
    LINEAR_DODGE = "linear_dodge"
    LINEAR_BURN = "linear_burn"
    LINEAR_LIGHT = "linear_light"
    VIVID_LIGHT = "vivid_light"
    PIN_LIGHT = "pin_light"
    HARD_MIX = "hard_mix"
    PASS_THROUGH = "pass_through"


class MaskType(str, Enum):
    """マスクタイプ"""
    TRANSPARENCY = "transparency"
    SELECTION = "selection"
    LOCAL_SELECTION = "local_selection"


class Vector2D(BaseModel):
    """2次元ベクトル"""
    x: float
    y: float


class Rectangle(BaseModel):
    """矩形領域"""
    x: float = Field(description="左上X座標")
    y: float = Field(description="左上Y座標")
    width: float = Field(ge=0, description="幅")
    height: float = Field(ge=0, description="高さ")


class LayerImage(BaseModel):
    """レイヤー画像データ"""
    width: int = Field(gt=0, description="画像の幅（ピクセル）")
    height: int = Field(gt=0, description="画像の高さ（ピクセル）")


class LayerMask(BaseModel):
    """レイヤーマスク"""
    enabled: bool = Field(description="マスクの有効/無効")
    type: MaskType = Field(description="マスクタイプ")
    linked: bool = Field(default=True, description="レイヤーとのリンク")
    data: Optional[LayerImage] = None


class LayerNode(BaseModel):
    """レイヤーノード（再帰的構造）"""
    model_config = ConfigDict(use_enum_values=True)

    id: str = Field(description="レイヤーの一意識別子")
    name: str = Field(description="レイヤー名")
    type: LayerType
    visible: bool = Field(default=True, description="表示/非表示")
    opacity: float = Field(default=1.0, ge=0.0, le=1.0, description="不透明度（0.0-1.0）")
    blend_mode: BlendMode = Field(default=BlendMode.NORMAL, description="ブレンドモード")
    children: Optional[List["LayerNode"]] = Field(default=None, description="子レイヤーのリスト（グループレイヤーの場合）")
    mask: Optional[LayerMask] = None


class ErrorInfo(BaseModel):
    """エラー情報"""
    code: str = Field(description="エラーコード")
    message: str = Field(description="エラーメッセージ")
    details: Optional[Dict[str, Any]] = Field(default=None, description="詳細情報")


class LayerTree(BaseModel):
    """レイヤーツリー全体"""
    root_layers: List[LayerNode] = Field(description="ルートレイヤーのリスト")
