import ubinascii
import json

class DeviceRegistrar:
    """负责设备注册流程的类"""

    def __init__(self, network_manager, display_controller):
        """
        初始化设备注册器。

        Args:
            network_manager: NetworkManager的实例，用于网络通信。
            display_controller: 显示控制器实例，用于更新UI。
        """
        self.net_manager = network_manager
        self.display = display_controller
        self.mac_addr = None

    def _get_mac_address(self):
        """
        获取并缓存设备的MAC地址。

        Returns:
            MAC地址字符串，如果失败则返回None。
        """
        if self.mac_addr is None:
            try:
                wlan = self.net_manager.get_wlan()
                self.mac_addr = ubinascii.hexlify(wlan.config('mac'), ':').decode()
                print(f"设备MAC地址: {self.mac_addr}")
            except Exception as e:
                print(f"获取MAC地址失败: {e}")
                self.display.update_state("cry")
                self.display.set_content("无法获取MAC地址")
                return None
        return self.mac_addr

    async def register_tools(self, tools):
        """
        向服务器注册客户端具备的工具。

        Args:
            tools (list): 一个包含工具定义的列表，遵循OpenAI tool-calling规范。

        Returns:
            bool: 表示注册消息是否成功发送。
        """
        mac = self._get_mac_address()
        if not mac:
            return False

        self.display.set_content("正在注册工具...")

        registration_msg = json.dumps({
            "jsonrpc": "2.0",
            "method": "mcp/registerTools",
            "params": {
                "mac_addr": mac,
                "tools": tools
            },
            "id": f"client-reg-{mac}"
        })

        # 使用await调用异步发送方法
        if not await self.net_manager.send_text_data(registration_msg):
            self.display.update_state("cry")
            self.display.set_content("工具注册失败！")
            return False
        
        print("工具注册消息已发送")
        return True 