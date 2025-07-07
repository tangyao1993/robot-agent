import gc
import time
import json
from machine import Pin
import lvgl as lv

# 导入网络和麦克风模块
from network_manager import NetworkManager, SERVER_IP, SERVER_PORT, WS_PATH
from microphone import Microphone
from device_registrar import DeviceRegistrar
from tools import client_tools, handle_tool_call
from speaker import Speaker

# 导入状态显示模块
from image_state_display import ImageStateDisplay


def connect_websocket_and_register(net_manager, display_controller, registrar, tools):
    if not net_manager.is_websocket_connected():
        display_controller.set_content("正在连接服务器...")
        if not net_manager.connect_websocket(SERVER_IP, SERVER_PORT, WS_PATH):
            display_controller.update_state("cry")
            display_controller.set_content("服务器连接失败！")
            return
        registrar.register_tools(tools)

def main():
    gc.collect()
    
    # 初始化LVGL和状态显示
    display_controller = ImageStateDisplay()
    
    try:
        # 网络管理器和麦克风
        net_manager = NetworkManager()
        microphone = Microphone()
        speaker = Speaker()
        registrar = DeviceRegistrar(net_manager, display_controller)
        
        # WiFi 连接
        if not net_manager.is_connected():
            display_controller.set_content("正在连接WiFi...")
            net_manager.connect_wifi()
        
        # WebSocket 连接  注册设备
        connect_websocket_and_register(net_manager, display_controller, registrar, client_tools)

        
        # 初始化成功
        display_controller.update_state("close_eyes_smile")
        time.sleep(2)
        display_controller.update_state("idle")
        display_controller.set_content(f"IP: {net_manager.get_ip()}\n按BOOT键开始录音")
        
        # Boot按钮初始化
        button = Pin(0, Pin.IN, Pin.PULL_UP)
        
        while True:
            # 等待按钮按下
            while button.value() == 1:
                display_controller.handle_blink()
                lv.task_handler()
                time.sleep_ms(50)
            
            connect_websocket_and_register(net_manager, display_controller, registrar, client_tools)
            
            # 录制、发送并处理响应
            handle_recording_and_streaming(display_controller, net_manager, microphone,speaker)
            
            display_controller.set_content(f"IP: {net_manager.get_ip()}\n按BOOT键开始录音")

            # 等待按钮释放
            while button.value() == 0:
                display_controller.handle_blink()
                lv.task_handler()
                time.sleep_ms(50)
    
    except Exception as e:
        print(f"System error: {e}")
        try:
            if 'display_controller' in locals():
                display_controller.update_state("cry")
                display_controller.set_content(f"系统错误: {e}")
            time.sleep(5)
        finally:
            import machine
            machine.reset()

def handle_recording_and_streaming(display_controller, net_manager, microphone,speaker):
    """录制、流式传输音频、接收并处理服务器响应"""
    
    # 切换到聆听状态
    display_controller.update_state("amazed")
    
    # 使用流式传输
    try:
        for audio_chunk in microphone.stream_audio(3):
            lv.task_handler()
            if not net_manager.send_binary_data(audio_chunk):
                display_controller.update_state("cry")
                display_controller.set_content("音频发送失败")
                net_manager.close()
                return
        
        # 发送结束信号
        if not net_manager.send_binary_data(b''):
            display_controller.update_state("cry")
            display_controller.set_content("结束信号发送失败")
            net_manager.close()
            return
            
    except Exception as e:
        display_controller.update_state("cry")
        display_controller.set_content(f"录音失败: {e}")
        return

    # 切换到空闲/思考状态，等待服务器响应
    display_controller.update_state("idle")
    display_controller.set_content("思考中...")
    
    # 等待并处理服务器响应
    start_time = time.ticks_ms()
    wait_time = 15000  # 等待15秒
    
    response_received = False
    while time.ticks_diff(time.ticks_ms(), start_time) < wait_time:
        lv.task_handler()
        
        raw_data = net_manager.receive_data()
        if raw_data:
            try:
                print(f"服务器->设备: {raw_data}")
                text_data = raw_data.decode('utf-8').strip()
                # 2. 解析JSON
                response_json = json.loads(text_data)

                # --- 新协议处理逻辑 ---

                # A. 检查是否是工具调用请求
                if response_json.get("method") == "mcp/tool/execute":
                    tool_call_id = response_json.get("id")
                    params = response_json.get("params", {})
                    tool_name = params.get("tool_name")
                    tool_input = params.get("tool_input")

                    # 执行工具
                    
                    tool_result = handle_tool_call(tool_name, tool_input, display_controller, speaker)
                    print(f"执行工具: {tool_name} 工具执行结果: {tool_result}")

                    # 构建并发送响应
                    response = {
                        "jsonrpc": "2.0",
                        "id": tool_call_id,
                    }
                    if tool_result["status"] == "success":
                        response["result"] = tool_result
                    else:
                        response["error"] = {"code": -32000, "message": tool_result["message"]}
                    
                    print(f"发送工具响应: {response}")
                    net_manager.send_text_data(json.dumps(response))
                    response_received = True 
                    continue # 继续等待，可能有后续消息

                # B. 检查是否是AI消息推送
                elif response_json.get("method") == "mcp/ai/message":
                    params = response_json.get("params", {})
                    content = params.get("content", "")
                    display_controller.set_content(content) # 直接显示内容
                    response_received = True
                    # 这是通知，不退出循环，等待最终结果或工具调用
                    continue

                # C. 检查是否是带id的响应（注册回执或其他）
                elif "id" in response_json:
                    if response_json["id"].startswith("client-reg-"):
                        print("设备工具注册成功确认！")
                        # 可以在这里处理注册成功的逻辑，例如设置一个标志位
                        response_received = True
                        continue # 继续等待LLM的真实响应
                    else:
                        # 这里可以处理其他请求的响应，如果需要的话
                        print(f"收到未知ID的响应: {response_json['id']}")

                
                # 如果收到了任何有效消息，就标记为已收到
                response_received = True
                # 对于大多数消息，我们不立即break，以支持流式响应

            except Exception as e:
                print(f"Error processing server response: {e}")
                display_controller.update_state("cry")
                # 显示原始数据以便调试
                display_controller.set_content(f"响应解析错误:\n{raw_data.decode('utf-8')}")
                response_received = True
                break
        
        time.sleep_ms(100)

    if not response_received:
        display_controller.update_state("cry")
        display_controller.set_content("服务器响应超时！")
    
    # 保持一段时间(例如5秒)让用户阅读，之后可以返回IDLE
    time.sleep(5)
    display_controller.update_state("idle")

if __name__ == "__main__":
    main()
