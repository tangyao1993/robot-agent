擦除 Flash (推荐):
python -m esptool --chip esp32s3 --port /dev/tty.usbserial-1440 erase_flash

烧录固件:
python -m esptool --chip esp32s3 --port /dev/tty.usbserial-1440 write_flash -z 0 firmware/lvgl_micropy_ESP32_GENERIC_S3-SPIRAM_OCT-16.bin

python -m esptool flash_id

进入开发板中进行文件上传
rshell -p COM4 



### 将PNG/JPG转换为LVGL兼容的C数组或二进制文件
python image_converter.py assets/ image_bin/ image_meta.py 240 240
python image_converter.py assets/close_eyes.png image_bin/close_eyes.bin 240 240



import speaker_test
speaker_test.main()