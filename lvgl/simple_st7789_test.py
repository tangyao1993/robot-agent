"""
ST7789显示器 LVGL功能测试程序
适用于ESP32-S3 + ST7789 240x240显示器
"""
from micropython import const
import time
import machine
import st7789
import lvgl as lv

# --- 屏幕硬件参数定义 ---
SCREEN_WIDTH = const(240)
SCREEN_HEIGHT = const(240)
SPI_NUM = const(1)      # SPI1
PIN_SCK = const(21)
PIN_MOSI = const(47)
PIN_MISO = const(13)
PIN_RES = const(45)
PIN_DC = const(40)
PIN_CS = const(41)
PIN_BL = const(42)
SPI_FREQ = const(40000000)  # 10MHz

def init_display():
    """初始化显示器"""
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

    # 创建LCD总线
    print("初始化LCD总线...")
    display_bus = lcd_bus.SPIBus(
        spi_bus=spi_bus,
        freq=SPI_FREQ,
        dc=PIN_DC,
        cs=PIN_CS,
    )

    # 初始化LVGL
    print("初始化LVGL...")
    lv.init()

    # 创建显示驱动
    print("创建ST7789驱动...")
    display = st7789.ST7789(
        data_bus=display_bus,
        display_width=SCREEN_WIDTH,
        display_height=SCREEN_HEIGHT,
        backlight_pin=PIN_BL,
        color_space=lv.COLOR_FORMAT.RGB565,
        color_byte_order=st7789.BYTE_ORDER_RGB,  # RGB顺序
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
    th = task_handler.TaskHandler()
    
    return display

def create_demo_ui():
    """创建演示UI界面 - 无需触摸操作"""
    print("创建UI界面...")
    scr = lv.screen_active()
    scr.set_style_bg_color(lv.color_hex(0xEEEEEE), lv.PART.MAIN)
    
    # 创建标题
    title = lv.label(scr)
    title.set_text("LVGL 测试程序")
    # 尝试设置更大字体，如果失败则使用默认字体
    try:
        title.set_style_text_font(lv.font_montserrat_22, 0)
    except:
        print("无法设置大字体，使用默认字体")
    title.set_style_text_color(lv.color_hex(0x303F9F), 0)
    title.align(lv.ALIGN.TOP_MID, 0, 10)
    
    # 创建信息标签
    label = lv.label(scr)
    label.set_text("ESP32-S3 + ST7789")
    label.align(lv.ALIGN.TOP_MID, 0, 40)
    
    # 创建按钮 - 使用基本对象lv.obj而不是lv.btn
    try:
        print("创建按钮...")
        # 使用基本对象创建按钮
        btn = lv.obj(scr)
        btn.set_size(120, 50)
        btn.align(lv.ALIGN.CENTER, 0, -40)
        # 简化按钮样式设置
        btn.set_style_bg_color(lv.color_hex(0x2196F3), 0)  # 蓝色
        btn.set_style_border_color(lv.color_hex(0x0D47A1), 0)
        btn.set_style_border_width(2, 0)
        btn.set_style_radius(10, 0)
        
        # 在按钮上添加标签
        btn_label = lv.label(btn)
        btn_label.set_text("按钮演示")
        btn_label.align(lv.ALIGN.CENTER, 0, 0)
    except Exception as e:
        print(f"创建按钮失败: {e}")
    
    # 创建彩色矩形
    try:
        print("创建矩形...")
        colors = [0xFF0000, 0x00FF00, 0x0000FF, 0xFFFF00]
        positions = [(-60, 30), (60, 30), (-60, 80), (60, 80)]
        
        rects = []
        for i, (color, pos) in enumerate(zip(colors, positions)):
            rect = lv.obj(scr)
            rect.set_size(50, 50)
            rect.align(lv.ALIGN.CENTER, pos[0], pos[1])
            rect.set_style_bg_color(lv.color_hex(color), 0)
            rect.set_style_border_width(0, 0)
            rect.set_style_radius(0, 0)
            rects.append(rect)
    except Exception as e:
        print(f"创建矩形失败: {e}")
    
    # 信息标签
    info = lv.label(scr)
    info.set_text("屏幕测试成功!")
    info.align(lv.ALIGN.BOTTOM_MID, 0, -10)
    
    return {
        "title": title,
        "rects": rects if 'rects' in locals() else None
    }

def main():
    """主函数"""
    print("ESP32-S3 + ST7789 LVGL测试程序")
    
    # 初始化显示器
    display = init_display()
    
    # 创建演示UI
    ui = create_demo_ui()
    
    print("测试程序运行中...")
    print("注意：此演示为无触摸版本")
    
    # 简单的动画效果
    counter = 0
    while True:
        # 处理LVGL任务
        lv.task_handler()
        time.sleep(0.01)
        
        counter += 1
        if counter % 500 == 0:
            # 每5秒打印一次保活信息
            print(f"程序运行中... {counter//500*5}秒")
        
if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"错误: {e}")
        print("类型:", type(e).__name__) 