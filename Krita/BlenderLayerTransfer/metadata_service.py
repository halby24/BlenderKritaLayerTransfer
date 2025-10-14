from __future__ import annotations

import json
from typing import Callable, Dict, Optional

from PyQt5.QtCore import QByteArray
from PyKrita.krita import Document


class DocumentMetadataService:
    """Wrapper around Krita document annotations used by Blender Layer Transfer."""

    def __init__(self, logger: Optional[Callable[[str, str], None]] = None):
        self._logger: Callable[[str, str], None] = logger or (lambda *_args, **_kwargs: None)

    def set_logger(self, logger: Callable[[str, str], None]) -> None:
        """Update logger callback used for reporting metadata operations."""
        self._logger = logger

    def get_save_directory(self, doc: Document) -> Optional[str]:
        """Return saved directory path stored in document metadata, if any."""
        try:
            annotation = doc.annotation("blt_save_directory")
            if not annotation:
                return None
            raw_data = annotation.data()
            json_str = raw_data.decode("utf-8") if isinstance(raw_data, bytes) else str(raw_data)
            data = json.loads(json_str)
            return data.get("directory")
        except Exception:
            self._logger("メタデータ取得失敗", "WARNING")
            return None

    def set_save_directory(self, doc: Document, directory: str) -> bool:
        """Persist directory path into document metadata."""
        try:
            payload = json.dumps({"directory": directory})
            doc.setAnnotation(
                "blt_save_directory",
                "Blender Layer Transfer Save Directory",
                QByteArray(payload.encode()),
            )
            return True
        except Exception as exc:
            self._logger(f"メタデータ保存失敗: {str(exc)}", "ERROR")
            return False

    def get_timeouts(self, doc: Document) -> Dict[str, float]:
        """Load timeout settings from document metadata."""
        try:
            annotation = doc.annotation("blt_timeout_settings")
            if not annotation:
                return {}
            raw_data = annotation.data()
            json_str = raw_data.decode("utf-8") if isinstance(raw_data, bytes) else str(raw_data)
            return json.loads(json_str)
        except Exception:
            return {}

    def set_timeouts(self, doc: Document, timeouts: Dict[str, float]) -> bool:
        """Store timeout settings into document metadata."""
        try:
            payload = json.dumps(timeouts)
            doc.setAnnotation(
                "blt_timeout_settings",
                "Blender Layer Transfer Timeout Settings",
                QByteArray(payload.encode()),
            )
            return True
        except Exception as exc:
            self._logger(f"タイムアウト設定のメタデータ保存失敗: {str(exc)}", "ERROR")
            return False

    def get_last_export(self, doc: Document) -> Dict[str, float]:
        """Return the last export timestamps dictionary from metadata."""
        try:
            annotation = doc.annotation("blt_last_export")
            if not annotation:
                return {}
            raw_data = annotation.data()
            json_str = raw_data.decode("utf-8") if isinstance(raw_data, bytes) else str(raw_data)
            return json.loads(json_str)
        except Exception:
            return {}

    def set_last_export(self, doc: Document, last_export: Dict[str, float]) -> bool:
        """Persist last export timestamps dictionary into metadata."""
        try:
            payload = json.dumps(last_export)
            doc.setAnnotation(
                "blt_last_export",
                "Blender Layer Transfer Last Export Times",
                QByteArray(payload.encode()),
            )
            return True
        except Exception as exc:
            self._logger(f"エクスポート時刻メタデータ保存失敗: {str(exc)}", "ERROR")
            return False

    def get_last_import(self, doc: Document) -> Dict[str, float]:
        """Return the last import timestamps dictionary from metadata."""
        try:
            annotation = doc.annotation("blt_last_import")
            if not annotation:
                return {}
            raw_data = annotation.data()
            json_str = raw_data.decode("utf-8") if isinstance(raw_data, bytes) else str(raw_data)
            return json.loads(json_str)
        except Exception:
            return {}

    def set_last_import(self, doc: Document, layer_id: str, import_time: float) -> bool:
        """Update the last import timestamp for a single layer."""
        try:
            annotation = doc.annotation("blt_last_import")
            if annotation:
                raw_data = annotation.data()
                json_str = raw_data.decode("utf-8") if isinstance(raw_data, bytes) else str(raw_data)
                last_import = json.loads(json_str)
            else:
                last_import = {}

            last_import[layer_id] = import_time
            payload = json.dumps(last_import)
            doc.setAnnotation(
                "blt_last_import",
                "Blender Layer Transfer Last Import Times",
                QByteArray(payload.encode()),
            )
            return True
        except Exception as exc:
            self._logger(f"読み込み時刻メタデータ保存失敗: {str(exc)}", "ERROR")
            return False
