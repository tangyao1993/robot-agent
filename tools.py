"""
简化的工具定义模块
只保留基本的表情控制功能
"""

# 简化的表情工具定义
set_virtual_human_expression_declaration = {
    "name": "set_virtual_human_expression",
    "description": "设置AI虚拟人的表情",
    "main_type": "remote",
    "sub_type": "control",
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
    },
}

# 客户端工具列表（简化版本）
client_tools = [
    set_virtual_human_expression_declaration,
]

def handle_tool_call(tool_name, tool_input, display_controller, speaker):
    """
    简化的工具调用处理
    只处理表情相关的工具调用
    """
    try:
        if tool_name == "set_virtual_human_expression":
            expression = tool_input.get("expression")
            if expression in ["close_eyes_smile", "close_eyes", "amazed", "smile", "cry", "idle"]:
                display_controller.update_state(expression)
                return {"status": "success", "message": f"表情已设置为: {expression}"}
            else:
                return {"status": "error", "message": f"无效的表情: {expression}"}
        else:
            return {"status": "error", "message": f"不支持的工具: {tool_name}"}
            
    except Exception as e:
        return {"status": "error", "message": f"工具调用失败: {e}"}