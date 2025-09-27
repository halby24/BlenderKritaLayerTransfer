# UCUPaint Operator呼び出しサンプルコード
# UCUPaintのOperatorを直接bpy.opsで呼び出す方法の調査結果

import bpy
from typing import Optional, Any

def create_image_layer(layer_name: str = "New Image", width: int = 1024, height: int = 1024, 
                      channel_idx: int = 0, blend_type: str = 'MIX', uv_map: str = 'UVMap') -> dict:
    """
    画像レイヤーを作成するOperatorを呼び出し
    
    Args:
        layer_name: レイヤー名
        width: 画像幅
        height: 画像高さ
        channel_idx: チャンネルインデックス（0=メインチャンネル）
        blend_type: ブレンドモード
        uv_map: 使用するUVマップ名
        
    Returns:
        Operatorの実行結果
    """
    return bpy.ops.wm.y_new_layer(
        name=layer_name,
        type='IMAGE',
        width=width,
        height=height,
        channel_idx=channel_idx,
        blend_type=blend_type,
        uv_map=uv_map
    )

def create_group_layer(layer_name: str = "New Group") -> dict:
    """
    グループレイヤーを作成するOperatorを呼び出し
    
    Args:
        layer_name: グループレイヤー名
        
    Returns:
        Operatorの実行結果
    """
    return bpy.ops.wm.y_new_layer(
        name=layer_name,
        type='GROUP'
    )

def create_solid_color_layer(layer_name: str = "Solid Color", 
                           solid_color: tuple = (1.0, 1.0, 1.0),
                           channel_idx: int = 0,
                           blend_type: str = 'MIX',
                           uv_map: str = 'UVMap') -> dict:
    """
    ソリッドカラーレイヤーを作成するOperatorを呼び出し
    
    Args:
        layer_name: レイヤー名
        solid_color: RGB色値 (R, G, B)
        channel_idx: チャンネルインデックス
        blend_type: ブレンドモード
        uv_map: 使用するUVマップ名
        
    Returns:
        Operatorの実行結果
    """
    return bpy.ops.wm.y_new_layer(
        name=layer_name,
        type='COLOR',
        solid_color=solid_color,
        channel_idx=channel_idx,
        blend_type=blend_type,
        uv_map=uv_map
    )

def create_layer_with_image_mask(layer_name: str = "Layer with Mask",
                               layer_type: str = 'COLOR',
                               solid_color: tuple = (1.0, 1.0, 1.0),
                               uv_map: str = 'UVMap',
                               mask_uv_name: str = 'UVMap',
                               mask_color: str = 'BLACK') -> dict:
    """
    画像マスク付きレイヤーを作成するOperatorを呼び出し
    
    Args:
        layer_name: レイヤー名
        layer_type: レイヤータイプ ('IMAGE', 'COLOR', etc.)
        solid_color: レイヤーの色（COLOR typeの場合）
        uv_map: メインのUVマップ名
        mask_uv_name: マスク用UVマップ名
        mask_color: マスクの初期色 ('WHITE'=不透明, 'BLACK'=透明)
        
    Returns:
        Operatorの実行結果
    """
    return bpy.ops.wm.y_new_layer(
        name=layer_name,
        type=layer_type,
        solid_color=solid_color,
        uv_map=uv_map,
        add_mask=True,
        mask_type='IMAGE',
        mask_uv_name=mask_uv_name,
        mask_color=mask_color
    )

def create_vertex_color_layer(layer_name: str = "Vertex Color",
                            channel_idx: int = 0,
                            blend_type: str = 'MIX',
                            vcol_data_type: str = 'BYTE_COLOR',
                            vcol_domain: str = 'POINT') -> dict:
    """
    頂点カラーレイヤーを作成するOperatorを呼び出し
    
    Args:
        layer_name: レイヤー名
        channel_idx: チャンネルインデックス
        blend_type: ブレンドモード
        vcol_data_type: 頂点カラーデータタイプ
        vcol_domain: 頂点カラードメイン
        
    Returns:
        Operatorの実行結果
    """
    return bpy.ops.wm.y_new_layer(
        name=layer_name,
        type='VCOL',
        channel_idx=channel_idx,
        blend_type=blend_type,
        vcol_data_type=vcol_data_type,
        vcol_domain=vcol_domain
    )

