import gc
import json
import sys
import uasyncio as asyncio
from collections import deque
from machine import Pin
import lvgl as lv

# 导入网络和麦克风模块
# 注意: 为了使异步操作正常工作，network_manager中的相关方法也需要是异步的 (async def)
from network_manager import NetworkManager, SERVER_IP, SERVER_PORT, WS_PATH
from microphone import Microphone
from device_registrar import DeviceRegistrar
from tools import client_tools, handle_tool_call
from speaker import Speaker

# 导入状态显示模块
from image_state_display import ImageStateDisplay

class AsyncQueue:
    """
    一个适用于 MicroPython uasyncio 的、健壮的、带反压功能的无损有界队列。
    这个实现修复了先前版本中存在的竞争条件和数据丢失问题。
    """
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
        """将一个项目放入队列。如果队列已满，则异步等待。"""
        while self.full():
            self._not_full.clear()
            await self._not_full.wait()
        
        self._queue.append(item)
        self._not_empty.set()

    async def get(self):
        """从队列中移除并返回一个项目。如果队列为空，则异步等待。"""
        while self.empty():
            self._not_empty.clear()
            await self._not_empty.wait()
            
        item = self._queue.popleft()
        self._not_full.set()
        
        return item


async def connect_websocket_and_register(net_manager, display_controller, registrar, tools):
    """异步连接到WebSocket并注册工具。"""
    if not net_manager.is_websocket_connected():
        display_controller.set_content("正在连接服务器...")
        # 假设 connect_websocket 是一个异步函数
        if not await net_manager.connect_websocket(SERVER_IP, SERVER_PORT, WS_PATH):
            display_controller.update_state("cry")
            display_controller.set_content("服务器连接失败！")
            return False
        # 假设 register_tools 是异步的或使用了异步发送方法
        await registrar.register_tools(tools)
    return True

async def lvgl_update_task(display_controller):
    """处理LVGL任务和眨眼动画。"""
    while True:
        display_controller.handle_blink()
        lv.task_handler()
        await asyncio.sleep_ms(50)

async def audio_player_task(speaker, audio_queue):
    """
    一个专门的后台任务，作为音频播放的消费者。
    它从异步队列中获取音频块并播放，并处理字节对齐问题。
    """
    SUB_CHUNK_SIZE = 512  # 将大块分解为512字节的小块
    odd_byte_buffer = bytearray() # 用于暂存未配对的字节

    while True:
        try:
            # 阻塞式地等待队列中的下一个音频块
            audio_chunk_from_queue = await audio_queue.get()
            
            # 使用一个特殊的哨兵值 (None) 来表示音频流的结束
            if audio_chunk_from_queue is None:
                speaker.stop()
                # 清理流结束时可能残留的任何字节
                odd_byte_buffer = bytearray()
                continue

            # 关键修复：将上一次遗留的字节与当前块合并
            full_chunk = odd_byte_buffer + audio_chunk_from_queue
            
            # 检查合并后的数据块长度是否为奇数
            if len(full_chunk) % 2 != 0:
                # 如果是奇数，将最后一个字节存入缓冲区以备下次使用
                odd_byte_buffer = full_chunk[-1:]
                chunk_to_process = full_chunk[:-1]
                # print(f"缓冲了一个奇数字节, 本次处理 {len(chunk_to_process)} 字节")
            else:
                # 如果是偶数，则缓冲区清空
                odd_byte_buffer = bytearray()
                chunk_to_process = full_chunk

            # 如果处理后没有数据（例如，只收到了1个字节），则等待下一个块
            if not chunk_to_process:
                continue

            # 将大块分解成小块，在每次小块播放后让出控制权
            for i in range(0, len(chunk_to_process), SUB_CHUNK_SIZE):
                sub_chunk = chunk_to_process[i:i + SUB_CHUNK_SIZE]
                speaker.play_audio_chunk(sub_chunk, is_stereo=False)
                # 这是关键：在处理完每个小块后立即让出CPU
                await asyncio.sleep_ms(0)

        except Exception as e:
            print(f"音频播放器任务错误: {e}")


