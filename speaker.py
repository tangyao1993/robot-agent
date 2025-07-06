from machine import I2S, Pin
import array
import time

class Speaker:
    def __init__(self, sck_pin, ws_pin, sd_pin, dout_pin, amp_pin_no=None):
        self.sck = Pin(sck_pin)
        self.ws = Pin(ws_pin)
        self.sd = Pin(sd_pin)
        self.dout = Pin(dout_pin)
        self.volume_factor = 1.0  # 默认音量因子
        
        # 对于某些定制固件，I2S ID可能是固定的，我们只需提供引脚
        # 并且 I2S ID 直接用整数 0 表示
        self.audio_out = I2S(
            0,  # 直接使用整数 0
            sck=self.sck,
            ws=self.ws,
            sd=self.sd,
            mode=I2S.TX,
            bits=16,
            format=I2S.MONO,
            rate=16000,
            ibuf=2048
        )
        
        if amp_pin_no is not None:
            print(f"[SPEAKER INIT] Sample Rate: 16000 Hz, Buffer: 2048 bytes")

    def set_volume(self, level):
        """
        设置音量。

        Args:
            level (int): 音量级别，0 到 100。
        """
        if 0 <= level <= 100:
            # 将0-100的级别映射到音量因子，例如0-2.0
            self.volume_factor = (level / 100) * 2.0 
            print(f"音量因子设置为: {self.volume_factor}")
        else:
            print("错误: 音量级别必须在0和100之间。")

    def convert_stereo_to_mono(self, audio_data):
        """将双声道数据转换为单声道数据"""
        print("The process of converting dual-channel data to single-channel is underway...")
        mono_data = bytearray(len(audio_data) // 2)
        
        # 循环处理双声道数据，每次读取4个字节（左右声道各2字节）
        for i in range(0, len(audio_data), 4):
            if i + 3 < len(audio_data):
                # 获取左声道样本 (第一个声道)
                left = audio_data[i] | (audio_data[i+1] << 8)
                if left >= 0x8000:
                    left -= 0x10000
                
                # 获取右声道样本 (第二个声道)
                right = audio_data[i+2] | (audio_data[i+3] << 8)
                if right >= 0x8000:
                    right -= 0x10000
                
                # 混合为单声道 (简单平均)
                mono = (left + right) // 2
                
                # 转回无符号表示
                if mono < 0:
                    mono += 0x10000
                
                # 写入单声道数据
                idx = i // 2
                mono_data[idx] = mono & 0xFF
                mono_data[idx+1] = (mono >> 8) & 0xFF
                
        return mono_data

    def play_audio_chunk(self, audio_data, is_stereo=False):
        try:
            # 如果是双声道数据，先转换为单声道
            if is_stereo:
                audio_data = self.convert_stereo_to_mono(audio_data)
                
            audio_samples = array.array('h')
            for i in range(0, len(audio_data), 2):
                if i + 1 < len(audio_data):
                    value = audio_data[i] | (audio_data[i+1] << 8)
                    if value >= 0x8000:
                        value -= 0x10000
                    value = int(value * self.volume_factor)
                    # 限制在16位范围内
                    value = max(-32768, min(32767, value))
                    audio_samples.append(value)
            if len(audio_samples) > 0:
                self.audio_out.write(audio_samples)
                # 短暂暂停，让芯片有时间处理
                time.sleep_ms(10)
            del audio_samples
        except Exception as e:
            print(f"Error handling playback data: {e}")

    # 播放，设置is_stereo=True表示这是双声道数据
    def play_audio_data(self, audio_data, is_stereo=False):
        print("Playing back...")
        chunk_size = 1024
        for i in range(0, len(audio_data), chunk_size):
            chunk = audio_data[i:i+chunk_size]
            self.play_audio_chunk(chunk, is_stereo)
        print("Playback finished.")
