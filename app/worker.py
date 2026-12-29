"""单进程串行生成。每个合成单元落盘后才推进断点。"""
import os
import sys
import time
import wave
import json
import msvcrt
import subprocess
import traceback
from pathlib import Path
import book as b
import quality
import retake
import checks

class ClipFailed(RuntimeError):
    """当前片段重试和安全拆分都未成功，保留断点等待复核。"""

def render_checked(engine,value,expected,tick,stop,stream,text,lo,hi,folder,path,guard,note):
    retry=''
    for attempt in range(2 if guard else 1):
        if stop():raise Stopped()
        if attempt:
            stream.mark(lo,hi,text)
            note(f'第 {lo+1} 字附近自动重试一次 · {retry[:35]}')
        start=time.perf_counter()
        first=[]
        def live(data):
            if not first:first.append(time.perf_counter()-start)
            stream.push(data)
        try:
            pcm=engine.render(value,expected,tick,stop,live)
            elapsed=time.perf_counter()-start
            print('render',lo,hi,'first',round(first[0],4),'seconds',round(elapsed,4),'frames',len(pcm)//2,flush=True)
            info=dict(edges=engine.last_edges,sampling=engine.sampling)
            if guard:
                issues=checks.inspect_pcm(pcm,expected)
                info['issues']=issues
                bad=next((label for label,at,hard in issues if hard),None)
                if bad:
                    saved=folder/'异常原声'
                    saved.mkdir(exist_ok=True)
                    b.write_pcm(saved/(path.stem+'_'+b.segment(0,1)['id']+'.wav'),[pcm],stop)
                    if attempt:
                        stream.rollback()
                        raise ClipFailed(f'第 {lo+1}–{hi} 字两次出现异常，{bad}')
                    raise Suspect(bad)
            if retry:info['recovered']=retry
            return pcm,info
        except Suspect as exc:
            if not guard or attempt:raise
            retry=str(exc)
            print('Retry',lo,hi,retry,flush=True)
            stream.rollback()

from monitor import Writer
from native import Engine, RATE, Stopped, Suspect, voices

def pause_only(text):
    return not b.spoken_text(text)


def gpu_free():
    try:
        return int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free',
            '--format=csv,noheader,nounits'],creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=5).splitlines()[0])
    except (OSError,subprocess.SubprocessError,ValueError,IndexError):
        return None

