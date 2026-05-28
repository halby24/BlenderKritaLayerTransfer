"""BLTExtensionのNotifier接続機能のテスト"""
import sys
import unittest
from unittest.mock import Mock, MagicMock, patch
from typing import Optional


class TestBLTExtensionNotifierSetup(unittest.TestCase):
    """BLTExtension.setup()メソッドのテスト"""

    def setUp(self):
        """各テストの前処理"""
        # Kritaモジュールをモック
        self.mock_krita = MagicMock()
        self.mock_pyqt5 = MagicMock()
        self.mock_notifier = MagicMock()

        # Krita.instance()とnotifier()をモック
        self.mock_krita.instance.return_value.notifier.return_value = self.mock_notifier

        # モジュールをパッチ（PyQt5も含める）
        self.modules_patcher = patch.dict('sys.modules', {
            'krita': self.mock_krita,
            'PyKrita.krita': MagicMock(),
            'PyQt5': self.mock_pyqt5,
            'PyQt5.QtWidgets': MagicMock(),
            'PyQt5.QtCore': MagicMock(),
        })
        self.modules_patcher.start()

    def tearDown(self):
        """各テストの後処理"""
        self.modules_patcher.stop()

    def test_setup_connects_to_notifier_signals(self):
        """setup()がNotifierのimageCreatedとviewCreatedシグナルに接続することを確認"""
        # Arrange
        sys.path.insert(0, 'Krita')
        from BlenderKritaLayerTransfer import BLTExtension
        extension = BLTExtension(None)

        # Act
        extension.setup()

        # Assert
        # imageCreatedシグナルに接続されたことを確認
        self.mock_notifier.imageCreated.connect.assert_called_once()
        # viewCreatedシグナルに接続されたことを確認
        self.mock_notifier.viewCreated.connect.assert_called_once()

    def test_setup_is_called_only_once(self):
        """setup()が1回のみ実行されることを確認（複数回呼び出しても接続は1回）"""
        # Arrange
        sys.path.insert(0, 'Krita')
        from BlenderKritaLayerTransfer import BLTExtension
        extension = BLTExtension(None)

        # Act
        extension.setup()
        extension.setup()  # 2回目の呼び出し

        # Assert
        # 接続は1回のみ実行される
        self.assertEqual(self.mock_notifier.imageCreated.connect.call_count, 1)
        self.assertEqual(self.mock_notifier.viewCreated.connect.call_count, 1)

    def test_setup_handles_notifier_retrieval_failure(self):
        """Notifier取得失敗時にエラーが発生しないことを確認"""
        # Arrange
        sys.path.insert(0, 'Krita')
        from BlenderKritaLayerTransfer import BLTExtension
        self.mock_krita.instance.return_value.notifier.side_effect = Exception("Notifier取得失敗")
        extension = BLTExtension(None)

        # Act & Assert
        # エラーが発生しないことを確認
        try:
            extension.setup()
        except Exception as e:
            self.fail(f"setup()がエラーをスローしました: {e}")


if __name__ == '__main__':
    unittest.main()
