# Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
# SPDX-License-Identifier: LicenseRef-Proprietary

from __future__ import annotations

import argparse
import base64
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile
from pathlib import Path
from tkinter import BooleanVar, StringVar, Tk, filedialog, messagebox, ttk
import tkinter as tk

APP_NAME = "CourseAssistant"
DISPLAY_NAME = "中国铁塔-铁塔e学学习器"
DISPLAY_NAME_EN = "China Tower e-Learning Study Assistant"
VERSION = "1.1.0"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\CourseAssistant"
LOG_PATH = Path(tempfile.gettempdir()) / "CourseAssistantSetup.log"

UNINSTALL_PS1 = r"""param([switch]$Quiet)
$ErrorActionPreference = 'SilentlyContinue'
$appDir = $PSScriptRoot
Get-Process CourseAssistant -ErrorAction SilentlyContinue | Stop-Process -Force
foreach ($name in @('中国铁塔-铁塔e学学习器.lnk', '课程学习助手.lnk')) {
    Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath('Desktop')) $name) -Force
    Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath('Programs')) $name) -Force
}
Remove-Item -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\CourseAssistant' -Recurse -Force
if (-not $Quiet) {
    Add-Type -AssemblyName System.Windows.Forms
    $answer = [System.Windows.Forms.MessageBox]::Show(
        '是否同时删除本机的课程记录、配置和登录会话？' + "`r`n`r`n" + '选择“否”将保留用户数据，仅删除程序。',
        '中国铁塔-铁塔e学学习器 - 卸载',
        [System.Windows.Forms.MessageBoxButtons]::YesNo,
        [System.Windows.Forms.MessageBoxIcon]::Question
    )
    if ($answer -eq [System.Windows.Forms.DialogResult]::Yes) {
        Remove-Item -LiteralPath (Join-Path $env:LOCALAPPDATA 'CourseAssistant') -Recurse -Force
    }
}
$cleanup = Join-Path $env:TEMP ('course-assistant-cleanup-' + [guid]::NewGuid().ToString() + '.ps1')
$content = 'Start-Sleep -Seconds 2' + "`r`n" + 'Remove-Item -LiteralPath ''' + $appDir + ''' -Recurse -Force' + "`r`n" + 'Remove-Item -LiteralPath $PSCommandPath -Force'
Set-Content -LiteralPath $cleanup -Value $content -Encoding UTF8
Start-Process -WindowStyle Hidden -FilePath powershell.exe -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',$cleanup
"""


def log(message: str) -> None:
    with LOG_PATH.open("a", encoding="utf-8", errors="replace") as handle:
        handle.write(time.strftime("%Y-%m-%d %H:%M:%S ") + message + "\n")


def resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / name


def default_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Programs" / APP_NAME


def running() -> bool:
    try:
        result = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq CourseAssistant.exe", "/NH"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return "CourseAssistant.exe" in (result.stdout or "")
    except Exception:
        return False


def ps(script: str) -> None:
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def create_shortcuts(target: Path) -> None:
    exe = target / "CourseAssistant.exe"
    script = f"""
$ws = New-Object -ComObject WScript.Shell
$exe = '{str(exe).replace("'", "''")}'
$dir = '{str(target).replace("'", "''")}'
foreach ($folder in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {{
    if (-not $folder) {{ continue }}
    $path = Join-Path $folder '中国铁塔-铁塔e学学习器.lnk'
    $shortcut = $ws.CreateShortcut($path)
    $shortcut.TargetPath = $exe
    $shortcut.WorkingDirectory = $dir
    $shortcut.IconLocation = "$exe,0"
    $shortcut.Description = '中国铁塔-铁塔e学学习器'
    $shortcut.Save()
}}
"""
    ps(script)


def write_uninstaller(target: Path) -> None:
    (target / "uninstall.ps1").write_text(UNINSTALL_PS1, encoding="utf-8-sig")


def write_registry(target: Path) -> None:
    import winreg

    exe = target / "CourseAssistant.exe"
    uninstall = target / "uninstall.ps1"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
        values = {
            "DisplayName": DISPLAY_NAME,
            "DisplayVersion": VERSION,
            "Publisher": "CourseAssistant contributors (Unofficial)",
            "DisplayIcon": str(exe),
            "InstallLocation": str(target),
            "UninstallString": f'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{uninstall}"',
            "QuietUninstallString": f'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{uninstall}" -Quiet',
            "NoModify": 1,
            "NoRepair": 1,
        }
        for name, value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ if isinstance(value, str) else winreg.REG_DWORD, value)
        total = sum(path.stat().st_size for path in target.rglob("*") if path.is_file())
        winreg.SetValueEx(key, "EstimatedSize", 0, winreg.REG_DWORD, max(1, int(total / 1024)))


def install(target: Path, payload: Path, shortcut: bool, launch: bool) -> None:
    target = target.expanduser().resolve()
    if not target.name or target.parent == target:
        raise ValueError("请选择有效的安装文件夹")
    if str(target).lower().startswith(os.environ.get("SystemRoot", r"C:\Windows").lower()):
        raise ValueError("不能安装到 Windows 系统目录")
    if target.exists() and any(target.iterdir()) and not (target / "CourseAssistant.exe").exists():
        raise ValueError("目标文件夹不是空的，请选择空文件夹或已有的 CourseAssistant 安装目录")
    if running():
        raise RuntimeError("中国铁塔-铁塔e学学习器正在运行，请先退出后再安装")

    log(f"installing to {target}")
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="course-assistant-payload-") as temp:
        temp_dir = Path(temp)
        with zipfile.ZipFile(payload) as archive:
            archive.extractall(temp_dir)
        shutil.copytree(temp_dir, target, dirs_exist_ok=True)

    write_uninstaller(target)
    if shortcut:
        create_shortcuts(target)
    write_registry(target)
    log("install complete")
    if launch:
        subprocess.Popen([str(target / "CourseAssistant.exe")], cwd=str(target), close_fds=True)


