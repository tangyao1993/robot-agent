"""
图片转换工具
将JPG/PNG图片转换为LVGL可用的RGB565格式二进制文件
"""

import os
import sys
from PIL import Image
import struct

def rgb888_to_rgb565(r, g, b):
    """将RGB888颜色转换为RGB565"""
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)

def convert_png_to_bin(image_path, max_width=240, max_height=240):
    """
    将单个PNG图像文件转换为RGB565格式的二进制数据。
    透明背景会被处理为白色。
    """
    try:
        img = Image.open(image_path)
        
        # 保持纵横比缩放
        original_width, original_height = img.size
        ratio = 1
        if original_width > max_width or original_height > max_height:
            ratio = min(max_width / original_width, max_height / original_height)
        
        width = int(original_width * ratio)
        height = int(original_height * ratio)

        if (width, height) != (original_width, original_height):
            img = img.resize((width, height), Image.LANCZOS)
        
        # 将图像与白色背景合成，处理透明度
        background = Image.new('RGBA', (width, height), (255, 255, 255, 255))
        img_rgba = img.convert('RGBA')
        composite_img = Image.alpha_composite(background, img_rgba)
        rgb_img = composite_img.convert('RGB')
            
        # 将像素数据转换为二进制
        binary_data = bytearray()
        for r, g, b in rgb_img.getdata():
            binary_data.extend(struct.pack("<H", rgb888_to_rgb565(r, g, b)))
            
        return width, height, binary_data
        
    except Exception as e:
        print(f"转换图像失败 '{image_path}': {e}")
        return None, None, None

def convert_single_image(input_path, output_bin_file, max_width=240, max_height=240):
    """
    转换单个PNG文件为二进制文件。
    """
    if not input_path.lower().endswith(".png"):
        print(f"错误: 输入文件必须是PNG格式: {input_path}")
        return

    width, height, binary_data = convert_png_to_bin(input_path, max_width, max_height)
    
    if binary_data:
        try:
            # 确保输出目录存在
            output_dir = os.path.dirname(output_bin_file)
            if output_dir:
                os.makedirs(output_dir, exist_ok=True)
            
            with open(output_bin_file, 'wb') as f:
                f.write(binary_data)
            print(f"成功: {input_path} -> {output_bin_file} ({width}x{height})")
        
        except Exception as e:
            print(f"保存二进制文件失败 '{output_bin_file}': {e}")

def batch_convert_images(input_dir, output_dir, meta_file, max_width=240, max_height=240):
    """
    批量转换目录中所有的PNG文件为独立的二进制文件，并生成元数据。
    """
    if not os.path.isdir(input_dir):
        print(f"错误: 输入目录不存在: {input_dir}")
        return

    os.makedirs(output_dir, exist_ok=True)
    image_meta_data = {}
    print(f"开始批量转换 '{input_dir}' 中的PNG图片...")

    for filename in os.listdir(input_dir):
        if filename.lower().endswith(".png"):
            image_path = os.path.join(input_dir, filename)
            base_name = os.path.splitext(filename)[0]
            
            width, height, binary_data = convert_png_to_bin(image_path, max_width, max_height)
            
            if binary_data:
                bin_filename = f"{base_name}.bin"
                output_bin_path = os.path.join(output_dir, bin_filename)
                
                # 保存二进制文件
                try:
                    with open(output_bin_path, 'wb') as f:
                        f.write(binary_data)
                    
                    # 生成设备上的文件路径并存入元数据
                    device_bin_dir = os.path.basename(os.path.abspath(output_dir))
                    device_path = f"/{device_bin_dir}/{bin_filename}"
                    image_meta_data[base_name] = {'w': width, 'h': height, 'path': device_path}
                    print(f"  - 成功: {filename} -> {bin_filename} ({width}x{height})")
                
                except Exception as e:
                    print(f"  - 失败: 保存 '{output_bin_path}' 时出错: {e}")

    # 生成元数据文件
    try:
        with open(meta_file, 'w', encoding='utf-8') as f:
            f.write("# 自动生成的图像元数据文件\n\n")
            f.write("IMAGE_META = {\n")
            for name, meta in sorted(image_meta_data.items()):
                f.write(f"    '{name}': {meta},\n")
            f.write("}\n")
        print(f"\n已生成图像元数据文件: {meta_file}")
    except Exception as e:
        print(f"保存元数据文件失败: {e}")

def main():
    if len(sys.argv) < 3:
        print("用法:")
        print("  批量转换: python image_converter.py <PNG输入目录> <二进制输出目录> <元数据输出文件> [最大宽度] [最大高度]")
        print("  单个转换: python image_converter.py <PNG输入文件> <二进制输出文件> [最大宽度] [最大高度]")
        sys.exit(1)
    
    input_path = sys.argv[1]

    # 根据输入是目录还是文件，选择不同的处理方式
    if os.path.isdir(input_path):
        # 批量转换
        if len(sys.argv) < 4:
            print("批量转换用法: python image_converter.py <PNG输入目录> <二进制输出目录> <元数据输出文件> [最大宽度] [最大高度]")
            sys.exit(1)
        
        image_dir, output_bin_dir, output_meta_file = sys.argv[1:4]
        max_width = int(sys.argv[4]) if len(sys.argv) > 4 else 240
        max_height = int(sys.argv[5]) if len(sys.argv) > 5 else 240
        
        batch_convert_images(image_dir, output_bin_dir, output_meta_file, max_width, max_height)

    elif os.path.isfile(input_path):
        # 单个文件转换
        if len(sys.argv) < 3:
            print("单个文件转换用法: python image_converter.py <PNG输入文件> <二进制输出文件> [最大宽度] [最大高度]")
            sys.exit(1)

        output_bin_file = sys.argv[2]
        max_width = int(sys.argv[3]) if len(sys.argv) > 3 else 240
        max_height = int(sys.argv[4]) if len(sys.argv) > 4 else 240
        
        convert_single_image(input_path, output_bin_file, max_width, max_height)
        
    else:
        print(f"错误: 输入路径不是一个有效的文件或目录: {input_path}")
        sys.exit(1)

if __name__ == "__main__":
    main()