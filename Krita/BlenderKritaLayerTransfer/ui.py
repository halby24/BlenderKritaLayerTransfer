from PyQt5.QtWidgets import *
# from PyQt5.QtCore import
from krita import *

class BLTDocker(DockWidget):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Blender Krita Layer Transfer")
        self.server_thread = None
        self.main_thread_executor = None
        self.setup_ui()

    def setup_ui(self):
        """UIを設定"""
        main_widget = QWidget(self)
        self.setWidget(main_widget)

        layout = QVBoxLayout(main_widget)

        # サーバーステータスラベル
        self.status_label = QLabel("サーバー: 停止中")
        self.status_label.setStyleSheet(
            "QLabel { padding: 5px; background-color: #f0f0f0; }"
        )
        layout.addWidget(self.status_label)

        # サーバー制御ボタン
        button_layout = QHBoxLayout()

        self.start_button = QPushButton("サーバー起動")
        self.start_button.clicked.connect(self.start_server)
        button_layout.addWidget(self.start_button)

        self.stop_button = QPushButton("サーバー停止")
        self.stop_button.clicked.connect(self.stop_server)
        self.stop_button.setEnabled(False)
        button_layout.addWidget(self.stop_button)

        layout.addLayout(button_layout)

        # ポート設定
        port_layout = QHBoxLayout()
        port_layout.addWidget(QLabel("ポート:"))
        self.port_spinbox = QSpinBox()
        self.port_spinbox.setRange(1024, 65535)
        self.port_spinbox.setValue(9001)
        port_layout.addWidget(self.port_spinbox)
        port_layout.addStretch()
        layout.addLayout(port_layout)

        layout.addStretch()


    def closeEvent(self, event):
        """ウィジェット終了時の処理"""
        super().closeEvent(event)
