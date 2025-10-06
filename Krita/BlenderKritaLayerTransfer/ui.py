from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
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
        self.ping_button = QPushButton("接続確認")
        self.ping_button.clicked.connect(self.operations.action_ping)
        operations_layout.addWidget(self.ping_button)

        # ディレクトリ設定欄
        dir_label = QLabel("画像ディレクトリ:")
        operations_layout.addWidget(dir_label)

        # ディレクトリ入力とフォルダ選択ボタンを横に配置
        dir_layout = QHBoxLayout()
        self.dir_edit = QLineEdit()
        dir_layout.addWidget(self.dir_edit)

        self.browse_button = QPushButton("...")
        self.browse_button.setMaximumWidth(30)
        self.browse_button.clicked.connect(self.browse_directory)
        dir_layout.addWidget(self.browse_button)

        operations_layout.addLayout(dir_layout)

        # レイヤー構造送信ボタン
        self.push_structure_button = QPushButton("レイヤー構造を送信")
        self.push_structure_button.clicked.connect(self.operations.action_push_structure)
        operations_layout.addWidget(self.push_structure_button)

        # 画像読み込みボタン
        self.load_images_button = QPushButton("Blenderから画像を読み込み")
        self.load_images_button.clicked.connect(self.operations.action_load_images)
        operations_layout.addWidget(self.load_images_button)

        operations_group.setLayout(operations_layout)
        layout.addWidget(operations_group)
        
        # デバッグ設定
        debug_group = QGroupBox("デバッグ")
        debug_layout = QVBoxLayout()
        
        # debugpyボタン
        self.debugpy_button = QPushButton("デバッガーを起動 (Port 5678)")
        self.debugpy_button.clicked.connect(self.operations.action_run_debugpy)
        debug_layout.addWidget(self.debugpy_button)
        
        debug_group.setLayout(debug_layout)
        layout.addWidget(debug_group)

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
        # UI値取得コールバック
        self.operations.set_ui_getter("host", lambda: self.host_edit.text())
        self.operations.set_ui_getter("port", lambda: self.port_spinbox.value())
        self.operations.set_ui_getter("directory", lambda: self.dir_edit.text())
        
        # UI値設定コールバック
        self.operations.set_ui_setter("host", lambda value: self.host_edit.setText(value))
        self.operations.set_ui_setter("port", lambda value: self.port_spinbox.setValue(value))
        self.operations.set_ui_setter("directory", lambda value: self.dir_edit.setText(value))

        # ログ出力をUIに接続
        self.operations.log = self.add_log

        # デフォルトディレクトリを設定（setterを使用）
        if hasattr(self.operations, 'default_directory') and self.operations.default_directory:
            self.operations.set_ui_value("directory", self.operations.default_directory)

    def add_log(self, message: str, level: str = "INFO"):
        """ログメッセージを追加

        Args:
            message: ログメッセージ
            level: ログレベル (INFO, ERROR, SUCCESS, WARNING)
        """
        from datetime import datetime
        timestamp = datetime.now().strftime("%H:%M:%S")

        # レベルに応じて色を設定
        color = {
            "INFO": "black",
            "SUCCESS": "green",
            "WARNING": "orange",
            "ERROR": "red"
        }.get(level, "black")

        formatted_msg = f'<span style="color: {color}">[{timestamp}] [{level}] {message}</span>'
        self.log_text.append(formatted_msg)

    def browse_directory(self):
        """フォルダ選択ダイアログを開く"""
        current_dir = self.dir_edit.text() or ""
        directory = QFileDialog.getExistingDirectory(
            self,
            "画像保存フォルダを選択",
            current_dir,
            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks
        )
        if directory:
            self.dir_edit.setText(directory)
            # メタデータに保存
            self.operations._save_directory_to_metadata(directory)

    def canvasChanged(self, canvas: Canvas):
        pass

    def closeEvent(self, event: QCloseEvent):
        """ウィジェット終了時の処理"""
        super().closeEvent(event)
