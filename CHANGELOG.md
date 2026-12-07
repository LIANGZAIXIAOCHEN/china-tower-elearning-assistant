# Changelog

## 1.1.0 - 2026-12-07

### 品牌与发布

- 项目更名为“中国铁塔-铁塔e学学习器 / China Tower e-Learning Study Assistant”
- 明确标注为第三方平台的非官方本地工具
- 安装器、桌面快捷方式、开始菜单、控制台标题和文档同步更名
- 发布包文件名改为 `ChinaTowerELearningAssistant-*`
- 内部数据目录和主程序名继续使用 `CourseAssistant`，保持升级兼容
- GitHub 仓库改为公开项目

## 1.0.0 - 2026-12-07

### 新增

- Windows 一键安装器，支持自选安装目录，默认 `%LOCALAPPDATA%\Programs\CourseAssistant`
- 桌面快捷方式和开始菜单快捷方式
- 卸载入口和用户数据保留选项
- 原创应用图标
- 课程搜索、状态筛选、待考试橙色高亮
- 全局播放倍速 1x / 1.25x / 1.5x / 1.75x / 2x，默认 1x
- 倍速同步平台播放器真实选中状态

### 改进

- 安装版配置和数据迁移到 `%LOCALAPPDATA%\CourseAssistant`
- 支持无参数双击启动
- 重复启动时复用已运行实例
- 课程级异常自动跳过，不中断队列

### 说明

- 仅支持 Windows 10/11 x64
- 默认使用系统 Microsoft Edge
- 遇到验证码、人脸或登录失效会暂停
