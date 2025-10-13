import sys
import os
from pathlib import Path

# .venv内のパッケージをパスに追加
venv_site_packages = Path(os.path.dirname(__file__)) / ".venv" / "Lib" / "site-packages"
print(venv_site_packages)
if venv_site_packages.exists() and str(venv_site_packages) not in sys.path:
    sys.path.insert(0, str(venv_site_packages))

from typing import Optional
from .ui import BLTDocker
from .context import ctx
from krita import *
from PyKrita.krita import *
from PyQt5.QtCore import *

class BLTExtension(Extension):

    def __init__(self, parent: Optional[QObject]):
        # これは親クラスを初期化します。サブクラス化の際に重要です。
        super().__init__(parent)

        # ImageMagickパスを設定
        current_dir = os.path.dirname(os.path.abspath(__file__))
        imagemagick_path = os.path.join(current_dir, "bin")
        ctx.set('image_magic_path', imagemagick_path)

        # Dockerインスタンスへの参照
        self._docker_instance = None
        # setup()が呼ばれたかを追跡
        self._setup_called = False


    def setup(self):
        """プラグイン設定 - Notifierシグナルに接続"""
        # 1回のみ実行
        if self._setup_called:
            return
        self._setup_called = True

        try:
            # Notifierを取得
            notifier = Krita.instance().notifier()

            # imageCreatedシグナルに接続
            notifier.imageCreated.connect(self.on_image_created)

            # viewCreatedシグナルに接続
            notifier.viewCreated.connect(self.on_view_created)
        except Exception as e:
            # エラーが発生してもプラグインの動作を継続
            print(f"Notifier接続エラー: {e}")

    def on_image_created(self, document):
        """画像作成イベントハンドラ"""
        print(f"画像作成イベント検知: {document}")
        self._load_metadata_from_document()

    def on_view_created(self, view):
        """ビュー作成イベントハンドラ"""
        print(f"ビュー作成イベント検知: {view}")
        self._load_metadata_from_document()

    def _load_metadata_from_document(self):
        """ドキュメントからメタデータを読み込む"""
        try:
            # Dockerインスタンスが設定されているか確認
            docker = self.get_docker_instance()
            if not docker:
                return

            # Operationsインスタンスが存在するか確認
            if not hasattr(docker, 'operations') or not docker.operations:
                return

            # メタデータを読み込む
            docker.operations.load_directory_from_metadata()
            docker.operations.load_timeouts_from_metadata()
        except Exception as e:
            # エラーが発生してもプラグインの動作を継続
            print(f"メタデータ読み込みエラー: {e}")

    def set_docker_instance(self, docker):
        """Dockerインスタンスを設定"""
        self._docker_instance = docker

    def get_docker_instance(self):
        """Dockerインスタンスを取得"""
        return self._docker_instance

    def createActions(self, window: Window):
        pass


# そして拡張機能を Krita の拡張機能一覧に追加します:
Krita.instance().addExtension(BLTExtension(Krita.instance()))

Krita.instance().addDockWidgetFactory(
    DockWidgetFactory(
        "BlenderLayerTransfer", DockWidgetFactoryBase.DockPosition.DockRight, BLTDocker
    )
)
