"""按目标语生成一次本地 ICL 参考。只在显式选择适配模式时运行。"""
import json
import os
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import book as b
from native import LOCAL, RATE, Stopped, speaker

LINES={
    '中文':'清晨，阳光透过窗帘照进屋里。我打开窗户，听见远处传来一阵清脆的鸟鸣。',
    '日语':'朝の光がカーテンの隙間から差し込んできた。窓を開けると、遠くから小鳥の声が聞こえた。',
    '英语':'The morning sun came through the curtains. I opened the window and heard birds singing in the distance.',
    '韩语':'아침 햇살이 커튼 사이로 들어왔어요. 창문을 열자 멀리서 새들이 지저귀는 소리가 들렸어요.',
    '法语':"Le soleil du matin passait à travers les rideaux. J’ai ouvert la fenêtre et entendu les oiseaux chanter au loin.",
    '德语':'Die Morgensonne schien durch die Vorhänge. Ich öffnete das Fenster und hörte in der Ferne die Vögel singen.',
    '西班牙语':'La luz de la mañana entraba por las cortinas. Abrí la ventana y escuché a los pájaros cantar a lo lejos.',
    '俄语':'Утреннее солнце светило сквозь шторы. Я открыла окно и услышала, как вдали поют птицы.',
    '意大利语':'Il sole del mattino filtrava dalle tende. Ho aperto la finestra e ho sentito gli uccelli cantare in lontananza.',
    '葡萄牙语':'A luz da manhã entrava pelas cortinas. Abri a janela e ouvi os pássaros cantando ao longe.',
}

def prepare(engine,folder,job,source,note,stop):
    lang=job['lang']
    line=LINES[lang]
    saved=folder/'目标语参考.json'
    vector=speaker(source)
    if len(vector)!=2048:
        raise ValueError('预设与当前 1.7B 模型的音色维度不符。')
    # Reuse the validated target-language reference already prepared by multi-role.
    if not job.get('adapt_hash'):
        from native import MODEL, DECODER
        key=hashlib.sha256((b.fingerprint(source)+lang+line+MODEL+DECODER).encode()).hexdigest()
        shared=b.HOME/'cache/adapt'/key
        try:
            meta=json.loads((shared/'task.json').read_text('utf8'))
            ref=shared/'目标语参考.json'
            wav_ref=shared/'目标语参考.wav'
            digest=b.fingerprint(ref)
            data=json.loads(ref.read_text('utf-8-sig'))
            if (meta.get('lang')==lang and meta.get('adapt_hash')==digest and
                data.get('speaker_embedding')==vector and data.get('reference_token_ids') and
                data.get('reference_codes',{}).get('codes') and wav_ref.is_file()):
                saved.write_bytes(ref.read_bytes())
                (folder/'目标语参考.wav').write_bytes(wav_ref.read_bytes())
                job['adapt_hash']=digest
                b.save(folder,job)
                note(f'已复用{lang}参考缓存')
        except (OSError,ValueError,KeyError):
            pass
    # DLL 的文件接口要求纯英文路径，用户任务目录可以含中文。
    LOCAL.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix='prepare-',dir=LOCAL) as tmp:
        tmp=Path(tmp)
        wav=tmp/'line.wav'
        prompt=tmp/'prompt.json'
        if job.get('adapt_hash'):
            if not saved.is_file() or b.fingerprint(saved)!=job['adapt_hash']:
                raise ValueError('原任务目标语参考缺失或已变更。请恢复文件或新建任务。')
            prompt.write_bytes(saved.read_bytes())
        else:
            if stop():
                raise Stopped()
            note(f'正在准备{lang}参考短句，不会写入正文…')
            emb=tmp/'speaker.json'
            emb.write_text(json.dumps(vector),'utf8')
            engine.speak=engine.embedding
            engine.prompt=os.fsencode(emb)
            # 估算只用于参考短句的保护阈值，兼顾语言差异。
            pcm=engine.render(line,min(9,b.estimate(line,lang)),lambda _:None,stop)
            if stop():
                raise Stopped()
            b.write_pcm(wav,[pcm],stop)
            note(f'正在提取{lang}参考的语音编码…')
            if not engine.extract(engine.ctx,os.fsencode(wav),line.encode(),os.fsencode(prompt)):
                raise RuntimeError('原生库未能提取目标语 ICL，请检查模型组件。')
            data=json.loads(prompt.read_text('utf-8-sig'))
            if not data.get('reference_token_ids') or not data.get('reference_codes',{}).get('codes'):
                raise ValueError('目标语参考不完整，已停止。')
            data['speaker_embedding']=vector
            prompt.write_text(json.dumps(data,ensure_ascii=False),'utf8')
            if stop():
                raise Stopped()
            b.write_pcm(folder/'目标语参考.wav',[pcm],stop)
            saved.write_bytes(prompt.read_bytes())
            job['adapt_hash']=b.fingerprint(saved)
            b.save(folder,job)
        digest=job['adapt_hash']
        cached=LOCAL/f'icl-{digest}.json'
        if not cached.exists() or b.fingerprint(cached)!=digest:
            prompt.replace(cached)
        engine.prompt=os.fsencode(cached)
        engine.speak=engine.icl
        print('ICL reference prepared for',lang,'body API: synthesize_with_icl_prompt_streaming',flush=True)

