from PyQt5.QtWidgets import *
from PyQt5.QtCore import QThread, pyqtSignal
from krita import *
import asyncio

# RPCクライアントをインポート
from .rpc_client import BlenderRPCClient

class RPCWorker(QThread):
    """RPC実行用のワーカースレッド"""
    result_ready = pyqtSignal(str)
    error_occurred = pyqtSignal(str)

    def __init__(self, method_name, host, port, *args, **kwargs):
        super().__init__()
        self.method_name = method_name
        self.host = host
        self.port = port
        self.args = args
        self.kwargs = kwargs

    def run(self):
        """メソッドを実行"""
        try:
            client = BlenderRPCClient(self.host, self.port)
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            method = getattr(client, self.method_name)
            result = loop.run_until_complete(method(*self.args, **self.kwargs))

            self.result_ready.emit(str(result))
        except Exception as e:
            self.error_occurred.emit(str(e))
        finally:
            loop.close()

class BLTDocker(DockWidget):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Blender Layer Transfer")
        self.worker = None
        self.setup_ui()

    def setup_ui(self):
        """UIを設定"""
        main_widget = QWidget(self)
        self.setWidget(main_widget)

        layout = QVBoxLayout(main_widget)

        # 接続設定
        connection_group = QGroupBox("接続設定")
        connection_layout = QGridLayout()

        # ホスト設定
        connection_layout.addWidget(QLabel("ホスト:"), 0, 0)
        self.host_edit = QLineEdit("localhost")
        connection_layout.addWidget(self.host_edit, 0, 1)

        # ポート設定
        connection_layout.addWidget(QLabel("ポート:"), 1, 0)
        self.port_spinbox = QSpinBox()
        self.port_spinbox.setRange(1024, 65535)
        self.port_spinbox.setValue(50051)
        connection_layout.addWidget(self.port_spinbox, 1, 1)

        connection_group.setLayout(connection_layout)
        layout.addWidget(connection_group)

        # RPC操作ボタン
        operations_group = QGroupBox("操作")
        operations_layout = QVBoxLayout()

        # Pingボタン
        self.ping_button = QPushButton("Ping")
        self.ping_button.clicked.connect(self.send_ping)
        operations_layout.addWidget(self.ping_button)

        # ディレクトリ設定ボタン
        dir_layout = QHBoxLayout()
        self.set_dir_button = QPushButton("ディレクトリ設定")
        self.set_dir_button.clicked.connect(self.set_directory)
        dir_layout.addWidget(self.set_dir_button)
        self.dir_edit = QLineEdit()
        dir_layout.addWidget(self.dir_edit)
        operations_layout.addLayout(dir_layout)

        # レイヤー構造送信ボタン
        self.push_structure_button = QPushButton("レイヤー構造を送信")
        self.push_structure_button.clicked.connect(self.push_structure)
        operations_layout.addWidget(self.push_structure_button)

        # 画像保存ボタン
        save_layout = QHBoxLayout()
        self.save_images_button = QPushButton("画像を保存")
        self.save_images_button.clicked.connect(self.save_all_images)
        save_layout.addWidget(self.save_images_button)
        self.save_dir_edit = QLineEdit()
        save_layout.addWidget(self.save_dir_edit)
        operations_layout.addLayout(save_layout)

        operations_group.setLayout(operations_layout)
        layout.addWidget(operations_group)

        # ログ表示
        log_group = QGroupBox("ログ")
        log_layout = QVBoxLayout()
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        # self.log_text.setMaximumHeight(150)
        log_layout.addWidget(self.log_text)
        log_group.setLayout(log_layout)
        layout.addWidget(log_group)

        layout.addStretch()

    def log(self, message: str):
        """ログメッセージを追加"""
        self.log_text.append(message)

    def send_ping(self):
        """Pingを送信"""
        self.log("Ping送信中...")
        self.execute_rpc("ping", "test ping")

    def set_directory(self):
        """ディレクトリを設定"""
        directory = self.dir_edit.text()
        if not directory:
            self.log("エラー: ディレクトリを入力してください")
            return
        self.log(f"ディレクトリ設定中: {directory}")
        self.execute_rpc("set_directory", directory)

    def push_structure(self):
        """現在のレイヤー構造を送信"""
        try:
            # Kritaのレイヤー構造を取得する処理をここに実装
            self.log("レイヤー構造送信中...")
            # TODO: Kritaからレイヤー情報を取得
            layers = []  # 仮のデータ
            self.execute_rpc("push_structure", layers)
        except Exception as e:
            self.log(f"エラー: {e}")

    def save_all_images(self):
        """全画像を保存"""
        directory = self.save_dir_edit.text()
        if not directory:
            self.log("エラー: 保存先ディレクトリを入力してください")
            return
        self.log(f"画像保存中: {directory}")
        self.execute_rpc("save_all_images", directory)

    def execute_rpc(self, method_name: str, *args, **kwargs):
        """RPCメソッドを実行"""
        if self.worker and self.worker.isRunning():
            self.log("エラー: 別の処理が実行中です")
            return

        host = self.host_edit.text()
        port = self.port_spinbox.value()

        self.worker = RPCWorker(method_name, host, port, *args, **kwargs)
        self.worker.result_ready.connect(self.handle_result)
        self.worker.error_occurred.connect(self.handle_error)
        self.worker.start()

    def handle_result(self, result: str):
        """RPC結果を処理"""
        self.log(f"結果: {result}")

    def handle_error(self, error: str):
        """RPCエラーを処理"""
        self.log(f"エラー: {error}")

    def canvasChanged(self, canvas):
        pass

    def closeEvent(self, event):
        """ウィジェット終了時の処理"""
        if self.worker and self.worker.isRunning():
            self.worker.quit()
            self.worker.wait()
        super().closeEvent(event)
