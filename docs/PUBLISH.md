# GitHub 发布流程

## 1. 先决定仓库可见性

本项目会操作第三方学习平台，建议先使用 **private** 仓库或仅限内部协作。确认所在单位和平台规则允许后，再考虑 public。

## 2. 创建远端仓库

任选一种方式：

```powershell
gh repo create china-tower-elearning-assistant --private --source . --remote origin --push
```

或手动在 GitHub 创建空仓库，然后：

```powershell
git remote add origin https://github.com/<your-account>/china-tower-elearning-assistant.git
git push -u origin main
```

## 3. 首次提交

```powershell
git init
git add .
git commit -m "chore: initial China Tower e-Learning Study Assistant 1.1.0"
git branch -M main
git push -u origin main
```

## 4. 发版

```powershell
git tag v1.1.0
git push origin v1.1.0
```

推送标签后，`.github/workflows/release.yml` 会自动：

1. 安装锁定依赖
2. 运行测试
3. 构建应用、便携包和安装器
4. 生成 SHA256
5. 创建 draft GitHub Release 并上传产物

到 GitHub 的 Releases 页面检查产物后，把 draft 发布即可。

## 5. 手工构建

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build_release.ps1
```

产物目录默认：

```text
D:\CourseAssistantBuild\artifacts
```

## 6. 签名（建议）

未签名安装器可能触发 SmartScreen。正式分发前建议购买代码签名证书，并在 CI 中加入签名步骤。证书和密码不要提交到仓库，使用 GitHub Secrets。

## 7. 发布检查清单

- [ ] 测试通过
- [ ] 安装器可以选择安装目录
- [ ] 桌面快捷方式可创建
- [ ] 卸载入口出现在 Windows 设置中
- [ ] 首次启动能自动生成 `%LOCALAPPDATA%\CourseAssistant\config.json`
- [ ] 默认倍速为 1x
- [ ] 安装包不含 `data/`、`browser-profile/`、账号或课程截图
- [ ] LICENSE / NOTICE / THIRD_PARTY_NOTICES 已包含
- [ ] SHA256SUMS 已生成
- [ ] Release 说明中写明“与第三方平台无隶属关系”
