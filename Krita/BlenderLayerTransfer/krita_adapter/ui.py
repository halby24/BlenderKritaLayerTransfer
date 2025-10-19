from typing import TypeVar
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from krita import *
from .doc import Doc
from .view_model import Property, ViewModel
from .action import Action


T = TypeVar('T')


class BLTDocker(DockWidget):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Blender Layer Transfer")
        self._view_model = ViewModel()
        self._action = Action(self._view_model, self._view_model.add_log)
        self._setup_ui()

    def _setup_ui(self):
        main_widget = QWidget(self)
        self.setWidget(main_widget)

        layout = QVBoxLayout(main_widget)

        # 接続設定
        connection_group = QGroupBox("接続設定")
        connection_layout = QGridLayout()

        # ホスト設定
        connection_layout.addWidget(QLabel("ホスト:"), 0, 0)
        self.host_edit = QLineEdit()
        self._bind(self.host_edit, self._view_model.host)
        self.host_edit.setText("localhost")
        connection_layout.addWidget(self.host_edit, 0, 1)

        # ポート設定
        connection_layout.addWidget(QLabel("ポート:"), 1, 0)
        self.port_spinbox = QSpinBox()
        self._bind(self.port_spinbox, self._view_model.port)
        self.port_spinbox.setRange(1024, 65535)
        self.port_spinbox.setValue(50051)
        connection_layout.addWidget(self.port_spinbox, 1, 1)

        connection_group.setLayout(connection_layout)
        layout.addWidget(connection_group)

        # フォルダ設定グループ
        folder_group = QGroupBox("フォルダ設定")
        folder_layout = QVBoxLayout()

        # ディレクトリ設定欄
        dir_label = QLabel("画像ディレクトリ:")
        folder_layout.addWidget(dir_label)

        # ディレクトリ入力とフォルダ選択ボタンを横に配置
        dir_layout = QHBoxLayout()
        self.dir_edit = QLineEdit()
        self._bind(self.dir_edit, self._view_model.directory)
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
        self.ping_button.clicked.connect(self._action.action_ping)
        ping_layout.addWidget(self.ping_button)

        ping_group.setLayout(ping_layout)
        layout.addWidget(ping_group)

        # レイヤー送受信グループ
        transfer_group = QGroupBox("レイヤー送受信")
        transfer_layout = QVBoxLayout()

        # レイヤー選択
        layer_select_layout = QHBoxLayout()
        layer_select_layout.addWidget(QLabel("送信するグループ:"))

        self.layer_combo = QComboBox()
        self._bind(self.layer_combo, self._view_model.selected_layer)
        layer_select_layout.addWidget(self.layer_combo)

        self.refresh_layers_button = QPushButton("更新")
        self.refresh_layers_button.setMaximumWidth(60)
        self.refresh_layers_button.clicked.connect(self._refresh_layer_list)
        layer_select_layout.addWidget(self.refresh_layers_button)

        transfer_layout.addLayout(layer_select_layout)

        # ボタンを横並びに配置
        button_layout = QHBoxLayout()

        # レイヤー構造送信ボタン
        self.push_structure_button = QPushButton("Blenderに送信")
        self.push_structure_button.clicked.connect(self._action.action_send_images)
        button_layout.addWidget(self.push_structure_button)

        # 画像読み込みボタン
        self.load_images_button = QPushButton("Blenderから受信")
        self.load_images_button.clicked.connect(self._action.action_load_images)
        button_layout.addWidget(self.load_images_button)

        transfer_layout.addLayout(button_layout)

        transfer_group.setLayout(transfer_layout)
        layout.addWidget(transfer_group)

        # 初回レイヤーリスト更新
        self._refresh_layer_list()

        # タイムアウト設定グループ
        timeout_group = QGroupBox("タイムアウト設定")
        timeout_layout = QGridLayout()

        # Pingタイムアウト
        timeout_layout.addWidget(QLabel("接続確認タイムアウト (秒):"), 0, 0)
        self.timeout_ping_spinbox = QSpinBox()
        self._bind(self.timeout_ping_spinbox, self._view_model.timeout_ping)
        self.timeout_ping_spinbox.setRange(1, 1000)
        self.timeout_ping_spinbox.setValue(3)
        timeout_layout.addWidget(self.timeout_ping_spinbox, 0, 1)

        # PushStructureタイムアウト
        timeout_layout.addWidget(QLabel("レイヤー送信タイムアウト (秒):"), 1, 0)
        self.timeout_push_structure_spinbox = QSpinBox()
        self._bind(self.timeout_push_structure_spinbox, self._view_model.timeout_push_structure)
        self.timeout_push_structure_spinbox.setRange(1, 1000)
        self.timeout_push_structure_spinbox.setValue(10)
        timeout_layout.addWidget(self.timeout_push_structure_spinbox, 1, 1)

        timeout_group.setLayout(timeout_layout)
        layout.addWidget(timeout_group)

        # ログ表示
        log_group = QGroupBox("ログ")
        log_layout = QVBoxLayout()
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self._bind(self.log_text, self._view_model.log)
        # ログが追加されたら自動的に最下部にスクロール
        self._view_model.log.valueChanged.connect(self._scroll_log_to_bottom)
        log_layout.addWidget(self.log_text)

        # ログクリアボタン
        self.clear_log_button = QPushButton("ログをクリア")
        self.clear_log_button.clicked.connect(self._view_model.clear_log)
        log_layout.addWidget(self.clear_log_button)

        log_group.setLayout(log_layout)
        layout.addWidget(log_group)

        layout.addStretch()

    @staticmethod
    def _bind(widget: QSpinBox | QLineEdit | QTextEdit | QComboBox,
             prop: Property[T]):
        if isinstance(widget, QSpinBox):
            widget.valueChanged.connect(prop.setValue)
            prop.valueChanged.connect(widget.setValue)
        elif isinstance(widget, QLineEdit):
            widget.textChanged.connect(prop.setValue)
            prop.valueChanged.connect(widget.setText)
        elif isinstance(widget, QTextEdit):
            prop.valueChanged.connect(widget.setText)
        else:
            widget.currentIndexChanged.connect(lambda: BLTDocker._set_node_to_prop(widget, widget.currentIndex(), prop))

    @staticmethod
    def _set_node_to_prop(combo: QComboBox, index: int, prop: Property[T]):
        assert index >= 0, "インデックスが負の値です"
        node: T = combo.itemData(index)
        prop.setValue(node)

    def _scroll_log_to_bottom(self):
        """ログを最後までスクロール"""
        scrollbar = self.log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _refresh_layer_list(self):
        """グループレイヤーのリストを更新"""
        self.layer_combo.clear()

        doc = Doc.doc()
        if not doc:
            return

        def collect_group_layers(node: Node, depth: int = 0) -> list[tuple[Node, int]]:
            """グループレイヤーを再帰的に収集"""
            result: list[tuple[Node, int]] = []
            if node.type() == "grouplayer":
                result.append((node, depth))

            for child in node.childNodes():
                result.extend(collect_group_layers(child, depth + 1))

            return result

        root = doc.rootNode()
        group_layers = collect_group_layers(root)

        for node, depth in group_layers:
            indent = "  " * depth
            self.layer_combo.addItem(f"{indent}{node.name()}", node)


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

    def canvasChanged(self, canvas: Canvas):
        pass

    def closeEvent(self, event: QCloseEvent):
        super().closeEvent(event)
