"""Krita側の操作処理"""

from typing import List, Optional, Tuple, Callable, Any, Dict
import asyncio
from PyQt5.QtCore import QThread, pyqtSignal
from krita import Krita, Node
from .rpc_client_final import BlenderRPCClient
from layer_transfer import (
    LayerNode,
    ErrorInfo,
    PingRequest,
    SetDirectoryRequest,
    PushStructureRequest,
    SaveAllImagesRequest,
    LayerType,
    BlendMode
)


class RPCWorker(QThread):
    """RPC実行用のワーカースレッド"""
    result_ready = pyqtSignal(object)
    error_occurred = pyqtSignal(str)
    log_message = pyqtSignal(str)

    def __init__(self, func: Callable, *args, **kwargs):
        super().__init__()
        self.func = func
        self.args = args
        self.kwargs = kwargs

    def run(self):
        """非同期関数を実行"""
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            result = loop.run_until_complete(self.func(*self.args, **self.kwargs))
            self.result_ready.emit(result)
        except Exception as e:
            self.error_occurred.emit(str(e))
        finally:
            loop.close()


class Operations:
    """Krita-Blender間の操作を管理"""

    def __init__(self):
        """初期化"""
        self.worker: Optional[RPCWorker] = None
        self.log_callback: Optional[Callable[[str], None]] = None
        self.ui_getters: Dict[str, Callable[[], Any]] = {}

    def set_log_callback(self, callback: Callable[[str], None]):
        """ログ出力用コールバックを設定"""
        self.log_callback = callback

    def set_ui_getter(self, name: str, getter: Callable[[], Any]):
        """UI値取得用コールバックを設定"""
        self.ui_getters[name] = getter

    def get_ui_value(self, name: str, default: Any = None) -> Any:
        """UI値を取得"""
        if name in self.ui_getters:
            return self.ui_getters[name]()
        return default

    def log(self, message: str):
        """ログメッセージを出力"""
        if self.log_callback:
            self.log_callback(message)

    def is_busy(self) -> bool:
        """処理中かどうかを確認"""
        return self.worker is not None and self.worker.isRunning()

    def cleanup(self):
        """ワーカースレッドをクリーンアップ"""
        if self.worker and self.worker.isRunning():
            self.worker.quit()
            self.worker.wait()

    # UI用のアクション関数
    def action_ping(self):
        """Pingアクション"""
        if self.is_busy():
            self.log("エラー: 別の処理が実行中です")
            return

        self.log("Ping送信中...")
        self._execute_async(self._ping_impl, "test ping")

    def action_set_directory(self):
        """ディレクトリ設定アクション"""
        if self.is_busy():
            self.log("エラー: 別の処理が実行中です")
            return

        directory = self.get_ui_value("directory", "")
        if not directory:
            self.log("エラー: ディレクトリを入力してください")
            return

        self.log(f"ディレクトリ設定中: {directory}")
        self._execute_async(self._set_directory_impl, directory)

    def action_push_structure(self):
        """レイヤー構造送信アクション"""
        if self.is_busy():
            self.log("エラー: 別の処理が実行中です")
            return

        self.log("レイヤー構造送信中...")
        self._execute_async(self._push_structure_impl)

    def action_load_images(self):
        """画像読み込みアクション"""
        if self.is_busy():
            self.log("エラー: 別の処理が実行中です")
            return

        directory = self.get_ui_value("load_directory", "")
        if not directory:
            self.log("エラー: 保存先ディレクトリを入力してください")
            return

        self.log(f"Blenderに画像保存をリクエスト中: {directory}")
        self._execute_async(self._save_and_load_images_impl, directory)

    # 内部実装
    def _execute_async(self, func: Callable, *args, **kwargs):
        """非同期処理を実行"""
        self.worker = RPCWorker(func, *args, **kwargs)
        self.worker.result_ready.connect(self._handle_result)
        self.worker.error_occurred.connect(self._handle_error)
        self.worker.start()

    def _handle_result(self, result):
        """結果を処理"""
        self.log(f"結果: {result}")

    def _handle_error(self, error: str):
        """エラーを処理"""
        self.log(f"エラー: {error}")

    def _get_client(self) -> BlenderRPCClient:
        """RPCクライアントを取得"""
        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)
        return BlenderRPCClient(host, port)

    # RPC実装
    async def _ping_impl(self, message: str = "ping") -> int:
        """Ping実装"""
        client = self._get_client()
        response = await client.ping(PingRequest())
        return  response.timestamp

    async def _set_directory_impl(self, directory: str) -> bool:
        """ディレクトリ設定実装"""
        client = self._get_client()
        response = await client.set_directory(SetDirectoryRequest(directory=directory))
        return response.success

    async def _push_structure_impl(self) -> Tuple[bool, List[ErrorInfo]]:
        """レイヤー構造送信実装"""
        layers = self._extract_layer_structure()
        if not layers:
            raise ValueError("アクティブなドキュメントがありません")

        client = self._get_client()
        response = await client.push_structure(PushStructureRequest(structure=layers))
        return response.success, response.errors

    async def _save_and_load_images_impl(self, directory: str) -> Tuple[bool, List[str]]:
        """画像保存・読み込み実装"""
        client = self._get_client()
        response = await client.save_all_images(SaveAllImagesRequest())
        success = response.success
        errors = response.errors

        if not success:
            error_msg = "\n".join([f"{e.code}: {e.message}" for e in errors])
            raise RuntimeError(f"画像保存に失敗: {error_msg}")

        # TODO: Kritaに画像を読み込む処理を実装
        return success, saved_paths

    # Kritaレイヤー処理
    def _extract_layer_structure(self) -> List[LayerNode]:
        """Kritaからレイヤー構造を抽出"""
        app = Krita.instance()
        doc = app.activeDocument()

        if not doc:
            return []

        root_node = doc.rootNode()
        return self._node_to_layer_nodes(root_node)

    def _node_to_layer_nodes(self, node: Node) -> List[LayerNode]:
        """KritaのNodeをLayerNodeに変換"""
        layers = []

        for child in node.childNodes():
            layer_node = LayerNode(
                id=child.uniqueId().toHex(),
                name=child.name(),
                layer_type=self._get_layer_type_enum(child),
                visible=child.visible(),
                opacity=child.opacity() / 255.0,
                blend_mode=self._get_blend_mode_enum(child.blendingMode()),
                children=[]  # 子レイヤーは後で設定
            )
            layers.append(layer_node)

            # 子レイヤーを再帰的に処理
            if child.childNodes():
                layer_node.children = self._node_to_layer_nodes(child)

        return layers

    def _get_layer_type_enum(self, node: Node) -> LayerType:
        """ノードタイプをLayerType enumに変換"""
        node_type = node.type()
        type_mapping = {
            "paintlayer": LayerType.PAINT,
            "grouplayer": LayerType.GROUP,
            "filllayer": LayerType.FILL
        }
        return type_mapping.get(node_type, LayerType.UNSPECIFIED)

    def _get_blend_mode_enum(self, blend_mode: str) -> BlendMode:
        """ブレンドモードをBlendMode enumに変換"""
        blend_mapping = {
            "normal": BlendMode.NORMAL,
            "multiply": BlendMode.MULTIPLY,
            "screen": BlendMode.SCREEN,
            "overlay": BlendMode.OVERLAY,
            "soft_light": BlendMode.SOFT_LIGHT,
            "hard_light": BlendMode.HARD_LIGHT,
            "color_dodge": BlendMode.COLOR_DODGE,
            "color_burn": BlendMode.COLOR_BURN,
            "darken": BlendMode.DARKEN,
            "lighten": BlendMode.LIGHTEN,
            "add": BlendMode.ADD,
            "subtract": BlendMode.SUBTRACT,
            "difference": BlendMode.DIFFERENCE
        }
        return blend_mapping.get(blend_mode.lower(), BlendMode.NORMAL)
