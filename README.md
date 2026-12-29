# 听澜 4.5 · Windows 本地配音

Qwen3-TTS 1.7B Base Q8_0、CUDA、24 kHz。支持单角色长文本、多角色章节、断点续跑、局部重读和分集导出。音色库初始为空。

## 安装

1. Windows x64，需 .NET Framework 4.8、Edge WebView2 Runtime、兼容 CUDA 13 的 NVIDIA 显卡与驱动。预留 6 GB。请阅读 [NVIDIA CUDA 许可](https://docs.nvidia.com/cuda/eula/)。
2. 在 Releases 下载 Tinglan-Setup-4.5.exe。可把两个原名 GGUF 放在安装程序旁，免去安装时下载模型。安装程序未签名，请核对 SHA256SUMS.txt。
3. 双击安装，选择可写的英文上级目录，将创建 Tinglan 文件夹。首次安装会从 NVIDIA 和 PyPI 下载 CUDA、FFmpeg，缺少模型时从 Hugging Face 下载。网络中断后重新选择相同位置。不会覆盖现有完整安装。
4. 双击 Tinglan.exe，进入音色库，用有权使用的录音和原语言逐字稿克隆，再选单角色试读。作品、声音、缓存和配置保存在安装目录。移除程序前请备份个人数据。

安装所需依赖也可以按 install.py 的原始文件名及 SHA-256 预先下载，放在安装程序旁。仅有源码无法直接运行。可选精对齐引擎未随包提供。

## 隐私

应用默认本地合成。启用第三方标注时，文本和角色信息可能送往配置的接口。不要提交工作目录、参考录音、声纹、项目或密钥。请获得录音授权，勿冒充他人。

## 源码与第三方组件

Start.cs 是启动器，app/Desk.cs 使用 WebView2，app/web 提供界面。将匹配的 WebView2 .NET Framework 程序集、x64 WebView2Loader.dll 放在 app 内，使用 Windows PowerShell 运行 build.ps1 编译。安装程序由 Setup.cs 嵌入程序和运行时 ZIP 资源 payload 构建。

- [Qwen3-TTS GGUF](https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF) 的 1.7B Base 和 12 Hz Tokenizer 为未修改文件，Apache-2.0，见 Apache-2.0.txt。
- [qwen3-tts.cpp](https://github.com/Danmoreng/qwen3-tts.cpp) 与 [ggml](https://github.com/ggml-org/ggml) 见 QwenCpp.txt、GGML.txt。
- [Huashuo](https://github.com/wixette/huashuo) 见 app/ensemble/huashuo 下的 LICENSE、NOTICE。通用操作符号见 app/web/Phosphor-LICENSE.txt。
- WebView2 许可见 app/LICENSE.txt 和 NOTICE.txt。Python、NumPy 及其组件保留随附许可。FFmpeg 由安装程序从 [imageio-ffmpeg](https://pypi.org/project/imageio-ffmpeg/) 下载。
- 本项目自有源码暂未指定开放许可，第三方组件沿用其各自许可。
