# Computer Use Agent — NMPA 医疗器械抓取

一个 **Computer Use（电脑操作）智能体**：通过"截图 → 多模态大模型决策 → 真实鼠标键盘执行"的循环，像人一样操作 Windows 浏览器，到国家药监局（NMPA）数据查询页搜索 **"联影"（United Imaging）** 的医疗器械并提取注册信息。

全程**不调用任何网站 API**，完全靠视觉识别 + 模拟操作完成。

---

## 技术栈

| 层 | 技术 | 作用 |
|----|------|------|
| 视觉决策模型 | **mimo-v2.5**（`api.xiaomimimo.com`，OpenAI 兼容协议） | 看截图、用 function-calling 返回下一步动作 |
| 推理/抽取模型 | **deepseek-v4-pro**（`api.deepseek.com/anthropic`） | 备用的文本推理/数据抽取（当前主循环未调用，预留） |
| 模型调用 | `openai` Python SDK | 统一走 OpenAI 兼容的 chat.completions 接口 |
| 屏幕截图 | `Pillow` (`PIL.ImageGrab`) | 抓全屏、缩放、转 base64 PNG |
| 动作执行 | `pyautogui` | 真实的鼠标点击/键盘输入/滚动/拖拽 |
| 中文输入 | `pyperclip` | 非 ASCII 文本走剪贴板 `Ctrl+V` 粘贴 |
| 运行环境 | Python 3.11+ / Windows 10·11 | — |

---

## 整体处理流程

```
┌─────────────┐   截图    ┌──────────────┐  tool_call  ┌──────────────┐  鼠标/键盘  ┌──────────┐
│ ScreenCapture├─────────►│  mimo-v2.5    ├────────────►│ ActionExecutor├───────────►│  Windows  │
│  (Pillow)    │  base64  │ (视觉+函数调用)│   动作 JSON  │  (pyautogui)  │  真实操作   │   屏幕    │
└─────────────┘          └──────────────┘             └──────────────┘            └────┬─────┘
       ▲                                                                                │
       └────────────────────────────  新一轮截图，循环往复  ──────────────────────────────┘
                          直到模型调用 done() 或达到 max_steps
```

一句话：**截图 → 模型决定点哪/输什么 → 程序执行 → 再截图**，循环到任务完成。

---

## 单步循环里每一步发生什么

`agent.py` 的 `run()` 每一轮（step）依次做以下事：

| 步骤 | 发生什么 |
|------|---------|
| **1. 截图** | `ImageGrab` 抓全屏，存 `output/screenshots/step_XXXX.png`，并缩放到 ≤1920 宽后编码为 base64 |
| **2. 卡死检测** | 把截图降到 128×72 灰度和上一帧逐像素比对：连续 3 帧几乎不变 → 标记"画面冻结"；同一个动作（坐标量化到 50px 网格）连续重复 3 次 → 标记"重复动作" |
| **2b. 强制搜索兜底** | 若**已进入网页**且**还没输入过关键词**、又触发了卡死 → 程序**绕过模型**自己执行：`点击上次点的位置 → Ctrl+A 清空 → type_text("联影") → 回车`（最多 2 次）。解决"模型死盯搜索框反复点却从不打字"的问题 |
| **3. 组装消息** | system 提示词（含动作说明、屏幕分辨率、操作规则）＋ 历史对话 ＋ 本步文字提问 ＋ 当前截图。若处于卡死状态，额外注入"换个动作/赶紧输入关键词"的恢复提示 |
| **4. 调用模型** | 把消息+截图发给 mimo-v2.5，失败自动重试 3 次，拿回带 `tool_calls` 的回复 |
| **5. 执行动作** | 解析每个 tool_call → `ActionExecutor` 用 pyautogui 真正操作鼠标键盘；动作与结果写回历史，供下一轮上下文。坐标会被钳制在屏幕范围内 |
| **6. 判定收尾** | 若模型调用 `done()` → 解析其中的 JSON 数据、存盘、结束；否则 `sleep` 后进入下一轮，直到 `done()` 或达到 `MAX_STEPS` |

### 模型可用的动作（function-calling 工具）

| 工具 | 说明 |
|------|------|
| `click(x,y,button)` / `double_click` | 在坐标点击 / 双击 |
| `type_text(text)` | 在当前光标输入文本；**中文自动走剪贴板粘贴** |
| `key_press(keys)` | 按键或组合键，如 `enter`、`ctrl+l`、`alt+left` |
| `scroll(x,y,direction,amount)` | 在指定位置滚轮滚动 |
| `drag` / `move_mouse` / `wait` | 拖拽 / 移动鼠标 / 等待加载 |
| `done(summary,data)` | 任务完成，附带提取的 JSON 数据 |

### 一次典型成功流程（实测）

```
Step 0  wait(3)               # 等页面加载
Step 1  click(996,328)        # 点中搜索输入框
Step 2  type_text("联影")     # 输入关键词  ✅
Step 3  click(1308,328)       # 点搜索按钮
Step 5  click(1516,433)       # 进入某条结果详情(查看)
...     提取字段后 done(data) # 保存结果
```

---

## 文件说明

| 文件 | 作用 |
|------|------|
| `config.py` | API 地址/密钥、模型名、步数、延时等参数 |
| `screenshot.py` | 屏幕截图、缩放、base64 编码 |
| `executor.py` | 把动作 JSON 翻译成真实鼠标键盘事件（pyautogui） |
| `llm_client.py` | 视觉模型 + 文本模型的 API 封装（OpenAI 兼容，含重试） |
| `tools.py` | function-calling 工具定义 |
| `agent.py` | 主循环：截图→模型→执行，含卡死检测与强制搜索兜底 |
| `main.py` | 入口：完整任务（自己开浏览器→导航→搜索→提取） |
| `verify_run.py` | 验证脚本：预先打开浏览器停在搜索页，直接验证搜索/提取流程 |
| `test_run.py` | 5 步快速冒烟测试 |

---

## 防卡死与容错机制

- **画面冻结检测**：连续 N 帧截图几乎一致 → 注入恢复提示，提醒模型换策略。
- **重复动作检测**：坐标量化到 50px 网格，识破"微移几像素绕过检测"。
- **强制搜索兜底**（本项目关键改进）：当模型陷入"反复点搜索框却从不输入"时，程序自动把关键词打进去并回车，确保搜索一定发生。
- **API 重试**：模型调用失败自动重试 3 次。
- **安全急停**：`pyautogui.FAILSAFE=True`——把鼠标甩到屏幕左上角即可中断；`Ctrl+C` 也可停止。

---

## 用法

```bash
# 交互模式（开始前需确认）
python main.py

# 自动开始
python main.py --auto

# 自定义最大步数
python main.py --auto --steps 50

# 验证模式：先开浏览器停在搜索页，再跑（推荐用于验证搜索/提取）
python verify_run.py
```

> ⚠️ 运行时程序会接管鼠标和键盘，请勿手动操作。把鼠标移到屏幕左上角可紧急停止。

---

## 环境依赖

- Python 3.11+，Windows 10/11
- 依赖：`openai`、`pillow`、`pyautogui`、`pyperclip`

```bash
pip install -r requirements.txt
```

---

## 输出

| 路径 | 内容 |
|------|------|
| `output/extracted_data.json` | 提取到的器械数据（含 task / summary / data / 时间戳） |
| `output/screenshots/` | 每一步的截图 `step_XXXX.png` |
| `output/logs/agent.log` | 逐步动作日志（UTF-8，含中文） |
