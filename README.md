擦除 Flash (推荐):
python -m esptool --chip esp32s3 --port COM4 erase_flash

烧录固件:
python -m esptool --chip esp32s3 --port COM4 write_flash -z 0 D:\Desktop\lvgl_micropy_ESP32_GENERIC_S3-SPIRAM_OCT-16.bin

python -m esptool flash_id

设置虚拟环境
python -m venv .venv
.\.venv\Scripts\Activate
虚拟环境中

pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple/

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