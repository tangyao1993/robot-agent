"""
简化的麦克风模块
专注于基本的音频录制功能
"""

from machine import I2S, Pin
import time
import array

# 麦克风配置
I2S_ID = 1
I2S_WS_PIN = 4
I2S_SCK_PIN = 5
I2S_SD_PIN = 6
SAMPLE_RATE = 16000
BIT_DEPTH = 16
BUFFER_SIZE = 2048

class Microphone:
    """简化的麦克风控制器"""
    
    def __init__(self, ws_pin=I2S_WS_PIN, sck_pin=I2S_SCK_PIN, sd_pin=I2S_SD_PIN):
        """初始化麦克风"""
        self.ws_pin = Pin(ws_pin)
        self.sck_pin = Pin(sck_pin)
        self.sd_pin = Pin(sd_pin)
        self.i2s = None
        
        # 初始化I2S
        self.init_i2s()
    
    def init_i2s(self):
        """初始化I2S总线"""
        if self.i2s is not None:
            return
        
        try:
            self.i2s = I2S(
                I2S_ID,
                sck=self.sck_pin,
                ws=self.ws_pin,
                sd=self.sd_pin,
                mode=I2S.RX,
                bits=BIT_DEPTH,
                format=I2S.MONO,
                rate=SAMPLE_RATE,
                ibuf=BUFFER_SIZE * 4,
            )
            print("麦克风I2S初始化成功")
        except Exception as e:
            print(f"麦克风I2S初始化失败: {e}")
            self.i2s = None
    
    def continuous_stream(self, amplification_factor=1.0):
        """持续音频流生成器"""
        if self.i2s is None:
            print("麦克风未初始化")
            return
        
        print(f"开始音频流，放大系数: {amplification_factor}")
        
        try:
            while True:
                # 读取音频数据
                audio_chunk = bytearray(BUFFER_SIZE)
                mv = memoryview(audio_chunk)
                num_read = self.i2s.readinto(mv)
                
                if num_read > 0:
                    chunk_data = mv[:num_read]
                    
                    # 应用放大
                    if amplification_factor > 1.0:
                        chunk_data = self._amplify_audio(chunk_data, amplification_factor)
                    
                    yield chunk_data
                    
        except Exception as e:
            print(f"音频流错误: {e}")
    
    def _amplify_audio(self, audio_data, factor):
        """放大音频数据"""
        amplified = bytearray(len(audio_data))
        
        for i in range(0, len(audio_data), 2):
            if i + 1 < len(audio_data):
                # 读取16位样本
                value = audio_data[i] | (audio_data[i+1] << 8)
                if value >= 0x8000:
                    value -= 0x10000
                
                # 放大
                value = int(value * factor)
                
                # 限制范围
                value = max(-32768, min(32767, value))
                
                # 写回
                if value < 0:
                    value += 0x10000
                
                amplified[i] = value & 0xFF
                amplified[i+1] = (value >> 8) & 0xFF
        
        return amplified
    
    def record_audio(self, duration_seconds, amplification_factor=1.0):
        """录制指定时长的音频"""
        if self.i2s is None:
            print("麦克风未初始化")
            return bytearray()
        
        total_samples = duration_seconds * SAMPLE_RATE
        total_bytes = total_samples * 2
        audio_buffer = bytearray(total_bytes)
        mv = memoryview(audio_buffer)
        
        print(f"开始录制 {duration_seconds} 秒音频...")
        
        try:
            bytes_read = 0
            while bytes_read < total_bytes:
                read_size = min(BUFFER_SIZE, total_bytes - bytes_read)
                num_read = self.i2s.readinto(mv[bytes_read:bytes_read + read_size])
                
                if num_read > 0:
                    bytes_read += num_read
            
            # 应用放大
            if amplification_factor > 1.0:
                audio_buffer = self._amplify_audio(audio_buffer, amplification_factor)
            
            print("录制完成")
            return audio_buffer
            
        except Exception as e:
            print(f"录制错误: {e}")
            return bytearray()
    
    def stop(self):
        """停止麦克风"""
        if self.i2s:
            try:
                self.i2s.deinit()
                self.i2s = None
                print("麦克风已停止")
            except:
                pass
    
    def __del__(self):
        """析构时清理"""
        self.stop()

