import gc
import json
import sys
import uasyncio as asyncio
from collections import deque
from machine import Pin
import lvgl as lv
import time

from network_manager import NetworkManager, SERVER_IP, SERVER_PORT, WS_PATH
from microphone import Microphone
from device_registrar import DeviceRegistrar
from tools import client_tools, handle_tool_call
from speaker import Speaker
from image_state_display import ImageStateDisplay

stop_recording_event = asyncio.Event()

class AsyncQueue:
    def __init__(self, maxsize=20):
        self.maxsize = maxsize
        self._queue = deque((), maxsize)
        self._not_empty = asyncio.Event()
        self._not_full = asyncio.Event()
        self._not_full.set()

    def full(self):
        return len(self._queue) >= self.maxsize

    def empty(self):
        return not self._queue

    async def put(self, item):
        while self.full():
            self._not_full.clear()
            await self._not_full.wait()
        
        self._queue.append(item)
        self._not_empty.set()

    async def get(self):
        while self.empty():
            self._not_empty.clear()
            await self._not_empty.wait()
            
        item = self._queue.popleft()
        self._not_full.set()
        
        return item

async def connect_websocket_and_register(net_manager, display_controller, registrar, tools):
    if not net_manager.is_websocket_connected():
        display_controller.set_content("正在连接服务器...")
        if not await net_manager.connect_websocket(SERVER_IP, SERVER_PORT, WS_PATH):
            display_controller.update_state("cry")
            display_controller.set_content("服务器连接失败！")
            return False
        await registrar.register_tools(tools)
    return True

async def lvgl_update_task(display_controller):
    while True:
        display_controller.handle_blink()
        lv.task_handler()
        await asyncio.sleep_ms(50)

async def audio_player_task(speaker, audio_queue):
    SUB_CHUNK_SIZE = 512
    odd_byte_buffer = bytearray()

    while True:
        try:
            audio_chunk_from_queue = await audio_queue.get()
            
            if audio_chunk_from_queue is None:
                speaker.stop()
                odd_byte_buffer = bytearray()
                continue

            full_chunk = odd_byte_buffer + audio_chunk_from_queue
            
            if len(full_chunk) % 2 != 0:
                odd_byte_buffer = full_chunk[-1:]
                chunk_to_process = full_chunk[:-1]
            else:
                odd_byte_buffer = bytearray()
                chunk_to_process = full_chunk

            if not chunk_to_process:
                continue

            for i in range(0, len(chunk_to_process), SUB_CHUNK_SIZE):
                sub_chunk = chunk_to_process[i:i + SUB_CHUNK_SIZE]
                speaker.play_audio_chunk(sub_chunk, is_stereo=False)
                await asyncio.sleep_ms(0)

        except Exception as e:
            print(f"音频播放器任务错误: {e}")