def create_texture_layer(layer_name: str = "Noise Texture",
                       texture_type: str = 'NOISE',
                       channel_idx: int = 0,
                       blend_type: str = 'MIX',
                       texcoord_type: str = 'UV',
                       uv_map: str = 'UVMap') -> dict:
    """
    プロシージャルテクスチャレイヤーを作成するOperatorを呼び出し
    
    Args:
        layer_name: レイヤー名
        texture_type: テクスチャタイプ ('NOISE', 'BRICK', 'CHECKER', 'GRADIENT', etc.)
        channel_idx: チャンネルインデックス
        blend_type: ブレンドモード
        texcoord_type: テクスチャ座標タイプ
        uv_map: 使用するUVマップ名
        
    Returns:
        Operatorの実行結果
    """
    return bpy.ops.wm.y_new_layer(
        name=layer_name,
        type=texture_type,
        channel_idx=channel_idx,
        blend_type=blend_type,
        texcoord_type=texcoord_type,
        uv_map=uv_map
    )

def open_image_as_layer(image_path: str, 
                       layer_name: Optional[str] = None,
                       channel_idx: int = 0,
                       blend_type: str = 'MIX',
                       texcoord_type: str = 'UV',
                       uv_map: str = 'UVMap') -> dict:
    """
    既存の画像ファイルをレイヤーとして開くOperatorを呼び出し
    
    Args:
        image_path: 画像ファイルのパス
        layer_name: レイヤー名（Noneの場合はファイル名を使用）
        channel_idx: チャンネルインデックス
        blend_type: ブレンドモード
        texcoord_type: テクスチャ座標タイプ
        uv_map: 使用するUVマップ名
        
    Returns:
        Operatorの実行結果
    """
    import os
    
    directory = os.path.dirname(image_path)
    filename = os.path.basename(image_path)
    
    return bpy.ops.wm.y_open_image_to_layer(
        files=[{"name": filename}],
        directory=directory,
        uv_map=uv_map,
        channel_idx=channel_idx,
        blend_type=blend_type,
        texcoord_type=texcoord_type
    )

def create_layer_mask(mask_name: str = "Image Mask",
                     mask_type: str = 'IMAGE',
                     mask_color: str = 'BLACK',
                     uv_name: str = 'UVMap') -> dict:
    """
    アクティブレイヤーにマスクを追加するOperatorを呼び出し
    
    Args:
        mask_name: マスク名
        mask_type: マスクタイプ ('IMAGE', 'VCOL', 'COLOR_ID', 'EDGE_DETECT')
        mask_color: マスクの初期色 ('WHITE'=不透明, 'BLACK'=透明)
        uv_name: 使用するUVマップ名
        
    Returns:
        Operatorの実行結果
    """
    return bpy.ops.wm.y_new_layer_mask(
        name=mask_name,
        type=mask_type,
        color_option=mask_color,
        uv_name=uv_name
    )

def duplicate_layer() -> dict:
    """
    アクティブレイヤーを複製するOperatorを呼び出し
    
    Returns:
        Operatorの実行結果
    """
    return bpy.ops.wm.y_duplicate_layer()

def remove_layer() -> dict:
    """
    アクティブレイヤーを削除するOperatorを呼び出し
    
    Returns:
        Operatorの実行結果
    """
    return bpy.ops.wm.y_remove_layer()

def move_layer(direction: str = 'UP') -> dict:
    """
    レイヤーを上下に移動するOperatorを呼び出し
    
    Args:
        direction: 移動方向 ('UP' or 'DOWN')
        
    Returns:
        Operatorの実行結果
    """
    return bpy.ops.wm.y_move_layer(direction=direction)

# Operatorの呼び出し時の注意点とコンテキスト要件

