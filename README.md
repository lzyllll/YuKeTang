# 雨课堂 TUI 工具

项目地址：`https://github.com/lzyllll`

## 项目说明

- 本项目用于雨课堂课程信息读取、课程树查看,答题查看，和 TUI 方式的批量操作。
- TUI 内提供了单独的“项目介绍”页面，可查看项目地址和使用声明。
- 可能随时失效，bug多

## 开源许可

本代码遵循 [GPL-3.0 License](LICENSE) 协议，允许开源/免费使用和引用/修改/衍生代码的开源/免费使用，不允许修改和衍生的代码作为闭源的商业软件发布和销售，禁止使用本代码盈利，以此代码为基础的程序必须同样遵守 GPL-3.0 License 协议。

## 快速开始

```powershell
uv sync
uv run tui.py
```

## 打包为 exe（Windows）

使用项目内提供的构建脚本：

```powershell
powershell -ExecutionPolicy Bypass -File .\script\build_exe.ps1
```

无控制台窗口版本：

```powershell
powershell -ExecutionPolicy Bypass -File .\script\build_exe.ps1 -Windowed
```

输出文件：`dist\yuketang-tui.exe`

## 字体

TTF 字体。当前实现采用 **ddddocr OCR** 方案：将每个字形渲染为图片后用 OCR 识别还原明文。
首次解析时需要初始化 OCR 引擎并逐字符识别，耗时较长。可能更优的方案是对 TTF 字体文件做 hash 缓存——同一字体文件只需 OCR 一次，后续直接查表即可。
