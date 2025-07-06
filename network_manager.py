import network
import socket
import time
import random
import ssl
from colors import RED, YELLOW, WHITE  # 从colors.py导入颜色常量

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
        self.sock = None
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
    
    def connect(self, host, port, path="/", use_ssl=False):
        """连接到WebSocket服务器"""
        
        # 创建socket
        addr_info = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)
        addr = addr_info[0][-1]
        
        s = socket.socket()
        s.settimeout(5.0)
        
        try:
            s.connect(addr)
            
            if use_ssl:
                # 使用SSL/TLS
                self.sock = ssl.wrap_socket(s)
            else:
                self.sock = s
            
            # 生成WebSocket握手密钥
            key = self._generate_key()
            
            # 发送WebSocket握手请求
            req = (
                f"GET {path} HTTP/1.1\r\n"
                f"Host: {host}:{port}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n"
                "\r\n"
            )
            
            self.sock.send(req.encode())
            
            # 解析服务器响应
            resp = b""
            while b"\r\n\r\n" not in resp:
                tmp = self.sock.recv(1024)
                if not tmp:
                    raise Exception("WebSocket握手失败")
                resp += tmp
            
            # 验证握手成功
            if b"HTTP/1.1 101" not in resp:
                raise Exception(f"WebSocket握手失败: {resp}")
            
            # --- 设置为非阻塞模式 ---
            self.sock.setblocking(False)
            
            self.connected = True
            return True
            
        except Exception as e:
            if self.sock:
                self.sock.close()
            self.sock = None
            self.connected = False
            return False
    
    def _send_all(self, data):
        """在非阻塞socket上确保所有数据都被发送"""
        total_to_send = len(data)
        bytes_sent = 0
        while bytes_sent < total_to_send:
            try:
                # 在非阻塞模式下，send可能只发送部分数据
                sent = self.sock.send(data[bytes_sent:])
                if sent is None or sent == 0:
                    # 如果缓冲区已满，send可能返回None或0。等待并重试。
                    time.sleep_ms(5)
                    continue
                bytes_sent += sent
            except OSError as e:
                if e.args[0] == 11: # EAGAIN (Resource temporarily unavailable)
                    # 这是非阻塞模式下的正常情况，意味着缓冲区已满。
                    # 等待一会，让网络堆栈清空缓冲区。
                    time.sleep_ms(10)
                else:
                    # 其他真正的错误
                    self.connected = False
                    return False
        return True

    def send_binary(self, data):
        """发送二进制数据帧"""
        if not self.connected or not self.sock:
            return False
        
        length = len(data)
        frame = bytearray()
        
        # 帧头: FIN=1, RSV1-3=0, Opcode=2 (binary)
        frame.append(0x82)  # 0x80 | 0x02
        
        # 掩码标记位(客户端发送必须设置)和有效负载长度
        if length < 126:
            frame.append(0x80 | length)  # 设置掩码位
        elif length < 65536:
            frame.append(0x80 | 126)  # 设置掩码位，指示后续2字节为长度
            frame.append((length >> 8) & 0xFF)
            frame.append(length & 0xFF)
        else:
            frame.append(0x80 | 127)  # 设置掩码位，指示后续8字节为长度
            for i in range(7, -1, -1):
                frame.append((length >> (i * 8)) & 0xFF)
        
        # 生成随机4字节掩码
        mask = bytearray([random.randint(0, 255) for _ in range(4)])
        frame.extend(mask)
        
        # 应用掩码到数据
        masked_data = bytearray(length)
        for i in range(length):
            masked_data[i] = data[i] ^ mask[i % 4]
        
        # 添加掩码后的数据
        frame.extend(masked_data)
        
        try:
            # 使用新的_send_all方法确保数据完整发送
            return self._send_all(frame)
        except Exception as e:
            self.connected = False
            return False

    def send_text(self, data):
        """发送文本数据帧"""
        if not self.connected or not self.sock:
            return False
        
        # 将字符串编码为UTF-8字节
        payload = data.encode('utf-8')
        length = len(payload)
        frame = bytearray()
        
        # 帧头: FIN=1, RSV1-3=0, Opcode=1 (text)
        frame.append(0x81)  # 0x80 | 0x01
        
        # 掩码标记位和长度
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

        # 掩码
        mask = bytearray([random.randint(0, 255) for _ in range(4)])
        frame.extend(mask)
        
        # 应用掩码
        masked_data = bytearray(length)
        for i in range(length):
            masked_data[i] = payload[i] ^ mask[i % 4]
        
        frame.extend(masked_data)
        
        try:
            return self._send_all(frame)
        except Exception:
            self.connected = False
            return False
    
    def receive(self, max_size=16384):
        """
        以非阻塞方式接收WebSocket帧。
        返回一个完整的帧数据，或者在没有数据时返回None。
        """
        if not self.connected or not self.sock:
            return None
        
        try:
            # --- 1. 读取并解析帧头 (2字节) ---
            header = self.sock.recv(2)
            if not header:
                return None # 没有数据，非阻塞模式下正常返回

            # 解析帧头
            fin = (header[0] & 0x80) != 0
            opcode = header[0] & 0x0F
            if opcode == 0x8:  # 关闭帧
                self.connected = False
                return b'' # 返回空字节表示连接关闭
            
            payload_len = header[1] & 0x7F

            # --- 2. 读取扩展长度 ---
            if payload_len == 126:
                len_bytes = self._recv_all(2)
                if len_bytes is None: return None
                payload_len = (len_bytes[0] << 8) | len_bytes[1]
            elif payload_len == 127:
                len_bytes = self._recv_all(8)
                if len_bytes is None: return None
                payload_len = 0
                for i in range(8):
                    payload_len = (payload_len << 8) | len_bytes[i]
            
            # --- 3. 读取完整的包体 ---
            payload = self._recv_all(payload_len, max_size)
            if payload is None:
                # 理论上读完长度后应该能读到完整数据，如果不能，说明连接可能出问题了
                return None 

            # 由于我们知道服务器发送的就是完整的协议包，直接返回
            return payload

        except OSError as e:
            if e.args[0] == 11: # EAGAIN, 在非阻塞模式下没有数据是正常的
                return None
            else: # 其他OSError，认为是连接错误
                self.connected = False
                return b'' # 返回空字节表示连接关闭
        except Exception as e:
            self.connected = False
            return b'' # 返回空字节表示连接关闭

    def _recv_all(self, size, max_chunk_size=4096):
        """确保从socket中读取指定大小的数据"""
        data = bytearray()
        while len(data) < size:
            remaining = size - len(data)
            chunk_size = min(remaining, max_chunk_size)
            try:
                chunk = self.sock.recv(chunk_size)
                if not chunk:
                    # 在期望更多数据时收到空数据，可能连接已关闭
                    return None
                data.extend(chunk)
            except OSError as e:
                 if e.args[0] == 11: # EAGAIN
                    # 在需要更多数据但暂时没有时，可以短暂等待或返回None
                    # 这里我们选择返回None，让上层调用者决定如何处理
                    time.sleep_ms(1) # 短暂休眠避免空转
                    continue
                 else:
                    raise e
        return data

    def close(self):
        """关闭WebSocket连接"""
        if self.sock:
            try:
                # 发送关闭帧
                close_frame = bytearray([0x88, 0x02, 0x03, 0xE8])  # 正常关闭代码1000
                self.sock.send(close_frame)
                self.sock.close()
            except:
                pass
            self.sock = None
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
            return True
        self.wlan.active(True)
        self.wlan.connect(self.WIFI_SSID, self.WIFI_PASSWORD)

        timeout = 20
        start_time = time.time()
        while not self.wlan.isconnected():
            if time.time() - start_time > timeout:
                self.wlan.disconnect()
                time.sleep(1)
                self.wlan.connect(self.WIFI_SSID, self.WIFI_PASSWORD)
                start_time = time.time()
            time.sleep(0.5)

        self.ip_address = self.wlan.ifconfig()[0]
        return True

    def connect_websocket(self, host, port, path="/"):
        """建立WebSocket连接"""
        if self.websocket_client and self.websocket_client.connected:
            return True
            
        self.websocket_client = WebSocketClient()
        return self.websocket_client.connect(host, port, path)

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
        
    def send_binary_data(self, data):
        """通过WebSocket发送二进制数据"""
        if not self.is_websocket_connected():
            return False
        return self.websocket_client.send_binary(data)
    
    def send_text_data(self, data):
        """通过WebSocket发送文本数据"""
        if not self.is_websocket_connected():
            return False
        return self.websocket_client.send_text(data)

    def receive_data(self):
        """从WebSocket接收数据"""
        if not self.is_websocket_connected():
            return None
        return self.websocket_client.receive()

    def close(self):
        """关闭所有连接"""
        if self.websocket_client:
            self.websocket_client.close()
            self.websocket_client = None
        # WiFi连接通常保持活动状态，以便快速重新连接

    def start_services(self):
        """启动所有网络服务"""
        if self.connect_wifi():
            return self.connect_websocket(self.SERVER_IP, self.SERVER_PORT, self.WS_PATH)
        return False

    def get_ip(self):
        """获取设备的IP地址"""
        return self.ip_address