"""
简化的网络管理器模块
专注于基本的WiFi和WebSocket连接功能
"""

import network
import time
import random
import uasyncio as asyncio

# 网络配置
WIFI_SSID = "CMCC-esdp"
WIFI_PASSWORD = "a9akt5aw"
SERVER_IP = "192.168.1.3"
SERVER_PORT = 8889  # 更新为重构后的服务器端口
WS_PATH = "/ws"

class WebSocketClient:
    """简化的WebSocket客户端"""
    
    def __init__(self):
        self.reader = None
        self.writer = None
        self.connected = False
    
    def _generate_key(self):
        """生成WebSocket握手密钥"""
        rand = bytes([random.randint(0, 255) for _ in range(16)])
        # 简化的base64编码
        base64_chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
        result = ""
        
        for i in range(0, len(rand), 3):
            chunk = rand[i:i+3]
            padded = chunk + b'\x00' * (3 - len(chunk))
            n = (padded[0] << 16) | (padded[1] << 8) | padded[2]
            
            chars = [
                base64_chars[(n >> 18) & 0x3F],
                base64_chars[(n >> 12) & 0x3F],
                base64_chars[(n >> 6) & 0x3F],
                base64_chars[n & 0x3F]
            ]
            
            if len(chunk) < 3:
                chars[3] = '='
                if len(chunk) < 2:
                    chars[2] = '='
            
            result += ''.join(chars)
            
        return result
    
    async def connect(self, host, port, path="/"):
        """连接到WebSocket服务器"""
        try:
            self.reader, self.writer = await asyncio.open_connection(host, port)
            
            # 发送握手请求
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
            
            # 验证响应
            line = await self.reader.readline()
            if b"HTTP/1.1 101" not in line:
                raise Exception(f"握手失败: {line.decode().strip()}")
            
            # 跳过头部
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
            print(f"WebSocket连接错误: {e}")
            return False
    
    async def send_binary(self, data):
        """发送二进制数据"""
        if not self.connected or not self.writer:
            return False
        
        try:
            # 简化的帧构建
            frame = bytearray([0x82])  # 二进制帧
            
            length = len(data)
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
            
            # 添加掩码
            mask = bytearray([random.randint(0, 255) for _ in range(4)])
            frame.extend(mask)
            
            # 掩码数据
            masked_data = bytearray(data[i] ^ mask[i % 4] for i in range(length))
            frame.extend(masked_data)
            
            self.writer.write(frame)
            await self.writer.drain()
            return True
            
        except Exception as e:
            self.connected = False
            print(f"发送二进制数据错误: {e}")
            return False
    
    async def send_text(self, data):
        """发送文本数据"""
        if not self.connected or not self.writer:
            return False
        
        try:
            payload = data.encode('utf-8')
            frame = bytearray([0x81])  # 文本帧
            
            length = len(payload)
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
            
            # 添加掩码
            mask = bytearray([random.randint(0, 255) for _ in range(4)])
            frame.extend(mask)
            
            # 掩码数据
            masked_data = bytearray(payload[i] ^ mask[i % 4] for i in range(length))
            frame.extend(masked_data)
            
            self.writer.write(frame)
            await self.writer.drain()
            return True
            
        except Exception as e:
            self.connected = False
            print(f"发送文本数据错误: {e}")
            return False
    
    async def receive(self):
        """接收数据"""
        if not self.connected or not self.reader:
            return None
        
        try:
            header = await asyncio.wait_for(self.reader.readexactly(2), timeout=1.0)
            
            opcode = header[0] & 0x0F
            if opcode == 0x8:  # 关闭帧
                self.connected = False
                print("收到关闭帧，连接已断开")
                return b''
            
            payload_len = header[1] & 0x7F
            
            if payload_len == 126:
                len_bytes = await asyncio.wait_for(self.reader.readexactly(2), timeout=1.0)
                payload_len = (len_bytes[0] << 8) | len_bytes[1]
            elif payload_len == 127:
                len_bytes = await asyncio.wait_for(self.reader.readexactly(8), timeout=1.0)
                payload_len = 0
                for i in range(8):
                    payload_len = (payload_len << 8) | len_bytes[i]
            
            payload = await asyncio.wait_for(self.reader.readexactly(payload_len), timeout=1.0)
            return payload
            
        except asyncio.TimeoutError:
            print("接收数据超时")
            return None
        except Exception as e:
            self.connected = False
            print(f"接收数据错误: {e}")
            return b''
    
    async def close(self):
        """关闭连接"""
        if self.writer:
            try:
                await self.writer.aclose()
            except:
                pass
        self.reader = None
        self.writer = None
        self.connected = False
    
    def __aiter__(self):
        """支持异步迭代"""
        return self
    
    async def __anext__(self):
        """异步迭代器的下一个元素"""
        try:
            data = await self.receive()
            if data is None or data == b'':
                raise StopAsyncIteration
            return data
        except Exception as e:
            print(f"异步迭代器错误: {e}")
            raise StopAsyncIteration

class NetworkManager:
    """简化的网络管理器"""
    
    def __init__(self, ssid=WIFI_SSID, password=WIFI_PASSWORD, 
                 server_ip=SERVER_IP, server_port=SERVER_PORT, ws_path=WS_PATH):
        self.ssid = ssid
        self.password = password
        self.server_ip = server_ip
        self.server_port = server_port
        self.ws_path = ws_path
        
        self.wlan = network.WLAN(network.STA_IF)
        self.wlan.active(True)
        self.websocket = None
        self.ip_address = None
    
    def connect_wifi(self):
        """连接WiFi"""
        if self.wlan.isconnected():
            self.ip_address = self.wlan.ifconfig()[0]
            return True
        
        print("正在连接WiFi...")
        self.wlan.connect(self.ssid, self.password)
        
        # 等待连接
        timeout = 20
        start_time = time.time()
        while not self.wlan.isconnected():
            if time.time() - start_time > timeout:
                print("WiFi连接超时")
                return False
            time.sleep(0.5)
        
        self.ip_address = self.wlan.ifconfig()[0]
        print(f"WiFi已连接, IP: {self.ip_address}")
        return True
    
    async def connect(self):
        """连接到服务器"""
        if not self.connect_wifi():
            return False
        
        print("正在连接WebSocket...")
        self.websocket = WebSocketClient()
        return await self.websocket.connect(self.server_ip, self.server_port, self.ws_path)
    
    async def send_binary_data(self, data):
        """发送二进制数据"""
        if self.websocket and self.websocket.connected:
            return await self.websocket.send_binary(data)
        return False
    
    async def send_text_data(self, data):
        """发送文本数据"""
        if self.websocket and self.websocket.connected:
            return await self.websocket.send_text(data)
        return False
    
    def is_connected(self):
        """检查是否连接"""
        if self.websocket is None or not self.websocket.connected:
            return False
        
        # 尝试发送ping消息检测连接是否仍然活跃
        # 由于MicroPython的限制，我们只能通过检查基本状态来判断
        return True
    
      
    async def close(self):
        """关闭连接"""
        if self.websocket:
            await self.websocket.close()
            self.websocket = None