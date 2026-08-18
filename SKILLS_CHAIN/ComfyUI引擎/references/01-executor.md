# 01 · 执行底座：comfy-cli 是引擎，MCP 只是壳

> 来源：2026-08-08 Comfy 官方 docs（docs.comfy.org/agent-tools）+ SkillsMP comfyui Agent Skill 实测 + 本会话调研。

## 定案
- **官方 Comfy Local MCP 本质就是 comfy-cli 的壳**：官方文档原话 "each tool shells out to the comfy command, so comfy-cli is the engine"。Local MCP 每个工具 = 带 `--where local` 调 `comfy` 命令；已于 **2026-06-29 进入 public beta**（首个生产级 MCP 服务器，Claude/Codex/Hermes/Cursor/WorkBuddy 可直接调 ComfyUI 生态，依赖 Comfy Cloud 付费 GPU）。
- **Comfy Cloud MCP**：已 public beta，远程 GPU、免本机算力，需 Comfy 账号+积分 → 仅作「本机 GPU 忙时」**远程溢出通道**（默认关）。
- **社区 MCP**（artokun/comfyui-mcp 等）：181 tools 控制平面，可选但引三方依赖——本引擎不依赖，核心路径不采用。
- **SkillsMP 实测结论**：官方 CLI 擅长安装/服务管理，但 workflow 执行支持极少，**参数注入/监控/下载必须由 REST/WS 层补**。

## 双层执行模型（本引擎采用）
| 层 | 角色 | 负责 | 何时 |
|---|---|---|---|
| `comfy-cli`（默认·引擎） | `comfy run` / `comfy --json validate` / `comfy run --print-prompt` / `comfy jobs watch` / `comfy download` / `comfy launch` / `comfy node` / `comfy free` / `comfy system-stats` | 安装·启动·停止·节点·模型·基础 run+校验+释放显存 | 检测到 `comfy` 在 PATH（本机 1.13.0 已装） |
| `HTTP/WS`（互补·控制层） | `POST /prompt` + WS `executing{node:null}` + `/history` + `/view` | 边界参数注入落地 / 实时监控 / 输出下载 / 批量 | cli 不覆盖的精细控制 |

## 关键 API 事实（0.30.0）
- 路由双前缀 `/xxx` 与 `/api/xxx` 均可用。
- `POST /prompt` 支持 `client_id` / `prompt_id`（规范小写连字符 UUID）/ `partial_execution_targets` / `front` / `extra_data`。
- **完成信号**：WS 事件 `executing{node:null}` 是可靠完成信号（history 落盘后才发，需 client_id）；HTTP 轮询 `/history/{prompt_id}` 兜底（10s 间隔）。
- 取产物：`/history outputs` 遍历全部媒体键（images/videos/gifs/audio）→ `/view?filename=...&subfolder=...&type=output` 下载。
- `POST /interrupt {"prompt_id":...}` 定向打断；`comfy free` / `POST /free` 释放显存（批量/连续生成后必做，见 references/02 OOM 降级链）。

## 参数注入：边界契约 + 引擎内部注入（v1.4.3 起）
- **调用方只传「子图节点暴露的可改参数」**：先用 `comfy.py inspect --workflow <wf>` 看某工作流暴露了哪些（如 303 暴露 `text/text_1/aspect_ratio/megapixels`），按子图节点**真实标题**（如 `B站UP（程序员萝卜）`）+ 这些暴露名注入。示例：`--overrides '{"B站UP（程序员萝卜）":{"text":"...","text_1":"...","aspect_ratio":"16:9 (Widescreen)"}}'`。
- **绝不碰子图内部**：调用方不传内部节点 id / ResolutionSelector 枚举 / KSampler 的 steps/cfg 等任何子图内部细节——那些是工作流作者预设的最优值。
- **引擎负责落地**：`comfy.py` 先 `comfy run --print-prompt` 展开子图拿到含内部节点的 API prompt，再按每个边界参数的**类型/标签语义**映射到内部节点注入（如 正向 text → CLIPTextEncode(Positive)、`aspect_ratio` → ResolutionSelector），**不读 `definitions/`、无全局参数黑名单**。未暴露的参数按该工作流契约报错拒绝。
- **为何必须展开后注入**：comfy-cli 无头展开**不采纳子图实例的 `widgets_values`**（实测：改实例顶层 widget 值后展开，内部节点仍是定义里的旧值），所以引擎必须在展开后的内部节点上注入才能让改动生效（这也是 v1.3.0 当年必须往展开后内部节点注入的原因）。

