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
        success = await self.network_manager.connect()
        
        if not success:
            print("连接服务器失败")
            return False
        
        # 注册设备
        registration_success = await self.device_registrar.register_device(
            self.network_manager, 
            client_tools=[]  # 简化版本，不注册工具
        )
        
        if not registration_success:
            print("设备注册失败")
            return False
        
        print("设备注册完成")
        return True
    
    async def handle_idle_state(self):
        """处理待机状态"""
        self.display.update_state("idle")
        self.display.set_content("请按BOOT键唤醒")
        
        while self.current_state == STATE_IDLE:
            # 检查是否有音频数据需要播放
            if self.audio_queue:
                print("状态切换: IDLE -> SPEAKING (自动)")
                self.current_state = STATE_SPEAKING
                self.state_changed_event.set()
                return
            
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
        timeout_ms = 3 * 1000  # 30秒超时
        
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
        print(f"切换到SPEAKING状态时，音频队列长度: {len(self.audio_queue)}")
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
        audio_received = False
        last_audio_time = start_time
        audio_wait_timeout = 2000  # 2秒没有新音频数据就结束播放
        
        while self.current_state == STATE_SPEAKING:
            # 检查超时
            if time.ticks_diff(time.ticks_ms(), start_time) > timeout_ms:
                print("说话状态超时，返回待机状态。")
                self.current_state = STATE_IDLE
                return
            
            # 检查是否有音频数据
            if self.audio_queue:
                audio_received = True
                audio_data = self.audio_queue.pop(0)
                print(f"从队列取出音频数据，大小: {len(audio_data)} 字节")
                await self.speaker.play_audio(audio_data)
                print("音频播放完成")
                last_audio_time = time.ticks_ms()
            else:
                # 如果已经收到过音频数据，但2秒内没有新数据，则结束播放
                if audio_received and time.ticks_diff(time.ticks_ms(), last_audio_time) > audio_wait_timeout:
                    print("音频播放完成，返回待机状态")
                    self.current_state = STATE_IDLE
                    return
                
                # 每5秒打印一次队列状态
                if time.ticks_diff(time.ticks_ms(), start_time) % 5000 < 100:
                    print(f"SPEAKING状态等待中，队列长度: {len(self.audio_queue)}")
            
            await asyncio.sleep_ms(100)
    
    async def websocket_listener_task(self):
        """WebSocket消息监听任务"""
        try:
            async for message in self.network_manager.websocket:
                if isinstance(message, str):
                    # JSON消息
                    try:
                        json_data = json.loads(message)
                        print(f"成功解析JSON消息: {json_data}")
                        await self._handle_json_message(json_data)
                    except Exception as e:
                        print(f"JSON解析错误: {e}")
                        print(f"原始消息内容: {message[:200]}...")
                else:
                    # 二进制消息（音频）
                    print(f"收到音频数据，大小: {len(message)} 字节")
                    print(f"收到音频数据时当前状态: {self.current_state}")
                    
                    # 将音频数据添加到队列，状态切换由主循环处理
                    self.audio_queue.append(message)
                    
                    # 如果当前不在SPEAKING状态，提示状态切换
                    if self.current_state != STATE_SPEAKING:
                        print(f"收到音频数据，等待主循环处理状态切换")
                    
        except Exception as e:
            print(f"WebSocket监听错误: {e}")
            self.current_state = STATE_IDLE
            print("WebSocket监听任务已停止，可能是连接断开")
    
    async def _handle_json_message(self, json_data):
        """处理JSON消息"""
        print(f"收到服务器JSON消息: {json_data}")
        method = json_data.get("method")
        
        if method == "mcp/server/start_audio":
            print("服务器->设备: [音频流开始]")
            print(f"当前音频队列长度: {len(self.audio_queue)}")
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
        if not await self.connect_to_server():
            print("初始连接失败，5秒后重试...")
            await asyncio.sleep_ms(5000)
            if not await self.connect_to_server():
                print("重连失败，程序退出")
                return
        
        # 启动WebSocket监听任务
        asyncio.create_task(self.websocket_listener_task())
        
        # 主状态循环
        connection_check_counter = 0
        while True:
            try:
                # 定期检查连接状态
                connection_check_counter += 1
                if connection_check_counter >= 100:  # 每10秒检查一次连接
                    connection_check_counter = 0
                    if not self.network_manager.is_connected():
                        print("检测到连接断开，尝试重新连接...")
                        if await self.connect_to_server():
                            print("重连成功，重新启动监听任务")
                            asyncio.create_task(self.websocket_listener_task())
                        else:
                            print("重连失败，继续尝试...")
                            await asyncio.sleep_ms(5000)
                            continue
                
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