async def websocket_listener_task(net_manager, display_controller, audio_queue, speaker):
    """
    监听并处理来自WebSocket的传入消息。
    作为音频流的生产者，它只负责快速地将音频块放入队列。
    """
    is_streaming_audio = False
    AUDIO_STREAM_MARKER = b'\x01'

    while True:
        if not net_manager.is_websocket_connected():
            await asyncio.sleep_ms(500)
            continue
        
        try:
            raw_data = await net_manager.receive_data()
            # 如果收到None或空字节串，说明连接可能已关闭，跳过本轮循环等待重连
            if raw_data is None or raw_data == b'':
                continue

            # --- 全新、健壮的、基于状态机的消息处理 ---
            if is_streaming_audio:
                # 状态1: 正在播放音频流。此时只关心音频结束或音频数据块。
                
                # 结束帧 (必须是完全匹配的结束标记)
                if raw_data == AUDIO_STREAM_MARKER:
                    print("服务器->设备: [音频流结束]")
                    print(f"音频流结束标记: {raw_data.hex()}")
                    await audio_queue.put(None)
                    display_controller.update_state("idle")
                    is_streaming_audio = False
                
                # 数据帧 (任何其他的二进制数据)
                elif isinstance(raw_data, bytes):
                    # 调试: 打印接收到的音频数据的前10个字节
                    if len(raw_data) > 0:
                        print(f"接收到音频数据，大小: {len(raw_data)} 字节, 前10个字节: {raw_data[:min(10, len(raw_data))].hex()}")
                    else:
                        print("警告: 接收到空的音频数据块")
                    await audio_queue.put(raw_data)
                    await asyncio.sleep_ms(0)
                
                # (在此状态下，忽略所有非二进制数据，例如意外的JSON)

            else: # is_streaming_audio is False
                # 状态2: 空闲，等待指令。此时只关心音频开始或JSON指令。

                # 开始帧 (必须以开始标记开头)
                if isinstance(raw_data, bytes) and raw_data.startswith(AUDIO_STREAM_MARKER):
                    print("服务器->设备: [音频流开始]")
                    print(f"音频流开始标记: {AUDIO_STREAM_MARKER.hex()}")
                    print(f"收到的完整数据大小: {len(raw_data)} 字节")
                    is_streaming_audio = True
                    display_controller.update_state("amazed")
                    
                    audio_chunk = raw_data[len(AUDIO_STREAM_MARKER):]
                    if audio_chunk:
                        print(f"首个音频块大小: {len(audio_chunk)} 字节, 前10个字节: {audio_chunk[:min(10, len(audio_chunk))].hex()}")
                        await audio_queue.put(audio_chunk)
                        await asyncio.sleep_ms(0)

                # JSON指令 (任何其他数据，尝试解析)
                else:
                    try:
                        text_data = raw_data.decode('utf-8')
                        parsed_json = json.loads(text_data)
                        
                        if not isinstance(parsed_json, dict):
                            print(f"警告: 收到一个非字典类型的JSON消息，已忽略: {parsed_json}")
                            continue

                        print(f"服务器->设备 (JSON): {text_data}")

                        if parsed_json.get("method") == "mcp/tool/execute":
                            tool_call_id = parsed_json.get("id")
                            params = parsed_json.get("params", {})
                            tool_name = params.get("tool_name")
                            tool_input = params.get("tool_input")
                            
                            tool_result = handle_tool_call(tool_name, tool_input, display_controller, speaker)
                            print(f"执行工具: {tool_name} 工具执行结果: {tool_result}")

                            response = {"jsonrpc": "2.0", "id": tool_call_id}
                            if tool_result["status"] == "success":
                                response["result"] = tool_result
                            else:
                                response["error"] = {"code": -32000, "message": tool_result["message"]}
                            
                            print(f"发送工具响应: {response}")
                            await net_manager.send_text_data(json.dumps(response))

                        elif parsed_json.get("method") == "mcp/ai/message":
                            params = parsed_json.get("params", {})
                            content = params.get("content", "")
                            display_controller.set_content(content)
                            
                        elif "id" in parsed_json and parsed_json["id"].startswith("client-reg-"):
                            print("设备工具注册成功确认！")
                    
                    except (UnicodeError, ValueError) as e:
                        # 打印更详细的错误，以便调试，使用!r确保二进制数据可读
                        print(f"警告: 在等待JSON时收到了非预期的二进制数据，已忽略。异常: {e}, 数据 (前50字节): {raw_data[:50]!r}")

        except asyncio.CancelledError:
            # 任务被取消是正常退出路径，直接重新抛出
            raise
        except Exception as e:
            print(f"WebSocket监听器错误: {e}")

            # --- 关键的清理步骤 ---
            # 1. 无论如何，都先通知播放器任务停止并重置扬声器
            if is_streaming_audio:
                await audio_queue.put(None)
                is_streaming_audio = False

            # 2. 更新UI并关闭网络连接
            display_controller.update_state("cry")
            display_controller.set_content("连接已断开")
            net_manager.close()
            print("连接已关闭，监听任务将退出。")
            raise # <-- 关键修复：重新抛出异常，以便gather捕获并触发主循环重启

