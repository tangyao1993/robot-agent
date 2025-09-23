"""
简化的扬声器控制器
专注于基本的音频播放功能
"""

from machine import I2S, Pin
import time
import asyncio

# I2S引脚定义
I2S_ID = 0
I2S_BCK_PIN = 15
I2S_WS_PIN = 16
I2S_SD_PIN = 7

# 音频参数
I2S_SAMPLE_RATE = 16000
I2S_BITS = 16
I2S_CHANNELS = 1
I2S_BUFFER_SIZE = 4096

class Speaker:
    """简化的扬声器控制器"""
    
    def __init__(self, bck_pin=I2S_BCK_PIN, ws_pin=I2S_WS_PIN, sd_pin=I2S_SD_PIN):
        """初始化扬声器"""
        self.bck = Pin(bck_pin)
        self.ws = Pin(ws_pin)
        self.sd = Pin(sd_pin)
        self.i2s_id = I2S_ID
        
        self.audio_out = None
        self.volume_factor = 0.8  # 适当提高音量
        
        try:
            self.init_i2s()
        except Exception as e:
            print(f"扬声器I2S初始化失败: {e}")
            self.audio_out = None
    
    def init_i2s(self):
        """初始化I2S总线"""
        if self.audio_out is not None:
            return
            
        try:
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
            print("I2S扬声器初始化成功")
        except Exception as e:
            print(f"I2S初始化错误: {e}")
            self.audio_out = None
    
    def set_volume(self, factor):
        """设置音量 (0.0 - 1.0)"""
        self.volume_factor = max(0.0, min(1.0, factor))
        print(f"音量设置为: {self.volume_factor}")
    
    async def play_audio(self, audio_data):
        """播放音频数据"""
        if not audio_data or self.audio_out is None:
            print("无音频数据或扬声器未初始化")
            return
        
        try:
            print(f"开始播放音频，长度: {len(audio_data)} 字节")
            
            # 应用音量调节
            if self.volume_factor != 1.0:
                # 将字节数据转换为整数数组，应用音量，再转换回字节
                import array
                try:
                    audio_array = array.array('h', audio_data)
                    for i in range(len(audio_array)):
                        audio_array[i] = int(audio_array[i] * self.volume_factor)
                    # MicroPython中使用bytes()而不是tobytes()
                    audio_data = bytes(audio_array)
                except Exception as e:
                    print(f"音量调节失败: {e}")
            
            # 直接写入音频数据
            self.audio_out.write(audio_data)
            
            # 等待播放完成
            await asyncio.sleep_ms(100)  # 简单延迟
            
            print("音频播放完成")
            
        except Exception as e:
            print(f"音频播放错误: {e}")
    
    def play_audio_chunk(self, chunk, is_stereo=False):
        """播放音频块（同步方式）"""
        if not chunk or self.audio_out is None:
            return
        
        try:
            self.audio_out.write(chunk)
        except Exception as e:
            print(f"音频块播放错误: {e}")
    
    def stop(self):
        """停止播放"""
        if self.audio_out:
            try:
                self.audio_out.deinit()
                self.audio_out = None
                print("扬声器已停止")
            except:
                pass
    
    def __del__(self):
        """析构时清理资源"""
        self.stop()