def generate(folder, job, index, note, stop, repair=None,override=None,trial=False,approved=None):
    text, lang = job['text'],job['lang']
    prompt = voices().get(job['voice'])
    # 旧任务始终沿用原来的完整 ICL，续跑时不会把两种模式拼到一起。
    mode = job.get('mode','icl')
    if not prompt or prompt.name != job['prompt']:
        raise ValueError('音色预设缺失，请恢复预设或新建任务。')
    source = b.source_for(prompt,mode)
    if b.fingerprint(source) != job.get('source_hash',job.get('icl')):
        raise ValueError('任务使用的音色文件已改变，请恢复原文件或新建任务。')
    pending = [p for i,p in enumerate(job['parts']) if i==index or (index<0 and not b.ready(folder,p))]
    if not pending:
        return
    if repair is not None:
        part=pending[0]
        if not b.ready(folder,part) or not any(lo<=repair<hi for lo,hi,_ in part.get('clips',[])):
            raise ValueError('该标记所在段尚未完成，请先续跑。')
    # 采用已经听过的 WAV 时只做完整性校验和拼接，不加载推理库。
    chosen=retake.checked(folder,job,part,repair,approved) if approved is not None else None
    free = None if chosen else gpu_free()
    if free is not None and free < 3700:
        raise RuntimeError(f'仅剩 {free} MiB 显存，请先关闭 Studio 或其他占用显存的应用，再继续。')
    note('正在写入选定的原速片段…' if chosen else '正在加载 1.7B Base Q8_0 与 Q8 解码器…')
    engine = None if chosen else Engine(source,lang,mode)
    guard=job.get('guard',True)
    failures=[]
    stream=Writer(folder)
    if engine:print('Active backend',engine.backend,'free MiB',free,flush=True)
    try:
        if engine and mode=='adapt':
            from language_ref import prepare
            prepare(engine,folder,job,source,note,stop)
        for part in pending:
            if stop():
                raise Stopped()
            i = job['parts'].index(part)
            redo = index>=0 and b.ready(folder,part)
            sampling=quality.params(chosen[1]['sampling'] if chosen else
                                    override if redo and override else job.get('sampling'))
            if engine:engine.sampling=sampling
            if trial:
                return retake.propose(folder,job,part,repair,engine,stream,note,stop)
            if redo and part.get('retry_sampling')!=sampling:
                part.pop('retry',None)
            # 重生成先写新版本，成功后才切换引用，停止时保留原段。
            if redo and repair is None and not part.get('retry'):
                part['retry_sampling']=engine.sampling.copy()
                part['retry'] = b.segment(0,1)['id']
                b.save(folder,job)
            if repair is not None:
                uid=b.segment(0,1)['id']
            else:
                uid=part['retry'] if redo else part['id']
            a,z = part['a'],part['b']
            total = b.estimate(text[a:z],lang)
            done = 0.
            clips = []
            meta={}
            print('Sampling',i+1,sampling,flush=True)
            def one(lo,hi,depth=0):
                nonlocal done
                if stop():
                    raise Stopped()
                original = text[lo:hi]
                value = b.spoken_text(original)
                expected = b.estimate(value,lang)
                key = f'{uid}_{lo}_{hi}'
                path = folder/'片段'/(key+'.wav')
                mid = job['splits'].get(key)
                # 旧版可能已把 $$$$一 从符号中间拆开。按完整原区间重新读短标题。
                if mid is not None and (not value or (value!=original.strip() and len(value)<5)):
                    mid=None
                if value!=original.strip():
                    print('Symbol cleanup',lo,hi,'spoken chars',len(value),flush=True)
                if mid is None:
                    stream.mark(lo,hi,text)
                    if b.frames(path):
                        stream.cached(path)
                    elif not value:
                        # 段间停顿由 gap 另加。沿用原字符区间和 WAV 缓存，确保试听和导出一致。
                        pcm = bytes(2*round(RATE*b.PAUSE_SECONDS))
                        b.write_pcm(path,[pcm],stop)
                        stream.push(pcm)
                        print('Punctuation pause',lo,hi,flush=True)
                    else:
                        def tick(seconds):
                            fraction = (done+min(seconds,expected*.97))/total
                            note(f'CUDA  ·  第 {i+1} 段  /  第 {len(clips)+1} 个语音片段  ·  已读 {seconds:.1f} 秒',
                                 i,min(.99,fraction))
                        tick(0)
                        try:
                            pcm,info=render_checked(engine,value,expected,tick,stop,stream,text,lo,hi,folder,path,guard,note)
                            meta[str(lo)]=info
                            path.with_suffix('.cuts').write_text(json.dumps(meta[str(lo)]),'utf8')
                            b.write_pcm(path,[pcm],stop)
                        except Suspect as exc:
                            stream.rollback()
                            if depth>=8 or len(value.strip())<5:
                                raise ClipFailed(f'第 {i+1} 段，原文第 {lo+1} 至 {hi} 字疑似截断，未完成。{exc}')
                            mid = lo+b.boundary(original,lang,expected/2,expected*.23,expected*.77)
                            if not text[lo:mid].strip() or not text[mid:hi].strip():
                                raise ClipFailed(f'第 {lo+1} 字附近无法继续拆分。{exc}')
                            print('Split',lo,mid,hi,str(exc),flush=True)
                            job['splits'][key] = mid
                            b.save(folder,job)
                    if mid is None:
                        if str(lo) not in meta and path.with_suffix('.cuts').is_file():
                            meta[str(lo)]=json.loads(path.with_suffix('.cuts').read_text('utf8'))
                        clips.append((lo,hi,path,b.frames(path)))
                        done += expected
                        return
                if not lo<mid<hi:
                    raise ValueError('断点记录无效')
                one(lo,mid,depth+1)
                one(mid,hi,depth+1)

            if repair is None:
                try:
                    for start,end in b.phrases(text,a,z,lang):
                        one(start,end)
                except ClipFailed as exc:
                    if not guard or index>=0:raise
                    part['failed']=str(exc)
                    failures.append(str(exc))
                    print('Deferred',i+1,str(exc),flush=True)
                    b.save(folder,job)
                    note(f'第 {i+1} 段未完成，保留断点，继续后续段落。')
                    continue
            else:
                # 只重读标记所落入的语音片段。其他片段直接从当前版 WAV 按采样点取回。
                with wave.open(str(folder/part['file']),'rb') as old:
                    offset=0
                    for start,end,count in part['clips']:
                        if offset:
                            offset+=round(b.gap(text,start)*RATE)
                        if start<=repair<end:
                            if chosen:
                                new_path,info=chosen
                                meta[str(start)]=info
                                clips.append((start,end,new_path,b.frames(new_path)))
                            else:one(start,end)
                        else:
                            old.setpos(offset)
                            data=old.readframes(count)
                            if len(data)!=count*2:
                                raise ValueError('分段录音不完整，请改用重生成该段。')
                            saved=folder/'片段'/f'{uid}_{start}_{end}.wav'
                            b.write_pcm(saved,[data],stop)
                            prior=part.get('clip_meta',{}).get(str(start),{})
                            info=dict(prior)
                            info.setdefault('sampling',job.get('sampling',quality.DEFAULT))
                            # 老档缺少逐块位置。采用候选后仍保留其他片段的接缝检查。
                            if 'edges' not in info:
                                info['edges']=([x-offset for x in part['edges'] if offset<x<offset+count]
                                               if 'edges' in part else list(range(36480,count,36480)))
                            meta[str(start)]=info
                            clips.append((start,end,saved,count))
                            done+=b.estimate(text[start:end],lang)
                        offset+=count
                    if offset!=part['frames']:
                        raise ValueError('分段时间索引不符，请改用重生成该段。')
            if not clips or clips[0][0]!=a or text[clips[-1][1]:z].strip() or any(
                    x[1]!=y[0] for x,y in zip(clips,clips[1:])):
                raise RuntimeError('原文范围不连续，已阻止导出')
            # 按实际采样数复核 4 分钟限制，超限时沿语句边界重新分配，音频无需重算。
            groups = [clips]
            while True:
                long = next((j for j,g in enumerate(groups) if sum(
                    c[3]+(round(b.gap(text,c[0])*RATE) if k else 0)
                    for k,c in enumerate(g))>240*RATE),None)
                if long is None:
                    break
                group = groups[long]
                if len(group)<2:
                    raise ValueError('音频超过单段上限')
                half = sum(c[3] for c in group)/2
                cut = min(range(1,len(group)),key=lambda j:abs(sum(c[3] for c in group[:j])-half))
                groups[long:long+1] = [group[:cut],group[cut:]]
            new = []
            for j,group in enumerate(groups):
                q = b.segment(group[0][0],groups[j+1][0][0] if j+1<len(groups) else z)
                if j==0:
                    q['id'] = uid
                q['file'] = f"分段_{q['a']+1:07d}_{q['id']}.wav"
                path = folder/q['file']
                b.join(path,[(lo,src) for lo,_,src,_ in group],text,stop)
                q['frames'] = b.frames(path)
                q['clips'] = [[lo,hi,n] for lo,hi,_,n in group]
                q['edges']=[]
                q['clip_meta']={}
                offset=0
                for lo,hi,_,count in group:
                    if offset:offset+=round(b.gap(text,lo)*RATE)
                    info=meta.get(str(lo),dict(sampling=sampling))
                    q['clip_meta'][str(lo)]=info
                    q['edges'].extend(offset+n for n in info.get('edges',[]) if 0<n<count)
                    offset+=count
                new.append(q)
            if stop():raise Stopped()
            job['parts'][i:i+1] = new
            job['revision'] += 1
            b.save(folder,job)
            note(f'已保存第 {i+1} 段',i,1.)
        if failures:
            checks.report(folder,job,stop,note)
            raise ClipFailed(f'还有 {len(failures)} 段未完成，未合并缺段音频。可点续跑。'+failures[0])
    finally:
        stream.close()
        if engine:engine.close()