async def websocket_listener_task(net_manager, display_controller, audio_queue, speaker):
    global current_state
    
    is_streaming_audio = False
    current_post_playback_action = "return_to_listening" # 默认行为

    while True:
        if not net_manager.is_websocket_connected():
            await asyncio.sleep_ms(500)
            continue
        
        try:
            raw_data = await net_manager.receive_data()
            if raw_data is None:
                continue

            # --- 新协议解析逻辑 ---
            if isinstance(raw_data, str): # 文本帧 (JSON)
                try:
                    parsed_json = json.loads(raw_data)
                    print(f"服务器->设备 (JSON): {raw_data}")

                    method = parsed_json.get("method")
                    params = parsed_json.get("params", {})

                    if method == "mcp/v2/audio/stream_start":
                        is_streaming_audio = True
                        audio_type = params.get("audio_type", "final_tts")
                        current_post_playback_action = params.get("post_playback_action", "return_to_listening")
                        
                        print(f"音频流开始: 类型={audio_type}, 下一步={current_post_playback_action}")
                        
                        if audio_type == "interim_tts":
                            display_controller.update_state("idle") # 思考中
                            display_controller.set_content("思考中...")
                            current_state = STATE_THINKING
                        else:
                            display_controller.update_state("amazed") # 说话中
                            display_controller.set_content("...") # 准备说话
                            current_state = STATE_SPEAKING

                    elif method == "mcp/audio/stop_stream":
                        print("服务器->设备: [VAD停止录音指令]")
                        stop_recording_event.set()
                        # 状态转换由 handle_listening_state 内部处理
                    
                    elif method == "mcp/tool/execute":
                        # (工具执行逻辑保持不变)
                        tool_call_id = parsed_json.get("id")
                        tool_name = params.get("tool_name")
                        tool_input = params.get("tool_input")
                        
                        tool_result = handle_tool_call(tool_name, tool_input, display_controller, speaker)
                        response = {"jsonrpc": "2.0", "id": tool_call_id}
                        if tool_result["status"] == "success":
                            response["result"] = tool_result
                        else:
                            response["error"] = {"code": -32000, "message": tool_result["message"]}
                        await net_manager.send_text_data(json.dumps(response))
                    
                    elif parsed_json.get("id", "").startswith("client-reg-"):
                        print("设备工具注册成功确认！")

                except (json.JSONDecodeError, KeyError) as e:
                    print(f"无法解析JSON或缺少键: {e}, 消息: {raw_data}")

            elif isinstance(raw_data, bytes): # 二进制帧
                if is_streaming_audio:
                    if len(raw_data) > 0:
                        # 音频数据块
                        await audio_queue.put(raw_data)
                    else:
                        # 0长度的二进制帧，代表音频流结束
                        print(f"音频流结束。下一步: {current_post_playback_action}")
                        is_streaming_audio = False
                        await audio_queue.put(None) # 发送None以停止播放器
                        
                        # 根据指令决定下一步状态
                        if current_post_playback_action == "return_to_listening":
                            current_state = STATE_LISTENING
                        elif current_post_playback_action == "standby":
                            # 保持在当前状态（可能是THINKING），等待下一个指令
                            print("动作: standby，保持当前状态")
                        else:
                            current_state = STATE_IDLE # 默认为待机

        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"WebSocket监听器错误: {e}")
            if is_streaming_audio:
                await audio_queue.put(None)
                is_streaming_audio = False
            display_controller.update_state("cry")
            display_controller.set_content("连接已断开")
            net_manager.close()
            print("连接已关闭，监听任务将退出。")
            raise

# 状态定义
STATE_IDLE = 0
STATE_LISTENING = 1
STATE_THINKING = 2
STATE_SPEAKING = 3

current_state = STATE_IDLE
state_changed_event = asyncio.Event()

async def handle_idle_state(button, display_controller):
    """处理待机状态，等待按键唤醒"""
    display_controller.update_state("idle")
    display_controller.set_content("请按BOOT键唤醒")
    
    while True:
        if button.value() == 0:
            await asyncio.sleep_ms(50) # 防抖
            if button.value() == 0:
                print("状态切换: IDLE -> LISTENING")
                return STATE_LISTENING
        await asyncio.sleep_ms(100)

