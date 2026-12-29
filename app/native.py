"""Studio 本地 C 接口。仅在工作进程中加载 DLL。"""
import ctypes as c
import os
from pathlib import Path
import json
import re

BASE=Path(__file__).resolve().parents[1]
ROOT=BASE/'runtime/cuda'
MODELS=BASE/'models/tts'
MODEL = 'qwen-talker-1.7b-base-Q8_0.gguf'
DECODER = 'qwen-tokenizer-12hz-Q8_0.gguf'
PRESETS=BASE/'voices'
LANGS = dict(中文=2055, 日语=2058, 英语=2050, 韩语=2064, 法语=2061, 德语=2053,
             西班牙语=2054, 俄语=2069, 意大利语=2070, 葡萄牙语=2071)
RATE = 24000

LOCAL = PRESETS/'local-prompts'
MODES = {'自动选择':'auto', '直接跨语言 ICL':'icl', '目标语适配 ICL':'adapt',
         '仅音色 · 跨语言':'embedding'}

def speaker(prompt):
    return json.loads(prompt.read_text('utf-8-sig'))['speaker_embedding']

def resolve_mode(prompt, language, choice):
    if choice not in MODES.values() or language not in LANGS:
        raise ValueError('未知的克隆模式或朗读语言')
    if not prompt:
        raise ValueError('请先选择音色预设')
    if choice!='auto':
        source_for(prompt,choice)
        return choice
    # Shared local voice bank records the original reference language.
    tag=prompt.with_suffix('.lang')
    if tag.is_file() and tag.read_text('utf8').strip() in LANGS and tag.read_text('utf8').strip()!=language:
        return 'adapt'
    return 'icl'

def source_for(prompt, mode):
    if mode in ('icl','adapt'):
        return prompt
    if mode!='embedding':
        raise ValueError('任务的克隆模式无效')
    path = PRESETS/'embeddings'/prompt.name
    if prompt.parent==LOCAL:
        path=next((p for p in (PRESETS/'embeddings').glob('*.json')
                   if json.loads(p.read_text('utf-8-sig'))==speaker(prompt)),None)
    if not path or not path.is_file():
        raise ValueError('缺少对应的说话人向量。请在 Studio 提取音色，或选择直接跨语言 ICL。')
    return path

def voices():
    result={}
    for path in (PRESETS/'refs').glob('*.json'):
        tag=path.with_suffix('.name')
        if tag.is_file():
            name=tag.read_text('utf8')
            if not path.with_suffix('.lang').is_file() or name in result:
                name='本地 · '+name
            result[name]=path
    return result

# 结构按本机 Studio 的 x64 C ABI 排列，保留原生对齐。
I, F, P, S = c.c_int32, c.c_float, c.c_void_p, c.c_char_p
class Params(c.Structure):
    _fields_ = [('max_audio_tokens',I),('temperature',F),('top_p',F),('top_k',I),
                ('threads',I),('progress',I),('timing',I),('penalty',F),('language',I),
                ('instruction',S),('speaker',S),('vocoder_left_context',F)]
class Stream(c.Structure):
    _fields_ = [('generation',Params),('chunk_sec',F),('left_context_sec',F),('collect_audio',I)]
class Result(c.Structure):
    _fields_ = [('audio',P),('length',I),('sample_rate',I),('success',I),('error',S),('total_ms',c.c_int64)]
class Chunk(c.Structure):
    _fields_ = [('samples',P),('n_samples',I),('sample_rate',I),
                ('start_sample',c.c_int64),('end_sample',c.c_int64),('start_frame',I),
                ('end_frame',I),('start_text_byte',I),('end_text_byte',I),
                ('text_alignment_kind',I),('confidence',F)]
CALL = c.CFUNCTYPE(I,c.POINTER(Chunk),P)

class Stopped(Exception):
    pass

class Suspect(Exception):
    pass

