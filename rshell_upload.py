import os
import subprocess
import tempfile

# 获取脚本所在的目录
script_dir = os.path.dirname(os.path.abspath(__file__))

# 更新文件列表
files_to_upload = [
    "colors.py",
    "device_registrar.py",
    "image_meta.py",
    "image_state_display.py",
    "main.py",
    "microphone.py",
    "network_manager.py",
    "speaker.py",
    "tools.py",
]

# 创建临时命令文件
with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.sh') as cmd_file:
    # 上传主文件
    for file in files_to_upload:
        cmd_file.write(f"cp {file} /pyboard/{file}\n")
    
    # 添加lib目录同步命令
    cmd_file.write("rsync lvgl /pyboard/lvgl/\n")
    cmd_file_path = cmd_file.name

try:
    # 执行单个rshell会话中的所有命令
    print("开始上传文件到ESP32...")
    rshell_path = "/Users/tangyao/Library/Python/3.9/bin/rshell"
    cmd = f"{rshell_path} -p /dev/cu.usbserial-1440 -f {cmd_file_path}"
    subprocess.run(cmd, shell=True, cwd=script_dir, check=True)
    print("文件上传完成!")
finally:
    # 删除临时文件
    os.unlink(cmd_file_path)
