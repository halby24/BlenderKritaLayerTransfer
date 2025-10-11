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

        # BLTExtensionへのdocker参照を設定
        try:
            # Krita.instance()からextensionを取得
            krita_app = Krita.instance()
            # Extensions一覧からBLTExtensionを探す
            for extension in krita_app.extensions():
                # BLTExtensionクラスかチェック
                if hasattr(extension, 'set_docker_instance'):
                    extension.set_docker_instance(self)
                    break
        except Exception as e:
            print(f"Extension参照設定エラー: {e}")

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
        self.host_edit.textEdited.connect(self.on_host_changed)
        connection_layout.addWidget(self.host_edit, 0, 1)

        # ポート設定
        connection_layout.addWidget(QLabel("ポート:"), 1, 0)
        self.port_spinbox = QSpinBox()
        self.port_spinbox.setRange(1024, 65535)
        self.port_spinbox.setValue(50051)
        self.port_spinbox.valueChanged.connect(self.on_port_changed)
        connection_layout.addWidget(self.port_spinbox, 1, 1)

        connection_group.setLayout(connection_layout)
        layout.addWidget(connection_group)

        # フォルダ設定グループ
        folder_group = QGroupBox("フォルダ設定")
        folder_layout = QVBoxLayout()

        # ドキュメントからディレクトリ読み込みボタン
        self.load_dir_button = QPushButton("ドキュメントから保存先を読み込み")
        self.load_dir_button.clicked.connect(self.operations.load_directory_from_metadata)
        folder_layout.addWidget(self.load_dir_button)

        # ディレクトリ設定欄
        dir_label = QLabel("画像ディレクトリ:")
        folder_layout.addWidget(dir_label)

        # ディレクトリ入力とフォルダ選択ボタンを横に配置
        dir_layout = QHBoxLayout()
        self.dir_edit = QLineEdit()
        self.dir_edit.textEdited.connect(self.on_directory_changed)
        dir_layout.addWidget(self.dir_edit)

        self.browse_button = QPushButton("...")
        self.browse_button.setMaximumWidth(30)
        self.browse_button.clicked.connect(self.browse_directory)
        dir_layout.addWidget(self.browse_button)

        folder_layout.addLayout(dir_layout)

        folder_group.setLayout(folder_layout)
        layout.addWidget(folder_group)

        # 接続確認グループ
        ping_group = QGroupBox("接続確認")
        ping_layout = QVBoxLayout()

        self.ping_button = QPushButton("接続確認")
        self.ping_button.clicked.connect(self.operations.action_ping)
        ping_layout.addWidget(self.ping_button)

        ping_group.setLayout(ping_layout)
        layout.addWidget(ping_group)

        # レイヤー送受信グループ
        transfer_group = QGroupBox("レイヤー送受信")
        transfer_layout = QVBoxLayout()

        # レイヤー構造送信ボタン
        self.push_structure_button = QPushButton("Blenderにレイヤー構造を送信")
        self.push_structure_button.clicked.connect(self.operations.action_push_structure)
        transfer_layout.addWidget(self.push_structure_button)

        # 画像読み込みボタン
        self.load_images_button = QPushButton("Blenderから画像を読み込み")
        self.load_images_button.clicked.connect(self.operations.action_load_images)
        transfer_layout.addWidget(self.load_images_button)

        transfer_group.setLayout(transfer_layout)
        layout.addWidget(transfer_group)

        # デバッグ設定
        debug_group = QGroupBox("デバッグ")
        debug_layout = QVBoxLayout()

        # debugpyボタン
        self.debugpy_button = QPushButton("デバッガーを起動 (Port 5678)")
        self.debugpy_button.clicked.connect(self.operations.action_run_debugpy)
        debug_layout.addWidget(self.debugpy_button)

        debug_group.setLayout(debug_layout)
        layout.addWidget(debug_group)

        # タイムアウト設定グループ
        timeout_group = QGroupBox("タイムアウト設定")
        timeout_layout = QGridLayout()

        # Pingタイムアウト
        timeout_layout.addWidget(QLabel("接続確認タイムアウト (秒):"), 0, 0)
        self.timeout_ping_spinbox = QSpinBox()
        self.timeout_ping_spinbox.setRange(1, 1000)
        self.timeout_ping_spinbox.setValue(3)
        self.timeout_ping_spinbox.valueChanged.connect(self.on_timeout_ping_changed)
        timeout_layout.addWidget(self.timeout_ping_spinbox, 0, 1)

        # PushStructureタイムアウト
        timeout_layout.addWidget(QLabel("レイヤー送信タイムアウト (秒):"), 1, 0)
        self.timeout_push_structure_spinbox = QSpinBox()
        self.timeout_push_structure_spinbox.setRange(1, 1000)
        self.timeout_push_structure_spinbox.setValue(10)
        self.timeout_push_structure_spinbox.valueChanged.connect(self.on_timeout_push_structure_changed)
        timeout_layout.addWidget(self.timeout_push_structure_spinbox, 1, 1)

        timeout_group.setLayout(timeout_layout)
        layout.addWidget(timeout_group)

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
        # UI値設定コールバック
        self.operations.set_ui_setter("host", lambda value: self.host_edit.setText(value))
        self.operations.set_ui_setter("port", lambda value: self.port_spinbox.setValue(value))
        self.operations.set_ui_setter("directory", lambda value: self.dir_edit.setText(value))
        self.operations.set_ui_setter("timeout_ping", lambda value: self.timeout_ping_spinbox.setValue(int(value)))
        self.operations.set_ui_setter("timeout_push_structure", lambda value: self.timeout_push_structure_spinbox.setValue(int(value)))

        # ログ出力をUIに接続
        self.operations.log = self.add_log

        # NOTE: タイムアウト値の読み込みはドキュメント開封時に実行されるため、ここでは削除

    def on_host_changed(self, text: str):
        """ホストが変更されたときの処理"""
        self.operations.set_ui_value("host", text)

    def on_port_changed(self, value: int):
        """ポートが変更されたときの処理"""
        self.operations.set_ui_value("port", value)

    def on_directory_changed(self, text: str):
        """ディレクトリが変更されたときの処理"""
        self.operations.set_ui_value("directory", text)

    def on_timeout_ping_changed(self, value: int):
        """Pingタイムアウト値が変更されたときの処理"""
        self.operations.set_timeout("ping", float(value))

    def on_timeout_push_structure_changed(self, value: int):
        """PushStructureタイムアウト値が変更されたときの処理"""
        self.operations.set_timeout("push_structure", float(value))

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
            "INFO": "white",
            "SUCCESS": "green",
            "WARNING": "orange",
            "ERROR": "red"
        }.get(level, "white")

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
            self.on_directory_changed(directory)
            self.operations.save_directory_to_metadata()


    def canvasChanged(self, canvas: Canvas):
        pass

    def closeEvent(self, event: QCloseEvent):
        """ウィジェット終了時の処理"""
        super().closeEvent(event)
