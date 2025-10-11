from dataclasses import dataclass
from pathlib import Path
import asyncio
import bpy
from bpy.types import Context, Image

from layer_transfer import ErrorInfo, LayerNode, LayerType, BlendMode
from .ucupaint_api import UcupaintApi

# タイムアウト設定（秒）
TIMEOUT_FILE_IO = 10.0  # 画像読み込みタイムアウト
TIMEOUT_UCUPAINT_API = 30.0  # Ucupaint API呼び出しタイムアウト


class LayerSyncError(Exception):
    """レイヤー同期処理固有のエラー"""
    pass


def _check_ucupaint_enabled() -> bool:
    """Ucupaintアドオンが有効化されているか確認

    Returns:
        bool: 有効な場合True

    Raises:
        LayerSyncError: Ucupaintアドオンが無効の場合
    """
    try:
        # Ucupaintアドオンのインポートを試行
        from bl_ext.blender_org.ucupaint import common
        return True
    except ImportError:
        raise LayerSyncError("Ucupaintアドオンが有効化されていません。アドオンを有効化してください。")


@dataclass
class Layer:
    id: str  # 内部管理用ID（順序番号）
    original_id: str  # Kritaレイヤー元ID（ファイル名と一致）
    name: str
    layer_type: LayerType
    depth: int
    opacity: float = 1.0
    blend_mode: BlendMode = BlendMode.NORMAL
    visible: bool = True


def flatten_layers(layers: list[LayerNode]) -> list[Layer]:
    """LayerNodeの階層構造を平坦化し、各階層で順序を反転してLayerに変換"""
    result: list[Layer] = []
    layer_id = 0

    def traverse(nodes: list[LayerNode], depth: int = 0):
        nonlocal layer_id
        # 現在の階層のノードを逆順で処理
        for node in reversed(nodes):
            # LayerNodeをLayerに変換（プロパティを含む）
            layer = Layer(
                id=str(layer_id),
                original_id=node.id,  # Kritaレイヤー元IDを保持
                name=node.name,
                layer_type=node.layer_type,
                depth=depth,
                opacity=node.opacity,
                blend_mode=node.blend_mode,
                visible=node.visible,
            )
            result.append(layer)
            layer_id += 1

            # 子要素があれば再帰的に処理
            if node.children:
                traverse(node.children, depth + 1)

    traverse(layers)
    return result


def create_layers(context: Context, layers: list[Layer], directory: str) -> tuple[int, list[ErrorInfo]]:
    """平坦化されたレイヤー構造から直接ucupaintのレイヤー構造を構築

    Args:
        context: Blenderコンテキスト
        layers: 平坦化されたレイヤーリスト
        directory: 画像ファイルディレクトリパス

    Returns:
        (成功数, エラーリスト)
    """
    from layer_transfer import ErrorInfo

    # Ucupaint有効化チェック
    try:
        _check_ucupaint_enabled()
    except LayerSyncError as e:
        print(f"⚠️ {e}")
        # Ucupaint無効の場合は全体エラーとして返す
        return 0, [ErrorInfo(
            code="UCUPAINT_DISABLED",
            message=str(e),
            details=""
        )]

    ucupaint_api = UcupaintApi()
    expected_depth = 0
    success_count = 0
    errors: list[ErrorInfo] = []

    for layer in layers:
        # layer_index = None

        try:
            if layer.layer_type == LayerType.GROUP:
                _create_group_layer(ucupaint_api, layer.name)
                expected_depth += 1
                success_count += 1
                print(f"✅ グループレイヤー '{layer.name}' 作成成功")
            elif layer.layer_type == LayerType.PAINT:
                _ = _create_paint_layer(ucupaint_api, context, layer, directory)
                success_count += 1
                print(f"✅ レイヤー '{layer.name}' 作成成功")

            if layer.depth < expected_depth:
                ucupaint_api.move_layer(direction="UP", inout="OUT")

        except LayerSyncError as e:
            # レイヤー同期エラーをキャッチし、エラーリストに追加
            error_info = ErrorInfo(
                code="LAYER_CREATE_FAILED",
                message=str(e),
                details=f"レイヤー名: {layer.name}, ID: {layer.original_id}"
            )
            errors.append(error_info)
            print(f"❌ レイヤー '{layer.name}' 作成失敗: {e}")
            # 次のレイヤー処理を継続

    return success_count, errors


def _validate_image_path(filepath: str, base_directory: str) -> bool:
    """画像ファイルパスの妥当性を検証

    Args:
        filepath: 検証対象のファイルパス
        base_directory: 許可されたベースディレクトリ

    Returns:
        bool: パスが妥当な場合True
    """
    try:
        resolved = Path(filepath).resolve()
        base = Path(base_directory).resolve()

        # ベースディレクトリ配下かチェック
        if not resolved.is_relative_to(base):
            print(f"❌ ディレクトリトラバーサル検出: {filepath}")
            return False

        # PNGフォーマットのみ許可
        if resolved.suffix.lower() != '.png':
            print(f"❌ サポート外のフォーマット: {resolved.suffix} (PNGのみサポート)")
            return False

        return True
    except Exception as e:
        print(f"❌ パス検証エラー: {e}")
        return False


