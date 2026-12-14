# Codex Bridge

在 Windows 版 Codex 的同一条对话中切换 GPT、DeepSeek Flash 和 DeepSeek V4 Pro。GPT 沿用你的 ChatGPT 登录，DeepSeek 使用你自己的 API Key。

**[下载 Windows x64 单文件程序](https://github.com/chengleran/CodexBridge/releases/download/v1.0.0/CodexBridge.exe)** · [下载含中文说明的 ZIP](https://github.com/chengleran/CodexBridge/releases/download/v1.0.0/CodexBridge-1.0-Windows-x64.zip) · [查看发布记录](https://github.com/chengleran/CodexBridge/releases)

## 首次使用

1. 在 Windows 10 或 11 x64 上安装 Codex，并用 ChatGPT 登录一次。
2. 在 [DeepSeek 开放平台](https://platform.deepseek.com/api_keys) 创建 API Key。双击 `CodexBridge.exe`，粘贴密钥，点击「验证密钥并一键配置」。程序固定使用 DeepSeek 官方接口，无需填写网址或安装 Python。
3. 回到 Codex，在聊天输入框的模型菜单里选择模型。若首次配置后列表没有刷新，等当前任务完成，完全退出并重新打开 Codex 一次。之后可以在对话中逐轮切换。

这是第三方工具。DeepSeek 按 API 用量独立计费，验证密钥时会查询可用模型。请在本机窗口输入密钥，勿将密钥贴到 GitHub Issue 中。

## 数据会发往哪里

| 选择的模型 | 请求目标 | 身份验证 |
| --- | --- | --- |
| GPT | `chatgpt.com/backend-api/codex` | Codex 已登录的 ChatGPT 账户 |
| DeepSeek | `api.deepseek.com/responses` | 个人 DeepSeek API Key |

切换模型时，Codex 提供的对话历史、代码、图片和工具输出可能随请求发送给新选择的服务商。涉及敏感内容时，请先确认可以共享这些上下文。路由为 DeepSeek 请求单独构造认证头。不同模型对长对话压缩、图片和工具调用的支持存在差异。

## 本地设置与恢复

- 本地服务仅监听 `127.0.0.1`。程序复制到 `%LOCALAPPDATA%\CodexBridge`，添加开始菜单入口及当前用户登录启动项。密钥通过 Windows DPAPI 按当前用户加密保存。
- 程序先备份现有配置，再向 Codex 的 `config.toml` 添加 `openai_base_url` 和 `model_catalog_json`。配置目录默认为 `%USERPROFILE%\.codex`，已设置 `CODEX_HOME` 时使用该目录。检测到其他路由、自定义模型目录或活动配置档案时会停止配置。
- **修复连接** 在开始菜单打开 CodexBridge，留空密钥并点击「更新密钥 / 修复路由」。更新 Codex 后，也可这样刷新模型目录。
- **恢复直连** 等回复完成后点击「恢复 ChatGPT 直连」，重新打开 Codex。程序会移除路由设置、保存的密钥和快捷方式。确认恢复后，可自行删除安装目录及其中的配置备份。请勿分享个人安装目录。

## 验证下载

v1.0.0 的 Windows 程序尚未进行代码签名。使用 PowerShell 核对文件哈希。

```powershell
Get-FileHash .\CodexBridge.exe -Algorithm SHA256
```

预期 SHA-256 为 `5c41d33ea63bf7a13828b2225f5ad967e2616a5601bdaaa2b9f630b7df5360be`。

## 从源码构建

在 Windows x64 上使用 CPython 3.12 和 PowerShell，从仓库根目录运行以下命令。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\build.ps1 -Python (Resolve-Path .\.venv\Scripts\python.exe).Path
```

生成的程序位于 `dist\CodexBridge.exe`。第三方组件声明见 [NOTICES.txt](NOTICES.txt)。

本版在一台 Windows x64 电脑上使用 Codex 0.177.4 测试过。通过 Codex 后台接口，在同一临时对话中依次调用 GPT、DeepSeek Flash、DeepSeek V4 Pro 和 GPT，核对了上下文延续。另在隔离配置中测试了路由修复与恢复直连。其他设备和版本尚未验证。
