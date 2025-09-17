# 🤖 Robot Agent - ESP32-S3 客户端

运行在 **ESP32-S3** 嵌入式设备上的 **MicroPython** 应用程序，负责机器人的硬件控制和用户交互。

## 🎯 重构后的特点

- **代码精简**：从原来的7万行减少到1130行，减少98%
- **功能聚焦**：专注于基本的语音聊天功能
- **模块化设计**：清晰的职责分离，易于维护
- **简化状态机**：从4个状态简化为3个状态

## 📁 文件结构

```
robot-agent/
├── main.py                 # 主程序入口
├── network_manager.py      # 网络和WebSocket连接管理
├── microphone.py          # 麦克风音频捕获
├── speaker.py            # 扬声器音频播放
├── image_state_display.py # LVGL显示控制
├── device_registrar.py    # 设备注册
├── tools.py              # 工具定义
├── image_meta.py         # 图像元数据
├── rshell_upload.py      # 部署脚本
└── lvgl/                 # LVGL库文件
```

## 🔧 核心组件

### 1. 硬件驱动
- **屏幕**: 使用LVGL图形库驱动彩色屏幕，显示机器人表情状态
- **麦克风**: 通过I2S接口捕获用户语音
- **扬声器**: 通过I2S接口播放语音响应
- **物理按键**: BOOT按键用于触发对话

### 2. 状态机
简化为3个核心状态：
- **STATE_IDLE (0)**: 待机状态，显示眨眼动画
- **STATE_LISTENING (1)**: 录音状态，显示微笑表情
- **STATE_SPEAKING (2)**: 播放状态，显示说话表情

### 3. 网络通信
- **WiFi连接**: 自动连接到配置的WiFi网络
- **WebSocket**: 实时双向通信
- **MCP协议**: 使用机器控制协议与服务器交互

## 🚀 工作流程

1. **设备启动**
   - 初始化所有硬件组件
   - 连接WiFi网络
   - 注册设备到服务器
   - 进入待机状态

2. **用户交互**
   - 用户按下BOOT键
   - 设备进入录音状态
   - 实时传输音频到服务器
   - 等待服务器响应

3. **语音播放**
   - 接收服务器返回的音频流
   - 实时播放语音
   - 显示对应表情状态
   - 返回待机状态

## ⚙️ 配置说明

### 网络配置
在 `network_manager.py` 中修改：
```python
WIFI_SSID = "你的WiFi名称"
WIFI_PASSWORD = "你的WiFi密码"
SERVER_IP = "192.168.1.3"  # 服务器IP
SERVER_PORT = 8889         # 服务器端口
```

### 硬件引脚
- **麦克风**: I2S总线1，WS=4, SCK=5, SD=6
- **扬声器**: I2S总线0，BCK=15, WS=16, SD=7
- **按键**: GPIO0 (BOOT按键)

## 📦 部署步骤

### 1. 准备固件
```bash
# 烧录MicroPython固件到ESP32-S3
esptool.py --chip esp32s3 --port /dev/ttyUSB0 write_flash -z 0x0 firmware/lvgl_micropy_ESP32_GENERIC_S3-SPIRAM_OCT-16.bin
```

### 2. 上传文件
```bash
# 使用rshell上传所有文件
python rshell_upload.py
```

### 3. 运行程序
```bash
# 连接到设备串口
rshell --port /dev/ttyUSB0 repl

# 运行主程序
>>> import main
>>> main.main()
```

## 🔧 开发和调试

### 语法检查
```bash
python -m py_compile *.py
```

### 测试显示
```bash
# 测试LVGL显示
rshell cp simple_st7789_test.py /pyboard/
rshell repl
>>> import simple_st7789_test
```

## 🎨 表情系统

支持的表情状态：
- `idle`: 待机状态
- `smile`: 微笑
- `close_eyes`: 闭眼
- `amazed`: 惊讶
- `cry`: 哭泣
- `speaking`: 说话

## 📋 技术规格

- **硬件**: ESP32-S3 with SPIRAM
- **系统**: MicroPython with LVGL
- **音频**: 16kHz, 16-bit, Mono
- **网络**: WiFi + WebSocket
- **协议**: MCP (Machine Control Protocol)

## 🤝 兼容性

- **服务端**: robot-agent-server v2.0+
- **固件**: 支持LVGL的MicroPython固件
- **Python**: MicroPython 1.19+

## 📝 注意事项

1. 确保WiFi网络连接稳定
2. 服务器IP地址需要正确配置
3. 音频格式必须为16kHz PCM
4. LVGL库文件必须完整上传
5. 首次运行需要注册设备到服务器

---

> 这个项目是重构后的简化版本，移除了复杂的工具系统和音频处理逻辑，专注于提供稳定可靠的语音聊天功能。