async def handle_listening_state(net_manager, microphone, display_controller):
    """处理聆听状态，录音并发送数据，并处理超时。"""
    global current_state
    display_controller.update_state("smile")
    display_controller.set_content("正在聆听...")
    
    # 启动音频流的信令
    start_signal = {"jsonrpc": "2.0", "method": "mcp/audio/start_stream", "params": {}}
    await net_manager.send_text_data(json.dumps(start_signal))
    print("设备->服务器: [音频流开始信号]")
    
    stop_recording_event.clear()
    
    # --- 超时逻辑 ---
    start_time = time.ticks_ms()
    timeout_ms = 60 * 1000  # 60秒超时

    try:
        # 使用 amplification_factor 来增强录音音量
        stream_generator = microphone.continuous_stream(amplification_factor=5)
        for audio_chunk in stream_generator:
            # 检查超时
            if time.ticks_diff(time.ticks_ms(), start_time) > timeout_ms:
                print("聆听超时，返回待机状态。")
                # 发送流结束信号以通知服务器
                end_signal = {"jsonrpc": "2.0", "method": "mcp/audio/end_stream", "params": {"reason": "timeout"}}
                await net_manager.send_text_data(json.dumps(end_signal))
                return STATE_IDLE

            # 检查是否有来自服务器的停止指令
            if stop_recording_event.is_set():
                print("收到服务器停止指令，进入思考状态。")
                # 录音已经由服务器的VAD判断结束，所以切换到思考状态
                return STATE_THINKING
            
            # 发送音频数据
            if net_manager.is_websocket_connected():
                await net_manager.send_binary_data(audio_chunk)
            else:
                print("连接已断开，停止发送音频。")
                return STATE_IDLE # 或者其他错误处理状态
            
            await asyncio.sleep_ms(20)

    except Exception as e:
        print(f"处理聆听状态时发生错误: {e}")
        return STATE_IDLE # 发生错误时返回待机
        
    # 正常情况下，循环会因为 stop_recording_event.is_set() 而退出
    # 如果循环因为其他原因结束（例如生成器耗尽），我们也返回待机
    print("录音流异常结束。")
    return STATE_IDLE


async def handle_thinking_state(display_controller):
    """处理思考状态，等待服务器响应。实际逻辑在websocket_listener_task中处理"""
    # 这个状态现在是过渡性的，我们等待websocket_listener_task接收到流开始或结束信号后改变状态
    # 这里可以设置一个看门狗定时器，以防流永远不来
    pass

async def handle_speaking_state(display_controller):
    """处理说话状态，等待音频播放完毕。实际播放由audio_player_task处理"""
    global current_state
    # 这个状态现在是过渡性的，我们等待websocket_listener_task接收到流结束信号后改变状态
    # 这里可以设置一个看门狗定时器，以防流结束信号丢失
    pass

async def main():
    global current_state
    gc.collect()
    
    display_controller = ImageStateDisplay()
    
    # 初始化外设
    button = Pin(0, Pin.IN, Pin.PULL_UP)
    speaker = Speaker()
    microphone = Microphone()
    
    # 初始化网络和服务
    net_manager = NetworkManager()
    registrar = DeviceRegistrar(net_manager, display_controller)
    
    # 显示初始化信息
    display_controller.set_content("正在初始化...")
    lv.task_handler()

    # 连接WiFi
    if not net_manager.connect_wifi():
        display_controller.update_state("cry")
        display_controller.set_content("WiFi连接失败！")
        return

    # 创建并启动后台任务
    audio_queue = AsyncQueue()
    asyncio.create_task(lvgl_update_task(display_controller))
    asyncio.create_task(audio_player_task(speaker, audio_queue))
    asyncio.create_task(websocket_listener_task(net_manager, display_controller, audio_queue, speaker))

    # 主状态机循环
    while True:
        if current_state == STATE_IDLE:
            if not await connect_websocket_and_register(net_manager, display_controller, registrar, client_tools):
                await asyncio.sleep(5) # 连接失败则5秒后重试
                continue
            current_state = await handle_idle_state(button, display_controller)

        elif current_state == STATE_LISTENING:
            current_state = await handle_listening_state(net_manager, microphone, display_controller)

        elif current_state == STATE_THINKING:
            current_state = await handle_thinking_state(display_controller)
            
        elif current_state == STATE_SPEAKING:
            current_state = await handle_speaking_state(display_controller)

        else:
            print(f"错误: 未知的状态 {current_state}")
            current_state = STATE_IDLE

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        print(f"程序主循环出现致命错误: {e}")
        # 可以在这里尝试优雅地重启设备
        # machine.reset()
