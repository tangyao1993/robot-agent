import gc
import time
import json
from machine import Pin
import lvgl as lv
import ubinascii

# 导入网络和麦克风模块
from network_manager import NetworkManager, SERVER_IP, SERVER_PORT, WS_PATH
from microphone import Microphone
from device_registrar import DeviceRegistrar

# 导入状态显示模块
from image_state_display import ImageStateDisplay


def connecte_websocket_and_register(net_manager, display_controller, registrar):
    if not net_manager.is_websocket_connected():
        display_controller.set_content("正在连接服务器...")
        if not net_manager.connect_websocket(SERVER_IP, SERVER_PORT, WS_PATH):
            display_controller.update_state("cry")
            display_controller.set_content("服务器连接失败！")
            return
        registrar.execute()

def main():
    gc.collect()
    
    # 初始化LVGL和状态显示
    display_controller = ImageStateDisplay()
    
    try:
        # 网络管理器和麦克风
        net_manager = NetworkManager()
        microphone = Microphone()
        registrar = DeviceRegistrar(net_manager, display_controller)
        
        # WiFi 连接
        if not net_manager.is_connected():
            display_controller.set_content("正在连接WiFi...")
            net_manager.connect_wifi()
        
        # WebSocket 连接  注册设备
        connecte_websocket_and_register(net_manager, display_controller, registrar)

        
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
            
            connecte_websocket_and_register(net_manager, display_controller, registrar)
            
            # 录制、发送并处理响应
            handle_recording_and_streaming(display_controller, net_manager, microphone)
            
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

def handle_recording_and_streaming(display_controller, net_manager, microphone):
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
                # 1. 清理Markdown格式
                text_data = raw_data.decode('utf-8').strip()
                if text_data.startswith("```json"):
                    text_data = text_data[len("```json"):].strip()
                if text_data.endswith("```"):
                    text_data = text_data[:-len("```")].strip()
                
                # 2. 解析JSON
                response_json = json.loads(text_data)

                # 检查是否是注册成功的消息
                if response_json.get("status") == "registered":
                    # 注册成功，可以忽略，因为我们已经继续了
                    response_received = True # 标记为已收到，避免超时
                    continue # 继续等待LLM的真实响应

                content = response_json.get("content", "没有内容")
                status = response_json.get("status", "idle")
                
                # 3. 直接使用服务器返回的状态更新UI
                display_controller.update_state(status)
                display_controller.set_content(content)
                
                response_received = True
                break # 成功处理后退出循环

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
