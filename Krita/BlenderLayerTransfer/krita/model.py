from dataclasses import dataclass
from datetime import datetime
import json
import struct
from typing import Type, TypeAlias, TypeVar, cast
from .constants import PLUGIN_NAME
from krita import Krita
from PyKrita.krita import Document
from PyQt5.QtCore import QByteArray

StoreType: TypeAlias = str | int | float
T = TypeVar("T", int, float, str)

@dataclass
class Model:
    _STORE_KEY = PLUGIN_NAME
    _DIRECTORY = "directory"
    _HOST = "host"
    _PORT = "port"
    _TIMEOUT_PING = "timeout_ping"
    _TIMEOUT_PUSH_STRUCTURE = "timeout_push_structure"
    _LAST_UPDATED = "last_updated"

    @property
    def directory(self) -> str | None:
        return self._get_from_doc(self._DIRECTORY, str)

    @directory.setter
    def directory(self, directory: str):
        self._set_to_doc(self._DIRECTORY, directory)

    @property
    def host(self) -> str | None:
        return self._get_from_app(self._HOST, str)

    @host.setter
    def host(self, host: str):
        self._set_to_app(self._HOST, host)

    @property
    def port(self) -> int | None:
        return self._get_from_app(self._PORT, int)

    @port.setter
    def port(self, port: int):
        self._set_to_app(self._PORT, port)

    @property
    def timeout_ping(self) -> int | None:
        return self._get_from_app(self._TIMEOUT_PING, int)

    @timeout_ping.setter
    def timeout_ping(self, timeout_ping: int):
        self._set_to_app(self._TIMEOUT_PING, timeout_ping)

    @property
    def timeout_push_structure(self) -> int | None:
        return self._get_from_app(self._TIMEOUT_PUSH_STRUCTURE, int)

    @timeout_push_structure.setter
    def timeout_push_structure(self, timeout_push_structure: int):
        self._set_to_app(self._TIMEOUT_PUSH_STRUCTURE, timeout_push_structure)

    @property
    def last_updated(self) -> dict[str, datetime]:
        data = self._get_from_doc(self._LAST_UPDATED, str)
        if not data:
            return {}

        json_data = json.loads(data)
        return {key: datetime.fromisoformat(value) for key, value in json_data.items()}

    @last_updated.setter
    def last_updated(self, last_updated: dict[str, datetime]):
        json_data = {key: value.isoformat() for key, value in last_updated.items()}
        self._set_to_doc(self._LAST_UPDATED, json.dumps(json_data))

    def update_last_updated(self, layer_id: str, timestamp: datetime | None = None):
        if timestamp is None:
            timestamp = datetime.now()

        current = self.last_updated
        current[layer_id] = timestamp
        self.last_updated = current

    @staticmethod
    def _app() -> Krita:
        return Krita.instance()

    @staticmethod
    def _doc() -> Document | None:
        return Model._app().activeDocument()

    @staticmethod
    def _get_from_doc(key: str, type: Type[T]) -> T | None:
        doc = Model._doc()
        if not doc:
            return None
        byteArray = doc.annotation(key)
        if not byteArray:
            return None
        return Model._decode_bytes(byteArray.data(), type)

    @staticmethod
    def _set_to_doc(key: str, value: StoreType):
        doc = Model._doc()
        if not doc:
            return None
        byteArray = Model._encode_value(value)
        doc.setAnnotation(key, "", byteArray)
        return True

    @staticmethod
    def _get_from_app(key: str, type: Type[T]) -> T | None:
        if not Model._app():
            return None
        value = Model._app().readSetting(Model._STORE_KEY, key, "")
        if not value:
            return None
        return Model._parse_string(value, type)

    @staticmethod
    def _set_to_app(key: str, value: StoreType):
        if isinstance(value, str):
            writeValue = value
        elif isinstance(value, int):
            writeValue = str(value)
        else:
            writeValue = str(value)
        Model._app().writeSetting(Model._STORE_KEY, key, writeValue)

    @staticmethod
    def _decode_bytes(data: bytes, type: Type[T]) -> T:
        """バイト列を指定された型に変換"""
        if type == str:
            returnValue = data.decode("utf-8")
        elif type == int:
            returnValue = struct.unpack("i", data)[0]
        elif type == float:
            returnValue = struct.unpack("d", data)[0]
        else:
            raise ValueError(f"Unsupported type: {type}")
        return cast(T, returnValue)

    @staticmethod
    def _encode_value(value: StoreType) -> QByteArray:
        """値をQByteArrayに変換"""
        if isinstance(value, str):
            return QByteArray(value.encode("utf-8"))
        elif isinstance(value, int):
            return QByteArray(struct.pack("i", value))
        else:
            return QByteArray(struct.pack("d", value))

    @staticmethod
    def _parse_string(value: str, type: Type[T]) -> T:
        """文字列を指定された型に変換"""
        if type == str:
            returnValue = value
        elif type == int:
            returnValue = int(value)
        elif type == float:
            returnValue = float(value)
        else:
            raise ValueError(f"Unsupported type: {type}")
        return cast(T, returnValue)
