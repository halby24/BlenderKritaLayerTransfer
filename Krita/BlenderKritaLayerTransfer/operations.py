"""Krita側の操作処理"""

from typing import List, Optional, Tuple, Callable, Any, Dict, TypeVar, Coroutine
from typing_extensions import TypeVarTuple, Unpack
import asyncio
import os
from datetime import datetime
from krita import Krita
from PyKrita.krita import Document
from .rpc_client import BlenderRPCClient
from layer_transfer import (
    ErrorInfo,
    PingRequest,
    PushStructureRequest
)
import debugpy # type: ignore

T = TypeVar('T')
Ts = TypeVarTuple('Ts')

class Operations:
    """Krita-Blender間の操作を管理"""

    def __init__(self):
        """初期化"""
        self.ui_getters: Dict[str, Callable[[], Any]] = {}
        self.ui_setters: Dict[str, Callable[[Any], None]] = {}
        self.log: Callable[[str, str], None] = self._default_log
        self._set_default_save_directory()

    def _set_default_save_directory(self):
        """デフォルトの保存ディレクトリを設定"""
        try:
            app = Krita.instance()
            if app:
                doc = app.activeDocument()
                if doc:
                    # メタデータから保存ディレクトリを取得
                    saved_dir = self._get_metadata_directory(doc)
                    if saved_dir:
                        self.default_directory = saved_dir
                    elif doc.fileName():
                        # メタデータがない場合はファイルパスからデフォルトを生成
                        file_dir = os.path.dirname(doc.fileName())
                        default_dir = os.path.join(file_dir, "layers")
                        self.default_directory = default_dir
                    else:
                        self.default_directory = ""
                else:
                    self.default_directory = ""
            else:
                self.default_directory = ""
        except Exception as e:
            self.default_directory = ""
            self.log(f"デフォルトディレクトリ設定失敗: {str(e)}", "WARNING")

    def _get_metadata_directory(self, doc: Document) -> Optional[str]:
        """ドキュメントのメタデータから保存ディレクトリを取得"""
        try:
            # Kritaのメタデータからディレクトリを取得
            # メタデータキー: "blt_save_directory"
            annotation = doc.annotation("blt_save_directory")
            if annotation:
                import json
                raw_data = annotation.data()
                # bytesの場合はデコードしてからjson.loads
                if isinstance(raw_data, bytes):
                    json_str = raw_data.decode('utf-8')
                else:
                    json_str = str(raw_data)
                data = json.loads(json_str)
                return data.get("directory", None)
        except Exception:
            pass
        return None

    def _set_metadata_directory(self, doc: Document, directory: str) -> bool:
        """ドキュメントのメタデータに保存ディレクトリを設定"""
        try:
            import json
            from PyQt5.QtCore import QByteArray

            # メタデータを作成
            data = {"directory": directory}
            json_str = json.dumps(data)

            # アノテーションとして保存
            doc.setAnnotation("blt_save_directory",
                             "Blender Layer Transfer Save Directory",
                             QByteArray(json_str.encode()))
            return True
        except Exception as e:
            self.log(f"メタデータ保存失敗: {str(e)}", "ERROR")
            return False

    def _save_directory_to_metadata(self, directory: str):
        """現在のディレクトリをメタデータに保存"""
        try:
            app = Krita.instance()
            if app:
                doc = app.activeDocument()
                if doc:
                    success = self._set_metadata_directory(doc, directory)
                    if success:
                        self.log(f"ディレクトリをメタデータに保存: {directory}", "INFO")
        except Exception as e:
            self.log(f"メタデータ保存処理失敗: {str(e)}", "ERROR")

    def set_ui_getter(self, name: str, getter: Callable[[], Any]):
        """UI値取得用コールバックを設定"""
        self.ui_getters[name] = getter

    def set_ui_setter(self, name: str, setter: Callable[[Any], None]):
        """UI値設定用コールバックを設定"""
        self.ui_setters[name] = setter

    def get_ui_value(self, name: str, default: Any = None) -> Any:
        """UI値を取得"""
        if name in self.ui_getters:
            return self.ui_getters[name]()
        # directoryの場合はデフォルトディレクトリを使用
        if name == "directory" and hasattr(self, 'default_directory'):
            return self.default_directory
        return default

    def set_ui_value(self, name: str, value: Any) -> bool:
        """UI値を設定

        Args:
            name: 設定対象のUI要素名
            value: 設定する値

        Returns:
            設定が成功したかどうか
        """
        if name in self.ui_setters:
            try:
                self.ui_setters[name](value)
                return True
            except Exception as e:
                self.log(f"UI値設定エラー ({name}): {str(e)}", "ERROR")
                return False
        return False

    def _default_log(self, message: str, level: str = "INFO"):
        """デフォルトのログメッセージ出力

        Args:
            message: ログメッセージ
            level: ログレベル (INFO, ERROR, SUCCESS, WARNING)
        """
        timestamp = datetime.now().strftime("%H:%M:%S")
        formatted_msg = f"[{timestamp}] [{level}] {message}"
        print(formatted_msg)

    def _run_async(self,
                   async_func: Callable[[Unpack[Ts]], Coroutine[Any, Any, T]],
                   *args: Unpack[Ts],
                   on_success: Optional[Callable[[T], None]] = None,
                   on_error: Optional[Callable[[Exception], None]] = None) -> None:
        """非同期関数を同期的に実行する共通処理"""
        loop: asyncio.AbstractEventLoop | None = None
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            result = loop.run_until_complete(async_func(*args))
            if on_success:
                on_success(result)
            else:
                self.log(f"完了: {result}", "SUCCESS")
        except Exception as e:
            import traceback
            if on_error:
                on_error(e)
            else:
                self.log(f"エラーが発生しました: {str(e)}", "ERROR")
                if hasattr(e, '__traceback__'):
                    self.log(f"スタックトレース:\n{traceback.format_exc()}", "ERROR")
        finally:
            if loop is not None:
                loop.close()

    # UI用のアクション関数
    def action_ping(self):
        """Pingアクション"""
        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)

        self.log(f"Ping送信中... ({host}:{port})", 'INFO')
        self._run_async(
            self._ping_impl,
            "test ping",
            on_success=lambda result: self.log(f"Ping成功: タイムスタンプ {result}", "SUCCESS"),
            on_error=lambda e: self.log(f"Ping失敗: {str(e)}", "ERROR")
        )

    def action_push_structure(self):
        """レイヤー構造送信アクション"""
        directory = self.get_ui_value("directory", "")
        if not directory:
            self.log("ディレクトリが指定されていません", "ERROR")
            return

        # ディレクトリをメタデータに保存
        self._save_directory_to_metadata(directory)

        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)

        self.log(f"レイヤー構造を収集中...", 'INFO')
        self.log(f"送信先: {host}:{port}", 'INFO')
        self.log(f"保存先: {directory}", 'INFO')

        def handle_success(result: Tuple[bool, List[ErrorInfo]]):
            success, errors = result
            if success:
                self.log("レイヤー構造の送信に成功しました", "SUCCESS")
            else:
                self.log("レイヤー構造の送信に失敗しました", "ERROR")
                for error in errors:
                    self.log(f"  - {error.code}: {error.message}", "ERROR")

        def handle_error(e: Exception):
            import traceback
            self.log(f"レイヤー構造の送信中にエラーが発生: {str(e)}", "ERROR")
            self.log(f"スタックトレース:\n{traceback.format_exc()}", "ERROR")

        self._run_async(
            self._push_structure_impl,
            directory,
            on_success=handle_success,
            on_error=handle_error
        )

    def action_load_images(self):
        """画像読み込みアクション"""
        directory = self.get_ui_value("directory", "")  # directoryを使用
        if not directory:
            self.log("保存先ディレクトリが指定されていません", "ERROR")
            return

        host = self.get_ui_value("host", "localhost")
        port = self.get_ui_value("port", 50051)

        self.log(f"Blenderから画像を読み込み中...", 'INFO')
        self.log(f"接続先: {host}:{port}", 'INFO')
        self.log(f"読み込み元: {directory}", 'INFO')

        # TODO: _save_and_load_images_implの実装後に同様の処理を追加
        self.log("この機能は現在実装中です", "WARNING")

    def action_run_debugpy(self):
        """debugpyデバッガーを起動"""
        debug_port = 5678  # デフォルトのデバッグポート

        try:
            # 既にリスナーが起動しているかチェック
            debugpy.listen(("localhost", debug_port))
            self.log(f"デバッガーを起動しました (ポート: {debug_port})", "SUCCESS")
            self.log("VSCode等からアタッチ待機中...", "INFO")

            # 必要に応じてブレークポイントで待機
            debugpy.wait_for_client()  # クライアント接続まで待機する場合
        except RuntimeError as e:
            if "already listening" in str(e).lower():
                self.log(f"デバッガーは既に起動しています (ポート: {debug_port})", "WARNING")
            else:
                self.log(f"デバッガー起動エラー: {str(e)}", "ERROR")
        except Exception as e:
            self.log(f"デバッガー起動に失敗しました: {str(e)}", "ERROR")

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

    async def _push_structure_impl(self, directory: str) -> Tuple[bool, List[ErrorInfo]]:
        """レイヤー構造送信実装"""
        from .layer import LayerManager

        self.log("ドキュメントを取得中...", 'INFO')
        layer_manager = LayerManager()
        doc = layer_manager.get_active_document()
        if not doc:
            raise ValueError("アクティブなドキュメントがありません")

        self.log("レイヤー構造を収集中...", 'INFO')
        root_node = doc.rootNode()
        layers = layer_manager.collect_layers(root_node)
        if not layers:
            raise ValueError("レイヤーが見つかりません")

        self.log(f"収集完了: {len(layers)}個のレイヤー", 'INFO')

        self.log("Blenderに送信中...", 'INFO')
        client = self._get_client()
        response = await client.push_structure(PushStructureRequest(structure=layers, directory=directory))
        return response.success, response.errors
