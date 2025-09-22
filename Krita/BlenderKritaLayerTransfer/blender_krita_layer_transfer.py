from PyQt5.QtWidgets import *
from PyQt5.QtCore import QThread, pyqtSignal, QTimer
from krita import *
import os
import sys
import logging
from xmlrpc.server import SimpleXMLRPCServer
from xmlrpc.server import SimpleXMLRPCRequestHandler
from typing import Any, List, Dict, Optional
import base64
import json

# ローカルモジュールをインポート
from .krita_layer_manager import KritaLayerManager

# ログ設定
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class RequestHandler(SimpleXMLRPCRequestHandler):
    """カスタムリクエストハンドラー"""
    rpc_paths = ('/RPC2',)
    
    def log_request(self, code='-', size='-'):
        """リクエストログをカスタマイズ"""
        logger.info(f"Request from {self.client_address[0]} - Code: {code}")


class KritaXMLRPCServerThread(QThread):
    """別スレッドで実行されるXMLRPCサーバー"""
    
    log_message = pyqtSignal(str)
    server_started = pyqtSignal(int)  # port
    server_stopped = pyqtSignal()
    server_error = pyqtSignal(str)
    
    def __init__(self, host='localhost', port=9001):
        super().__init__()
        self.host = host
        self.port = port
        self.server = None
        self._running = False
        # KritaLayerManagerにログコールバックを渡す
        self.layer_manager = KritaLayerManager(log_callback=self._emit_log)
        
    def _emit_log(self, message):
        """ログメッセージをシグナルで送信"""
        self.log_message.emit(message)
        
    def run(self):
        """サーバーを起動"""
        try:
            # IPv6デュアルスタックを有効化するための設定
            import socket
            
            # サーバーインスタンスを作成
            class DualStackXMLRPCServer(SimpleXMLRPCServer):
                address_family = socket.AF_INET6
                
                def server_bind(self):
                    # IPv6ソケットでIPv4も受け入れる（デュアルスタック）
                    self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
                    super().server_bind()
            
            # IPv6アドレス形式に変換（localhostの場合は::1を使用）
            host_addr = '::' if self.host == 'localhost' or self.host == '0.0.0.0' else self.host
            
            self.server = DualStackXMLRPCServer(
                (host_addr, self.port),
                requestHandler=RequestHandler,
                allow_none=True,
                logRequests=False
            )
            
            # introspection機能を有効化（デバッグ用）
            self.server.register_introspection_functions()
            
            # サーバーメソッドを登録
            self._register_functions()
            
            self._running = True
            self.log_message.emit(f"XMLRPCサーバーを起動しました: {self.host}:{self.port}")
            self.server_started.emit(self.port)
            
            # サーバーを実行
            while self._running:
                self.server.handle_request()
                
        except Exception as e:
            self.server_error.emit(f"サーバーエラー: {e}")
            logger.error(f"Server error: {e}")
        finally:
            if self.server:
                self.server.server_close()
            self.server_stopped.emit()
            
    def stop(self):
        """サーバーを停止"""
        self._running = False
        if self.server:
            # ダミーリクエストでhandle_requestループを終了
            try:
                import xmlrpc.client
                dummy_proxy = xmlrpc.client.ServerProxy(f"http://{self.host}:{self.port}/RPC2")
                dummy_proxy.ping()  # サーバーが停止中であれば例外が発生
            except:
                pass  # 期待される例外
            
    def _register_functions(self):
        """関数を登録"""
        # 基本メソッド
        self.server.register_function(self.ping, 'ping')
        self.server.register_function(self.echo, 'echo')
        self.server.register_function(self.get_server_info, 'get_server_info')
        
        # レイヤー操作メソッド
        self.server.register_function(self.get_layers, 'get_layers')
        self.server.register_function(self.get_layer_info, 'get_layer_info')
        self.server.register_function(self.set_layer_visible, 'set_layer_visible')
        self.server.register_function(self.set_layer_opacity, 'set_layer_opacity')
        self.server.register_function(self.create_layer, 'create_layer')
        self.server.register_function(self.delete_layer, 'delete_layer')
        self.server.register_function(self.rename_layer, 'rename_layer')
        self.server.register_function(self.move_layer, 'move_layer')
        
        # 画像転送メソッド
        self.server.register_function(self.get_layer_image, 'get_layer_image')
        self.server.register_function(self.set_layer_image, 'set_layer_image')
        
        # ドキュメント操作メソッド
        self.server.register_function(self.get_document_info, 'get_document_info')
        self.server.register_function(self.save_document, 'save_document')
        self.server.register_function(self.export_document, 'export_document')
        
    def ping(self) -> str:
        return "pong"
        
    def echo(self, message: str) -> str:
        return f"Echo: {message}"
        
    def get_server_info(self) -> Dict[str, Any]:
        return {
            'host': self.host,
            'port': self.port,
            'python_version': sys.version,
            'server_type': 'KritaXMLRPCServer',
            'version': '1.0.0'
        }
        
    # レイヤー操作メソッド（KritaLayerManagerに委譲）
    def get_layers(self) -> List[Dict[str, Any]]:
        """全レイヤーのリストを取得"""
        return self.layer_manager.get_layers()
        
    def get_layer_info(self, layer_id: str) -> Dict[str, Any]:
        """特定レイヤーの詳細情報を取得"""
        return self.layer_manager.get_layer_info(layer_id)
    
    def set_layer_visible(self, layer_id: str, visible: bool) -> bool:
        """レイヤーの表示/非表示を設定"""
        return self.layer_manager.set_layer_visible(layer_id, visible)
    
    def set_layer_opacity(self, layer_id: str, opacity: int) -> bool:
        """レイヤーの不透明度を設定"""
        return self.layer_manager.set_layer_opacity(layer_id, opacity)
    
    def create_layer(self, name: str, layer_type: str = "paintlayer") -> str:
        """新しいレイヤーを作成"""
        return self.layer_manager.create_layer(name, layer_type)
    
    def delete_layer(self, layer_id: str) -> bool:
        """レイヤーを削除"""
        return self.layer_manager.delete_layer(layer_id)
    
    def rename_layer(self, layer_id: str, new_name: str) -> bool:
        """レイヤーの名前を変更"""
        return self.layer_manager.rename_layer(layer_id, new_name)
    
    def move_layer(self, layer_id: str, target_index: int) -> bool:
        """レイヤーの順序を変更"""
        return self.layer_manager.move_layer(layer_id, target_index)
    
    # 画像転送メソッド
    def get_layer_image(self, layer_id: str) -> str:
        """レイヤーの画像データをbase64で取得"""
        return self.layer_manager.get_layer_image(layer_id)
    
    def set_layer_image(self, layer_id: str, image_data: str) -> bool:
        """レイヤーに画像データを設定"""
        return self.layer_manager.set_layer_image(layer_id, image_data)
    
    # ドキュメント操作メソッド
    def get_document_info(self) -> Dict[str, Any]:
        """現在のドキュメント情報を取得"""
        return self.layer_manager.get_document_info()
    
    def save_document(self, file_path: Optional[str] = None) -> bool:
        """ドキュメントを保存"""
        return self.layer_manager.save_document(file_path)
    
    def export_document(self, file_path: str, format_type: str = "png") -> bool:
        """ドキュメントをエクスポート"""
        return self.layer_manager.export_document(file_path, format_type)


