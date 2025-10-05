from typing import Any, TypedDict
from PyQt5.QtCore import QObject, pyqtSignal, QReadWriteLock

class ContextData(TypedDict, total=False):
    image_magic_path: str

class GlobalContext(QObject):
    changed = pyqtSignal(str, object)  # (key, value)

    def __init__(self):
        super().__init__()
        self._lock = QReadWriteLock()
        self._data: ContextData = {}

    def get(self, key: str, default: Any = None):
        self._lock.lockForRead()
        try:
            return self._data.get(key, default)
        finally:
            self._lock.unlock()

    def set(self, key: str, value: Any):
        self._lock.lockForWrite()
        try:
            self._data[key] = value
        finally:
            self._lock.unlock()
        self.changed.emit(key, value)

ctx = GlobalContext()
