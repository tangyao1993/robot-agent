"""
简化的图像状态显示模块
专注于基本的表情显示功能
"""

import gc
import time
import lvgl as lv

# 导入显示模块
import sys
sys.path.append('lvgl')
from lvgl_display import LVGL_Display

# 导入图像元数据
from image_meta import IMAGE_META

# 状态描述
STATE_DESCRIPTIONS = {
    "close_eyes_smile": "微笑",
    "close_eyes": "闭眼",
    "amazed": "惊讶",
    "smile": "微笑",
    "cry": "哭泣",
    "idle": "待机",
    "speaking": "说话",
}

class ImageStateDisplay:
    """简化的图像状态显示器"""
    
    def __init__(self):
        """初始化显示器"""
        gc.collect()
        
        # 初始化显示管理器
        self.display_manager = LVGL_Display()
        self.display = self.display_manager.init()
        self.display_manager.create_basic_ui("Robot AI", "ESP32-S3")
        
        # 当前状态
        self.current_state = "idle"
        self.img_obj = None
        self.status_label = None
        self.content_label = None
        
        # 图像缓存
        self.image_cache = {}
        
        # 眨眼动画
        self.idle_start_time = 0
        self.is_eye_closed = False
        
        # 创建UI元素
        self.create_ui()
    
    def create_ui(self):
        """创建用户界面"""
        scr = lv.screen_active()
        
        # 状态标签
        self.status_label = lv.label(scr)
        self.status_label.set_text(STATE_DESCRIPTIONS[self.current_state])
        self.status_label.align(lv.ALIGN.TOP_MID, 0, 5)
        
        # 图像对象
        self.img_obj = lv.image(scr)
        self.img_obj.align(lv.ALIGN.CENTER, 0, -10)
        
        # 内容标签
        self.content_label = lv.label(scr)
        self.content_label.set_long_mode(lv.label.LONG.WRAP)
        self.content_label.set_width(300)
        self.content_label.set_text("")
        self.content_label.align(lv.ALIGN.BOTTOM_MID, 0, -5)
        
        # 设置初始状态
        self.update_state(self.current_state)
    
    def set_content(self, text):
        """设置显示内容"""
        if self.content_label:
            self.content_label.set_text(text)
            lv.task_handler()
    
    def get_image_descriptor(self, image_name):
        """获取图像描述符"""
        # 检查缓存
        if image_name in self.image_cache:
            return self.image_cache[image_name]
        
        # 加载图像
        if image_name in IMAGE_META:
            meta = IMAGE_META[image_name]
            try:
                with open(meta['path'], 'rb') as f:
                    img_data = f.read()
                
                # 创建LVGL图像描述符
                img_dsc = self.create_image_descriptor(meta['w'], meta['h'], img_data)
                self.image_cache[image_name] = img_dsc
                gc.collect()
                return img_dsc
                
            except Exception as e:
                print(f"无法加载图像 {meta['path']}: {e}")
                return None
        
        print(f"找不到图像元数据: {image_name}")
        return None
    
    def create_image_descriptor(self, width, height, data):
        """创建LVGL图像描述符"""
        img_dsc = lv.image_dsc_t()
        img_dsc.data = bytearray(data)
        img_dsc.data_size = len(data)
        img_dsc.header.w = width
        img_dsc.header.h = height
        img_dsc.header.cf = lv.COLOR_FORMAT.RGB565
        return img_dsc
    
    def update_state(self, new_state):
        """更新显示状态"""
        if new_state not in STATE_DESCRIPTIONS:
            print(f"未知状态: {new_state}")
            return
        
        # 重置眨眼计时器
        if new_state == "idle":
            self.idle_start_time = time.ticks_ms()
            self.is_eye_closed = False
        
        self.current_state = new_state
        
        # 更新状态标签
        if self.status_label:
            self.status_label.set_text(STATE_DESCRIPTIONS[new_state])
        
        # 更新图像
        img_dsc = self.get_image_descriptor(new_state)
        if img_dsc and self.img_obj:
            self.img_obj.set_src(img_dsc)
        
        # 清空内容
        self.set_content("")
        lv.task_handler()
    
    def handle_blink(self):
        """处理眨眼动画"""
        if self.current_state != "idle":
            return
        
        now = time.ticks_ms()
        blink_interval = 3000  # 3秒眨一次
        blink_duration = 200    # 闭眼0.2秒
        
        if not self.is_eye_closed:
            # 眨眼
            if time.ticks_diff(now, self.idle_start_time) > blink_interval:
                img_dsc = self.get_image_descriptor("close_eyes")
                if img_dsc and self.img_obj:
                    self.img_obj.set_src(img_dsc)
                self.is_eye_closed = True
                self.eye_closed_time = now
        else:
            # 睁眼
            if time.ticks_diff(now, self.eye_closed_time) > blink_duration:
                img_dsc = self.get_image_descriptor("idle")
                if img_dsc and self.img_obj:
                    self.img_obj.set_src(img_dsc)
                self.is_eye_closed = False
                self.idle_start_time = now
    
    def cleanup(self):
        """清理资源"""
        # 清理图像缓存
        for img_dsc in self.image_cache.values():
            try:
                del img_dsc
            except:
                pass
        self.image_cache.clear()
        gc.collect()

