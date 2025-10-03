"""RPC通信用のPydanticモデル定義"""
from typing import List, Optional
from enum import Enum
from pydantic import BaseModel, Field
from layer_models import LayerNode, ErrorInfo


class SyncMode(str, Enum):
    """同期モード"""
    MERGE = "merge"
    REPLACE = "replace"
    UPDATE = "update"


class PushOptions(BaseModel):
    """レイヤー構造送信オプション"""
    include_image_data: bool = Field(default=False, description="画像データを含めるか")
    compression_level: int = Field(default=6, ge=0, le=9, description="圧縮レベル（0:無圧縮, 9:最大圧縮）")
    sync_mode: SyncMode = Field(default=SyncMode.MERGE, description="同期モード")


class PushStructureInput(BaseModel):
    """layers.pushStructure入力パラメータ"""
    structure: List[LayerNode] = Field(description="送信するレイヤー構造")
    options: Optional[PushOptions] = None


class PushStructureResult(BaseModel):
    """layers.pushStructure結果"""
    success: bool
    received_layer_count: int = Field(description="受信したレイヤー数")
    operations: Optional[List[LayerNode]] = Field(default=None, description="実行された操作リスト")
    errors: Optional[List[ErrorInfo]] = None


class PullOptions(BaseModel):
    """レイヤー構造取得オプション"""
    include_image_data: bool = Field(default=False, description="画像データを含めるか")
    layer_ids: Optional[List[str]] = Field(default=None, description="特定のレイヤーのみ取得（省略時は全レイヤー）")


class PullStructureInput(BaseModel):
    """layers.pullStructure入力パラメータ"""
    options: Optional[PullOptions] = None


class SetDirectoryInput(BaseModel):
    """setDirectory入力パラメータ"""
    directory: str = Field(description="設定するディレクトリパス")


class SetDirectoryResult(BaseModel):
    """setDirectory結果"""
    success: bool