# LVGL micropython 编译烧录固件


macOS

xcode-select --install
brew install cmake
brew install ninja
brew install python >=3.10
git clone https://github.com/kdschlosser/lvgl_micropython

cd lvgl_micropython
git submodule update --init --recursive
./lib/esp-idf/install.sh esp32-s3
source ./lib/esp-idf/export.sh
python3 make.py esp32 BOARD=ESP32_GENERIC_S3 BOARD_VARIANT=SPIRAM_OCT DISPLAY=st7789 --flash-size=16







