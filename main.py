"""
简化的客户端主程序
专注于基本的语音聊天功能
"""

import json
import uasyncio as asyncio
from machine import Pin
import time

from network_manager import NetworkManager
from microphone import Microphone
from device_registrar import DeviceRegistrar
from speaker import Speaker
from image_state_display import ImageStateDisplay

# 简化的状态定义
STATE_IDLE = 0
STATE_LISTENING = 1
STATE_SPEAKING = 2

class RobotClient:
    """简化的机器人客户端"""
    
    def __init__(self):
        self.current_state = STATE_IDLE
        self.network_manager = NetworkManager()
        self.microphone = Microphone()
        self.speaker = Speaker()
        self.display = ImageStateDisplay()
        self.device_registrar = DeviceRegistrar()
        
        # 事件
        self.state_changed_event = asyncio.Event()
        self.stop_recording_event = asyncio.Event()
        self.audio_queue = []
        
        # 按钮
        self.button = Pin(0, Pin.IN, Pin.PULL_UP)  # BOOT按键
        
    async def connect_to_server(self):
        """连接到服务器"""
        print("正在连接到服务器...")
        await self.network_manager.connect()
        
        # 注册设备
        await self.device_registrar.register_device(
            self.network_manager, 
            client_tools=[]  # 简化版本，不注册工具
        )
        
        print("设备注册完成")
    
    async def handle_idle_state(self):
        """处理待机状态"""
        self.display.update_state("idle")
        self.display.set_content("请按BOOT键唤醒")
        
        while self.current_state == STATE_IDLE:
            if self.button.value() == 0:  # 按键按下
                await asyncio.sleep_ms(50)  # 防抖
                if self.button.value() == 0:
                    print("状态切换: IDLE -> LISTENING")
                    self.current_state = STATE_LISTENING
                    self.state_changed_event.set()
                    return
            
            await asyncio.sleep_ms(100)
    
    async def handle_listening_state(self):
        """处理聆听状态"""
        self.display.update_state("smile")
        self.display.set_content("正在聆听...")
        
        # 发送开始录音信号
        start_signal = {
            "jsonrpc": "2.0", 
            "method": "mcp/audio/start_stream", 
            "params": {}
        }
        await self.network_manager.send_text_data(json.dumps(start_signal))
        print("设备->服务器: [音频流开始信号]")
        
        self.stop_recording_event.clear()
        
        # 录音超时设置
        start_time = time.ticks_ms()
        timeout_ms = 30 * 1000  # 30秒超时
        
        try:
            # 开始录音
            stream_generator = self.microphone.continuous_stream(amplification_factor=5)
            for audio_chunk in stream_generator:
                # 检查超时
                if time.ticks_diff(time.ticks_ms(), start_time) > timeout_ms:
                    print("聆听超时，返回待机状态。")
                    await self._send_end_signal("timeout")
                    self.current_state = STATE_IDLE
                    return
                
                # 检查是否需要停止录音
                if self.stop_recording_event.is_set():
                    print("停止录音")
                    break
                
                # 发送音频数据
                await self.network_manager.send_binary_data(audio_chunk)
                
        except Exception as e:
            print(f"录音错误: {e}")
        
        # 发送结束信号
        await self._send_end_signal("user_complete")
        
        # 切换到说话状态（等待服务器响应）
        print("状态切换: LISTENING -> SPEAKING")
        self.current_state = STATE_SPEAKING
        self.state_changed_event.set()
    
    async def _send_end_signal(self, reason):
        """发送录音结束信号"""
        end_signal = {
            "jsonrpc": "2.0", 
            "method": "mcp/audio/end_stream", 
            "params": {"reason": reason}
        }
        await self.network_manager.send_text_data(json.dumps(end_signal))
        print(f"设备->服务器: [音频流结束信号 - {reason}]")
    
    async def handle_speaking_state(self):
        """处理说话状态"""
        self.display.update_state("speaking")
        self.display.set_content("正在说话...")
        
        # 等待音频数据
        start_time = time.ticks_ms()
        timeout_ms = 60 * 1000  # 60秒超时
        
        while self.current_state == STATE_SPEAKING:
            # 检查超时
            if time.ticks_diff(time.ticks_ms(), start_time) > timeout_ms:
                print("说话状态超时，返回待机状态。")
                self.current_state = STATE_IDLE
                return
            
            # 检查是否有音频数据
            if self.audio_queue:
                audio_data = self.audio_queue.pop(0)
                await self.speaker.play_audio(audio_data)
                print("音频播放完成")
                self.current_state = STATE_IDLE
                return
            
            await asyncio.sleep_ms(100)
    
    async def websocket_listener_task(self):
        """WebSocket消息监听任务"""
        try:
            async for message in self.network_manager.websocket:
                if isinstance(message, str):
                    # JSON消息
                    try:
                        json_data = json.loads(message)
                        await self._handle_json_message(json_data)
                    except:
                        print(f"JSON解析错误: {message}")
                else:
                    # 二进制消息（音频）
                    self.audio_queue.append(message)
                    
        except Exception as e:
            print(f"WebSocket监听错误: {e}")
            self.current_state = STATE_IDLE
    
    async def _handle_json_message(self, json_data):
        """处理JSON消息"""
        print(f"收到服务器JSON消息: {json_data}")
        method = json_data.get("method")
        
        if method == "mcp/server/start_audio":
            print("服务器->设备: [音频流开始]")
            # 音频数据将作为二进制消息到达
        elif method == "mcp/server/end_audio":
            print("服务器->设备: [音频流结束]")
        elif method == "mcp/audio/stop_stream":
            print("服务器->设备: [停止录音指令]")
            self.stop_recording_event.set()
    
    async def run(self):
        """主运行循环"""
        print("启动机器人客户端...")
        
        # 连接服务器
        await self.connect_to_server()
        
        # 启动WebSocket监听任务
        asyncio.create_task(self.websocket_listener_task())
        
        # 主状态循环
        while True:
            try:
                if self.current_state == STATE_IDLE:
                    await self.handle_idle_state()
                elif self.current_state == STATE_LISTENING:
                    await self.handle_listening_state()
                elif self.current_state == STATE_SPEAKING:
                    await self.handle_speaking_state()
                
                await asyncio.sleep_ms(100)
                
            except Exception as e:
                print(f"状态处理错误: {e}")
                self.current_state = STATE_IDLE
                await asyncio.sleep_ms(1000)

def main():
    """主函数"""
    client = RobotClient()
    
    try:
        asyncio.run(client.run())
    except KeyboardInterrupt:
        print("程序被用户中断")
    except Exception as e:
        print(f"程序错误: {e}")
    finally:
        print("程序结束")

if __name__ == "__main__":
    main()