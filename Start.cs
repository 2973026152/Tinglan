using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
class Start {
 [STAThread] static void Main(string[] args){
  string root=AppDomain.CurrentDomain.BaseDirectory;
  try{
   var missing="";
   foreach(string f in new[]{"runtime/python/python.exe","runtime/cuda/qwen3_tts.dll","runtime/ffmpeg/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe"})
    if(!File.Exists(Path.Combine(root,f))){missing+="\n02 运行库";break;}
   foreach(string f in new[]{"qwen-talker-1.7b-base-Q8_0.gguf","qwen-tokenizer-12hz-Q8_0.gguf"})
    if(!File.Exists(Path.Combine(root,"models/tts",f))){missing+="\n03 语音模型";break;}
   if(missing!=""){MessageBox.Show("请将以下组件解压至核心包的同一上级目录，合并 Tinglan 文件夹。"+missing,"听澜 · 组件未就绪");return;}
   foreach(string d in new[]{"作品","多角色作品","voices/refs","voices/local-prompts","voices/assets","cache/adapt","cache/temp","config","app/头像"})
    Directory.CreateDirectory(Path.Combine(root,d));
   var info=new ProcessStartInfo(Path.Combine(root,"app","Tinglan.UI.exe"),args.Length==1&&args[0]=="--check"?"--check":"");
   info.WorkingDirectory=Path.Combine(root,"app");info.UseShellExecute=false;
   info.EnvironmentVariables["TMP"]=info.EnvironmentVariables["TEMP"]=Path.Combine(root,"cache","temp");
   using(var child=Process.Start(info)){if(info.Arguments.Length>0)child.WaitForExit();}
  }catch(Exception e){MessageBox.Show(e.Message,"听澜");}
 }
}