def gui(payload: Path) -> int:
    root = Tk()
    root.title(f"{DISPLAY_NAME} 安装程序 | Setup")
    root.geometry("720x600")
    root.minsize(680, 560)
    icon = resource_path("app.ico")
    if icon.exists():
        try:
            root.iconbitmap(str(icon))
        except Exception:
            pass

    frame = ttk.Frame(root, padding=24)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=DISPLAY_NAME, font=("Microsoft YaHei UI", 20, "bold")).pack(anchor="w")
    ttk.Label(frame, text=DISPLAY_NAME_EN, font=("Segoe UI", 11), foreground="#607086").pack(anchor="w", pady=(2, 0))
    ttk.Label(frame, text=f"版本 {VERSION} · 本地运行 · 人工登录 · 不自动考试", foreground="#607086").pack(anchor="w", pady=(4, 18))

    ttk.Label(frame, text="安装位置").pack(anchor="w")
    path_var = StringVar(value=str(default_dir()))
    path_row = ttk.Frame(frame)
    path_row.pack(fill="x", pady=(6, 12))
    entry = ttk.Entry(path_row, textvariable=path_var)
    entry.pack(side="left", fill="x", expand=True)

    def choose_dir() -> None:
        current = Path(path_var.get() or default_dir())
        chosen = filedialog.askdirectory(initialdir=str(current.parent if current.parent.exists() else Path.home()), title="选择安装位置")
        if chosen:
            selected = Path(chosen)
            path_var.set(str(selected if selected.name.lower() == APP_NAME.lower() else selected / APP_NAME))

    ttk.Button(path_row, text="浏览…", command=choose_dir).pack(side="left", padx=(8, 0))

    shortcut_var = BooleanVar(value=True)
    launch_var = BooleanVar(value=True)
    ttk.Checkbutton(frame, text="创建桌面和开始菜单快捷方式", variable=shortcut_var).pack(anchor="w", pady=3)
    ttk.Checkbutton(frame, text="安装完成后启动中国铁塔-铁塔e学学习器", variable=launch_var).pack(anchor="w", pady=3)

    ttk.Separator(frame).pack(fill="x", pady=16)
    notice = (
        "本工具是独立的本地辅助程序，与任何第三方学习平台无隶属关系。\n"
        "请只使用本人已授权账号，并遵守平台规则；不得用于绕过验证码、人脸、考试或访问控制。"
    )
    ttk.Label(frame, text=notice, foreground="#7a5a20", wraplength=610, justify="left").pack(anchor="w")
    ttk.Label(
        frame,
        text="安装包会写入当前用户目录，不需要管理员权限。卸载入口会出现在 Windows 设置 → 应用中。",
        foreground="#607086",
        wraplength=610,
        justify="left",
    ).pack(anchor="w", pady=(10, 0))

    progress = ttk.Progressbar(frame, mode="indeterminate")
    progress.pack(fill="x", pady=(18, 10))
    status_var = StringVar(value="准备安装")
    ttk.Label(frame, textvariable=status_var, foreground="#607086").pack(anchor="w")

    def finish(ok: bool) -> None:
        progress.stop()
        install_button.configure(state="normal")
        if ok:
            status_var.set("安装完成")
            if not launch_var.get():
                messagebox.showinfo("安装完成", "中国铁塔-铁塔e学学习器安装完成。桌面快捷方式已创建。")
            root.destroy()
        else:
            messagebox.showerror("安装失败", f"安装失败，详情见：\n{LOG_PATH}")
            status_var.set("安装失败")
            install_button.configure(state="normal")

    def do_install() -> None:
        install_button.configure(state="disabled")
        progress.start(12)
        status_var.set("正在安装…")
        root.update_idletasks()

        def worker() -> None:
            try:
                install(Path(path_var.get()), payload, shortcut_var.get(), launch_var.get())
            except Exception:
                log(traceback.format_exc())
                root.after(0, lambda: finish(False))
            else:
                root.after(0, lambda: finish(True))

        import threading

        threading.Thread(target=worker, daemon=True).start()

    install_button = tk.Button(
        frame,
        text="一键安装",
        command=do_install,
        bg="#1769d2",
        fg="#ffffff",
        activebackground="#0d56ad",
        activeforeground="#ffffff",
        relief="flat",
        bd=0,
        cursor="hand2",
        font=("Microsoft YaHei UI", 12, "bold"),
    )
    install_button.pack(fill="x", pady=(18, 0), ipady=9)
    root.mainloop()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--payload", default=None)
    parser.add_argument("--silent", action="store_true")
    parser.add_argument("--dir", default=None)
    parser.add_argument("--no-shortcut", action="store_true")
    parser.add_argument("--no-launch", action="store_true")
    args = parser.parse_args()
    payload = Path(args.payload) if args.payload else resource_path("payload.zip")
    if not payload.exists():
        if args.silent:
            print(f"missing payload: {payload}", file=sys.stderr)
        else:
            messagebox.showerror("安装包损坏", f"找不到安装负载：\n{payload}")
        return 1
    if args.silent:
        target = Path(args.dir) if args.dir else default_dir()
        try:
            install(target, payload, not args.no_shortcut, not args.no_launch)
            print(f"installed: {target}")
            return 0
        except Exception:
            log(traceback.format_exc())
            print(f"install failed, see {LOG_PATH}", file=sys.stderr)
            return 1
    return gui(payload)


if __name__ == "__main__":
    raise SystemExit(main())
