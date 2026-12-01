# Xiaomi-OCR-0 App
官方项目地址：https://github.com/xiaomi-research/Xiaomi-OCR-0
以官方 `demo/` 功能为基础重做的**独立 App 界面**：打开即用——自动对接本机 Ollama 里的
xiaomi-ocr-0 模型，什么都不用填。
`python/` 整个文件夹自包含、可整体拷走，不依赖仓库任何其他目录（后处理代码已内联到 `python/core/vendor/`）。

> 模型运行时三平台统一走 **Ollama**（2026-12-01 起移除 llama.cpp sidecar 与随包 GGUF，
> 与 `go/` 版对齐）：使用前需自行安装 Ollama 并拉取模型，App 不随包模型、不导入、不下载。

## 使用要求

| 项目 | 要求 |
| --- | --- |
| Python | ≥ 3.10（启动时只需 Pillow、pypdfium2 两个包） |
| 模型运行时 | **Ollama**（ollama.com 全平台安装包），且已拉取模型：`ollama pull longwayxu/xiaomi-ocr-0`（约 1.8 GB） |
| 磁盘 | App 本身几 MB；模型在 Ollama 侧约 1.8GB；`out/` 作业缓存若干 |
| 浏览器 | Chrome/Edge 80+、Firefox 105+、Safari 14.1+（iOS 14.5+）；前端原生 JS + 自带 KaTeX，可离线 |

Ollama 是共享系统服务：App 只探测与对接已装好的模型，**不拉起也不停止** Ollama。
全程无需填写任何 API。

## 启动方法

```bash
# 三平台统一启动器（Windows 用 python 替代 python3；首次自动建 venv 并装依赖）
python3 python/run.py          # 默认 http://127.0.0.1:8790 并自动打开浏览器
```

```bash
# 进阶：已有 Python 环境、不想用 venv
pip install -r python/core/requirements.txt
python3 python/core/server.py --port 8790 --open
```

`run.py` 是三平台（macOS/Windows/Linux）统一入口：`.venv` 缺失或损坏（含跨机器拷来的坏
venv）时自动重建再启动；后面可直接追加任意 `server.py` 参数（如 `--port 9000`）。

**关闭**：前台启动时 Ctrl+C 即可；任何情况下（终端已关、后台启动、找不到窗口）用
`python3 python/run.py --stop`（配合 `--port` 指定端口）手动关闭 web 服务——按端口找监听
进程、先确认是本应用再优雅停止、超时逐级升级（Ollama 不受影响）；默认端口可用 `PORT`
环境变量覆盖。

打开浏览器 → 状态行显示「Xiaomi-OCR-0 0.8B · Ollama · <模型标签>」与绿点后即可拖入图片。
Ollama 未装/未启动/未拉模型时，状态行给出对应的安装指引；端口被占用时不抛异常：
已有本 App 实例则提示打开现有地址，否则提示换端口。

## 功能

- **文档解析**：整页模式（Markdown + OTSL 表格 → HTML + LaTeX 公式）。界面固定整页识别。
- **字段提取（KIE）**：逗号分隔字段名，输出 JSON 键值表。
- **图像问答（VQA）**。
- **PDF 解析**：逐页渲染（pypdfium2）、并发 OCR、实时进度与缩略图、可取消、导出 `.md`；纯空白页自动跳过。
- 结果视图：预览 / 原文 / JSON；复制、下载（浏览器本地生成 `源文件名.md/.json`，失败自动走服务器兜底）。
- 快捷键：`⌘/Ctrl + Enter` 开始解析。

## 高级设置（「高级设置 ▾」下拉）

默认即常用值、改动即时保存：max_tokens 4096（每页）、temperature 0、并发 4（PDF 页）、
PDF DPI 150、PDF 页数不限。

> 服务端接口（`/api/run` 的 `config` 字段）仍接受自定义模型配置，供程序化调用等进阶用途；
> 浏览器界面不提供这些选项。协议形状由 `tests/` 快照测试钉死，改动前跑：
> `python3 -m unittest discover -s tests -t .`（在 `python/` 目录内，无需 Ollama）。

## 模型安装与识别（Ollama）

```bash
ollama serve                          # 若未运行
ollama pull longwayxu/xiaomi-ocr-0    # 约 1.8 GB
```

App 在 Ollama 已装模型里按优先级匹配：`longwayxu/xiaomi-ocr-0:latest` →
`longwayxu/xiaomi-ocr-0:bf16` → `xiaomi-ocr-0:latest` → 历史本地导入标签
`xiaomi-ocr-0:app`（老用户无缝沿用）；都未命中时接受任何包含 `xiaomi-ocr-0` 的标签。
`POST /api/model/serve` 只做对接（幂等），缺失时返回带安装指引的错误。

## 目录结构

```
python/
  run.py            # 三平台统一启动器：.venv 自愈 + 装依赖 + 启动 core/server.py；--stop 手动关闭
  README.md
  core/             # 核心模块（包）
    server.py          # 入口：HTTP、SSE 进度、PDF 作业、导出、模型状态接口
    ocr_pipeline.py    # 模型客户端（OpenAI 兼容 / Ollama）+ OCR/KIE/VQA/PDF 流水线
    model_manager.py   # Ollama 探测与对接（不拉起、不停止、不导入）
    requirements.txt   # Pillow、pypdfium2（推理走 Ollama，无需 SDK）
    vendor/            # 内联依赖（与仓库实现逐行一致：finalize_document 等）
  web/              # 独立前端（原生 JS + 自带 KaTeX，可离线；与 go/web 同一套）
  tests/            # wire 快照测试（unittest，假模型接缝，无需 Ollama）
  out/              # PDF 作业缓存（gitignore）
```

根目录只保留 `run.py`、`README.md` 两个文件；入口是 `core/server.py`，由 `run.py` 拉起。

## 换电脑运行（已实测）

把 `python/` 整个文件夹拷到新电脑（**跳过 `.venv/` 和 `out/`**——虚拟环境绑定原机器的系统与
Python，跨系统必坏；`run.py` 检测到不可用的 `.venv` 会自动重建），
新机器装好 Ollama 并 `ollama pull longwayxu/xiaomi-ocr-0` 后按「启动方法」操作即可。
例如：`rsync -a --exclude .venv --exclude out python/ user@host:~/xiaomi/python/`。
`--stop` 只使用系统自带工具（macOS/Linux：lsof/ss/fuser；Windows：netstat/taskkill）。