def check_ucupaint_context() -> bool:
    """
    UCUPaintのOperatorを呼び出すためのコンテキストをチェック
    
    Returns:
        コンテキストが有効かどうか
    """
    # 1. アクティブオブジェクトがあるか
    if not bpy.context.object:
        print("❌ アクティブオブジェクトがありません")
        return False
    
    # 2. メッシュオブジェクトか（頂点カラーレイヤーの場合は必須）
    if bpy.context.object.type != 'MESH':
        print("⚠️ アクティブオブジェクトがメッシュではありません（頂点カラーレイヤーは作成できません）")
    
    # 3. アクティブマテリアルがあるか
    if not bpy.context.object.active_material:
        print("❌ アクティブマテリアルがありません")
        return False
    
    # 4. Y Paintノードがあるか
    material = bpy.context.object.active_material
    if not material.node_tree:
        print("❌ マテリアルにノードツリーがありません")
        return False
    
    yp_node = None
    for node in material.node_tree.nodes:
        if node.type == 'GROUP' and hasattr(node.node_tree, 'yp'):
            yp_node = node
            break
    
    if not yp_node:
        print("❌ Y Paintノードが見つかりません")
        return False
    
    print("✅ UCUPaintのコンテキストが有効です")
    return True

def setup_ucupaint_node() -> dict:
    """
    Y Paintノードをセットアップするクイックセットアップを実行
    
    Returns:
        Operatorの実行結果
    """
    return bpy.ops.wm.y_quick_ypaint_node_setup(type='BSDF_PRINCIPLED')

# 実行例とエラーハンドリング

def safe_create_layer(layer_name: str, layer_type: str = 'IMAGE', **kwargs) -> bool:
    """
    安全にレイヤーを作成（エラーハンドリング付き）
    
    Args:
        layer_name: レイヤー名
        layer_type: レイヤータイプ
        **kwargs: その他のパラメータ
        
    Returns:
        作成成功かどうか
    """
    try:
        # コンテキストチェック
        if not check_ucupaint_context():
            print(f"❌ コンテキストエラー: レイヤー '{layer_name}' を作成できません")
            return False
        
        # Operatorを実行
        result = bpy.ops.wm.y_new_layer(
            name=layer_name,
            type=layer_type,
            **kwargs
        )
        
        if result == {'FINISHED'}:
            print(f"✅ レイヤー作成成功: '{layer_name}' (タイプ: {layer_type})")
            return True
        else:
            print(f"❌ レイヤー作成失敗: '{layer_name}' - 結果: {result}")
            return False
            
    except Exception as e:
        print(f"❌ レイヤー作成エラー: '{layer_name}' - {str(e)}")
        return False

# 調査結果サマリー
"""
=== UCUPaint Operator呼び出し調査結果 ===

1. YNewLayerオペレーターの正確なbl_idname:
   "wm.y_new_layer"

2. 主要なパラメータ:
   - name: レイヤー名 (StringProperty)
   - type: レイヤータイプ ('IMAGE', 'GROUP', 'COLOR', 'VCOL', 'NOISE', 'BRICK', etc.)
   - width/height: 画像サイズ (IntProperty, default=1024)
   - channel_idx: チャンネルインデックス (EnumProperty)
   - blend_type: ブレンドモード (EnumProperty, default='MIX')
   - texcoord_type: テクスチャ座標タイプ (EnumProperty, default='UV')
   - uv_map: UVマップ名 (StringProperty)
   - solid_color: ソリッドカラー (FloatVectorProperty)
   - add_mask: マスク追加フラグ (BoolProperty)
   - mask_type: マスクタイプ ('IMAGE', 'VCOL', 'COLOR_ID', 'EDGE_DETECT')

3. コンテキスト要件:
   - アクティブオブジェクトが必要
   - アクティブマテリアルが必要  
   - Y Paintノード（ucupaintのメインノード）が必要
   - 頂点カラーレイヤーの場合はメッシュオブジェクトが必要

4. 関連Operator:
   - wm.y_new_layer_mask: レイヤーマスク作成
   - wm.y_open_image_to_layer: 画像ファイルからレイヤー作成
   - wm.y_duplicate_layer: レイヤー複製
   - wm.y_remove_layer: レイヤー削除
   - wm.y_move_layer: レイヤー移動
   - wm.y_quick_ypaint_node_setup: Y Paintノード初期セットアップ

5. 呼び出し例:
   bpy.ops.wm.y_new_layer(name='My Layer', type='IMAGE', width=1024, height=1024)
   bpy.ops.wm.y_new_layer(name='Group', type='GROUP')
   bpy.ops.wm.y_new_layer(name='Color', type='COLOR', solid_color=(1,0,0))

6. 注意点:
   - Operatorを呼び出す前にcheck_ucupaint_context()でコンテキストを確認推奨
   - エラーハンドリングを適切に行う
   - Y Paintノードが存在しない場合は先にsetup_ucupaint_node()を実行
"""