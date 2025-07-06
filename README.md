# ESP32-S3 麦克风测试程序

这个项目用于测试ESP32-S3连接的INMP441麦克风是否正常工作，并将录音保存到SD卡或内部存储。

## 硬件连接

INMP441麦克风连接：
- VDD -> 3.3V
- GND -> GND
- SD -> GPIO6 (数据输入)
- WS -> GPIO4 (左右声道时钟)
- SCK -> GPIO5 (比特时钟)
- L/R -> GND (设置为左声道)

SD卡连接 (如果使用)：
- CS -> GPIO38
- MOSI -> GPIO35
- MISO -> GPIO37
- SCK -> GPIO36
- VCC -> 3.3V
- GND -> GND

## 使用方法

1. 将`mic_test.py`和`boot.py`上传到ESP32-S3
2. 如果使用SD卡，请确保SD卡已正确格式化为FAT32并插入SD卡插槽
3. 如果不使用SD卡，请在`mic_test.py`中将`USE_SD_CARD`设置为`False`
4. 重启ESP32-S3，测试程序将自动运行
5. 对着麦克风说话5秒钟
6. 程序将保存两个文件：
   - `raw_32bit.raw`: 原始32位数据
   - `converted_16bit.wav`: 转换为16位的WAV文件

## 调试

测试程序会在REPL终端输出以下信息：
- 录音进度百分比
- 音频能量水平
- 文件保存位置
- 错误信息（如果有）

如果能量水平始终很低或为零，可能是麦克风连接有问题或麦克风损坏。
如果文件保存失败，可能是存储问题。

## 文件测试

将生成的WAV文件下载到电脑后，可以使用音频播放器测试录音质量。
如果WAV文件可以正常播放但没有声音，问题可能出在麦克风连接或配置上。
如果WAV文件无法播放，问题可能出在数据转换或文件保存过程中。

## 贡献

欢迎提交 Issue 和 Pull Request 来改进本项目。

## 许可证

本项目基于 MIT 许可证开源，详情请参见 [LICENSE](LICENSE) 文件。

---

希望本项目能为你提供帮助！如果有任何问题或建议，欢迎在 Issue 中提出。

# 烧录方法
安装工具
esptool: 用于刷入固件。
ampy: 一个简单的工具，用于在电脑和 MicroPython 开发板之间传输文件。
pip install esptool ampy

您还需要下载专门为 ESP32-S3 准备的 MicroPython 固件。
访问 MicroPython 官方下载页面。
下载最新的稳定版固件，它会是一个 .bin 文件。例如：ESP32_GENERIC_S3-20240222-v1.22.2.bin。请将这个文件保存在您项目的根目录中，方便访问。

刷入 MicroPython 固件

### 注意必须使用项目中提供的固件firmware.bin，因为视频功能需要解码库，目前很难找到现成的micropython库

擦除 Flash (推荐):
python -m esptool --chip esp32s3 --port COM4 erase_flash

烧录固件:
python -m esptool --chip esp32s3 --port COM4 write_flash -z 0 D:\Desktop\lvgl_micropy_ESP32_GENERIC_S3-SPIRAM_OCT-16.bin

python -m esptool flash_id

设置虚拟环境
python -m venv .venv

.\.venv\Scripts\Activate
虚拟环境中

进入开发板中进行文件上传
rshell -p COM4 


进入开发板python命令行
repl

rsync lib /pyboard/lib/
cp main.py /pyboard/main.py
cp display_component.py /pyboard/display_component.py


cp /pyboard/recording.wav ./recording.wav
rm /pyboard/recording.wav

help('modules')


### 将PNG/JPG转换为LVGL兼容的C数组或二进制文件
python image_converter.py assets/ image_bin/ image_meta.py 240 240
python image_converter.py assets/close_eyes.png image_bin/close_eyes.bin 240 240



import image_state_display_demo
image_state_display_demo.main()