## 子图（subgraph）工作流展开（v1.3.0 起 · 2026-08-09 实测，v1.4.3 改为边界驱动注入）
- **现象**：303/299/Klein/H3 系（305 文生/图生/306）工作流均为**子图嵌套格式**——顶层 `nodes` 只有 2~3 个（SaveImage + UUID 型子图占位），真正的 CLIPTextEncode/KSampler 藏在 `definitions` 里。
- **展开**：`comfy.py` 的 `get_api_prompt()` 自动 `comfy run --print-prompt` 拿展开后的 API prompt（节点 id 形如 `17:6`）；正/负 CLIPTextEncode 按 `_meta.title` 含 "Positive"/"Negative" 区分。
- **边界→内部映射（v1.4.3）**：调用方只给边界暴露参数（如 303 的 `text`/`text_1`/`aspect_ratio`），引擎按参数类型/标签语义落到对应内部节点（正向 text→CLIPTextEncode(Positive)、`aspect_ratio`→ResolutionSelector），保存 `*.patched_api.json`（**临时目录**，避免污染 workflows 被索引误扫）后 `comfy run --wait` 直跑。`inspect` 命令只打印顶层节点 + 暴露参数，不碰 `definitions/`。
- **用法**：导演引擎调用前先 `inspect` 查该工作流暴露参数，再 `--overrides '{"子图节点真实标题":{"暴露参数名":"值"}}'` 注入；引擎自动展开 + 按边界契约落到内部节点。这是双池闭环（S-A 意图 → S-T 翻译 → 任意工作流）的底层保障。

## 工作流预设封装（所有工作流通用铁律 · v1.4.3 重构）
- **核心原则**：调用方 ONLY 传「子图节点暴露的可改参数」；**不解析子图内部**。不同工作流暴露不同外层参数（303 暴露 text/text_1/aspect_ratio/megapixels，某工作流可能还暴露 seed/width 等），引擎不预设任何参数名清单——"能不能改"由工作流顶层暴露决定。
- **画幅由 `--aspect` 统一传入**：`comfy.py run --workflow <wf> --aspect 16:9` 内部映射到 `ResolutionSelector` 的 `aspect_ratio` 枚举（如 `16:9 (Widescreen)`）。调用方不拼内部枚举。
- **无全局黑名单**：不再用 `PRESET_BLOCKLIST` 之类硬拦参数名（不同工作流可用参数本就不同，全局清单是错的）。未暴露的参数按该工作流契约报错（"未暴露参数 X，其暴露参数=[...]"）。
- **预设可变需求走工作流变体**：如某工作流默认与场景不符，应回到 ComfyUI UI 中把该参数**提升为子图暴露参数**，或另存为 `* -fast` / `* -quality` / 画幅变体，**不要运行时 patch 内部节点**。
- **已知边界**：303 顶层未暴露 `seed` → 新方案下 303 无法直接设随机种子（符合不解析子图；需要则在 ComfyUI 提升 seed 为暴露参数）。

## 错误枚举（统一回写）
`SERVER_DOWN`（端口不通） / `AUTH` / `MODEL_MISSING` / `NODE_MISSING` / `OOM`（→ 调优引擎降级） / `NO_OUTPUTS` / `TIMEOUT`（按模型超时阈值表） / `INVALID_WORKFLOW`。

## 迁移备忘
- 新工作流一律直接喂 UI 格式 JSON（`comfy run` 客户端转 API），**不自写 UI→API 转换器**（官方转换稳得多；旧技能手写转换器经验仅作降级参考）。
- 想暴露给外部 MCP 客户端时，再考虑封装 stdio MCP 接口（官方 Local MCP 公开后一行可切）。
