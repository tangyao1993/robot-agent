import network
import time
import random
import ssl
import uasyncio as asyncio # 导入uasyncio

# --- WiFi 和 服务器配置 ---
WIFI_SSID = "Xiaomi_F402"
WIFI_PASSWORD = "wznba778899"
SERVER_IP = "192.168.31.157"
SERVER_PORT = 8888
WS_PATH = "/ws"  # WebSocket路径，根据服务器配置调整

# 尝试导入ubinascii，如果不可用则提供备选方案
try:
    import ubinascii
except ImportError:
    # 如果没有ubinascii，使用普通的binascii或者定义自己的base64编码函数
    ubinascii = None

class WebSocketClient:
    def __init__(self):
        self.reader = None
        self.writer = None
        self.connected = False
    
    def _generate_key(self):
        """生成WebSocket握手密钥"""
        rand = bytes([random.randint(0, 255) for _ in range(16)])
        
        # 如果ubinascii可用，使用它进行base64编码
        if ubinascii:
            return ubinascii.b2a_base64(rand).decode().strip()
        else:
            # 备选方案：使用binascii库的标准函数或自定义编码
            # 简单的base64实现（针对WebSocket握手）
            base64_chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
            result = ""
            
            # 处理每组3字节
            for i in range(0, len(rand), 3):
                chunk = rand[i:i+3]
                padded = chunk + b'\x00' * (3 - len(chunk))
                
                n = (padded[0] << 16) | (padded[1] << 8) | padded[2]
                
                # 将24位转换为4个6位值
                chars = [
                    base64_chars[(n >> 18) & 0x3F],
                    base64_chars[(n >> 12) & 0x3F],
                    base64_chars[(n >> 6) & 0x3F],
                    base64_chars[n & 0x3F]
                ]
                
                # 处理填充
                if len(chunk) < 3:
                    chars[3] = '='
                    if len(chunk) < 2:
                        chars[2] = '='
                
                result += ''.join(chars)
                
            return result
    
    async def connect(self, host, port, path="/", use_ssl=False):
        """异步连接到WebSocket服务器"""
        try:
            # 使用uasyncio.open_connection进行异步连接
            self.reader, self.writer = await asyncio.open_connection(host, port, ssl=use_ssl)
            
            # 生成并发送WebSocket握手请求
            key = self._generate_key()
            req = (
                f"GET {path} HTTP/1.1\r\n"
                f"Host: {host}:{port}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n"
                "\r\n"
            )
            self.writer.write(req.encode())
            await self.writer.drain()
            
            # 异步读取和验证服务器响应
            line = await self.reader.readline()
            if b"HTTP/1.1 101" not in line:
                raise Exception(f"WebSocket握手失败: {line.decode().strip()}")
            
            # 读取并丢弃所有头部，直到遇到空行
            while True:
                header_line = await self.reader.readline()
                if header_line == b'\r\n':
                    break
            
            self.connected = True
            return True
            
        except Exception as e:
            if self.writer:
                await self.writer.aclose()
            self.reader = None
            self.writer = None
            self.connected = False
            print(f"WebSocket连接异常: {e}")
            return False
    
    async def send_binary(self, data):
        """异步发送二进制数据帧"""
        if not self.connected or not self.writer:
            return False
        
        length = len(data)
        frame = bytearray()
        
        frame.append(0x82)
        
        if length < 126:
            frame.append(0x80 | length)
        elif length < 65536:
            frame.append(0x80 | 126)
            frame.append((length >> 8) & 0xFF)
            frame.append(length & 0xFF)
        else:
            frame.append(0x80 | 127)
            for i in range(7, -1, -1):
                frame.append((length >> (i * 8)) & 0xFF)
        
        mask = bytearray([random.randint(0, 255) for _ in range(4)])
        frame.extend(mask)
        
        masked_data = bytearray(data[i] ^ mask[i % 4] for i in range(length))
        frame.extend(masked_data)
        
        try:
            self.writer.write(frame)
            await self.writer.drain()
            return True
        except Exception as e:
            self.connected = False
            print(f"WebSocket send_binary error: {e}")
            return False

    async def send_text(self, data):
        """异步发送文本数据帧"""
        if not self.connected or not self.writer:
            return False
        
        payload = data.encode('utf-8')
        length = len(payload)
        frame = bytearray()
        
        frame.append(0x81)
        
        if length < 126:
            frame.append(0x80 | length)
        elif length < 65536:
            frame.append(0x80 | 126)
            frame.append((length >> 8) & 0xFF)
            frame.append(length & 0xFF)
        else:
            frame.append(0x80 | 127)
            for i in range(7, -1, -1):
                frame.append((length >> (i * 8)) & 0xFF)

        mask = bytearray([random.randint(0, 255) for _ in range(4)])
        frame.extend(mask)
        
        masked_data = bytearray(payload[i] ^ mask[i % 4] for i in range(length))
        frame.extend(masked_data)
        
        try:
            self.writer.write(frame)
            await self.writer.drain()
            return True
        except Exception as e:
            self.connected = False
            print(f"WebSocket send_text error: {e}")
            return False
    
    async def receive(self, max_size=16384):
        """异步接收一个完整的WebSocket帧。"""
        if not self.connected or not self.reader:
            return None
        
        try:
            header = await self.reader.readexactly(2)
            
            opcode = header[0] & 0x0F
            if opcode == 0x8:  # 关闭帧
                self.connected = False
                return b''
            
            payload_len = header[1] & 0x7F

            if payload_len == 126:
                len_bytes = await self.reader.readexactly(2)
                payload_len = (len_bytes[0] << 8) | len_bytes[1]
            elif payload_len == 127:
                len_bytes = await self.reader.readexactly(8)
                payload_len = 0
                for i in range(8):
                    payload_len = (payload_len << 8) | len_bytes[i]
            
            if payload_len > max_size:
                raise ValueError(f"Payload size {payload_len} exceeds max_size {max_size}")

            payload = await self.reader.readexactly(payload_len)
            return payload

        except (asyncio.IncompleteReadError, EOFError) as e:
            self.connected = False
            print(f"WebSocket连接已关闭: {e}")
            return b''
        except Exception as e:
            self.connected = False
            print(f"WebSocket接收错误: {e}")
            return b''

    async def close(self):
        """异步关闭WebSocket连接"""
        if self.writer:
            try:
                close_frame = bytearray([0x88, 0x02, 0x03, 0xE8])
                self.writer.write(close_frame)
                await self.writer.drain()
                await self.writer.aclose()
            except Exception as e:
                print(f"关闭连接时出错: {e}")
            finally:
                self.writer = None
                self.reader = None
        self.connected = False

