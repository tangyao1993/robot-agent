import gc
import json
import uasyncio as asyncio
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

async def websocket_listener_task(net_manager, display_controller, speaker):
    """监听并处理来自WebSocket的传入消息。"""
    is_streaming_audio = False
    AUDIO_STREAM_MARKER = b'\x01'

    while True:
        if not net_manager.is_websocket_connected():
            await asyncio.sleep_ms(500)
            continue
        
        try:
            raw_data = await net_manager.receive_data()
            if raw_data is None:
                continue

            # --- Protocol-based State Machine ---
            if isinstance(raw_data, bytes):
                # Case 1: End frame (marker only)
                if raw_data == AUDIO_STREAM_MARKER:
                    if is_streaming_audio:
                        print("服务器->设备: [音频流结束]")
                        speaker.stop()
                        display_controller.update_state("idle")
                        is_streaming_audio = False
                    continue

                # Case 2: Start frame (marker + data)
                if raw_data.startswith(AUDIO_STREAM_MARKER):
                    # 如果之前意外地在播放，先停掉
                    if is_streaming_audio:
                         speaker.stop()
                    
                    print("服务器->设备: [音频流开始]")
                    is_streaming_audio = True
                    display_controller.update_state("Amazed")
                    
                    audio_chunk = raw_data[len(AUDIO_STREAM_MARKER):]
                    if audio_chunk:
                        speaker.play_audio_chunk(audio_chunk, is_stereo=False)
                    continue

                # Case 3: Data frame (only if we are already in audio stream mode)
                if is_streaming_audio:
                    speaker.play_audio_chunk(raw_data, is_stereo=False)
                    continue

            # --- JSON消息处理 (仅在非音频流模式下) ---
            if not is_streaming_audio:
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
                        # CRITICAL: 不再通过此消息设置音频状态
                        
                    elif "id" in parsed_json and parsed_json["id"].startswith("client-reg-"):
                        print("设备工具注册成功确认！")
                
                except (UnicodeError, ValueError):
                    print(f"警告: 在等待JSON时收到了非预期的二进制数据，已忽略。")
            
            # 如果正在播放音频，但收到了文本(或其他非字节)消息，则忽略
            elif is_streaming_audio: 
                 try:
                    text_for_check = raw_data.decode('utf-8')
                    print(f"信息: 在音频流期间收到意外的文本消息，已忽略: {text_for_check}")
                 except (UnicodeError, ValueError):
                    pass # 忽略无法解码的二进制数据

        except Exception as e:
            print(f"WebSocket监听器错误: {e}")
            display_controller.update_state("cry")
            display_controller.set_content("连接已断开")
            net_manager.close()
            await asyncio.sleep(3)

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
        listener_task = asyncio.create_task(websocket_listener_task(net_manager, display_controller, speaker))
        interaction_task = asyncio.create_task(interaction_handler_task(button, net_manager, microphone, speaker, display_controller, registrar))
        
        # 并发运行所有任务
        await asyncio.gather(lvgl_task, listener_task, interaction_task)

    except Exception as e:
        print(f"系统错误: {e}")
        try:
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
        # 在此级别，显示可能未初始化，但可以尝试重置
        import machine
        machine.reset()