def _load_or_create_image(filepath: str, layer_name: str, base_directory: str) -> Image:
    """画像ファイルを読み込むか、透明画像を生成

    Args:
        filepath: 画像ファイルパス
        layer_name: レイヤー名（Image Objectの名前として使用）
        base_directory: ベースディレクトリ（パス検証用）

    Returns:
        Blender Image Object

    Raises:
        LayerSyncError: 画像読み込みと透明画像生成の両方が失敗
    """
    # ファイルパス検証
    if not _validate_image_path(filepath, base_directory):
        raise LayerSyncError(f"無効な画像ファイルパス: {filepath}")

    # 既存画像データブロックの再利用
    existing_image = bpy.data.images.get(layer_name)
    if existing_image:
        print(f"♻️ 既存画像を再利用: '{layer_name}'")
        # ファイルが存在すれば再読み込み
        if Path(filepath).exists():
            try:
                existing_image.filepath = filepath
                existing_image.reload()
                print(f"✅ 画像を再読み込み: '{layer_name}'")
                return existing_image
            except Exception as e:
                print(f"⚠️ 画像再読み込み失敗: {e}")
                # 再読み込み失敗時は既存画像をそのまま返す
                return existing_image
        else:
            # ファイルが存在しない場合は既存画像をそのまま返す
            print(f"⚠️ ファイル不在、既存画像を使用: '{layer_name}'")
            return existing_image

    # 画像ファイルからの読み込みを試行
    if Path(filepath).exists():
        try:
            image = bpy.data.images.load(filepath)
            image.name = layer_name
            print(f"✅ 画像読み込み成功: '{layer_name}' <- {filepath}")
            return image
        except Exception as e:
            print(f"⚠️ 画像読み込み失敗: {e}")
            # 読み込み失敗時は透明画像生成にフォールバック

    # 透明画像生成（1024x1024 RGBA）
    try:
        image = bpy.data.images.new(
            name=layer_name,
            width=1024,
            height=1024,
            alpha=True,
            float_buffer=False
        )
        print(f"🆕 透明画像生成: '{layer_name}' (1024x1024 RGBA)")
        return image
    except Exception as e:
        raise LayerSyncError(f"画像読み込みと透明画像生成の両方が失敗: {e}")


def _map_blend_mode(krita_blend_mode: BlendMode) -> str:
    """Kritaブレンドモード → ucupaintブレンドモード変換

    Args:
        krita_blend_mode: Protocol Buffersで定義されたブレンドモード

    Returns:
        ucupaintブレンドモード文字列（サポート外は"MIX"）
    """
    # ブレンドモードマッピングテーブル
    blend_mode_map = {
        BlendMode.NORMAL: "MIX",
        BlendMode.MULTIPLY: "MULTIPLY",
        BlendMode.SCREEN: "SCREEN",
        BlendMode.OVERLAY: "OVERLAY",
        BlendMode.ADD: "ADD",
        BlendMode.SUBTRACT: "SUBTRACT",
        BlendMode.DARKEN: "DARKEN",
        BlendMode.LIGHTEN: "LIGHTEN",
        BlendMode.COLOR_DODGE: "COLOR_DODGE",
        BlendMode.COLOR_BURN: "COLOR_BURN",
        BlendMode.SOFT_LIGHT: "SOFT_LIGHT",
        BlendMode.HARD_LIGHT: "HARD_LIGHT",
        BlendMode.DIFFERENCE: "DIFFERENCE",
    }

    # マッピングテーブルから取得、サポート外は"MIX"にフォールバック
    ucupaint_mode = blend_mode_map.get(krita_blend_mode, "MIX")

    # サポート外のブレンドモード使用時は警告ログを出力
    if krita_blend_mode not in blend_mode_map:
        print(f"⚠️ サポート外のブレンドモード: {krita_blend_mode.name} → MIX にフォールバック")

    return ucupaint_mode


def _create_group_layer(ucupaint_api: UcupaintApi, layer_name: str):
    """Group Layerを作成（UCUPaint自然仕様使用）"""
    return ucupaint_api.add_layer(
        name=layer_name,
        layer_type="GROUP",
    )


def _create_paint_layer(
    ucupaint_api: UcupaintApi,
    context: Context,
    layer: Layer,
    directory: str
) -> int:
    """Paint Layerを作成（画像読み込み・プロパティ設定を含む）

    Args:
        ucupaint_api: Ucupaint API
        context: Blenderコンテキスト
        layer: レイヤー情報
        directory: 画像ファイルディレクトリパス

    Returns:
        レイヤーインデックス

    Raises:
        LayerSyncError: 画像読み込み/レイヤー作成失敗時
    """
    # レイヤーIDからファイルパスを構築
    filepath = f"{directory}/{layer.original_id}.png"

    # 画像を読み込むか透明画像を生成
    try:
        image = _load_or_create_image(filepath, layer.name, directory)
    except LayerSyncError as e:
        raise LayerSyncError(f"画像読み込み失敗: {e}")

    # ブレンドモードを変換
    ucupaint_blend_mode = _map_blend_mode(layer.blend_mode)

    # ucupaintレイヤーを作成（Image Object、ブレンドモード、不透明度、可視性を設定）
    layer_index = ucupaint_api.add_layer_from_image(
        layer.name,
        image,
        blend_mode=ucupaint_blend_mode,
        # TODO: opacityとvisibleのサポート（ucupaint APIが対応しているか確認が必要）
    )

    if layer_index is None:
        raise LayerSyncError(f"レイヤー '{layer.name}' の作成に失敗しました")

    return layer_index
