from colors import RED, YELLOW, GREEN, BLUE, CYAN, WHITE

import lvgl as lv
import time

class SimpleLogger:
    """简化版日志记录器，基于LVGL显示"""
    def __init__(self, display_manager):
        self.display_manager = display_manager
        self.log_elements = []
        self.max_logs = 5
        self.init_ui()
    
    def init_ui(self):
        """初始化日志UI元素"""
        if not self.display_manager.is_initialized:
            print("显示器未初始化")
            return
            
        scr = lv.screen_active()
        
        # 创建日志容器
        log_container = lv.obj(scr)
        log_container.set_size(220, 100)
        log_container.align(lv.ALIGN.BOTTOM_MID, 0, -10)
        log_container.set_style_bg_color(lv.color_hex(0x111111), 0)
        log_container.set_style_bg_opa(150, 0)
        log_container.set_style_radius(5, 0)
        log_container.set_style_pad_all(5, 0)
        
        # 创建初始日志标签
        for i in range(self.max_logs):
            log_label = lv.label(log_container)
            log_label.set_text("")
            log_label.align(lv.ALIGN.TOP_LEFT, 5, 5 + i * 18)
            log_label.set_style_text_color(lv.color_hex(WHITE), 0)
            log_label.set_width(210)
            self.log_elements.append(log_label)
    
    def log(self, message, color=WHITE):
        """记录消息"""
        print(message)  # 控制台输出
        
        # 在LVGL UI上显示
        if self.display_manager.is_initialized and self.log_elements:
            # 移动现有日志向上
            for i in range(1, self.max_logs):
                self.log_elements[i-1].set_text(self.log_elements[i].get_text())
                
            # 添加新日志到底部
            self.log_elements[-1].set_text(message)
            self.log_elements[-1].set_style_text_color(lv.color_hex(color), 0)
            
            # 处理一次LVGL任务以更新显示
            lv.task_handler() 