class MyExtension(Extension):

    def __init__(self, parent):
        # これは親クラスを初期化します。サブクラス化の際に重要です。
        super().__init__(parent)

    def setup(self):
        pass

    def createActions(self, window):
        pass


# そして拡張機能を Krita の拡張機能一覧に追加します:
Krita.instance().addExtension(MyExtension(Krita.instance()))


class MyDocker(DockWidget):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Blender Krita Layer Transfer")
        self.server_thread = None
        self.setup_ui()

    def setup_ui(self):
        """UIを設定"""
        main_widget = QWidget(self)
        self.setWidget(main_widget)

        layout = QVBoxLayout(main_widget)

        # サーバーステータスラベル
        self.status_label = QLabel("サーバー: 停止中")
        self.status_label.setStyleSheet("QLabel { padding: 5px; background-color: #f0f0f0; }")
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

        # ログ表示エリア
        layout.addWidget(QLabel("サーバーログ:"))
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumHeight(200)
        layout.addWidget(self.log_text)

        # レイヤー操作ボタン
        layout.addWidget(QLabel("レイヤー操作:"))

        layer_button_layout = QVBoxLayout()

        refresh_button = QPushButton("レイヤーリストを更新")
        refresh_button.clicked.connect(self.refresh_layers)
        layer_button_layout.addWidget(refresh_button)

        export_button = QPushButton("現在のレイヤーを転送")
        export_button.clicked.connect(self.export_current_layer)
        layer_button_layout.addWidget(export_button)

        import_button = QPushButton("Blenderから画像を読み込み")
        import_button.clicked.connect(self.import_from_blender)
        layer_button_layout.addWidget(import_button)

        layout.addLayout(layer_button_layout)

        # スペーサー
        layout.addStretch()

    def start_server(self):
        """XMLRPCサーバーを起動"""
        if self.server_thread is not None and self.server_thread.isRunning():
            self.log_text.append("サーバーは既に起動しています")
            return
            
        port = self.port_spinbox.value()
        
        # サーバースレッドを作成して起動
        self.server_thread = KritaXMLRPCServerThread('localhost', port)
        
        # シグナルを接続
        self.server_thread.log_message.connect(self.log_text.append)
        self.server_thread.server_started.connect(self.handle_server_started)
        self.server_thread.server_stopped.connect(self.handle_server_stopped)
        self.server_thread.server_error.connect(self.handle_server_error)
        
        # スレッド開始
        self.server_thread.start()
        
        self.log_text.append(f"サーバーを起動中... (ポート: {port})")
        self.status_label.setText(f"サーバー: 起動中 (ポート: {port})")
        self.status_label.setStyleSheet("QLabel { padding: 5px; background-color: #90EE90; }")
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.port_spinbox.setEnabled(False)

    def stop_server(self):
        """XMLRPCサーバーを停止"""
        if self.server_thread and self.server_thread.isRunning():
            self.log_text.append("サーバーを停止中...")
            self.server_thread.stop()
            self.server_thread.wait(5000)  # 最大5秒待機

    def handle_server_started(self, port):
        """サーバー開始を処理"""
        self.status_label.setText(f"サーバー: 実行中 (ポート: {port})")
        self.status_label.setStyleSheet("QLabel { padding: 5px; background-color: #90EE90; }")
        
    def handle_server_stopped(self):
        """サーバー停止を処理"""
        self.status_label.setText("サーバー: 停止中")
        self.status_label.setStyleSheet("QLabel { padding: 5px; background-color: #f0f0f0; }")
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.port_spinbox.setEnabled(True)
        
    def handle_server_error(self, error_msg):
        """サーバーエラーを処理"""
        self.log_text.append(f"エラー: {error_msg}")
        self.handle_server_stopped()  # UIを停止状態にリセット

    def refresh_layers(self):
        """レイヤーリストを更新"""
        self.log_text.append("レイヤーリストを更新中...")
        # TODO: 実際のレイヤー情報取得処理

    def export_current_layer(self):
        """現在のレイヤーをエクスポート"""
        self.log_text.append("現在のレイヤーを転送中...")
        # TODO: レイヤーエクスポート処理

    def import_from_blender(self):
        """Blenderから画像をインポート"""
        self.log_text.append("Blenderから画像を読み込み中...")
        # TODO: インポート処理

    def canvasChanged(self, canvas):
        pass
        
    def closeEvent(self, event):
        """ウィジェット終了時の処理"""
        self.stop_server()
        if self.server_thread:
            self.server_thread.wait(2000)  # 2秒待機
        super().closeEvent(event)


Krita.instance().addDockWidgetFactory(DockWidgetFactory("BlenderKritaLayerTransfer", DockWidgetFactoryBase.DockRight, MyDocker))