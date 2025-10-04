"""Krita(gRPC¯é¤¢óÈ"""

import asyncio
from typing import Optional, List
from grpclib.client import Channel
import sys
from pathlib import Path

# UŒ_³üÉ’¤óİüÈÑ¹kı 
api_path = Path(__file__).parent.parent.parent / "API" / "gen" / "python"
sys.path.insert(0, str(api_path))

from layer_transfer import (
    BlenderStub,
    PingRequest,
    SetDirectoryRequest,
    PushStructureRequest,
    SaveAllImagesRequest,
    LayerNode,
    ErrorInfo
)


class BlenderRPCClient:
    """Blender gRPCµüÓ¹hná¯é¤¢óÈ"""
    
    def __init__(self, host: str = "localhost", port: int = 50051):
        """
        
        
        Args:
            host: µüĞüÛ¹È
            port: µüĞüİüÈ
        """
        self.host = host
        self.port = port
        self.channel: Optional[Channel] = None
        self.stub: Optional[BlenderStub] = None
    
    async def connect(self):
        """µüĞük¥š"""
        self.channel = Channel(self.host, self.port)
        self.stub = BlenderStub(self.channel)
    
    async def disconnect(self):
        """µüĞüK‰­"""
        if self.channel:
            self.channel.close()
            self.channel = None
            self.stub = None
    
    async def ping(self, message: str = "ping") -> tuple[str, int]:
        """
        Pingê¯¨¹È’á
        
        Args:
            message: ááÃ»ü¸
            
        Returns:
            (áÃ»ü¸, ¿¤à¹¿ó×)n¿×ë
        """
        if not self.stub:
            raise RuntimeError("Not connected to server")
        
        request = PingRequest(message=message)
        response = await self.stub.ping(request)
        return response.message, response.timestamp
    
    async def set_directory(self, directory: str) -> bool:
        """
        İXÇ£ì¯Èê’-š
        
        Args:
            directory: Ç£ì¯ÈêÑ¹
            
        Returns:
            ŸW_4True
        """
        if not self.stub:
            raise RuntimeError("Not connected to server")
        
        request = SetDirectoryRequest(directory=directory)
        response = await self.stub.set_directory(request)
        return response.success
    
    async def push_structure(self, layers: List[LayerNode]) -> tuple[bool, int, List[LayerNode], List[ErrorInfo]]:
        """
        ì¤äüË ’á
        
        Args:
            layers: ì¤äüÎüÉnê¹È
            
        Returns:
            (ŸÕé°, ×áì¤äüp, Í\ê¹È, ¨éüê¹È)n¿×ë
        """
        if not self.stub:
            raise RuntimeError("Not connected to server")
        
        request = PushStructureRequest(structure=layers)
        response = await self.stub.push_structure(request)
        return (
            response.success,
            response.received_layer_count,
            response.operations,
            response.errors
        )
    
    async def save_all_images(self, directory: str, format: str = "png") -> tuple[bool, int, List[str], List[ErrorInfo]]:
        """
        h;Ï’İX
        
        Args:
            directory: İXHÇ£ì¯Èê
            format: ;ÏÕ©üŞÃÈ (png, jpgI)
            
        Returns:
            (ŸÕé°, İXp, İXÑ¹ê¹È, ¨éüê¹È)n¿×ë
        """
        if not self.stub:
            raise RuntimeError("Not connected to server")
        
        request = SaveAllImagesRequest(directory=directory, format=format)
        response = await self.stub.save_all_images(request)
        return (
            response.success,
            response.saved_count,
            response.saved_paths,
            response.errors
        )
    
    async def __aenter__(self):
        """³óÆ­¹ÈŞÍü¸ãühWf(Bn¥š"""
        await self.connect()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """³óÆ­¹ÈŞÍü¸ãühWf(Bn­"""
        await self.disconnect()


# (‹
async def main():
    """(‹"""
    async with BlenderRPCClient() as client:
        # Pingá
        message, timestamp = await client.ping("hello")
        print(f"Ping response: {message} at {timestamp}")
        
        # Ç£ì¯Èê-š
        success = await client.set_directory("/tmp/images")
        print(f"Set directory: {success}")


if __name__ == "__main__":
    asyncio.run(main())