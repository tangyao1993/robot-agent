import gc
import json
import sys
import uasyncio as asyncio
from collections import deque
from machine import Pin
import lvgl as lv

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
    is_streaming_audio = False
    AUDIO_STREAM_MARKER = b'\x01'

    while True:
        if not net_manager.is_websocket_connected():
            await asyncio.sleep_ms(500)
            continue
        
        try:
            raw_data = await net_manager.receive_data()
            if raw_data is None or raw_data == b'':
                continue

            if is_streaming_audio:
                if raw_data == AUDIO_STREAM_MARKER:
                    print("服务器->设备: [音频流结束]")
                    await audio_queue.put(None)
                    display_controller.update_state("idle")
                    is_streaming_audio = False
                elif isinstance(raw_data, bytes):
                    if len(raw_data) > 0:
                        await audio_queue.put(raw_data)
                
            else:
                if isinstance(raw_data, bytes) and raw_data.startswith(AUDIO_STREAM_MARKER):
                    print("服务器->设备: [音频流开始]")
                    is_streaming_audio = True
                    display_controller.update_state("amazed")
                    
                    audio_chunk = raw_data[len(AUDIO_STREAM_MARKER):]
                    if audio_chunk:
                        await audio_queue.put(audio_chunk)

                else:
                    try:
                        text_data = raw_data.decode('utf-8')
                        parsed_json = json.loads(text_data)
                        
                        if not isinstance(parsed_json, dict):
                            print(f"警告: 收到一个非字典类型的JSON消息，已忽略: {parsed_json}")
                            continue

                        print(f"服务器->设备 (JSON): {text_data}")

                        method = parsed_json.get("method")
                        if method == "mcp/tool/execute":
                            tool_call_id = parsed_json.get("id")
                            params = parsed_json.get("params", {})
                            tool_name = params.get("tool_name")
                            tool_input = params.get("tool_input")
                            
                            tool_result = handle_tool_call(tool_name, tool_input, display_controller, speaker)
                            response = {"jsonrpc": "2.0", "id": tool_call_id}
                            if tool_result["status"] == "success":
                                response["result"] = tool_result
                            else:
                                response["error"] = {"code": -32000, "message": tool_result["message"]}
                            
                            await net_manager.send_text_data(json.dumps(response))

                        elif method == "mcp/ai/message":
                            params = parsed_json.get("params", {})
                            content = params.get("content", "")
                            display_controller.set_content(content)
                        
                        elif method == "mcp/audio/stop_stream":
                            print("服务器->设备: [停止音频流指令]")
                            stop_recording_event.set()

                        elif "id" in parsed_json and parsed_json["id"].startswith("client-reg-"):
                            print("设备工具注册成功确认！")
                    
                    except (UnicodeError, ValueError):
                        print(f"警告: 在等待JSON时收到了非预期的二进制数据，已忽略。")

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

async def interaction_handler_task(button, net_manager, microphone, display_controller, registrar):
    while True:
        # 1. 等待按钮按下 (非阻塞方式)
        while button.value() == 1:
            await asyncio.sleep_ms(20)
        
        # 短暂延时防抖
        await asyncio.sleep_ms(50)
        if button.value() == 1:
            continue

        print("按钮被按下。")

        if not net_manager.is_websocket_connected():
            if not await connect_websocket_and_register(net_manager, display_controller, registrar, client_tools):
                continue

        display_controller.update_state("smile")
        display_controller.set_content("正在聆听...")
        
        stop_recording_event.clear()
        
        start_signal = {"jsonrpc": "2.0", "method": "mcp/audio/start_stream", "params": {}}
        await net_manager.send_text_data(json.dumps(start_signal))
        print("设备->服务器: [音频流开始信号]")

        try:
            # 使用3.0倍的放大系数来增强录音音量
            stream_generator = microphone.continuous_stream(amplification_factor=10)
            for audio_chunk in stream_generator:
                if stop_recording_event.is_set():
                    print("检测到停止事件，正在停止录音...")
                    break
                
                if net_manager.is_websocket_connected():
                    await net_manager.send_binary_data(audio_chunk)
                else:
                    print("连接已断开，停止发送音频。")
                    break
                
                # 关键：让出控制权给其他任务
                await asyncio.sleep_ms(20)
            
            if net_manager.is_websocket_connected():
                # 检查事件是否被设置，避免在VAD触发停止后仍发送结束信号
                if not stop_recording_event.is_set():
                    end_signal = {"jsonrpc": "2.0", "method": "mcp/audio/end_stream", "params": {}}
                    await net_manager.send_text_data(json.dumps(end_signal))
                    print("设备->服务器: [音频流结束信号]")

        except Exception as e:
            print(f"录音和流式传输任务中发生错误: {e}")
        
        finally:
            display_controller.update_state("idle")
            display_controller.set_content("思考中...")
            print("录音循环结束。等待下一次按钮按下。")

async def main():
    gc.collect()
    
    display_controller = ImageStateDisplay()
    
    try:
        net_manager = NetworkManager()
        microphone = Microphone(i2s_id=1)
        speaker = Speaker(i2s_id=0)
        registrar = DeviceRegistrar(net_manager, display_controller)
        button = Pin(0, Pin.IN, Pin.PULL_UP)
        
        audio_queue = AsyncQueue(maxsize=30)

        if not net_manager.is_connected():
            display_controller.set_content("正在连接WiFi...")
            net_manager.connect_wifi()
        
        await connect_websocket_and_register(net_manager, display_controller, registrar, client_tools)
        
        display_controller.update_state("close_eyes_smile")
        await asyncio.sleep(2)
        display_controller.update_state("idle")
        display_controller.set_content(f"IP: {net_manager.get_ip()}\n按BOOT键开始录音")
        
        lvgl_task = asyncio.create_task(lvgl_update_task(display_controller))
        player_task = asyncio.create_task(audio_player_task(speaker, audio_queue))
        listener_task = asyncio.create_task(websocket_listener_task(net_manager, display_controller, audio_queue, speaker))
        interaction_task = asyncio.create_task(interaction_handler_task(button, net_manager, microphone, display_controller, registrar))
        
        await asyncio.gather(lvgl_task, player_task, listener_task, interaction_task)

    except Exception as e:
        print(f"系统错误: {e}")
        try:
            sys.print_exception(e)
            if 'display_controller' in locals():
                display_controller.update_state("cry")
                display_controller.set_content(f"系统错误: {e}")
            await asyncio.sleep(5)
        finally:
            import machine
            machine.reset()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        print(f"主程序崩溃: {e}")
        import time
        time.sleep(5)
        import machine
        machine.reset()
