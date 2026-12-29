"""试听专用。worker 只追加 PCM，播放速度和设备状态不会阻塞原生推理。"""
import ctypes as c
import time
import subprocess
import threading
import collections
import wave
import book as b
from native import RATE

# .pcm 只在当前会话中使用。索引记录每个语音片段在原稿和试听轨上的位置。
class Writer:
    def __init__(self,folder):
        self.out = self.index = None
        self.cut = 0
        try:
            self.out=(folder/'试听.pcm').open('wb',buffering=0)
            self.index=(folder/'试听.idx').open('wb',buffering=0)
        except OSError:
            self.close()

    def close(self):
        for f in (self.out,self.index):
            if f:
                f.close()
        self.out=self.index=None

    def mark(self,lo,hi,text):
        if not self.out:
            return
        try:
            self.cut=self.out.tell()
            if self.cut:
                self.out.write(bytes(2*round(b.gap(text,lo)*RATE)))
            self.index.write(f'{self.out.tell()//2} {lo} {hi}\n'.encode())
        except OSError:
            self.close()

    def push(self,pcm):
        if self.out:
            try:
                self.out.write(pcm)
            except OSError:
                self.close()

    def rollback(self):
        if self.out:
            try:
                self.out.seek(self.cut)
                self.out.truncate()
                self.index.write(f'{self.cut//2} -1 -1\n'.encode())
            except OSError:
                self.close()

    def cached(self,path):
        if self.out:
            try:
                with wave.open(str(path),'rb') as f:
                    while block:=f.readframes(32768):
                        self.push(block)
            except (OSError,EOFError,wave.Error):
                self.close()


class Header(c.Structure):
    _fields_=[('data',c.c_void_p),('size',c.c_uint32),('recorded',c.c_uint32),
              ('user',c.c_size_t),('flags',c.c_uint32),('loops',c.c_uint32),
              ('next',c.c_void_p),('reserved',c.c_size_t)]

class Device:
    """用 Windows waveOut 排队，保留缓冲区直到 WHDR_DONE。"""
    def __init__(self):
        self.mm=c.WinDLL('winmm')
        self.h=c.c_void_p()
        self.q=collections.deque()
        import struct
        fmt=c.create_string_buffer(struct.pack('<HHIIHHH',1,1,RATE,2*RATE,2,16,0))
        self.check(self.mm.waveOutOpen(c.byref(self.h),-1,fmt,0,0,0))

    @staticmethod
    def check(rc):
        if rc:
            raise OSError(f'播放设备错误 {rc}，请检查默认音频设备')

    def send(self,data,end):
        buf=c.create_string_buffer(data)
        hdr=Header(c.addressof(buf),len(data))
        self.check(self.mm.waveOutPrepareHeader(self.h,c.byref(hdr),c.sizeof(hdr)))
        self.q.append((hdr,buf,end))
        self.check(self.mm.waveOutWrite(self.h,c.byref(hdr),c.sizeof(hdr)))

    def release(self):
        while self.q and self.q[0][0].flags & 1:
            hdr,buf,end=self.q[0]
            self.check(self.mm.waveOutUnprepareHeader(self.h,c.byref(hdr),c.sizeof(hdr)))
            self.q.popleft()
            yield end

    def close(self):
        self.mm.waveOutReset(self.h)
        for hdr,buf,_ in self.q:
            self.mm.waveOutUnprepareHeader(self.h,c.byref(hdr),c.sizeof(hdr))
        self.mm.waveOutClose(self.h)

class Player:
    def __init__(self,path,live=False):
        self.path=path
        self.live=live
        self.done=not live
        self.pos=0
        self.error=''
        self.thread=None
        self.cancel=threading.Event()
        self.speed=1.
        self.ended=False
        self.played=0
        self.offset=0
        if not live:
            with wave.open(str(path),'rb') as f:
                self.total=f.getnframes()
                if f.getparams()[:3]!=(1,2,RATE):
                    raise ValueError('试听需要 24 kHz 单声道 PCM')
            # 用 wave 解码 WAV 头，保留原始样本偏移。
            with path.open('rb') as src:
                with wave.open(src,'rb') as f:
                    f.readframes(1)
                    self.offset=src.tell()-2

    @property
    def length(self):
        if not self.live:
            return self.total
        try:
            return self.path.stat().st_size//2
        except OSError:
            return 0

    @property
    def running(self):
        return bool(self.thread and self.thread.is_alive() and not self.cancel.is_set())

    def pause(self):
        self.cancel.set()
        if self.thread:
            self.thread.join(timeout=.4)

    def play(self,at=None,speed=None):
        self.pause()
        if at is not None:
            self.pos=max(0,min(int(at),self.length))
        if self.done and self.pos>=self.length:
            self.pos=0
        self.error=''
        self.ended=False
        self.speed=speed or self.speed
        self.cancel=threading.Event()
        self.thread=threading.Thread(target=self._run,args=(self.cancel,self.pos,self.speed),daemon=True)
        self.thread.start()

    def _run(self,stop,start,speed):
        device=ff=None
        try:
            while self.length<=start and not self.done:
                if stop.wait(.04):
                    return
            if stop.is_set() or self.length<=start:
                return
            device=Device()
            # 非原速时采用连续的 atempo 管线，让滤镜跨越模型回调边界。
            if speed!=1:
                exe=next((b.HOME/'runtime/ffmpeg'/'imageio_ffmpeg'/'binaries').glob('ffmpeg*.exe'))
                ff=subprocess.Popen([str(exe),'-nostdin','-loglevel','error','-probesize','32',
                      '-analyzeduration','0','-f','s16le','-ar',str(RATE),'-ac','1','-i','pipe:0',
                      '-af',f'atempo={speed:.2f}','-flush_packets','1','-f','s16le','pipe:1'],
                      stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                      creationflags=subprocess.CREATE_NO_WINDOW)
            def blocks():
                with self.path.open('rb',buffering=0) as src:
                    src.seek(self.offset+2*start)
                    while not stop.is_set():
                        finished=self.done
                        data=src.read(3840)
                        if data:
                            yield data
                        elif finished:
                            break
                        else:
                            stop.wait(.025)
            def pump():
                try:
                    with ff.stdin as dest:
                        for block in blocks():
                            dest.write(block)
                        dest.flush()
                except (OSError,ValueError):
                    pass
            if ff:
                feeder=threading.Thread(target=pump,daemon=True)
                feeder.start()
                stream=iter(lambda:ff.stdout.read(3840),b'')
            else:
                stream=blocks()
            n=0
            def drain(maximum):
                while len(device.q)>maximum and not stop.is_set():
                    for end in device.release():
                        if not stop.is_set():
                            self.pos=min(self.length,end)
                            self.played+=1
                    if len(device.q)>maximum:
                        stop.wait(.008)
            for data in stream:
                if stop.is_set():
                    return
                drain(4)
                if stop.is_set():
                    return
                n+=len(data)//2
                device.send(data,start+round(n*speed))
            drain(0)
            if not stop.is_set():
                if ff and ff.wait(timeout=2):
                    raise OSError('实时变速失败，请切换到原速')
                self.pos=self.length
                self.ended=True
        except Exception as e:
            if not stop.is_set():
                self.error=str(e) or '无法启动试听'
        finally:
            if device:
                device.close()
            if ff:
                if ff.poll() is None:
                    ff.terminate()
                ff.wait(timeout=2)
                ff.stdout.close()

