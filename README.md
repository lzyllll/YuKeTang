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
运行打包脚本时会提示交互式选项，可选择打包：
1. **完整版 (yuketang-tui.exe)**：带 `ddddocr` 的 OCR 解码引擎（体积较大）。
2. **轻量版 (yuketang-tui-lite.exe)**：不含 `ddddocr`，只使用基于原生字形比对的 `BitmapFontDecoder`（打包速度快，体积较小）。
3. **全部打包**。

无控制台窗口打包方式：

```powershell
powershell -ExecutionPolicy Bypass -File .\script\build_exe.ps1 -Windowed
```

输出文件：`dist\` 目录下对应的 `.exe` 文件。

## 字体混淆解析

目前的实现同时支持两种解码方案，系统会根据包内是否安装了 `ddddocr` 自动选择：
1. **纯净位图比对 (BitmapFontDecoder) [推荐/轻量版]**：将字形按位图提取并结合 `SourceHanSansSC-VF` 这类参考字体通过 XOR 比对像素。这种方式摆脱了庞大的深度学习库依赖，准确率高且性能更好。（实现参考自 [AutoYuketang](https://github.com/MengTL4/AutoYuketang/blob/main/utils/yuketang_exam_decoder.py)）
2. **OCR 方案 (OCRFontDecoder) [完整版]**：采用 **ddddocr**，将每个字形渲染为图片后用深度学习 OCR 识别还原明文。处理过程可能相对缓慢一些。
程序会在检测时缓存映射供相同 `font_url` 页面重用。