async def interaction_handler_task(button, net_manager, microphone, speaker, display_controller, registrar):
    """等待按钮按下，并处理音频录制和流式传输。"""
    while True:
        # 1. 非阻塞地等待按钮按下
        while button.value() == 1:
            await asyncio.sleep_ms(50)

        # 2. 如果需要，重新连接
        await connect_websocket_and_register(net_manager, display_controller, registrar, client_tools)
        if not net_manager.is_websocket_connected():
            # 等待按钮释放，防止在连接失败时卡在循环中
            while button.value() == 0:
                await asyncio.sleep_ms(50)
            continue

        # 3. 开始录音和流式传输
        
        try:
            # 创建一个同步生成器
            audio_generator = microphone.stream_audio(2)
            for audio_chunk in audio_generator:
                if not await net_manager.send_binary_data(audio_chunk):
                    display_controller.update_state("cry")
                    display_controller.set_content("音频发送失败")
                    net_manager.close()
                    break
                # 关键：在每次发送后，立即让出控制权给其他任务
                await asyncio.sleep_ms(0)
            else: # for循环正常结束后执行
                await net_manager.send_binary_data(b'') # 发送结束信号
                display_controller.update_state("idle")
                display_controller.set_content("思考中...")
                
        except Exception as e:
            display_controller.update_state("cry")
            display_controller.set_content(f"录音失败: {e}")

        # 4. 等待按钮释放
        while button.value() == 0:
            await asyncio.sleep_ms(50)
        
        display_controller.set_content(f"IP: {net_manager.get_ip()}\n按BOOT键开始录音")

async def main():
    gc.collect()
    
    display_controller = ImageStateDisplay()
    
    try:
        net_manager = NetworkManager()
        microphone = Microphone(i2s_id=1)  # 分配I2S总线1给麦克风
        speaker = Speaker(i2s_id=0)      # 分配I2S总线0给扬声器
        registrar = DeviceRegistrar(net_manager, display_controller)
        button = Pin(0, Pin.IN, Pin.PULL_UP)
        
        # 创建一个异步队列用于音频数据缓冲
        audio_queue = AsyncQueue()

        if not net_manager.is_connected():
            display_controller.set_content("正在连接WiFi...")
            net_manager.connect_wifi()
        
        await connect_websocket_and_register(net_manager, display_controller, registrar, client_tools)
        
        display_controller.update_state("close_eyes_smile")
        await asyncio.sleep(2)
        display_controller.update_state("idle")
        display_controller.set_content(f"IP: {net_manager.get_ip()}\n按BOOT键开始录音")
        
        # 创建并启动并发任务
        lvgl_task = asyncio.create_task(lvgl_update_task(display_controller))
        player_task = asyncio.create_task(audio_player_task(speaker, audio_queue))
        listener_task = asyncio.create_task(websocket_listener_task(net_manager, display_controller, audio_queue, speaker))
        interaction_task = asyncio.create_task(interaction_handler_task(button, net_manager, microphone, speaker, display_controller, registrar))
        
        # 并发运行所有任务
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
        # 对于顶层的同步错误或asyncio本身的问题
        print(f"无法启动异步事件循环: {e}")
        sys.print_exception(e)
        # 在此级别，显示可能未初始化，但可以尝试重置
        import machine
        machine.reset()
