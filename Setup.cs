using System;
using System.Windows.Forms;
using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.Reflection;
using System.Threading.Tasks;
using System.Text;
class Setup {
 [STAThread] static void Main(string[] args){
  Application.EnableVisualStyles();
  if(args.Length==2 && args[0]=="--test-install"){
   try{Install(args[1],Console.WriteLine);}catch(Exception e){File.WriteAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"setup-error.log"),e.Message);Environment.ExitCode=1;}return;
  }
  if(MessageBox.Show("在所选位置新建 Tinglan 文件夹。请使用可写英文路径，预留 6 GB。\n优先使用安装包旁的模型和依赖，缺失时将从 NVIDIA、PyPI、Hugging Face 下载约 2.8 GB。\n请先阅读随附说明及 NVIDIA CUDA 许可 https://docs.nvidia.com/cuda/eula/ 。同意相关条款并继续？","听澜 4.5 安装",MessageBoxButtons.YesNo)!=DialogResult.Yes)return;
  using(var dlg=new FolderBrowserDialog()){
   dlg.Description="选择安装位置的上级文件夹（英文路径）";
   if(dlg.ShowDialog()!=DialogResult.OK)return;
   string dir=Path.Combine(dlg.SelectedPath,"Tinglan");
   var f=new Form{Text="听澜 4.5 安装",Width=540,Height=150,StartPosition=FormStartPosition.CenterScreen,ControlBox=false,ShowIcon=false};
   var label=new Label{Dock=DockStyle.Fill,TextAlign=System.Drawing.ContentAlignment.MiddleCenter,Text="正在解压…"};
   f.Controls.Add(label);
   f.Shown+=async delegate{
    try{await Task.Run(()=>Install(dir,s=>f.BeginInvoke(new Action(()=>label.Text="正在安装，请保持网络连接\n"+s))));
     MessageBox.Show("安装完成。双击 Tinglan.exe 启动。"); Process.Start("explorer.exe","\""+dir+"\"");}
    catch(Exception e){MessageBox.Show(e.Message+"\n如下载中断，请重新选择相同位置继续。");}
    finally{f.Close();}
   };Application.Run(f);
  }
 }
 static void Install(string dir,Action<string> report){
  dir=Path.GetFullPath(dir);
  foreach(char c in dir)if(c>127)throw new Exception("请选择英文安装目录。");
  string flag=Path.Combine(dir,".installing");
  if(Directory.Exists(dir)&&!File.Exists(flag))throw new Exception("此处已存在 Tinglan，请选其他位置。");
  Directory.CreateDirectory(dir);
  File.WriteAllText(flag,"4.5");
  using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("payload"))
  using(var zip=new ZipArchive(stream,ZipArchiveMode.Read)){
   foreach(var e in zip.Entries){
    string file=Path.GetFullPath(Path.Combine(dir,e.FullName));
    if(!file.StartsWith(dir+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new Exception("安装路径无效");
    Directory.CreateDirectory(Path.GetDirectoryName(file));
    using(var input=e.Open())using(var output=File.Create(file))input.CopyTo(output);
   }
  }
  string folder=AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\')+"\\.";
  var psi=new ProcessStartInfo(Path.Combine(dir,@"runtime\python\python.exe"),"-I -B -u install.py \""+folder+"\""){WorkingDirectory=dir,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};
  psi.EnvironmentVariables["TEMP"]=psi.EnvironmentVariables["TMP"]=dir;
  string component="";
  using(var p=Process.Start(psi)){
   p.OutputDataReceived+=(o,e)=>{if(e.Data!=null){component=e.Data;report(component);}};
   p.BeginOutputReadLine();string err=p.StandardError.ReadToEnd();p.WaitForExit();
   if(p.ExitCode!=0)throw new Exception("安装未完成，请检查网络、文件及磁盘空间。\n"+component+(err.Contains("SHA-256")?" 校验失败":""));
  }
  File.Delete(flag);
 }
}