def run(folder,action,index,step,stop,note,opts=None):
    job = b.read(folder)
    opts=opts or {}
    flags=quality.effects(opts.get('effects',job.get('effects')))
    if action not in ('trial','accept','scan') and flags!=job.get('effects'):
        job['effects']=flags
        b.save(folder,job)
    if action=='scan':
        checks.report(folder,job,stop,note,force=True)
        return folder/'复听清单.json'
    if action in ('run','redo','fix','accept','export'):
        job['guard']=bool(opts.get('guard',job.get('guard',True)))
        job['compact']=bool(opts.get('compact',job.get('compact',False)))
        job['speed_step']=step
        b.save(folder,job)
    repair=None
    if action in ('fix','trial','accept'):
        repair=index
        index=next((i for i,p in enumerate(job['parts']) if p['a']<=repair<p['b']),len(job['parts']))
    if not 16<=step<=24 or index>=len(job['parts']):
        raise ValueError('参数超出范围')
    if action=='trial':
        return generate(folder,job,index,note,stop,repair,opts['sampling'],trial=True)
    if action in ('run','redo','fix','accept'):
        generate(folder,job,index,note,stop,repair,opts.get('sampling'),approved=opts['token'] if action=='accept' else None)
        if action=='accept' and flags!=job.get('effects'):
            job['effects']=flags
            b.save(folder,job)
    if stop():
        raise Stopped()
    if action in ('run','redo','fix','accept','export') and job.get('guard'):
        note('整理全篇复听清单…')
        checks.report(folder,job,stop,note)
    if action=='listen' and index>=0:
        if not b.ready(folder,job['parts'][index]):
            raise ValueError('请先生成所选段落')
        src = folder/job['parts'][index]['file']
    else:
        if not all(b.ready(folder,p) for p in job['parts']):
            if action in ('redo','fix','accept'):
                return None
            raise ValueError('尚有未完成的段落，请先继续生成。')
        src = folder/b.ORIGINAL
        if job['merged']!=job['revision'] or b.frames(src)!=job.get('frames'):
            note('正在按原文顺序拼接原速 WAV…')
            b.join(src,[(p['a'],folder/p['file']) for p in job['parts']],job['text'],stop)
            job['merged'] = job['revision']
            job['frames'] = b.frames(src)
            b.save(folder,job)
    if action!='listen' and (any(flags.values()) or job.get('compact')):
        note('正在使用 CPU 处理副本，保留原速 WAV…')
        t=time.perf_counter()
        target=quality.process(src,step,flags,quality.edges(job,b.gap),stop,job if job.get('compact') else None)
        print('CPU post seconds',round(time.perf_counter()-t,4),flush=True)
        return target
    if step!=20:
        note(f'正在保音高变速  ·  {step/20:.2f} 倍')
    return b.adjusted(src,step,stop)

def main():
    folder,action,index,step = sys.argv[1:5]
    opts=json.loads(sys.argv[5]) if len(sys.argv)>5 else {}
    folder = b.safe_dir(Path(folder))
    def note(msg,i=-1,f=0,state='busy',file=''):
        obj = dict(msg=msg,index=i,frac=f,state=state,file=file)
        tmp = folder/'status.tmp'
        tmp.write_text(json.dumps(obj),encoding='utf8')
        for attempt in range(5):
            try:
                tmp.replace(folder/'status.json')
                break
            except PermissionError:
                if attempt==4:
                    raise
                time.sleep(.05)
    def stop():
        return (folder/'stop.flag').exists()
    with (b.HOME/'engine.lock').open('a+b') as lock:
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            print('Another task is running',flush=True)
            sys.exit(23)
        try:
            path = run(folder,action,int(index),int(step),stop,note,opts)
            note('完成  ·  '+(path.name if path else '所选段已更新'),state='ok',file=str(path or ''))
        except Stopped:
            note('已停止，已完成的语音片段已保存。',state='stopped')
        except BaseException as exc:
            traceback.print_exc()
            note(str(exc),state='error')
            sys.exit(1)

if __name__=='__main__':
    main()

