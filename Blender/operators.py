from bpy.types import Operator, Context
from . import rpc_server
from .rpc_service import BlenderService


class BKLT_OT_StartServer(Operator):
    """RPCサーバーを起動する"""

    bl_idname = "bklt.start_server"
    bl_label = "Start RPC Server"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: Context):
        try:
            if rpc_server.is_server_running():
                self.report({"INFO"}, "サーバーは既に起動しています")
            else:
                service = BlenderService()
                if rpc_server.start_server(service):
                    self.report({"INFO"}, "サーバーを起動しました")
                else:
                    self.report({"ERROR"}, "サーバーの起動に失敗しました")
                    return {"CANCELLED"}
        except Exception as e:
            self.report({"ERROR"}, f"サーバーの起動に失敗: {str(e)}")
            return {"CANCELLED"}

        return {"FINISHED"}


class BKLT_OT_StopServer(Operator):
    """RPCサーバーを停止する"""

    bl_idname = "bklt.stop_server"
    bl_label = "Stop RPC Server"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: Context):
        try:
            if not rpc_server.is_server_running():
                self.report({"INFO"}, "サーバーは起動していません")
            else:
                if rpc_server.stop_server():
                    self.report({"INFO"}, "サーバーを停止しました")
                else:
                    self.report({"ERROR"}, "サーバーの停止に失敗しました")
                    return {"CANCELLED"}
        except Exception as e:
            self.report({"ERROR"}, f"サーバーの停止に失敗: {str(e)}")
            return {"CANCELLED"}

        return {"FINISHED"}


# 登録用リスト
operator_classes: list[type] = [
    BKLT_OT_StartServer,
    BKLT_OT_StopServer,
]
