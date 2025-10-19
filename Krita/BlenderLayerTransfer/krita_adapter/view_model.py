from typing import TypeVar, Generic
from PyQt5.QtCore import QObject, pyqtSignal, pyqtProperty
from .model import Model
from krita import Krita, Node

T = TypeVar('T')

class Property(QObject, Generic[T]):
    valueChanged = pyqtSignal(object)

    def __init__(self, value: T = None):
        super().__init__()
        self._value = value

    def getValue(self) -> T:
        return self._value

    def setValue(self, v: T):
        if self._value != v:
            self._value = v
            self.valueChanged.emit(v)

    value = pyqtProperty(object, fget=getValue, fset=setValue, notify=valueChanged)

class ViewModel:
    """UIに紐づくプロパティを管理するクラス"""
    host: Property[str] = Property("")
    port: Property[int] = Property(0)
    directory: Property[str] = Property("")
    timeout_ping: Property[int] = Property(0)
    timeout_push_structure: Property[int] = Property(0)
    log: Property[str] = Property("")
    selected_layer: Property[Node | None] = Property(None)

    def __init__(self):
        self._setup_notifier()
        self._model = Model()
        self._setup_signal()
        self._load_from_app()

    def add_log(self, message: str, level: str = "INFO"):
        from datetime import datetime
        timestamp = datetime.now().strftime("%H:%M:%S")

        # レベルに応じて色を設定
        color = {
            "INFO": "white",
            "SUCCESS": "green",
            "WARNING": "orange",
            "ERROR": "red"
        }.get(level, "white")

        formatted_msg = f'<span style="color: {color}">[{timestamp}] [{level}] {message}</span><br>'
        self.log.setValue(self.log.getValue() + formatted_msg)

    def clear_log(self):
        self.log.setValue("")

    def _setup_signal(self):
        self.host.valueChanged.connect(self._set_host)
        self.port.valueChanged.connect(self._set_port)
        self.directory.valueChanged.connect(self._set_directory)
        self.timeout_ping.valueChanged.connect(self._set_timeout_ping)
        self.timeout_push_structure.valueChanged.connect(self._set_timeout_push_structure)

    def _setup_notifier(self):
        notifier = Krita.instance().notifier()
        notifier.imageCreated.connect(self.load_from_doc)
        notifier.viewCreated.connect(self.load_from_doc)

    def load_from_doc(self):
        if self._model.directory:
            self.directory.setValue(self._model.directory)

    def _load_from_app(self):
        if self._model.host:
            self.host.setValue(self._model.host)
        if self._model.port:
            self.port.setValue(self._model.port)
        if self._model.timeout_ping:
            self.timeout_ping.setValue(self._model.timeout_ping)
        if self._model.timeout_push_structure:
            self.timeout_push_structure.setValue(self._model.timeout_push_structure)

    def _set_host(self, host: str):
        self._model.host = host

    def _set_port(self, port: int):
        self._model.port = port

    def _set_directory(self, directory: str):
        self._model.directory = directory

    def _set_timeout_ping(self, timeout_ping: int):
        self._model.timeout_ping = timeout_ping

    def _set_timeout_push_structure(self, timeout_push_structure: int):
        self._model.timeout_push_structure = timeout_push_structure
