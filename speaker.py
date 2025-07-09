from machine import I2S, Pin
import array
import time

# 默认I2S引脚定义
I2S_ID = 0
I2S_BCK_PIN = 15  # 根据接线图设置
I2S_WS_PIN = 16   # 根据接线图设置
I2S_SD_PIN = 7    # 根据接线图设置

# I2S参数
I2S_SAMPLE_RATE = 16000
I2S_BITS = 16
I2S_CHANNELS = 1
# 修改：将I2S缓冲区加倍，以更好地应对网络抖动或数据流不纯导致的延迟，减少噪音。
I2S_BUFFER_SIZE = 8192

class Speaker:
    """扬声器控制器，用于播放音频"""
    
    def __init__(self, bck_pin=I2S_BCK_PIN, ws_pin=I2S_WS_PIN, sd_pin=I2S_SD_PIN, i2s_id=I2S_ID):
        """
        初始化I2S扬声器
        
        参数:
            bck_pin (int): I2S位时钟引脚
            ws_pin (int): I2S字选择引脚
            sd_pin (int): I2S数据引脚
            i2s_id (int): I2S端口ID (0 或 1)
        """
        self.bck = Pin(bck_pin)
        self.ws = Pin(ws_pin)
        self.sd = Pin(sd_pin)
        self.i2s_id = i2s_id
        
        self.audio_out = None
        self.is_playing = False
        self.volume_factor = 0.5
        
        # 修改：在对象创建时立即配置I2S，并在此后保持开启状态
        try:
            self.init_i2s()
        except Exception as e:
            print(f"扬声器I2S初始化失败: {e}")
            self.audio_out = None

    def init_i2s(self):
        """初始化I2S总线为发送(TX)模式，如果尚未初始化。"""
        if self.audio_out is not None:
            return

        print("正在初始化扬声器I2S...")
        self.audio_out = I2S(
            self.i2s_id,
            sck=self.bck,
            ws=self.ws,
            sd=self.sd,
            mode=I2S.TX,
            bits=I2S_BITS,
            format=I2S.MONO,
            rate=I2S_SAMPLE_RATE,
            ibuf=I2S_BUFFER_SIZE,
        )
        print("扬声器I2S初始化完成，将保持活动状态。")

    def deinit_i2s(self):
        """明确地释放I2S总线资源。"""
        if self.audio_out:
            self.audio_out.deinit()
            self.audio_out = None
            self.is_playing = False
            print("扬声器I2S已释放")

    def stop(self):
        """停止当前音频流，但保持I2S资源开启以备下次使用。"""
        if self.is_playing:
            self.is_playing = False
            print("扬声器: 音频流停止，I2S保持活动。")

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
            # 修改：现在假定I2S在启动时已初始化，只需检查是否存在即可。
            if not self.audio_out:
                print("错误：扬声器I2S未初始化，无法播放。")
                return

            if not self.is_playing:
                self.is_playing = True
                print("扬声器: 开始播放音频流...")
                
            # 如果是双声道数据，先转换为单声道
            if is_stereo:
                audio_data = self.convert_stereo_to_mono(audio_data)
                
            # --- 优化点：直接写入，避免慢速的Python循环 ---
            # 仅在需要软件调整音量时才进入循环。
            # 默认情况下，音量因子为1.0，可以直接写入。
            if self.volume_factor == 1.0:
                # 直接将字节数据写入I2S缓冲区，这是最高效的方式
                self.audio_out.write(audio_data)
            else:
                # 如果需要调整音量，则进行处理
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
                del audio_samples
            
            # 移除：这个固定的延迟很可能是导致“吱吱声”（缓冲区欠载）的元凶
            # time.sleep_ms(10)

        except Exception as e:
            print(f"Error handling playback data: {e}")

    # 播放，设置is_stereo=True表示这是双声道数据
    def play_audio_data(self, audio_data, is_stereo=False):
        print("Playing back...")
        chunk_size = 1024
        for i in range(0, len(audio_data), chunk_size):
            chunk = audio_data[i:i+chunk_size]
            self.play_audio_chunk(chunk, is_stereo)
        self.stop() # 播放完后停止并释放资源
        print("Playback finished.")
