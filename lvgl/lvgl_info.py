"""
此文件用于测试LVGL的版本信息和可用API，获得信息后可提供给AI模型，用于后续开发
"""
import time
import machine
import lvgl as lv
import gc
import esp

# 先初始化LVGL
lv.init()

# --- 屏幕硬件参数定义 ---
SCREEN_WIDTH = 240
SCREEN_HEIGHT = 240
SPI_NUM = 1
PIN_SCK = 21
PIN_MOSI = 47
PIN_MISO = 13
PIN_RES = 45
PIN_DC = 40
PIN_CS = 41
PIN_BL = 42
SPI_FREQ = 40000000  # 40MHz

print("初始化显示屏...")

# 使用新的SPI总线初始化方式
try:
    # 创建SPI总线
    print("初始化SPI总线...")
    spi_bus = machine.SPI.Bus(
        host=SPI_NUM,
        mosi=PIN_MOSI,
        miso=PIN_MISO, 
        sck=PIN_SCK
    )

    # 手动复位显示器
    print("手动复位显示器...")
    rst = machine.Pin(PIN_RES, machine.Pin.OUT)
    rst.value(1)
    time.sleep(0.1)
    rst.value(0)
    time.sleep(0.1)
    rst.value(1)
    time.sleep(0.1)

    # 导入LCD总线模块
    import lcd_bus
    import st7789

    # 创建LCD总线
    print("初始化LCD总线...")
    display_bus = lcd_bus.SPIBus(
        spi_bus=spi_bus,
        freq=SPI_FREQ,
        dc=PIN_DC,
        cs=PIN_CS,
    )

    # 创建显示驱动
    print("创建ST7789驱动...")
    display = st7789.ST7789(
        data_bus=display_bus,
        display_width=SCREEN_WIDTH,
        display_height=SCREEN_HEIGHT,
        backlight_pin=PIN_BL,
        color_space=lv.COLOR_FORMAT.RGB565,
        color_byte_order=st7789.BYTE_ORDER_RGB,
        rgb565_byte_swap=False,
    )
    
    print("初始化显示器...")
    display.init()
    
    # 打开显示器电源
    try:
        display.set_power(True)
    except:
        print("设置电源失败，但继续执行")
    
    # 设置背光
    print("设置背光...")
    display.set_backlight(100)
    
    # 设置旋转
    try:
        display.set_rotation(lv.DISPLAY_ROTATION._0)
    except:
        print("设置旋转失败，但继续执行")
    
    # 创建任务处理器
    print("创建任务处理器...")
    import task_handler
    task_handler = task_handler.TaskHandler()
    
    # 设置背景颜色
    scr = lv.screen_active()
    scr.set_style_bg_color(lv.color_hex(0xEEEEEE), lv.PART.MAIN)
    
    # 创建简单的测试UI
    label = lv.label(scr)
    label.set_text("LVGL初始化成功!")
    label.align(lv.ALIGN.CENTER, 0, 0)
    
    # 处理一次LVGL任务
    lv.task_handler()
    
except Exception as e:
    print(f"初始化错误: {e}")
    print("类型:", type(e).__name__)

# 检查LVGL版本和可用API
print("\nLVGL版本信息和可用API:")
print("="*40)
for item in dir(lv):
    print(item)
print("="*40)

# 尝试获取LVGL版本
if hasattr(lv, 'version_info'):
    print(f"LVGL版本: {lv.version_info()}")
elif hasattr(lv, 'VERSION'):
    print(f"LVGL版本: {lv.VERSION}")
else:
    print("无法获取LVGL版本信息")

# 显示系统信息
print("\n系统信息:")
print("="*40)
mem_free = gc.mem_free()
mem_total = gc.mem_alloc() + gc.mem_free()
flash_size = esp.flash_size()

print(f"Flash大小: {flash_size / (1024*1024):.2f} MB")
print(f"总内存: {mem_total / (1024*1024):.2f} MB")
print(f"空闲内存: {mem_free / (1024*1024):.2f} MB")
print("="*40)

# 在程序结束前保持LVGL活动一段时间
print("\n程序将在5秒后结束...")
for i in range(5):
    lv.task_handler()
    time.sleep(1)
    print(f"倒计时: {5-i}秒")
