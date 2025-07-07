"""
LVGL显示器模块
为ESP32-S3 + ST7789提供显示功能封装
"""
from micropython import const
import time
import machine
import st7789
import lvgl as lv

class LVGL_Display:
    # 默认硬件参数
    DEFAULT_SCREEN_WIDTH = const(240)
    DEFAULT_SCREEN_HEIGHT = const(240)
    DEFAULT_SPI_NUM = const(1)      # SPI1
    DEFAULT_PIN_SCK = const(21)
    DEFAULT_PIN_MOSI = const(47)
    DEFAULT_PIN_MISO = const(13)
    DEFAULT_PIN_RES = const(45)
    DEFAULT_PIN_DC = const(40)
    DEFAULT_PIN_CS = const(41)
    DEFAULT_PIN_BL = const(42)
    DEFAULT_SPI_FREQ = const(80000000)  # 80MHz
    
    def __init__(self, config=None):
        """
        初始化LVGL显示器
        
        参数:
            config (dict): 配置参数，可选，如果未提供则使用默认值
        """
        # 使用提供的配置或默认值
        self.config = {
            'width': self.DEFAULT_SCREEN_WIDTH,
            'height': self.DEFAULT_SCREEN_HEIGHT,
            'spi_num': self.DEFAULT_SPI_NUM,
            'pin_sck': self.DEFAULT_PIN_SCK,
            'pin_mosi': self.DEFAULT_PIN_MOSI,
            'pin_miso': self.DEFAULT_PIN_MISO,
            'pin_res': self.DEFAULT_PIN_RES,
            'pin_dc': self.DEFAULT_PIN_DC,
            'pin_cs': self.DEFAULT_PIN_CS,
            'pin_bl': self.DEFAULT_PIN_BL,
            'spi_freq': self.DEFAULT_SPI_FREQ
        }
        
        if config:
            for key, value in config.items():
                if key in self.config:
                    self.config[key] = value
        
        self.display = None
        self.task_handler = None
        self.ui_elements = {}
        self.is_initialized = False
    
    def init(self):
        """初始化显示器"""
        print("初始化LVGL显示器...")
        
        # 创建SPI总线
        print("初始化SPI总线...")
        spi_bus = machine.SPI.Bus(
            host=self.config['spi_num'],
            mosi=self.config['pin_mosi'],
            miso=self.config['pin_miso'], 
            sck=self.config['pin_sck']
        )

        # 手动复位显示器
        print("手动复位显示器...")
        rst = machine.Pin(self.config['pin_res'], machine.Pin.OUT)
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
            freq=self.config['spi_freq'],
            dc=self.config['pin_dc'],
            cs=self.config['pin_cs'],
        )

        # 初始化LVGL
        print("初始化LVGL...")
        lv.init()

        # 创建显示驱动
        print("创建ST7789驱动...")
        self.display = st7789.ST7789(
            data_bus=display_bus,
            display_width=self.config['width'],
            display_height=self.config['height'],
            backlight_pin=self.config['pin_bl'],
            color_space=lv.COLOR_FORMAT.RGB565,
            color_byte_order=st7789.BYTE_ORDER_BGR,
            rgb565_byte_swap=True,
        )
        
        print("初始化显示器...")
        self.display.init()
        
        # 打开显示器电源
        try:
            self.display.set_power(True)
        except:
            print("设置电源失败，但继续执行")
        
        # 设置背光
        print("设置背光...")
        self.display.set_backlight(100)
        
        # 设置旋转
        try:
            self.display.set_rotation(lv.DISPLAY_ROTATION._0)
        except:
            print("设置旋转失败，但继续执行")
        
        # 创建任务处理器
        print("创建任务处理器...")
        import task_handler
        self.task_handler = task_handler.TaskHandler()
        
        # 设置背景颜色
        scr = lv.screen_active()
        scr.set_style_bg_color(lv.color_hex(0xEEEEEE), lv.PART.MAIN)
        
        self.is_initialized = True
        print("LVGL显示器初始化完成")
        return self.display
    
    def create_basic_ui(self, title_text="LVGL测试", subtitle_text="ESP32-S3 + ST7789"):
        """
        创建基本UI界面
        
        参数:
            title_text (str): 标题文字
            subtitle_text (str): 副标题文字
        
        返回:
            dict: 创建的UI元素
        """
        if not self.is_initialized:
            print("错误：显示器尚未初始化")
            return None
            
        print("创建基本UI界面...")
        scr = lv.screen_active()
        
        # 创建标题
        title = lv.label(scr)
        title.set_text(title_text)
        try:
            title.set_style_text_font(lv.font_montserrat_16, 0)
        except Exception as e:
            print(f"无法设置大字体，使用默认字体: {e}")
        title.set_style_text_color(lv.color_hex(0x303F9F), 0)
        title.align(lv.ALIGN.TOP_MID, 0, 10)
        
        # 创建信息标签
        label = lv.label(scr)
        label.set_text(subtitle_text)
        label.align(lv.ALIGN.TOP_MID, 0, 40)
        
        # 创建信息标签
        info = lv.label(scr)
        info.set_text("屏幕初始化成功!")
        info.align(lv.ALIGN.BOTTOM_MID, 0, -10)
        
        self.ui_elements = {
            "title": title,
            "subtitle": label,
            "info": info
        }
        
        return self.ui_elements
    
    def create_demo_objects(self):
        """创建演示对象（彩色矩形等）"""
        if not self.is_initialized:
            print("错误：显示器尚未初始化")
            return None
            
        scr = lv.screen_active()
        print("创建演示对象...")
        
        try:
            # 创建按钮
            print("创建按钮...")
            btn = lv.obj(scr)
            btn.set_size(120, 50)
            btn.align(lv.ALIGN.CENTER, 0, -40)
            btn.set_style_bg_color(lv.color_hex(0x2196F3), 0)
            btn.set_style_border_color(lv.color_hex(0x0D47A1), 0)
            btn.set_style_border_width(2, 0)
            btn.set_style_radius(10, 0)
            
            # 在按钮上添加标签
            btn_label = lv.label(btn)
            btn_label.set_text("按钮演示")
            btn_label.align(lv.ALIGN.CENTER, 0, 0)
            
            self.ui_elements["button"] = btn
            self.ui_elements["button_label"] = btn_label
        except Exception as e:
            print(f"创建按钮失败: {e}")
        
        try:
            # 创建彩色矩形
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
            
            self.ui_elements["rects"] = rects
        except Exception as e:
            print(f"创建矩形失败: {e}")
        
        return self.ui_elements
    
    def update_info_text(self, text):
        """更新底部信息文本"""
        if "info" in self.ui_elements:
            self.ui_elements["info"].set_text(text)
    
    def set_backlight(self, value):
        """设置背光亮度 (0-100)"""
        if self.is_initialized and self.display:
            self.display.set_backlight(value)
    
    def run(self):
        """启动主循环"""
        if not self.is_initialized:
            print("错误：显示器尚未初始化")
            return
        
        print("启动LVGL主循环...")
        counter = 0
        try:
            while True:
                # 处理LVGL任务
                lv.task_handler()
                time.sleep(0.01)
                
                counter += 1
                if counter % 500 == 0:
                    # 每5秒打印一次保活信息
                    seconds = counter//500*5
                    print(f"程序运行中... {seconds}秒")
                    self.update_info_text(f"运行时间: {seconds}秒")
        except KeyboardInterrupt:
            print("用户中断，程序结束")
        except Exception as e:
            print(f"运行错误: {e}")

# 快捷方法创建并初始化显示
def create_display(config=None):
    """
    创建并初始化显示
    
    参数:
        config (dict): 配置参数，可选
    
    返回:
        LVGL_Display: 初始化后的显示对象
    """
    display = LVGL_Display(config)
    display.init()
    return display

# 使用示例
if __name__ == "__main__":
    try:
        # 创建并初始化显示
        display = create_display()
        
        # 创建UI
        display.create_basic_ui("LVGL测试程序", "ESP32-S3 + ST7789")
        display.create_demo_objects()
        
        # 运行主循环
        display.run()
    except Exception as e:
        print(f"错误: {e}")
        print("类型:", type(e).__name__) 