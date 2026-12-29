$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$env:TEMP=$env:TMP=$pwd.Path
$csc="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $csc /nologo /target:winexe /platform:x64 /codepage:65001 /out:Tinglan.exe Start.cs
if($LASTEXITCODE){throw 'Start failed'}
Set-Location app
& $csc /nologo /r:System.Web.Extensions.dll /target:winexe /platform:x64 /codepage:65001 /out:Tinglan.UI.exe /r:Microsoft.Web.WebView2.Core.dll /r:Microsoft.Web.WebView2.WinForms.dll Desk.cs
if($LASTEXITCODE){throw 'UI failed'}
