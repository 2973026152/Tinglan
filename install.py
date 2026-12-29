"""安装可选下载项。仅使用固定上游和已知 SHA-256，支持同目录离线文件。"""
from pathlib import Path
import sys, urllib.request, hashlib, zipfile, shutil, os
base=Path(__file__).resolve().parent
cdn='https://developer.download.nvidia.com/compute/cuda/redist/'
hf='https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF/resolve/main/'
packages=[
(cdn+'cuda_cudart/windows-x86_64/cuda_cudart-windows-x86_64-13.3.29-archive.zip','1feb7dd266813ffe8dbc24e115183a5ac35a4795c8d34aca0df85ab616b64d9c',['cudart64_13.dll']),
(cdn+'libcublas/windows-x86_64/libcublas-windows-x86_64-13.5.1.27-archive.zip','c946e1c825e05895747a95ed4fee18030b08052c09783b9b7b19818fd2e31f58',['cublas64_13.dll','cublasLt64_13.dll']),
('https://files.pythonhosted.org/packages/d9/07/73b19acba7237928a8199c5526d9370b842bf51db457c4cbe835d7d2b9cd/imageio_ffmpeg-0.8.2-py3-none-win_amd64.whl','c5d528e1daa9c17c71d7a600c31e1a0983ca739a20dd014159b2b7431b0b1ea7',['ffmpeg-win-x86_64-v9.0.2.exe']),
(hf+'qwen-tokenizer-12hz-Q8_0.gguf','1883beeed99348fc35e23dd225e9082f93f6f8c109330a33d935baa8acdbfd94',[]),
(hf+'qwen-talker-1.7b-base-Q8_0.gguf','4b9a33a236908dd9435a42f7a396e38038329d053b704342a6413c08544c4fda',[])]
def valid(p,h):
 if not p.is_file():return False
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()==h
offline={'cublas64_13.dll': 'f1d500d0cd892f5b8c6b6cdbffd82d0c55d5f5427215668e7ceb55aeeccc1b63', 'cublasLt64_13.dll': 'b592cd016d7673e9cb97716a22b27c4010ee635377a3ba28f37070a9bdb76a68', 'cudart64_13.dll': 'b00ca6f53699120da815bf3e06e2e4285fae2f201235b883dcbb50eec51e2a2a', 'ffmpeg-win-x86_64-v9.0.2.exe': '3256173f3f8bffd7df12227c68adf68025edb1832273a9530688a7bb1ed8edec'}
def install(folder):
 cache=base/'cache/install'
 cache.mkdir(parents=True,exist_ok=True)
 for url,h,names in packages:
  name=url.rsplit('/',1)[1]
  print(name,flush=True)
  target=base/'models/tts'/name
  if not names and valid(target,h):continue
  if names and all(valid(folder/n,offline[n]) for n in names):
   for n in names:
    dst=base/('runtime/cuda' if n.endswith('.dll') else 'runtime/ffmpeg/imageio_ffmpeg/binaries')/n
    dst.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(folder/n,dst)
   continue
  file=folder/name
  temp=cache/name
  if not valid(file,h):
   file=temp
   if not valid(temp,h):
    with urllib.request.urlopen(url,timeout=90) as src,temp.open('wb') as dst:
     shutil.copyfileobj(src,dst,1024*1024)
    if not valid(temp,h):raise RuntimeError('SHA-256 mismatch: '+name)
  if not names:
   target.parent.mkdir(parents=True,exist_ok=True)
   if file==temp:os.replace(temp,target)
   else:shutil.copyfile(file,target)
   continue
  with zipfile.ZipFile(file) as z:
   for item in names:
    dest=base/('runtime/cuda' if item.endswith('.dll') else 'runtime/ffmpeg/imageio_ffmpeg/binaries')/item
    dest.parent.mkdir(parents=True,exist_ok=True)
    entry,=[x for x in z.namelist() if x.endswith('/'+item)]
    with z.open(entry) as src,dest.open('wb') as dst:shutil.copyfileobj(src,dst,1024*1024)
  if file==temp:temp.unlink()
if __name__=='__main__':install(Path(sys.argv[1]))

