using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
class Desk:Form{
 string home=AppDomain.CurrentDomain.BaseDirectory;
 WebView2 web=new WebView2();
 Process py;
 bool testing,busy,ready;
 Rectangle normal;
 [DllImport("user32.dll")] static extern bool ReleaseCapture();
 [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h,int m,IntPtr w,IntPtr l);
 [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
 [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
 public Desk(bool test){
  testing=test;Text=test?"听澜 4.5 验收":"听澜 4.5";ShowIcon=false;
  FormBorderStyle=FormBorderStyle.None;StartPosition=FormStartPosition.CenterScreen;
  BackColor=Color.White;MinimumSize=new Size(1060,700);
  Size=new Size(Math.Min(1500,Screen.PrimaryScreen.WorkingArea.Width),Math.Min(940,Screen.PrimaryScreen.WorkingArea.Height));
  if(Screen.PrimaryScreen.WorkingArea.Width<1060)MinimumSize=new Size(860,600);
  web.Dock=DockStyle.Fill;Controls.Add(web);
  Shown+=async (s,e)=>{try{await Init();}catch(Exception ex){Fail(ex.Message);}};
  FormClosing+=(s,e)=>{if(busy&&!testing){e.Cancel=true;MessageBox.Show("制作中，请先停止任务并等待缓存保存。","听澜");return;}
   ready=false;web.Dispose();try{py.StandardInput.Close();}catch{}};
 }
 protected override CreateParams CreateParams{get{var c=base.CreateParams;c.Style|=0x00020000|0x00010000|0x00080000|0x00040000;return c;}}
 protected override void WndProc(ref Message m){
  if(m.Msg==0x83&&m.WParam!=IntPtr.Zero){m.Result=IntPtr.Zero;return;}
  if(m.Msg==0x112&&(m.WParam.ToInt64()&0xfff0)==0xf030){MaximizedBounds=Screen.FromHandle(Handle).WorkingArea;}
  base.WndProc(ref m);
 }
 void Fail(string e){File.AppendAllText(home+@"..\cache\窗口错误.log",e+Environment.NewLine);if(!testing)MessageBox.Show(e,"听澜");busy=false;Close();}
 void ControlMsg(string s){
   if(s=="pick-txt"||s=="pick-json"||s=="pick-audio"){
    using(var dlg=new OpenFileDialog()){
     dlg.Filter=s=="pick-txt"?"追加章节|*.txt":s=="pick-json"?"标签数组|*.json":"配音|*.mp3;*.wav";
     dlg.InitialDirectory=Path.GetFullPath(Path.Combine(home,@"..\多角色作品"));
     dlg.RestoreDirectory=true;
     if(dlg.ShowDialog(this)==DialogResult.OK)web.CoreWebView2.PostWebMessageAsJson(new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(new {picked=s.Substring(5),path=dlg.FileName}));
    }
   }else if(s=="referenceFile"){
    using(var dlg=new OpenFileDialog()){
     dlg.Filter="参考音频|*.wav;*.mp3;*.m4a;*.flac;*.ogg;*.opus;*.aac;*.webm;*.wma";
     dlg.RestoreDirectory=true;
     if(dlg.ShowDialog(this)==DialogResult.OK)web.CoreWebView2.PostWebMessageAsJson(new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(new {referenceFile=dlg.FileName}));
    }
   }else if(s=="soloDir"){
    using(var dlg=new FolderBrowserDialog()){
     dlg.Description="选择 安装目录下的输出位置";
     dlg.SelectedPath=Path.GetFullPath(Path.Combine(home,@"..\作品"));
     if(dlg.ShowDialog(this)==DialogResult.OK)web.CoreWebView2.PostWebMessageAsJson(new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(new {soloDir=dlg.SelectedPath}));
    }
   }else if(s=="close")Close();
   else if(s=="min")WindowState=FormWindowState.Minimized;
   else if(s=="max"){if(WindowState==FormWindowState.Maximized){WindowState=FormWindowState.Normal;if(!normal.IsEmpty)Bounds=normal;}else{normal=Bounds;MaximizedBounds=Screen.FromHandle(Handle).WorkingArea;WindowState=FormWindowState.Maximized;}}
   else if(s=="busy")busy=true;
   else if(s=="idle")busy=false;
   else if(s.StartsWith("hit")){
    int v=int.Parse(s.Substring(3));if(v!=2&&(v<10||v>17||WindowState==FormWindowState.Maximized))return;
    ReleaseCapture();Point p=Cursor.Position;SendMessage(Handle,0xa1,(IntPtr)v,(IntPtr)((p.Y<<16)|(p.X&65535)));
   }
 }
 async Task Init(){
   Directory.SetCurrentDirectory(home);
   var env=await CoreWebView2Environment.CreateAsync(null,home+@"..\cache\web",new CoreWebView2EnvironmentOptions("--disable-background-networking --disable-gpu --no-first-run"));
   await web.EnsureCoreWebView2Async(env);
   var core=web.CoreWebView2;
   core.SetVirtualHostNameToFolderMapping("desk.tinglan.test",home+"web",CoreWebView2HostResourceAccessKind.Deny);
   Directory.CreateDirectory(home+@"..\cache\preview");
   core.SetVirtualHostNameToFolderMapping("audio.tinglan.test",home+@"..\cache\preview",CoreWebView2HostResourceAccessKind.Allow);
   core.Settings.AreDevToolsEnabled=false;core.Settings.AreDefaultContextMenusEnabled=false;core.Settings.IsStatusBarEnabled=false;core.Settings.IsZoomControlEnabled=false;
   core.NavigationStarting+=(s,e)=>{if(e.Uri!="https://desk.tinglan.test/index.html")e.Cancel=true;};
   core.NewWindowRequested+=(s,e)=>e.Handled=true;
   core.PermissionRequested+=(s,e)=>e.State=e.PermissionKind==CoreWebView2PermissionKind.Microphone&&e.Uri.StartsWith("https://desk.tinglan.test/")?CoreWebView2PermissionState.Default:CoreWebView2PermissionState.Deny;

   string runtime=Path.GetFullPath(Path.Combine(home,@"..\runtime\python\python.exe"));
   string args="-I -B -u -X utf8 bridge.py";

   var psi=new ProcessStartInfo(runtime,args+(testing?" --check":""));
   psi.EnvironmentVariables["TEMP"]=home;psi.EnvironmentVariables["TMP"]=home;
   psi.EnvironmentVariables["CUDA_CACHE_PATH"]=Path.GetFullPath(Path.Combine(home,@"..\cache\cuda"));
   psi.WorkingDirectory=home;psi.UseShellExecute=false;psi.CreateNoWindow=true;
   psi.RedirectStandardOutput=true;psi.RedirectStandardInput=true;psi.RedirectStandardError=true;psi.StandardErrorEncoding=Encoding.UTF8;psi.StandardOutputEncoding=Encoding.UTF8;
   py=new Process();py.StartInfo=psi;py.EnableRaisingEvents=true;
   py.OutputDataReceived+=(s,e)=>{if(e.Data!=null&&e.Data.StartsWith("{")&&ready)BeginInvoke(new Action(()=>{if(ready)core.PostWebMessageAsJson(e.Data);}));};
   py.ErrorDataReceived+=(s,e)=>{if(e.Data!=null)try{File.AppendAllText(home+@"..\cache\运行日志.txt",e.Data+"\n");}catch{}};
   py.Exited+=(s,e)=>{if(ready)BeginInvoke(new Action(()=>{if(ready)Fail("后台连接已结束，请查看 4.5 运行日志。");}));};
   py.Start();ready=true;py.BeginOutputReadLine();py.BeginErrorReadLine();
   core.WebMessageReceived+=(s,e)=>{
    if(e.Source!="https://desk.tinglan.test/index.html")return;
    var msg=e.TryGetWebMessageAsString();
    if(msg.StartsWith("{")){var bytes=Encoding.UTF8.GetBytes(msg+"\n");var io=py.StandardInput.BaseStream;io.Write(bytes,0,bytes.Length);io.Flush();}
    else ControlMsg(msg);
   };
   if(testing)core.NavigationCompleted+=async(s,e)=>{
    try{
     for(int i=0;i<120;i++){if(await core.ExecuteScriptAsync("!!window.loaded")=="true")break;await Task.Delay(120);}
     string script=File.ReadAllText(home+"构建\\验收.js");
     await core.ExecuteScriptAsync(script);
     for(int i=0;i<400;i++){if(await core.ExecuteScriptAsync("!!window.finished")=="true")break;await Task.Delay(150);}
     File.WriteAllText(home+"构建\\验收结果.json",await core.ExecuteScriptAsync("window.results||document.body.innerText.slice(0,300)"));
     foreach(string page in new string[]{"2","6","0"}){
      if(page=="6")Size=new Size(1060,728);await core.ExecuteScriptAsync("go("+page+")");await Task.Delay(610);
      using(var f=File.Create(home+"界面"+page+".png"))await core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,f);
     }
     ControlMsg("max");await Task.Delay(350);
     File.WriteAllText(home+"构建\\窗口.txt",WindowState.ToString()+" "+Bounds.ToString());
     ControlMsg("max");await Task.Delay(280);File.AppendAllText(home+"构建\\窗口.txt"," => "+WindowState.ToString()+" "+Bounds.ToString());
     Close();
    }catch(Exception ex){Fail(ex.ToString());}
   };
   core.Navigate("https://desk.tinglan.test/index.html");
 }
 [STAThread] static void Main(string[] args){
  bool test=args.Length==1&&args[0]=="--check";
  using(var mutex=new Mutex(false,"Local\\Tinglan45Modular")){
   bool acquired;try{acquired=mutex.WaitOne(0);}catch(AbandonedMutexException){acquired=true;}
   if(!acquired){foreach(var p in Process.GetProcessesByName(Process.GetCurrentProcess().ProcessName))if(p.MainWindowHandle!=IntPtr.Zero)SetForegroundWindow(p.MainWindowHandle);return;}
   SetProcessDPIAware();Application.EnableVisualStyles();Application.Run(new Desk(test));mutex.ReleaseMutex();
  }
 }
}




