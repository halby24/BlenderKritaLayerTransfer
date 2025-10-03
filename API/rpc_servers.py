"""RPCサーバー実装（Blender/ペイントツール共通）"""
from typing import Optional, Callable, Dict, Any
import threading
import asyncio
import signal
import os
from enum import Enum
from tabella import Tabella
from protocols import BlenderServerProtocol, PainterServerProtocol, CommonServerProtocol


class ServerStatus(Enum):
    """サーバー状態"""
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    ERROR = "error"


class BaseRPCServer:
    """RPCサーバー基底クラス"""

    def __init__(
        self,
        implementation: CommonServerProtocol,
        host: str = "localhost",
        port: int = 9000,
        title: str = "RPC Server",
        version: str = "1.0.0",
        status_callback: Optional[Callable[[ServerStatus, Optional[Dict[str, Any]]], None]] = None
    ):
        self.impl = implementation
        self.host = host
        self.port = port
        self.title = title
        self.version = version
        self.status_callback = status_callback
        self.status = ServerStatus.STOPPED
        self.app: Optional[Tabella] = None
        self._server_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._thread_pid: Optional[int] = None

        # サーバーを自動起動
        self._start_server()

    def _notify_status(self, status: ServerStatus, details: Optional[Dict[str, Any]] = None):
        """ステータス変更を通知"""
        self.status = status
        if self.status_callback:
            self.status_callback(status, details)

    def _register_common_methods(self):
        """共通メソッドを登録"""
        if self.app:
            self.app.method()(self.impl.set_directory)

    def _register_specific_methods(self):
        """サブクラスで実装する固有メソッドの登録"""
        pass

    def _run_server(self):
        """サーバーを別スレッドで実行"""
        try:
            # スレッドのPIDを保存
            self._thread_pid = os.getpid()

            # asyncioイベントループを作成
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            # Tabellaアプリケーションを作成
            self.app = Tabella(title=self.title, version=self.version)
            self._register_common_methods()
            self._register_specific_methods()

            self._notify_status(ServerStatus.RUNNING, {"host": self.host, "port": self.port})

            # 停止イベントを監視しながらサーバーを実行
            if not self._stop_event.is_set():
                self.app.run(host=self.host, port=self.port)
        except Exception as e:
            self._notify_status(ServerStatus.ERROR, {"error": str(e)})
        finally:
            self._notify_status(ServerStatus.STOPPED)
            if 'loop' in locals():
                loop.close() # type: ignore

    def _start_server(self):
        """サーバーを起動"""
        if self.status == ServerStatus.RUNNING:
            return

        self._notify_status(ServerStatus.STARTING)
        self._stop_event.clear()

        # サーバーを別スレッドで起動
        self._server_thread = threading.Thread(target=self._run_server, daemon=True)
        self._server_thread.start()

    def _stop_server(self):
        """サーバーを停止"""
        if self.status != ServerStatus.RUNNING:
            return

        try:
            self._notify_status(ServerStatus.STOPPING)

            # 停止イベントをセット
            self._stop_event.set()

            # スレッドにシグナルを送信（Windowsでは動作しない可能性がある）
            if self._thread_pid and hasattr(signal, 'SIGINT'):
                try:
                    os.kill(self._thread_pid, signal.SIGINT)
                except:
                    pass

            # スレッドの終了を待つ（タイムアウト付き）
            if self._server_thread:
                self._server_thread.join(timeout=2.0)
                if self._server_thread.is_alive():
                    # スレッドがまだ生きている場合は強制終了
                    print(f"Warning: Server thread did not stop gracefully")
                self._server_thread = None

            self.app = None
            self._thread_pid = None

        except Exception as e:
            self._notify_status(ServerStatus.ERROR, {"error": f"Stop failed: {str(e)}"})

    def set_host_port(self, host: str, port: int):
        """ホストとポートを変更して再起動"""
        if self.host == host and self.port == port:
            return

        self.host = host
        self.port = port

        # サーバーが起動中の場合は再起動
        if self.status == ServerStatus.RUNNING:
            self._stop_server()
            # 少し待つ（ポート開放待ち）
            import time
            time.sleep(1.0)
            self._start_server()

    def stop(self):
        """サーバーを停止（公開メソッド）"""
        self._stop_server()


class BlenderServer(BaseRPCServer):
    """Blender RPCサーバー（Protocol実装を注入）"""

    def __init__(
        self,
        implementation: BlenderServerProtocol,
        host: str = "localhost",
        port: int = 9002,
        title: str = "Blender RPC Server",
        version: str = "1.0.0",
        status_callback: Optional[Callable[[ServerStatus, Optional[Dict[str, Any]]], None]] = None
    ):
        super().__init__(implementation, host, port, title, version, status_callback)
        self.impl: BlenderServerProtocol = implementation

    def _register_specific_methods(self):
        """Blender固有メソッドを登録"""
        if self.app:
            self.app.method(name="layers.pullStructure")(self.impl.layers_pull_structure)


class PainterServer(BaseRPCServer):
    """ペイントツールRPCサーバー（Protocol実装を注入）"""

    def __init__(
        self,
        implementation: PainterServerProtocol,
        host: str = "localhost",
        port: int = 9001,
        title: str = "Painter RPC Server",
        version: str = "1.0.0",
        status_callback: Optional[Callable[[ServerStatus, Optional[Dict[str, Any]]], None]] = None
    ):
        super().__init__(implementation, host, port, title, version, status_callback)
        self.impl: PainterServerProtocol = implementation

    def _register_specific_methods(self):
        """ペイントツール固有メソッドを登録"""
        if self.app:
            self.app.method(name="layers.pushStructure")(self.impl.layers_push_structure)
