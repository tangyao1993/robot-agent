"""
工具定义和实现模块
"""

# 定义客户端支持的工具
client_tools = [
    {
        "type": "function",
        "function": {
            "name": "amplify_volume",
            "description": "放大或设置设备的音量",
            "parameters": {
                "type": "object",
                "properties": {
                    "level": {
                        "type": "integer",
                        "description": "目标的音量级别，必须在 0 到 100 之间"
                    }
                },
                "required": ["level"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "set_screen_brightness",
            "description": "设置设备的屏幕亮度",
            "parameters": {
                "type": "object",
                "properties": {
                    "level": {
                        "type": "integer",
                        "description": "目标的亮度级别，必须在 0 到 100 之间"
                    }
                },
                "required": ["level"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "set_virtual_human_expression",
            "description": "设置AI虚拟人的表情",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "要设置的表情",
                        "enum": ["close_eyes_smile", "close_eyes", "amazed", "smile", "cry", "idle"]
                    }
                },
                "required": ["expression"]
            }
        }
    }
]

# 工具的具体实现
def amplify_volume(level, speaker_instance):
    print(f"设置音量到: {level}")
    speaker_instance.set_volume(level)
    return {"status": "success", "message": f"音量已成功设置为 {level}"}

def set_screen_brightness(level, display_controller):
    print(f"设置屏幕亮度到: {level}")
    if hasattr(display_controller, 'display_manager') and hasattr(display_controller.display_manager, 'set_backlight'):
        display_controller.display_manager.set_backlight(level)
        return {"status": "success", "message": f"亮度已成功设置为 {level}"}
    else:
        return {"status": "error", "message": "无法找到亮度控制方法"}

def set_virtual_human_expression(expression, display_controller):
    print(f"设置表情为: {expression}")
    display_controller.update_state(expression)
    return {"status": "success", "message": f"表情已成功设置为 {expression}"}

def handle_tool_call(tool_name, tool_input, display_controller, speaker_instance):
    """处理来自服务器的工具调用请求"""
    
    # 工具名称到函数的映射
    tool_functions = {
        "amplify_volume": lambda: amplify_volume(tool_input.get("level"), speaker_instance),
        "set_screen_brightness": lambda: set_screen_brightness(tool_input.get("level"), display_controller),
        "set_virtual_human_expression": lambda: set_virtual_human_expression(tool_input.get("expression"), display_controller)
    }
    
    if tool_name in tool_functions:
        try:
            result = tool_functions[tool_name]()
            return {
                "status": "success",
                "message": result.get("message", "")
            }
        except Exception as e:
            print(f"执行工具 {tool_name} 失败: {e}")
            return {
                "status": "error",
                "message": str(e)
            }
    else:
        print(f"未知的工具名称: {tool_name}")
        return {
            "status": "error",
            "message": f"未找到名为 {tool_name} 的工具"
        } 