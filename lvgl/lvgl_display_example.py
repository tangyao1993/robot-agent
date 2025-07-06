import lvgl_display as lvgl_display

# 创建并初始化显示
display = lvgl_display.create_display()

# 创建基础UI
display.create_basic_ui("我的LVGL应用", "ESP32-S3")

# 创建示例组件
display.create_demo_objects()

# 运行主循环
display.run()