# 中国铁塔-铁塔e学学习器 / China Tower e-Learning Study Assistant

> 非官方本地工具 / Unofficial local study assistant

一个运行在本机的 Windows 课程学习辅助工具。它使用真实浏览器页面完成课程播放、下一节切换、倍速选择和进度核对，不上传账号，不修改平台接口。

> **重要声明**
> 本项目是独立工具，与**中国铁塔、铁塔e学或任何第三方学习平台无隶属、合作或背书关系**。
> 项目名称仅用于说明适配的学习平台，不代表官方产品或官方授权。
> 请只使用**本人已授权账号**，并遵守所在单位和平台的使用规则。
> 本项目不提供验证码识别、人脸绕过、自动考试、答题、刷学时或平台接口改写能力。
> 遇到考试会自动跳过；遇到验证码、人脸或登录失效会暂停。

## 功能

- 自动读取课程列表，支持多页课程
- 自动播放视频、切换下一节
- 全局播放倍速：`1x / 1.25x / 1.5x / 1.75x / 2x`，默认 `1x`
- 播放倍速会同步到平台播放器的真实倍速菜单，并沿用到后续课程
- 课程搜索、状态筛选、待考试橙色高亮
- 考试课程自动跳过并标记“视频完成，待考试”
- PPT/PDF 等非视频课程自动跳过
- 课程级异常自动跳过，不中断整个队列
- 本地控制台：开始、暂停、恢复、停止、已登录确认
- 日志、状态、浏览器会话只保存在本机

## 系统要求

- Windows 10 / 11 x64
- Microsoft Edge：安装版默认调用系统 Edge，无需单独安装 Chromium
- 首次使用需要人工登录学习平台
- 需要能正常访问课程平台网络

## 下载与安装

从 GitHub Releases 下载：

```text
ChinaTowerELearningAssistant-Setup-x.y.z-win-x64.exe
```

双击安装：

1. 安装器默认安装到 `%LOCALAPPDATA%\Programs\CourseAssistant`
2. 可以点击“浏览”选择其他安装位置
3. 勾选“创建桌面快捷方式”
4. 点击“一键安装”
5. 安装完成后自动启动控制台

便携版解压后直接运行 `CourseAssistant.exe`。

> 安装目录、数据目录和主程序文件名沿用内部技术名 `CourseAssistant`，用于保持升级兼容；桌面快捷方式和界面显示名称为“中国铁塔-铁塔e学学习器”。

## 首次使用

1. 启动“中国铁塔-铁塔e学学习器”
2. 在独立 Edge 窗口人工完成平台登录
3. 回到控制台点“已登录”
4. 选择播放倍速（默认 `1x`）
5. 点“开始”

任务运行过程中可以随时暂停、恢复、停止或切换倍速。切换后的倍速会立即应用，并沿用到后续全部课程。

## 数据位置

安装版用户数据默认位于：

```text
%LOCALAPPDATA%\CourseAssistant\
├─ config.json
├─ data\
└─ browser-profile\
```

- `config.json`：课程范围、选择器、播放倍速
- `data\`：状态、日志、错误截图
- `browser-profile\`：登录会话 Cookie

控制台只监听 `127.0.0.1`，不会对局域网开放。

## 从源码运行

```powershell
python -m pip install -r requirements.lock
python -m course_assistant serve --config config.json --open
```

或双击 `start.bat`。

## 构建安装包

```powershell
python -m pip install -r requirements.lock pyinstaller pillow
powershell -ExecutionPolicy Bypass -File scripts/build_release.ps1
```

产物：

```text
artifacts/ChinaTowerELearningAssistant-Setup-1.1.0-win-x64.exe
artifacts/ChinaTowerELearningAssistant-Portable-1.1.0-win-x64.zip
artifacts/SHA256SUMS.txt
```

构建脚本会：

1. 生成应用图标
2. 使用 PyInstaller 构建应用目录
3. 打包便携版
4. 生成安装器
5. 计算 SHA256

## 已知限制

- 平台页面结构变更后，选择器可能需要更新
- 默认安装版依赖系统 Edge，不支持没有 Edge 的 Windows 环境
- 未签名的安装器可能触发 Windows SmartScreen 提示
- 不保证平台账号不会触发风控；请自行评估使用环境
- macOS / Linux 暂未提供官方安装包

## 合规与免责

使用前请阅读：

- [LICENSE](LICENSE)
- [NOTICE](NOTICE)
- [COMPLIANCE.md](COMPLIANCE.md)
- [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

本项目按“现状”提供，不对账号限制、学习记录丢失、数据丢失或平台变更承担责任。

## 版权

Copyright (c) 2026 CourseAssistant contributors. All rights reserved.

本项目采用 `China Tower e-Learning Study Assistant Personal Use License 1.0`，仅允许个人、非商业、授权账号范围内的使用。未经书面许可，不得用于商业销售、绕过访问控制或去除版权声明。
