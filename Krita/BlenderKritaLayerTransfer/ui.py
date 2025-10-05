from PyQt5.QtWidgets import *
from krita import *

# 処理部分をインポート
from .operations import Operations


class BLTDocker(DockWidget):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Blender Layer Transfer")
        self.operations = Operations()
        self.setup_ui()
        self.setup_operations()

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
        self.ping_button.clicked.connect(self.operations.action_ping)
        operations_layout.addWidget(self.ping_button)

        # ディレクトリ設定ボタン
        dir_layout = QHBoxLayout()
        self.dir_edit = QLineEdit()
        dir_layout.addWidget(self.dir_edit)
        self.set_dir_button = QPushButton("ディレクトリ設定")
        self.set_dir_button.clicked.connect(self.operations.action_set_directory)
        dir_layout.addWidget(self.set_dir_button)
        operations_layout.addLayout(dir_layout)

        # レイヤー構造送信ボタン
        self.push_structure_button = QPushButton("レイヤー構造を送信")
        self.push_structure_button.clicked.connect(self.operations.action_push_structure)
        operations_layout.addWidget(self.push_structure_button)

        # 画像読み込みボタン
        load_layout = QHBoxLayout()
        self.load_dir_edit = QLineEdit()
        load_layout.addWidget(self.load_dir_edit)
        self.load_images_button = QPushButton("Blenderから画像を読み込み")
        self.load_images_button.clicked.connect(self.operations.action_load_images)
        load_layout.addWidget(self.load_images_button)
        operations_layout.addLayout(load_layout)

        operations_group.setLayout(operations_layout)
        layout.addWidget(operations_group)

        # ログ表示
        log_group = QGroupBox("ログ")
        log_layout = QVBoxLayout()
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        log_layout.addWidget(self.log_text)
        log_group.setLayout(log_layout)
        layout.addWidget(log_group)

        layout.addStretch()
    
    def setup_operations(self):
        """Operationsの設定"""
        # ログコールバック
        self.operations.set_log_callback(lambda msg: self.log_text.append(msg))
        
        # UI値取得コールバック
        self.operations.set_ui_getter("host", lambda: self.host_edit.text())
        self.operations.set_ui_getter("port", lambda: self.port_spinbox.value())
        self.operations.set_ui_getter("directory", lambda: self.dir_edit.text())
        self.operations.set_ui_getter("load_directory", lambda: self.load_dir_edit.text())

    def canvasChanged(self, canvas):
        pass

    def closeEvent(self, event):
        """ウィジェット終了時の処理"""
        self.operations.cleanup()
        super().closeEvent(event)