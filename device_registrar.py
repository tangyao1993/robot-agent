"""
简化的设备注册器模块
专注于基本的设备注册功能
"""

import ubinascii
import json

class DeviceRegistrar:
    """简化的设备注册器"""
    
    def __init__(self):
        """初始化设备注册器"""
        self.mac_addr = None
    
    def get_mac_address(self, network_manager):
        """获取设备MAC地址"""
        if self.mac_addr is None:
            try:
                wlan = network_manager.wlan
                self.mac_addr = ubinascii.hexlify(wlan.config('mac'), ':').decode()
                print(f"设备MAC地址: {self.mac_addr}")
            except Exception as e:
                print(f"获取MAC地址失败: {e}")
                return None
        return self.mac_addr
    
    async def register_device(self, network_manager, client_tools=None):
        """注册设备到服务器"""
        mac = self.get_mac_address(network_manager)
        if not mac:
            return False
        
        print("正在注册设备...")
        
        # 简化的注册消息
        registration_msg = json.dumps({
            "jsonrpc": "2.0",
            "method": "mcp/registerTools",
            "params": {
                "mac_addr": mac,
                "tools": client_tools or []
            },
            "id": f"client-reg-{mac}"
        })
        
        # 发送注册消息
        success = await network_manager.send_text_data(registration_msg)
        
        if success:
            print("设备注册成功")
        else:
            print("设备注册失败")
        
        return success

