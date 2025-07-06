"""
图片状态显示
加载并显示由Photopea预处理过的最终状态图片
"""
import gc
import time
from machine import Pin
import lvgl as lv

# 导入显示模块
import sys
sys.path.append('lvgl')
from lvgl_display import LVGL_Display

# 导入图像元数据
from image_meta import IMAGE_META

# 状态（图片文件名）对应的文本描述
STATE_DESCRIPTIONS = {
    "close_eyes_smile": "Smiling (Eyes Closed)",
    "close_eyes": "Eyes Closed",
    "amazed": "Amazed",
    "smile": "Smiling",
    "cry": "Crying",
    "idle": "Idle",
}

class ImageStateDisplay:
    """图像状态显示控制器"""
    
    def __init__(self):
        gc.collect()
        self.display_manager = LVGL_Display()
        self.display = self.display_manager.init()
        self.display_manager.create_basic_ui("Robot AI", "ESP32-S3")
        
        self.current_state = "idle"
        self.img_obj = None
        self.status_label = None
        self.content_label = None  # 新增：用于显示LLM响应内容
        self.image_dsc_cache = {}
        
        # 用于idle状态下的眨眼动画
        self.idle_start_time = 0
        self.is_eye_closed = False
        
        self.create_ui_elements()

    def create_ui_elements(self):
        scr = lv.screen_active()
        
        self.status_label = lv.label(scr)
        self.status_label.set_text(STATE_DESCRIPTIONS[self.current_state])
        self.status_label.align(lv.ALIGN.TOP_MID, 0, 5) # 调整位置
        
        self.img_obj = lv.image(scr)
        self.img_obj.align(lv.ALIGN.CENTER, 0, -10) # 调整位置
        
        # 新增：创建用于显示内容的文本标签
        self.content_label = lv.label(scr)
        self.content_label.set_long_mode(lv.label.LONG.WRAP)
        self.content_label.set_width(300)
        self.content_label.set_text("")
        self.content_label.align(lv.ALIGN.BOTTOM_MID, 0, -5)
        
        self.update_state(self.current_state)

    def set_content(self, text):
        """设置并显示LLM响应的文本内容"""
        print(f"=========: {text}")
        self.content_label.set_text(text)
        lv.task_handler()

    def get_image_descriptor(self, image_name):
        if image_name in self.image_dsc_cache:
            return self.image_dsc_cache[image_name]
            
        if image_name in IMAGE_META:
            meta = IMAGE_META[image_name]
            try:
                with open(meta['path'], 'rb') as f:
                    img_data = f.read()
                
                img_dsc = self.create_lvgl_img_from_data(meta['w'], meta['h'], img_data)
                self.image_dsc_cache[image_name] = img_dsc
                gc.collect()
                return img_dsc
            except Exception as e:
                print(f"错误: 无法加载图像 '{meta['path']}': {e}")
                return None
            
        print(f"错误: 在 IMAGE_META 中找不到图像元数据 '{image_name}'")
        return None
    
    def update_state(self, new_state):
        # 检查状态描述是否存在
        if new_state not in STATE_DESCRIPTIONS:
            print(f"警告: 未知的状态 '{new_state}'")
            return
        
        # 如果进入idle状态，重置眨眼计时器
        if new_state == "idle":
            self.idle_start_time = time.ticks_ms()
            self.is_eye_closed = False
        
        self.current_state = new_state
        self.status_label.set_text(STATE_DESCRIPTIONS[new_state])
        
        img_dsc = self.get_image_descriptor(new_state)
        if img_dsc:
            self.img_obj.set_src(img_dsc)
        
        self.set_content("") # 切换状态时清空内容
        lv.task_handler()

    def handle_blink(self):
        """处理idle状态下的眨眼动画"""
        if self.current_state != "idle":
            return

        now = time.ticks_ms()
        blink_interval = 3000  # 每3秒眨一次眼
        blink_duration = 200   # 闭眼持续0.2秒

        if not self.is_eye_closed:
            # 如果到了眨眼时间，闭上眼睛
            if time.ticks_diff(now, self.idle_start_time) > blink_interval:
                img_dsc = self.get_image_descriptor("close_eyes")
                if img_dsc:
                    self.img_obj.set_src(img_dsc)
                self.is_eye_closed = True
                self.eye_closed_time = now
        else:
            # 如果眼睛是闭着的，并且持续时间足够长，就睁开眼睛
            if time.ticks_diff(now, self.eye_closed_time) > blink_duration:
                img_dsc = self.get_image_descriptor("idle")
                if img_dsc:
                    self.img_obj.set_src(img_dsc)
                self.is_eye_closed = False
                self.idle_start_time = now  # 重置计时器

    def test_state_cycle(self):
        """测试状态循环显示"""
        # 测试状态列表
        states_to_test = [
            "idle", "close_eyes_smile", "amazed",
            "smile", "cry"
        ]
        
        def state_switcher(timer):
            # 使用一个函数属性来跟踪当前状态的索引
            if not hasattr(state_switcher, "idx"):
                state_switcher.idx = 0
            
            state = states_to_test[state_switcher.idx]
            print(f"切换到状态: {STATE_DESCRIPTIONS.get(state, state)}")
            self.update_state(state)
            
            state_switcher.idx = (state_switcher.idx + 1) % len(states_to_test)

        # 创建一个LVGL定时器来切换状态
        lv.timer_create(state_switcher, 5000, None) # 每5秒切换一次

    @staticmethod
    def create_lvgl_img_from_data(width, height, data):
        img_dsc = lv.image_dsc_t()
        img_dsc.data = bytearray(data)
        img_dsc.data_size = len(data)
        img_dsc.header.w = width
        img_dsc.header.h = height
        img_dsc.header.cf = lv.COLOR_FORMAT.RGB565
        return img_dsc

def main():
    try:
        display_controller = ImageStateDisplay()
        
        # 如果需要，可以启用状态循环测试
        # display_controller.test_state_cycle()

        while True:
            display_controller.handle_blink()
            lv.task_handler()
            time.sleep_ms(5)

    except KeyboardInterrupt:
        print("\n程序被用户中断")
    except Exception as e:
        print(f"系统错误: {e}")
        import sys
        sys.print_exception(e)

if __name__ == "__main__":
    main()