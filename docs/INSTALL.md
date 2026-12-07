# 安装与卸载

## 一键安装版

1. 从 GitHub Releases 下载 `ChinaTowerELearningAssistant-Setup-x.y.z-win-x64.exe`
2. 双击运行
3. 安装器会显示预设目录：

```text
%LOCALAPPDATA%\Programs\CourseAssistant
```

4. 如需修改，点击“浏览”选择其他目录
5. 保持勾选“创建桌面快捷方式”
6. 点击“一键安装”
7. 安装完成后可选择立即启动

安装器为当前用户安装，默认不需要管理员权限。安装位置可以是任意有写入权限的目录。

## 启动

桌面快捷方式名称：`中国铁塔-铁塔e学学习器`

安装目录内的主程序：`CourseAssistant.exe`

双击主程序会自动启动本地控制台并打开浏览器页面。

## 便携版

1. 解压 `ChinaTowerELearningAssistant-Portable-x.y.z-win-x64.zip`
2. 双击 `CourseAssistant.exe`
3. 不写系统目录；配置和数据仍保存在 `%LOCALAPPDATA%\CourseAssistant`

内部技术名 `CourseAssistant` 仅用于安装目录、数据目录和主程序文件，界面和快捷方式使用项目名称。

## 卸载

Windows 设置 → 应用 → 中国铁塔-铁塔e学学习器 → 卸载。

卸载时会删除程序文件和快捷方式，并询问是否保留用户数据。

## 首次使用

1. 控制台打开后，在独立 Edge 窗口登录学习平台
2. 回到控制台点“已登录”
3. 选择播放倍速
4. 点“开始”

登录必须由用户本人完成，工具不保存账号密码。

## 数据目录

```text
%LOCALAPPDATA%\CourseAssistant\
```

删除该目录会清除配置、状态记录和登录会话。