class Engine:
    def __init__(self, prompt, language, mode='icl'):
        import numpy as np
        self.np = np
        self.sampling = {}
        self.prompt = os.fsencode(prompt) if prompt else b''
        self.lang = LANGS[language]
        for path in (ROOT/'qwen3_tts.dll', MODELS/MODEL, MODELS/DECODER) + ((prompt,) if prompt else ()):
            if not path.is_file():
                raise FileNotFoundError(str(path))
        self.directory = os.add_dll_directory(str(ROOT))
        d = c.CDLL(str(ROOT/'qwen3_tts.dll'))
        def bind(name, output, *args):
            f = getattr(d, 'qwen3_tts_'+name)
            f.restype, f.argtypes = output, args
            return f
        self.free = bind('free',None,P)
        self.release = bind('free_result',None,Result)
        self.icl = bind('synthesize_with_icl_prompt_streaming',Result,P,S,S,Stream,CALL,P)
        self.embedding = bind('synthesize_with_speaker_embedding_streaming',Result,P,S,S,Stream,CALL,P)
        self.extract = bind('extract_icl_prompt',I,P,S,S,S) if mode=='adapt' else None
        api = {'adapt':'synthesize_with_icl_prompt_streaming',
               'embedding':'synthesize_with_speaker_embedding_streaming',
               'icl':'synthesize_with_icl_prompt_streaming'}[mode]
        self.speak = bind(api, Result,P,S,S,Stream,CALL,P)
        print('Voice API',api,'language_id',self.lang,flush=True)
        bind('set_backend_preference',I,I)(2)
        self.ctx = bind('init',P)()
        if not self.ctx:
            raise RuntimeError('原生库初始化失败')
        try:
            if not bind('load_models_with_name',I,P,S,S)(self.ctx,os.fsencode(MODELS),MODEL.encode()):
                err = bind('get_last_error',P,P)(self.ctx)
                detail = c.string_at(err).decode(errors='replace') if err else '请检查显存'
                if err:
                    bind('free_string',None,P)(err)
                raise RuntimeError('加载模型失败，'+detail)
            self.backend = bind('get_active_backend_name',S)().decode()
            if 'cuda' not in self.backend.lower():
                raise RuntimeError('未能启用 CUDA，当前后端为 '+self.backend)
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.ctx:
            self.free(self.ctx)
            self.ctx = None
            self.directory.close()

    def render(self, text, estimate, tick, stop, preview=None):
        np = self.np
        # 12.5 帧/秒。为真实语速留余量，异常超长交由上层重新分句。
        limit = min(3000, max(150, round((estimate*1.65+4)*12.5)))
        from quality import params as checked
        v=checked(self.sampling)
        params=Params(limit,v['temperature'],v['top_p'],v['top_k'],4,0,0,v['penalty'],self.lang,None,None,0.)
        self.last_edges=[]
        pieces, errors = [], []
        count = 0
        @CALL
        def audio(ptr, _):
            nonlocal count
            try:
                ch = ptr.contents
                if stop():
                    return 0
                if (not ch.samples or ch.n_samples < 1 or ch.sample_rate != RATE or
                    ch.start_sample != count or ch.end_sample != count+ch.n_samples):
                    raise RuntimeError('音频回调不连续或采样率异常')
                data = np.ctypeslib.as_array(c.cast(ch.samples,c.POINTER(F)),(ch.n_samples,))
                if not np.isfinite(data).all():
                    raise Suspect('音频数值异常')
                pieces.append(np.rint(np.clip(data,-1.,1.)*32767).astype('<i2').tobytes())
                if count:self.last_edges.append(count)
                count += ch.n_samples
                if preview:
                    preview(pieces[-1])
                tick(count/RATE)
                return 1
            except BaseException as exc:
                errors.append(exc)
                return 0
        result = self.speak(self.ctx,text.strip().encode(),self.prompt,Stream(params,1.5,2.,0),audio,None)
        try:
            if stop():
                raise Stopped()
            if errors:
                raise errors[0]
            if not result.success:
                detail = (result.error or b'').decode(errors='replace')
                if any(x in detail.lower() for x in ('too long','context length','max tokens','truncat')):
                    raise Suspect(detail)
                raise RuntimeError('原生合成失败 '+detail)
            if count >= (limit-1)*1920:
                raise Suspect('达到音频帧上限')
            if count < RATE*max(.20,estimate*.54):
                raise Suspect(f'音频明显短于预计时长（实际 {count/RATE:.2f}s，最低 {max(.20,estimate*.54):.2f}s）')
            pcm = b''.join(pieces)
            a = np.frombuffer(pcm,dtype='<i2')
            if np.max(a) < 24 or np.min(a) > -24:
                raise Suspect('没有有效语音')
            return pcm
        finally:
            self.release(result)

