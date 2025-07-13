from machine import I2S, Pin
import time
import math
import os
import array
import asyncio

# 麦克风配置
I2S_ID = 1  # 修改：为麦克风分配I2S总线1
I2S_WS   = Pin(4)
I2S_SCK  = Pin(5)
I2S_SD   = Pin(6)
# I2S配置
SAMPLE_RATE = 16000
BIT_DEPTH = 16
CHANNELS = 2

class Microphone:
    """
    通过I2S接口与麦克风交互的类.
    """
    def __init__(self, i2s_id=I2S_ID, bck_pin=I2S_SCK, ws_pin=I2S_WS, sdout_pin=I2S_SD):
        """
        初始化麦克风.
        Args:
            i2s_id (int): 使用的I2S总线ID (0 或 1).
            bck_pin (int): I2S BCK (Bit Clock) 引脚.
            ws_pin (int): I2S WS (Word Select) 引脚.
            sdout_pin (int): I2S SDout (Serial Data Out) 引脚.
        """
        self.i2s_id = i2s_id
        self.bck_pin = Pin(bck_pin)
        self.ws_pin = Pin(ws_pin)
        self.sdout_pin = Pin(sdout_pin)
        self.i2s = None
        # 修改：在对象创建时就初始化I2S
        self.i2s = self._init_i2s()

    def _init_i2s(self):
        """初始化I2S总线"""
        # 如果已经初始化，则直接返回
        if self.i2s:
            return self.i2s

        print("正在初始化麦克风I2S...")
        return I2S(
            self.i2s_id,  # 使用实例变量中的I2S ID
            sck=self.bck_pin,
            ws=self.ws_pin,
            sd=self.sdout_pin,
            mode=I2S.RX,  # 接收模式
            bits=16,
            format=I2S.MONO,
            rate=16000,
            ibuf=20000
        )

    def deinit(self):
        """明确地停用并释放I2S资源。"""
        if self.i2s:
            self.i2s.deinit()
            self.i2s = None
            print("麦克风I2S已释放")

    def continuous_stream(self, chunk_size=2048, amplification_factor=1.0):
        """
        一个同步生成器，持续不断地从麦克风读取音频数据块。
        调用者需要在循环中手动让出CPU控制权 (e.g., await asyncio.sleep_ms(0)).
        """
        if not self.i2s:
            print("错误：麦克风I2S未初始化，无法开始流式传输。")
            return

        print(f"持续音频流开始... 放大系数: {amplification_factor}")
        try:
            while True:
                audio_chunk = bytearray(chunk_size)
                mv = memoryview(audio_chunk)
                
                num_read = self.i2s.readinto(mv)

                if num_read > 0:
                    chunk_to_yield = mv[:num_read]
                    
                    # 如果需要，进行放大
                    if amplification_factor > 1.0:
                        chunk_to_yield = self.amplify_audio_data(bytearray(chunk_to_yield), amplification_factor)
                    
                    if num_read < chunk_size:
                        yield chunk_to_yield[:num_read]
                    else:
                        yield chunk_to_yield
        except Exception as e:
            print(f"音频流生成时出错: {e}")
        finally:
            print("持续音频流结束。")

    def analyze_audio(self, buffer, bytes_read):
        """分析音频数据并计算音量电平"""
        # 将字节数据直接处理，不使用array.frombytes
        # 每2个字节组成一个16位有符号整数
        samples = []
        for i in range(0, bytes_read, 2):
            if i+1 < bytes_read:
                # 小端序，低字节在前
                value = buffer[i] + (buffer[i+1] << 8)
                # 处理有符号16位整数
                if value >= 0x8000:
                    value -= 0x10000
                samples.append(value)
        
        if len(samples) == 0:
            return 0
        
        # 计算音量电平
        sum_squares = 0
        for sample in samples:
            sum_squares += sample * sample
        
        rms = math.sqrt(sum_squares / len(samples))
        
        # 增强灵敏度：应用非线性变换，对小信号进行放大
        # 使用对数函数来增强小信号的可见度
        # 调整底数可以控制灵敏度
        sensitivity_factor = 5  # 增加这个值会提高灵敏度
        
        if rms > 0:
            # 对数变换后再归一化
            level = min(100, int((math.log(1 + rms * sensitivity_factor) / math.log(1 + 32768 * sensitivity_factor)) * 100))
        else:
            level = 0
        
        return level

    def display_level_meter(self, level):
        """显示音量电平表，使用基本ASCII字符"""
        meter_length = 40
        filled = int(level * meter_length / 100)
        meter = '#' * filled + '-' * (meter_length - filled)
        print(f"Volume: [{meter}] {level}%")

    def amplify_audio_data(self, audio_data, amplification_factor=5.0):
        """放大音频数据
        
        Args:
            audio_data: 原始音频数据 (bytearray)
            amplification_factor: 放大系数 (默认 5.0)
        
        Returns:
            放大后的音频数据 (bytearray)
        """
        # 创建新的bytearray来存储放大后的数据
        amplified_data = bytearray(len(audio_data))
        
        # 每两个字节处理一次，16位PCM
        for i in range(0, len(audio_data), 2):
            if i + 1 < len(audio_data):
                # 从bytearray中读取16位有符号整数 (小端序)
                value = audio_data[i] + (audio_data[i+1] << 8)
                if value >= 0x8000:
                    value -= 0x10000  # 转为有符号整数
                
                # 放大音频
                value = int(value * amplification_factor)
                
                # 限制范围在16位有符号整数范围内 (-32768 到 32767)
                value = max(-32768, min(32767, value))
                
                # 转回无符号表示
                if value < 0:
                    value += 0x10000
                
                # 写回bytearray (小端序)
                amplified_data[i] = value & 0xFF
                amplified_data[i+1] = (value >> 8) & 0xFF
        
        return amplified_data
        

    def stream_audio(self, duration_s, chunk_size=2048):
        """
        以流式方式录制音频，并作为同步生成器返回数据块。
        """
        if not self.i2s:
            print("错误：麦克风I2S未初始化，无法录音。")
            return

        num_samples_total = duration_s * 16000
        total_bytes_to_read = num_samples_total * 2  # 16-bit samples
        bytes_read = 0

        print(f"Starting audio stream for {duration_s} seconds...")
        print("Please speak into the microphone...")

        try:
            while bytes_read < total_bytes_to_read:
                # 创建一个缓冲区来存放数据块
                read_size = min(chunk_size, total_bytes_to_read - bytes_read)
                audio_chunk = bytearray(read_size)
                mv = memoryview(audio_chunk)
                
                # 从I2S读取数据，这是一个阻塞操作
                num_read_in_chunk = self.i2s.readinto(mv)

                if num_read_in_chunk > 0:
                    bytes_read += num_read_in_chunk
                    # 只返回实际读取到的部分
                    if num_read_in_chunk < read_size:
                        yield mv[:num_read_in_chunk]
                    else:
                        yield mv
            
            print("Audio streaming finished.")

        finally:
            print("麦克风: 音频流结束，I2S保持活动。")

    def record_audio(self, duration_s, amplify=1.0):
        """
        录制指定时长的音频.

        Args:
            duration_s (int): 录制时长 (秒).
            amplify (float): 放大系数.
            compress (bool): 是否压缩音频
            downsample_factor (int): 降采样因子

        Returns:
            bytearray: 录制的音频数据.
        """
        if not self.i2s:
            print("错误：麦克风I2S未初始化，无法录音。")
            return
        
        num_samples = duration_s * 16000
        audio_buffer = bytearray(num_samples * 2) # 16-bit samples
        mv = memoryview(audio_buffer)

        print(f"Starting recording for {duration_s} seconds...")
        print("Please speak into the microphone...")

        try:
            num_read = 0
            while num_read < len(audio_buffer):
                num_read += self.i2s.readinto(mv[num_read:])
            
            print("Recording finished.")

            # 如果需要放大
            if amplify != 1.0:
                # 使用 MicroPython 兼容的方式处理音频数据
                # 创建 array 并直接初始化
                samples = array.array('h', audio_buffer)
                
                # 如果放大倍数是整数，可以使用更快的整数乘法
                if amplify == int(amplify):
                    amp_factor = int(amplify)
                    for i in range(len(samples)):
                        sample = samples[i]
                        # 使用位移操作加速特定的放大倍数
                        if amp_factor == 2:
                            amplified_sample = sample << 1
                        elif amp_factor == 4:
                            amplified_sample = sample << 2
                        elif amp_factor == 8:
                            amplified_sample = sample << 3
                        elif amp_factor == 16:
                            amplified_sample = sample << 4
                        elif amp_factor == 32:
                            amplified_sample = sample << 5
                        elif amp_factor == 64:
                            amplified_sample = sample << 6
                        else:
                            amplified_sample = sample * amp_factor
                        
                        # 限制范围
                        if amplified_sample > 32767:
                            amplified_sample = 32767
                        elif amplified_sample < -32768:
                            amplified_sample = -32768
                            
                        samples[i] = amplified_sample
                else:
                    # 浮点数放大
                    for i in range(len(samples)):
                        amplified_sample = int(samples[i] * amplify)
                        
                        # 限制范围
                        if amplified_sample > 32767:
                            amplified_sample = 32767
                        elif amplified_sample < -32768:
                            amplified_sample = -32768
                            
                        samples[i] = amplified_sample
                
                # 将 array 转换回 bytearray
                audio_buffer = bytearray(2 * len(samples))
                for i in range(len(samples)):
                    sample = samples[i]
                    audio_buffer[i*2] = sample & 0xFF
                    audio_buffer[i*2+1] = (sample >> 8) & 0xFF

            return audio_buffer

        finally:
            # 确保I2S被正确关闭
            if self.i2s:
                self.i2s.deinit()
                self.i2s = None
            print("麦克风I2S已释放")

    def save_audio_to_file(self, filename, audio_data):
        """
        将音频数据保存为WAV文件，用于测试
        
        Args:
            filename: 保存的文件名
            audio_data: 音频数据 (bytearray)
        """
        try:
            import ustruct as struct
        except ImportError:
            import struct
        
        num_channels = CHANNELS
        bits_per_sample = BIT_DEPTH
        sample_rate = SAMPLE_RATE
        data_size = len(audio_data)
        
        # WAV文件头
        header = struct.pack(
            '<4sI4s4sIHHIIHH4sI',
            b'RIFF', 36 + data_size, b'WAVE',
            b'fmt ', 16, 1, num_channels, sample_rate,
            sample_rate * num_channels * bits_per_sample // 8,
            num_channels * bits_per_sample // 8,
            bits_per_sample,
            b'data', data_size
        )
        
        try:
            with open(filename, 'wb') as f:
                f.write(header)
                f.write(audio_data)
            print(f"Audio successfully saved to: {filename}")
            return True
        except Exception as e:
            print(f"Failed to save WAV file: {e}")
            return False


if __name__ == "__main__":
    microphone = Microphone()
    microphone.record_audio(3, 50.0)