class NetworkManager:
    def __init__(self, ssid=WIFI_SSID, password=WIFI_PASSWORD, server_ip=SERVER_IP, server_port=SERVER_PORT, ws_path=WS_PATH):
        self.WIFI_SSID = ssid
        self.WIFI_PASSWORD = password
        self.SERVER_IP = server_ip
        self.SERVER_PORT = server_port
        self.WS_PATH = ws_path
        self.wlan = network.WLAN(network.STA_IF)
        self.wlan.active(True)
        self.websocket_client = None
        self.ip_address = None
        self.connected = False

    def get_wlan(self):
        """返回WLAN实例"""
        return self.wlan

    def connect_wifi(self):
        """连接到Wi-Fi，带超时和重试机制"""
        if self.wlan.isconnected():
            self.ip_address = self.wlan.ifconfig()[0]
            return True
        self.wlan.active(True)
        self.wlan.connect(self.WIFI_SSID, self.WIFI_PASSWORD)

        timeout = 20
        start_time = time.time()
        while not self.wlan.isconnected():
            if time.time() - start_time > timeout:
                print("WiFi连接超时，正在重试...")
                self.wlan.disconnect()
                time.sleep(1)
                self.wlan.connect(self.WIFI_SSID, self.WIFI_PASSWORD)
                start_time = time.time()
            time.sleep(0.5)

        self.ip_address = self.wlan.ifconfig()[0]
        print(f"WiFi已连接, IP: {self.ip_address}")
        return True

    async def connect_websocket(self, host, port, path="/"):
        """建立WebSocket连接"""
        if self.websocket_client and self.websocket_client.connected:
            return True
            
        self.websocket_client = WebSocketClient()
        return await self.websocket_client.connect(host, port, path)

    def is_connected(self):
        """检查WiFi是否连接"""
        return self.wlan.isconnected()

    def is_websocket_connected(self):
        """检查WebSocket是否连接"""
        return self.websocket_client is not None and self.websocket_client.connected

    def get_socket(self):
        """获取底层WebSocket客户端对象，用于兼容性"""
        if not self.is_connected():
            if not self.connect_websocket(self.SERVER_IP, self.SERVER_PORT, self.WS_PATH):
                return None
        
        return self.websocket_client
        
    async def send_binary_data(self, data):
        """通过WebSocket发送二进制数据"""
        if not self.is_websocket_connected():
            return False
        return await self.websocket_client.send_binary(data)
    
    async def send_text_data(self, data):
        """通过WebSocket发送文本数据"""
        if not self.is_websocket_connected():
            return False
        return await self.websocket_client.send_text(data)

    async def receive_data(self):
        """从WebSocket接收数据"""
        if not self.is_websocket_connected():
            return None
        return await self.websocket_client.receive()

    async def close(self):
        """关闭所有连接"""
        if self.websocket_client:
            await self.websocket_client.close()
            self.websocket_client = None
        # WiFi连接通常保持活动状态，以便快速重新连接

    async def start_services(self):
        """启动所有网络服务"""
        if self.connect_wifi():
            return await self.connect_websocket(self.SERVER_IP, self.SERVER_PORT, self.WS_PATH)
        return False

    def get_ip(self):
        """获取设备的IP地址"""
        return self.ip_address