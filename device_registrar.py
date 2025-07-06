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

    def execute(self):
        """
        执行完整的设备注册流程。

        Returns:
            一个元组 (bool, str|None)，表示注册是否成功以及设备的MAC地址。
        """
        mac = self._get_mac_address()
        if not mac:
            return False, None

        self.display.set_content("正在注册设备...")
        
        registration_msg = json.dumps({
            "type": "register",
            "mac_addr": mac
        })

        if not self.net_manager.send_text_data(registration_msg):
            self.display.update_state("cry")
            self.display.set_content("设备注册失败！")
            return False, None
        
        print("设备注册消息已发送")
        return True, mac 