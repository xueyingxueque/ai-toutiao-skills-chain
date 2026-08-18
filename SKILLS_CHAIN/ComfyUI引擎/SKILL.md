---
name: ComfyUI引擎
displayName: ComfyUI引擎 · 本地 ComfyUI 全控总控（出图/出视频/工作流驱动/自动调优维护）
version: 1.4.8
agent_created: true
type: engine
tags:
  - comfyui
  - stable-diffusion
  - flux
  - wan2.2
  - image-generation
  - video-generation
  - 本地部署
  - 4070s
  - comfy-cli
  - agent-control
  - tuning
  - maintenance
description: >
  本地 ComfyUI 全控引擎（Agent 直接驱动本机 ComfyUI，RTX 4070S 12GB / Windows，服务
  127.0.0.1:8188）。一句话需求 → 路由决策 → 提交工作流 → 轮询 → 回写出图/出视频。 执行底座 = 官方 comfy-cli（自带
  UI→API 转换/校验/轮询/下载，是官方 Local MCP 的底层引擎） + 自写 HTTP/WS
  层（边界参数注入落地/监控/批量）。内置三闭环：★调优引擎（启动档/量化库/加速栈 +
  自动降级）、★维护引擎（升级+快照回滚+健康检查+节点/模型补齐）、★进化闭环（test-prompts 驱动 +
  经验回写）。契约式工作流：workflow JSON 即契约，丢进目录→重扫索引→自动可调用，零代码扩展。 对接
  Agent导演引擎：本引擎是导演引擎的**统一生图生视频执行底座**——导演引擎只做编排决策， 所有图像/视频实际生成一律经本引擎。
trigger: 本地出图, 生视频, ComfyUI, ComfyUI工作流, 跑工作流, 批量出图, 文生图, 图生图, 图生视频, 文生视频, 高清放大,
  换脸, 动作迁移, 调优ComfyUI, 升级ComfyUI, 维护ComfyUI, 自动出片, comfy run
---

# ComfyUI引擎 v1.4.8

**一句话**：让 Agent 直接驱动本机 ComfyUI 出图/出视频的通用总控引擎——薄执行层 + 三闭环（调优/维护/进化）+ 契约式工作流。**v1.0.0 为全新架构**，不继承旧 comfyui 技能任何假设。

> 硬件：RTX 4070 SUPER 12GB GDDR6X · Windows · ComfyUI **v0.32.0**（2026-08-11 稳定版，commit c2bcbecd8） · 服务 http://127.0.0.1:8188
> 版本态势（2026-08-14 升级）：本机 ComfyUI 已升级至 **v0.32.0**（2026-08-11 稳定版，含 LTX 2.5 原生支持 / Qwen-Image 3.0·3.0 Pro 节点 / 最低 PyTorch 2.7 / MiniMax-H3 VAE 优化）；上游更新 tag 已到 v0.33.x（开发版，未采用）。回滚锚点 = 旧 commit `7d11ec31c`。升级实录见维护引擎。
> 本机环境：comfy-cli **1.13.0** 已装（1.11.0+ 已 agent-first：管道/重定向输出默认 JSON 信封，本引擎 `get_api_prompt` 已兼容解析）；ComfyUI-Manager 独立版 4.2.2（`/v2/` API）；torch cu130 硬件激活
> 定位：本机**统一生图生视频引擎**——文生图/图生图/文生视频/图生视频/数字人/放大/换脸等全部经本引擎；导演引擎为上层编排，调用本引擎执行

---

## 0 · Agent 快速上手（调用前必读）

> 本节能让 Agent **不读任何 reference** 就完成「判断服务 → 选工作流 → 跑通」三件最关键的事。细节看对应 reference。

### 🚀 0.0 快速启动 ComfyUI（Agent 直启，复制即用）

> 其他 Agent 调本引擎前，先确保 ComfyUI 已起。**无头直启（不开浏览器，最适合 Agent）**：

```powershell
# 1) 探活：有返回即已起（HTTP 200）
curl -s -m 5 http://127.0.0.1:8188/system_stats

# 2) 未起则无头启动（正确 .venv + 统一调优参数 + 自动停旧实例 + 健康检查，不开浏览器）
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\AITools\comfy-agent\start_comfyui.ps1"

# 3) 等就绪：重复第 1 步直到返回 200（通常 20~40s，视 custom_nodes 数量）
```

- **人类入口**（会弹浏览器）：双击桌面 **「ComfyUI 启动.bat」**，或 `powershell ... launch_comfyui.ps1 -Profile video`。
- 两个入口最终都调用同一个无头工人 `start_comfyui.ps1`；区别仅在于 `launch_comfyui.ps1` 末尾多一步 `Start-Process` 开浏览器。Agent 请用上面的无头版。
- 完整启动铁律 / 调优参数 / 进程架构，见 **§0.2**。

### 0.1 本机怎么用 ComfyUI（Agent 的三种通道）

| 通道 | 是什么 | 本引擎用不用 | 何时用 |
|---|---|---|---|
| **① comfy-cli**（官方 `comfy` 命令） | 自带 UI→API 转换/校验/轮询/下载；也是官方 Local MCP 的底层引擎 | ✅ **核心执行路径** | 一切 run/校验/释放显存/节点管理 |
| **② HTTP/WS**（自写控制层） | `POST /prompt` + WS 监听 + `/history` + `/view` | ✅ **互补控制层** | comfy-cli 不覆盖的边界参数注入落地/监控/批量 |
| **③ Comfy MCP / 本机连接器** | Comfy MCP **2026-06-29 public beta**（官方点名支持 **WorkBuddy** / Claude / Codex / Hermes / Cursor，直调 Comfy Cloud 付费 GPU）；官方 **Local MCP 仍私测**；社区本地 MCP 可选；本机另有 WorkBuddy 连接器 `comfyui-local` 对接本地 8188 | ⚪ 不主用 | MCP 作「本机 GPU 忙时远程溢出」；连接器作替代入口 |

**决策**：本引擎统一走 **① + ②**（保留 comfy-cli 精细控制 + 离线可跑），③ 仅可选溢出。**入口脚本永远是 `scripts/comfy.py`**，它内部自动选 comfy-cli 或 HTTP/WS（含子图工作流自动展开）。

> **comfy-cli 1.11.0+ 新能力（维护/进化闭环可逐步接入）**：`comfy validate`（跑前按 live `object_info` 校验图，避免白跑）、`comfy jobs wait`（批量作业阻塞等待）、`comfy preview`（图→缩略 / 视频→contact sheet / 音频→波形）、`comfy skills`（内置运维技能）、`comfy setup` 向导。管道输出默认 JSON 信封，本引擎 `get_api_prompt` 已兼容解析（`type=="envelope" → data.prompt`）；如需文本输出设 `COMFY_OUTPUT=pretty` 或 `--no-json`。

### 0.2 ComfyUI 启动判断（每次跑前先判断）

```
跑工作流前，第一步永远是「判断 ComfyUI 起没起」：

1) 探活：python comfy.py health
   → 看输出 server:true / version / vram_free_gb
   → 或直连 http://127.0.0.1:8188/system_stats

2) 分支：
   ├─ server:true 且有 checkpoint  → 已启动，直接进 §3 工作流程
   └─ server:false / 端口不通      → 未启动，按下面启动

3) 启动（Agent 无头直启，复制即用；禁止手动拼 main.py 参数）：
   powershell -NoProfile -ExecutionPolicy Bypass -File "D:\AITools\comfy-agent\start_comfyui.ps1"
   · 该无头工人脚本：停旧实例 → 正确 .venv python（torch cu130）→ 拼统一调优参数 → 独立后台进程 → 健康检查（**不开浏览器**，适合 Agent）
   · 人类入口（会开浏览器）：`powershell ... launch_comfyui.ps1 -Profile video` 或双击桌面「ComfyUI 启动.bat」
   · 档位 video/flux/sdxl/batch 仅日志标识，参数已统一，不影响行为

4) 启动档定稿参数（2026-08-10 黑图真凶锁定）：
   --use-pytorch-cross-attention --cache-lru 1 --reserve-vram 1
   （智能显存 / async offload 保持默认开；~~--use-sage-attention~~ 已移除——对 Qwen-Image/AuraFlow 生图输出纯黑图）

5) 进程架构注意：父 .venv 进程 + 子 uv-cpython-3.11 进程是**一对合法实例**
   （子进程才是真监听 8188 者），勿当重复实例误杀。
```

> 为什么不能手动拼参数：易走错解释器（uv shim）、进程不独立、漏掉自动停旧+健康检查、重定向触发 tqdm stderr `OSError [Errno 22]`。详见 references/02 §0 启动铁律。

### 0.3 常用工作流查询表（快速选流）

> 权威全量 = 引擎根 `workflow_index.json`（`test_state==OK` 优先）。下表摘**高频核心**，路径相对 `<COMFYUI_ROOT>/user/default/workflows/`。

| 意图 | 推荐工作流 | 路径（相对 workflows/） | 状态·实测 | 备注 |
|---|---|---|---|---|
| 文生图·质量王 | 303-2512 文生图 | `0-Agent常用/303-2512文生图.json`（Agent 统一入口；原版 `1-图像生成/1-文生图/…`） | ✅ 39s/张 | 中文文字最强 |
| 文生图·快通道 | 299-ZIT-INT8 文生图 | `1-图像生成/…/299-ZIT-INT8-文生图.json` | ✅ 12s/张 | 批量版 284s |
| 图编/换脸/重绘 | flux.2-klein-9B 工作台 | `1-图像生成/…/flux.2-klein-9B工作台.json` | ✅ 3s | 9 模式全家桶 |
| 文生视频·质量 | 305 H3 文生视频 | `2-视频生成/MiniMaxH3-视频流/文生视频/305_h3_文生视频.json` | ✅ 222s@10s竖屏 | steps=20 成片 |
| 文生视频·极速 | 308 文生视频V1 | `…/308-加速LORA/308-文生视频V1.json` | ✅ 188s@5s | steps=8 + turbo LoRA 0.7 |
| **图生视频·首选(首尾帧·加速)** | **308-加速-FL2VA** | `0-Agent常用/308-加速-FL2VA.json` | ✅ 链路校验 | **默认优先**：加速版(308)+首尾帧(FL2VA)；核心参数 `duration`(秒)/`prompt`/`noise_seed`/`width`/`height`/`first_frame`/`last_frame`，见 §0.4 |
| 图生视频·首尾帧·高质量 | 305-FL2VA | `0-Agent常用/305-FL2VA.json` | ✅ 链路校验 | 高质量版(305)+首尾帧；无 `lora_name`（308 才有） |
| 图生视频·单首帧·加速 | 308-加速-I2V | `0-Agent常用/308-加速-I2V.json` | ✅ 链路校验 | 加速版+单首帧（少尾帧 LoadImage）；核心参数同 FL2VA |
| 图生视频·单首帧·高质量 | 305-I2V | `0-Agent常用/305-I2V.json` | ✅ 链路校验 | 高质量版+单首帧；无 `lora_name` |
| 多图参考锁角色 | 306 三图参考视频 | `…/全能参考/306_3图参考视频.json` | ✅ 132s | REF2VA 类 |
| 多图参考·极速 | 308 全能参考视频V2 | `…/308-加速LORA/308_全能参考视频V2.json` | ✅ 211s | REF2VA turbo |
| 短剧流 | MiniMaxH3 单场景短剧流V1 | `…/…/MiniMaxH3单场景短剧流V1.json` | ✅ 394s | 数字人短剧 |
| 图生视频·单图推进 | 302-图片转视频 | `…/数字人导演台/302-图片转视频.json` | ⚠️ FAIL 待重测 | 400 参数 LoadAudio 已修 |
| 图片放大·快 | 图片放大-RTX-VSR | `…/图片放大-RTX-VSR.json` | ✅ 3s | |
| 图片放大·极致 | 图片放大-SeedVR2 | `…/图片放大-SeedVR2.json` | ✅ 27s | |
| **视频放大·推荐** | **RTX-VSR** | `…/视频放大-RTX-VSR.json` | ✅ **27s@5s(4x→4K UHD)** | 40 系原生 Tensor Core，最快；`quality=ULTRA`+`scale=4` 实测 |
| 视频放大（画质天花板，慢） | SeedVR2 | `…/视频放大-SeedVR2.json` | ⚠️ FAIL | 老架构 `ResizeImageMaskNode` numpy CPU OOM（5s×24fps×2x 92.9 MiB）→ 见新架构工作流 `utility_seedvr2_3b_int8_upscale_video.json`（官方模板，需改用 `SeedVR2LoadDiTModel`+`SeedVR2VideoUpscaler`） |
| 视频放大（流式，需下载） | FlashVSR | `…/视频放大-FlashVSR.json` | ⚠️ FAIL | 缺 4 权重（DiT 2.5GB+TCDecoder 0.3GB+VAE+TinyLQ_proj，HF 下载~3GB）→ 12GB tiny 档适配 |
| 换脸 | ReActor 换脸 | `…/ReActor换脸.json` | ✅ OK | |
| 视频抠图 | 273-SAM3 视频抠图 | `…/273-SAM3视频抠图.json` | ✅ 169s | |

> 完整 48 个 OK 工作流 + 缺模型/失败明细见 `workflow_index.json` 与 references/07。

### 0.4 常用功能调用示例（Agent 直抄，已实测校验）

> 🔴 **★ 写词来源铁律**：**本引擎只执行生成，不负责写词**。`prompt` / `text` 字段必须是**上层技能产出**——
> - 生图 prompt → 来自【千问图像提示词工坊】（check_prompt 通过）
> - 生视频 H3 prompt → 来自【MiniMaxH3视频引擎】（validate_prompt 通过）
> **禁止在本引擎示例里自行填 prompt 直接跑**——`prompt` 不是让你现编的，是引用上层技能词。以下示例的 `"prompt":"..."` 占位符替换为技能产出词。

> 所有调用走 `scripts/comfy.py`。**Agent 常用工作流统一放 `0-Agent常用/`**（305=高质量版 / 308=加速版；FL2VA=首尾帧 / I2V=单首帧，两两组合 4 个文件）。H3 图生视频工作流的顶层节点 **title 全为 null**，override 的 key 用**节点 id**（或唯一 type），不靠标题。先 `inspect` 拿真实契约，再只传暴露参数。
>
> **H3 核心参数（用户定）**：`noise_seed` / `duration`(秒) / `height` / `width` / `first_frame` / `last_frame` / `prompt`。其中 **`duration` 语义=秒**：引擎检测到工作流含 `ComfyMathExpression`（表达式 `round(a*24)`+17k+5 网格对齐）时，把 duration 注入 `PrimitiveFloat` 源头，由表达式换算成帧数喂给 H3（如 5 秒 → 124 帧）；**无换算链路的老工作流**回落 `value_1→length`（帧数）旧逻辑。UI 暴露名可能是 `value_1`，Agent 传 `duration` 引擎自动归一化。

**① 图生视频·308-加速-FL2VA（首尾帧·加速版，默认优先）**

```bash
PY="<COMFYUI_ROOT>/.venv/Scripts/python.exe"
COM="<SKILLS_ROOT>/ComfyUI引擎/scripts/comfy.py"
WF="<COMFYUI_ROOT>/user/default/workflows/0-Agent常用/308-加速-FL2VA.json"

"$PY" "$COM" run --workflow "$WF" \
  --overrides '{
    "105": {"prompt":"视频运动描述","width":1344,"height":768,"duration":5,"noise_seed":0,"lora_name":"<加速LoRA文件>"},
    "122": {"image":"首帧.png"},
    "123": {"image":"尾帧.png"}
  }' --output-dir outputs
```

- `105` = 核心 H3 节点：`prompt`(运动/画面描述) · `width`/`height`(分辨率，默认1344×768) · **`duration`(秒，经 ComfyMathExpression 换算帧数；UI 暴露名 `value_1`)** · `noise_seed`(随机种子) · `lora_name`(308 专属加速 LoRA)
- `122` = 首帧 LoadImage · `123` = 尾帧 LoadImage（均经 `image` widget 传入；**引擎按节点 id 精准注入，互不串**）
- `92`(SaveVideo) 暴露 `filename_prefix`/`format`/`codec`，要改输出名/格式再补 `"92": {...}`

**② 图生视频·305-FL2VA（首尾帧·高质量版，无 lora_name）**

```bash
"$PY" "$COM" run --workflow "<COMFYUI_ROOT>/user/default/workflows/0-Agent常用/305-FL2VA.json" \
  --overrides '{"105": {"prompt":"...","duration":5,"noise_seed":0}, "114": {"image":"首帧.png"}, "122": {"image":"尾帧.png"}}' \
  --output-dir outputs
```

- 高质量版（305）**无 `lora_name`**；FL2VA=首尾帧（`114`=首帧 / `122`=尾帧，注意 305 的帧节点 id 与 308 不同）。
- **I2V=单首帧**变体（`305-I2V.json` / `308-加速-I2V.json`）：只有一个 LoadImage（305-I2V 用 `114`、308-I2V 用 `122`），H3 `last_frame` 为 null，只传首帧即可。

**③ 图生图·303（对照，正负向提示词）**

```bash
"$PY" "$COM" run --workflow "<COMFYUI_ROOT>/user/default/workflows/1-图像生成/1-文生图/303-2512文生图.json" \
  --overrides '{"B站UP（程序员萝卜）": {"text":"正向提示词","text_1":"负向提示词","aspect_ratio":"16:9 (Widescreen)"}}' \
  --output-dir outputs
```

> 边界契约铁律（v1.4.x 核心）：调用方 **ONLY 传子图节点暴露的可改参数**；不同工作流暴露不同（303 暴露 text/text_1/aspect_ratio，308 暴露 prompt/duration/width…，305 同 308 但无 lora_name）；引擎展开后按节点 id / 类型 / 别名语义落到内部节点（如 `duration→PrimitiveFloat`(秒→帧换算)、`prompt→MiniMaxH3ImageToVideo`），**不读 definitions、无全局黑名单**；未暴露参数按契约报错。帧（LoadImage）按节点 id 原地注入，多同类节点不串。

---

## 1 · 快速路由（一句话分流）

```
用户要出图 / 出视频 / 跑工作流？
└─ 一律经本引擎（统一生图生视频执行底座）
    ├─ 生图（文生图/图生图/放大/换脸）→ 303/299/Klein/任意工作流
    ├─ 生视频（文生视频/图生视频/数字人/长视频链式）→ MiniMax-H3/Wan2.2/VACE
    ├─ 调优/排障 → 调优引擎（tune.py）+ references/02
    ├─ 升级/维护 → 维护引擎（maintain.py）+ references/03
    ├─ 加新工作流 → 丢进 workflows 目录 → gen_workflow_index.py 重扫 + sync_workflow_index.py 合并测试状态（references/07）
    └─ 工作流状态变了（用户测通/补模型）→ sync_workflow_index.py 一键刷新索引（references/07）
导演引擎等上层编排技能调用本引擎作为执行底座（接收分镜包/参数表批量出片）。
```

## 2 · 核心能力

| 能力 | 入口 | 说明 |
|---|---|---|
| 健康检查 | `scripts/comfy.py health` | comfy 在 PATH？ComfyUI 服务通？至少一个 checkpoint？ |
| 跑工作流 | `scripts/comfy.py run --workflow wf.json` | 优先 `comfy run`（UI 格式直吃，客户端转 API）；HTTP 层做产物下载/监控/批量；参数注入由 comfy.py 展开后按边界契约落到内部节点 |
| 校验 | `scripts/comfy.py run --dry-run` | `comfy --json validate` + `comfy run --print-prompt`，不 POST |
| 查外层契约 | `scripts/comfy.py inspect --workflow wf.json` | 只打印顶层节点 + 各自**暴露的可改参数**（诚实的"外层契约"发现工具，不解析子图内部）；调用前用它确认某工作流到底能改啥 |
| 参数注入 | `run --overrides '{"子图节点标题":{"text":"...","text_1":"...","aspect_ratio":"16:9 (Widescreen)"}}'` | **边界契约（所有工作流通用）**：调用方 ONLY 传「子图节点暴露的可改参数」——先用 `inspect` 看某工作流暴露了哪些（如 303 暴露 text/text_1/aspect_ratio/megapixels），按子图节点真实标题 + 这些暴露名注入；**绝不碰内部节点 id / ResolutionSelector 枚举 / KSampler 的 steps/cfg**。引擎展开后按边界参数的类型/标签语义映射到内部节点注入（如 正向text→CLIPTextEncode(Positive)），**不读 definitions/、无全局参数黑名单**；未暴露的参数按该工作流契约报错拒绝 |
| 批量 | `run` 循环逐条（**`--batch` 声明态/未实现**，cmd_run 尚无 batch 分支） | 分发镜/参数表批量出片：稳定路径=导演引擎侧循环逐条 `run`（串行 + 段间 `free`），见 06 §2.2 |
| 调优 | `scripts/tune.py` | 启动档/量化库/加速栈 + OOM 自动降级链 + 基线入库 `tuning_profile.json` |
| 维护 | `scripts/maintain.py` | 升级（git pull / comfy node update-all）+ **快照回滚** + 健康检查 + 节点/模型补齐 |
| 工作流索引 | `scripts/gen_workflow_index.py` | 扫描 → `workflow_index.json`（READY/NEED_PLUGIN/NEED_MODEL/BLOCKED） |
| 索引同步 | `scripts/sync_workflow_index.py` | **合并全量测试结果** → 索引加 `test_state`（OK/FAIL/SKIP_MODEL）+ 实测耗时 + 定位/场景；用户测通新工作流后必跑 |

## 3 · 工作流程（一次跑通闭环）

1. **路由**：按「1 · 快速路由」定位意图 → 本引擎内选模块执行；导演引擎编排的跨引擎任务直接接收分镜包/参数表。
2. **启动判断**：先走 **§0.2**——`comfy.py health`；未启动 → 委托 `launch_comfyui.ps1 -Profile <档>`（**禁止手动拼 `main.py` 参数**，见 references/02 §0 启动铁律）。
3. **选工作流**：`workflow_index.json` 按意图选——**`test_state==OK` 优先**（真出过片），其次 `state==READY`（静态可加载，`test_state=UNKNOWN` 需 dry-run 校验）；没有 → 用户提供/新建，丢进 `workflows/` 重扫（gen + sync）。
4. **校验**：`comfy.py run --dry-run --workflow wf.json` → 红点/缺模型 → 维护引擎补齐（registry 装节点 / 百度网盘补模型）。
5. **查契约 + 参数注入 + 提交**：先用 `comfy.py inspect --workflow wf.json` 看该工作流暴露了哪些可改参数；`--overrides` 只传这些**边界暴露参数**（按子图节点真实标题 + 暴露名，如 303 的 `{"B站UP（程序员萝卜）":{"text":"...","text_1":"...","aspect_ratio":"..."}}`）；**绝不传内部节点 id / ResolutionSelector 枚举 / KSampler 的 steps/cfg**——引擎展开后按边界契约落到内部节点，**不读 definitions/、无全局参数黑名单**，未暴露的参数会按工作流契约报错；画幅统一走 `--aspect`（简写→枚举）→ `comfy run`。
6. **轮询**：`comfy jobs watch` 阻塞到 terminal；HTTP 层 WS 监听 `executing{node:null}` + 10s `/history/{prompt_id}` 兜底。
7. **取回产物**：`/history outputs` 遍历全部媒体键（images/videos/gifs/audio）→ `/view` 下载到输出目录；回写 JSON（prompt_id / 文件 / 尺寸 / 耗时）。
8. **沉淀**：真实「参数 vs 结果」写回 `memory/`；新踩坑第 2 次出现补 references；基线进 `tuning_profile.json`。

## 4 · 输出规范

- **成功**：JSON 到 stdout：`{"status":"success","prompt_id":"...","outputs":[{"file":"...","node_id":"9","type":"image|video","filename":"..."}],"elapsed_s":42}`；同时把产物落盘。
- **失败**：统一错误枚举 `error{type,reason,fix}`（如 `NO_OUTPUTS`/`OOM`/`MODEL_MISSING`/`NODE_MISSING`/`TIMEOUT`/`SERVER_DOWN`），不吞错。
- **诚实标注**：未实测的命令/参数标「待实测」，不写「已验证」。

## 5 · References（按使用时机）

| 时机 | 文件 | 内容 |
|---|---|---|
| 执行 | `references/01-executor.md` | comfy-cli 引擎 + HTTP/WS 互补层；MCP 只是壳；边界契约+引擎内部注入 + 子图自动展开 |
| 调优 | `references/02-tuning.md` | 启动档定稿（pytorch-cross-attention）+ 量化库 + 加速栈 + OOM 降级链 + 黑图真凶复盘 |
| 维护 | `references/03-maintenance.md` | 升级 + 快照回滚 + 健康检查 + 节点/模型补齐 + 维护日历 |
| 扩展 | `references/04-extensibility.md` | 契约式工作流索引 + Mute/Bypass 分支拆分 + 模板策略 + 编排解耦 |
| 质量 | `references/05-quality-pipeline.md` | 高质量视频/图片自动生成管线（三档预设 + 后处理链） |
| 对接 | `references/06-director-contract.md` | ★导演引擎对接：G-01/G-03/G-04 工作流映射 + 调用/回写协议 + 实测基线（含 308 入库） |
| 索引 | `references/07-workflow-index.md` | ★工作流索引动态同步：test_state 字段含义 + 同步流程 + 当前状态快照（111 条） |

## 6 · 三闭环（本引擎自带）

- **调优闭环**：监控真实指标（耗时/显存/质量）→ OOM 自动降级 → 慢则试加速栈 → 基线回写 `tuning_profile.json`。
- **维护闭环**：升级前必 Snapshot → git pull / comfy update → 同步 pip 依赖 → 出问题一键回滚。
- **进化闭环**：每次真实出片「参数 vs 结果」写回 `memory/`；错误第 2 次出现即补对应 reference；`test-prompts.json` 可喂「知识蒸馏总引擎」进化模块一键迭代（含非生图任务诱饵，防误调用）；用户纠正决策立即沉淀；模板连用 3 次成功升默认。

## 7 · 注意事项

- **执行底座定案**：comfy-cli 是引擎，HTTP/WS 层做 cli 不覆盖的精细控制（边界参数注入/监控/批量）。Agent 调用 ComfyUI 另有官方通道 Comfy MCP（2026-06-29 public beta，依赖 Comfy Cloud 付费 GPU）+ 本机 `comfyui-local` 连接器，详解见 §0.1 ③；**本引擎仍不把 MCP 当核心执行路径**（保留 comfy-cli 精细控制 + 离线可跑）。
- **Mute/Bypass 无法经 API 表达**（issue #4028）：含分支的工作流拆成多份 UI 文件，运行时按意图选。
- **registry-only 安装**：只 `comfy node install <registry-id>`，禁 git clone 第三方。
- **★ 子图封装铁律（所有工作流通用）**：调用方 ONLY 传「子图节点暴露的可改参数」——先 `inspect` 看某工作流暴露了哪些（**不同工作流暴露不同**：303 暴露 text/text_1/aspect_ratio/megapixels，某工作流可能还暴露 seed/width 等）。**绝不碰内部节点 id / ResolutionSelector 枚举 / KSampler 的 steps/cfg** 等任何子图内部细节。引擎负责把边界参数展开后按「类型/标签」语义落到内部节点（如 正向text→CLIPTextEncode(Positive)、aspect_ratio→ResolutionSelector），**不读 definitions/、无全局参数黑名单**；工作流没暴露的参数，引擎不注入（按该工作流契约报错拒绝）。需要不同预设（快慢两档/横竖屏）应**在 ComfyUI 中提升为暴露参数或另存工作流变体**，而不是运行时 patch 内部节点。
- **重大结构变更报大魔王拍板**；跨引擎任务先给整体 pipeline 计划再分步执行。
- **诚实边界**：`comfy update` / `comfy node update-all` / async offload / NVFP4 均**待本机实测**，执行前先 `--help` 验证，失败回退 git pull / Manager 前端。

## 8 · 版本记录

| 版本 | 日期 | 主要变更 |
|------|------|---------|
| v1.0.0 | 2026-08-09 | **全新架构**（知识蒸馏总引擎蒸馏产物）：删旧 comfyui 技能（备份 `<ENGINE_ROOT>/旧comfyui技能备份_20260809.zip`）；执行底座定案 comfy-cli 引擎 + HTTP/WS 互补层；三闭环（调优/维护/进化）+ 契约式工作流索引；四 scripts + 五 references + test-prompts.json |
| v1.0.1 | 2026-08-09 | **身份重定位（大魔王指令）**：删「§4 12GB 显存铁律」（已调优，内容下沉 references/05 + tuning_profile）；删除全部「走专项引擎 G-01/G-02/G-03」路由引用，定位从「兜底总控」翻转为「统一生图生视频执行底座」；§5→§4 重编号；test-prompts 删 t06/t07/t08 反路由诱饵（与「生图生视频一律调用本引擎」冲突） |
| v1.1.0 | 2026-08-09 | **对接导演引擎（大魔王指令：本地生图/生视频方案统一经本引擎执行）**：新增 `references/06-director-contract.md`——G 映射表（G-01 生视频→`305_h3_文生视频/图生视频.json`、G-03 生图→`303-2512/299-ZIT/Klein` 工作流、G-04→`302-图片转视频`、放大→RTX-VSR/FlashVSR）+ 调用协议（`comfy.py run --workflow` + overrides 注入 + 链式段间 free）+ 回写协议（对齐导演引擎统一错误枚举 + 实测时长必回写）+ 模式覆盖边界（FL2VA/REF2VA 需补工作流文件）+ 实测基线表；同步：导演引擎侧 11 号契约 §1 矩阵/§2.4/§4.3/§5 更新、能力矩阵 G-01/G-03/G-04 指向本引擎 |
| v1.2.0 | 2026-08-09 | **工作流动态索引（119 全量实测落地）**：① 新增 `scripts/sync_workflow_index.py`——合并 `<ENGINE_ROOT>/comfy_scan/coverage_results.json`（全量冒烟测试）→ `workflow_index.json` 每条目加 `test_state`（OK/FAIL/SKIP_MODEL/UNKNOWN）+ `elapsed_s` + `test_error` + `定位/场景`；用户测通新工作流 → 更新测试结果 → 跑 sync 一键刷新（**非一成不变**）② 新增 `references/07-workflow-index.md`（索引字段/同步流程/状态快照 OK 49·FAIL 40·SKIP_MODEL 30）③ §2 选工作流逻辑改 `test_state==OK` 优先 ④ 06 契约 G 映射表刷新实测基线（H3 文生 92s/图生 78s/306 参考 132s、303≈39s、299≈12s、Klein 3s）+ 修正 H3 路径（`MiniMaxH3-视频流/`，非旧 `04-文生视频/`）+ 新增 §6 映射校验流程；同步：导演引擎 11 号契约 §1/§2.4/§4.3 实测基线更新 |
| v1.3.0 | 2026-08-09 | **子图工作流自动展开 + 锚点注入打通（双池闭环底层保障）**。实测发现 303/299/Klein/H3 系工作流均为**子图嵌套格式**（顶层 nodes 只有 SaveImage + UUID 占位，真节点在 definitions 里）→ 旧 `apply_overrides` 锚点注入全部失效。修复：`scripts/comfy.py` 新增 `is_subgraph_workflow`/`get_api_prompt`/`apply_overrides_api`——检测子图格式自动 `--print-prompt` 拿展开 API prompt → 按 class_type + `_meta.title` 注入 → `comfy run --wait` 直跑；正负 CLIP 按 title 区分；`seed:-1` 自动转正随机（catalog 校验 seed>=0）。`references/01-executor.md` 新增「子图工作流自动展开」小节。导演引擎双池闭环（S-A 意图 → S-T 翻译 → 任意工作流语义锚点注入）就此打通，首张巨构克苏鲁图经标准 CLI 路径 49.3s 验证出图。**版本纪律修正**：frontmatter 从 1.1.0 直升 1.3.0（v1.2.0 漏同步 frontmatter） |
| v1.3.1 | 2026-08-09 | **gen_workflow_index 模型缺失误报修复**。原实现把「工作流里 LoadImage/Loader 节点引用的文件名」**直接当缺失模型，从不查磁盘**——导致 REF2VA 系列模型齐全的 305_h3_全能参考 永远标 NEED_MODEL。修复：`scripts/gen_workflow_index.py` 加 `MODEL_DIR_MAP`（节点类型→models 子目录）+ `model_missing()`（磁盘存在性检查），模型文件在 = 不算缺失；索引新增 `missing_models` 字段区分「真缺模型」与「缺输入素材示例图」。重扫 READY 20→32，305_h3_全能参考视频 模型缺失清零（剩余仅为工作流内 LoadImage 默认示例素材图，运行时被 overrides 覆盖不影响使用）。**实证**：用户本机 REF2VA 系列（ref2va pruned / qwen3vl 32B / audio-vae / video-vae）全部在位，之前 NEED_MODEL 纯属误报 |
| v1.3.2 | 2026-08-09 | **API 锚点注入两条静默失效 bug 修复**。Vox 实跑踩坑：①`prompt/negative`（WIDGET_KEYS 里的 UI widget 名）未映射到 CLIPTextEncode 的真实 input key `text` → 子图分支下 `apply_overrides_api` 注入静默失效，跑的是工作流默认值（Vox 纸艺板首版出的是 303 默认模板图）；②`seed=-1` 自动随机化只覆盖 KSampler 的 `seed` 字段，没覆盖 RandomNoise 的 `noise_seed`（H3 图生视频走 RandomNoise，catalog min 0 校验拒收）。修复：`scripts/comfy.py` 新增 `_resolve_input_key()`（字段别名映射 `prompt/negative → text`），注入逻辑重构：seed 类字段名（含 `seed`/`noise_seed`）走自动随机、其它字段走别名解析。单元验证两条全过 + Vox 实跑验证通过。**教训**：API 格式的 input key 与 UI widget 名不一致时必须显式映射；H3/RandomNoise 等非 KSampler 节点的 seed 字段名差异需要覆盖 |
| v1.3.3 | 2026-08-10 | **升级 ComfyUI 到 origin/master (7d11ec31c) + H3 加速 LORA 版(308)用法入库**。① 维护引擎实跑：本地 v0.30.0-4(9a9fdb1) → origin/master 7d11ec31c（领先 v0.31.0 的 10 提交滚动版，torch 2.9.1+cu130 满足 pytorch≥2.7），24s 启动无回归，回滚锚点 9a9fdb1；03-maintenance 补升级实录+稳定版vs滚动版策略。② 调优引擎：02-tuning 新增「版本红利」段（H3 int8_convrot VAE / EasyCache 音频修复 / VAE 优化#15446 / res_multistep 提速 / 更多采样器），EasyCache 提速对 H3 安全可用。③ H3 用法双路径入库：06-director-contract §H3 调参要点区分 **路径A 基础版(steps=20 不带LoRA)** vs **路径B 308 加速LORA版(steps=4+strength 0.7+res_multistep+simple)**，补社区依据（lightx2v FL2V v0.1 Kijai 建议 strength 0.75/4步/er_sde 或 sa_solver；larryvrh v4 替代版需自定义节点 strength 1.0+6-8步）；G-01 映射新增 308 加速LORA 行。④ 同步导演引擎 11 号 §2.4 H3 采样参数补 308 加速版路径。社区来源：comfyui-wiki.com(2026-08-07)/Kijai/MiniMax-H3_comfy/larryvrh/MiniMax-H3-Turbo-Lora。 |
| v1.3.4 | 2026-08-10 | **统一启动档 + 黑图真凶锁定 + H3 Turbo 8 步社区共识(全网蒸馏三轮实验)**。① **大魔王指令：调优不再区分视频/图片档**，`start_comfyui.ps1` 去四档(sdxl/batch/flux/video)合并为统一档，`-Profile` 参数仅日志标识不再影响参数，保留 `launch_comfyui.ps1 -Profile <x>` 调用兼容；统一档注释固化「智能显存保持默认开」「async offload 默认开保留」原则。② **黑图真凶锁定(用户报「生图全黑」三轮对照实验)**：第一轮曾误判 `--disable-smart-memory` 为根因(实际只是嫌疑)；**真凶 = `--use-sage-attention` 对 Qwen-Image/AuraFlow 生图输出纯黑图**(同 303-2512 工作流：sage 下 PNG mean=0.0/std=0.0/100%黑像素；切 `--use-pytorch-cross-attention` 立即正常 PNG mean=68.2/std=55.8 输出完整亚洲女性肖像)。社区早有同警告(qumge 启动旗标库「Sage gives black output on some models」+ SECourses Patreon「Sage may reduce quality or cause black output on some models rarely」)。**统一参数定稿 = `--use-pytorch-cross-attention --cache-lru 1 --reserve-vram 1`**。③ **H3 Turbo 8 步社区共识蒸馏**：larryvrh 本人 + 网易/腾讯/微博多源一致「试镜头 4 步 / 出成片 6-8 步」，4 步「明显偏软」+ InfoQ/Reddit 反馈人体结构/Anatomy 退化；06-director-contract §H3 路径 B 参数从「4-8 有用，6-8 更好」明确为「试镜头 4 / 成片 6-8」。④ **v0.31.0 async offload / pinned memory 默认开**(PR #10953，2025-12 起 NVIDIA 全卡)：本机 H3 慢 2.2 倍合理解释(模型 12GB 装得下时无收益但有调度开销)，社区 issue #11081 同反馈；03-maintenance 新增 §1.1 沉淀；本机策略保留默认开(关掉 Flux OOM 风险)，追 H3 速度待专项测 `--disable-async-offload`。⑤ **诚实修正**：之前对黑图根因误判(曾归于 disable-smart-memory)已在 02-tuning 修正为 sage；frontmatter 同步 1.3.2→1.3.4。蒸馏来源：qumge.com/en/skills/artokun/comfyui-mcp/comfyui-launch-flags(June 2026 验 cli_args.py)/ SECourses Patreon / DeepWiki / ComfyUI LTS / comfyui-wiki / 网易/腾讯/微博/InfoQ/Reddit。 |
| v1.3.5 | 2026-08-12 | **工作流索引重扫 + 308 入库 + Comfy MCP 公测文案修正（用户指令：查最新信息升级 + 输出已记录工作流）**。① `workflow_index.json` 重扫同步（gen_workflow_index + sync_workflow_index）：扫描目录从 119(08-09，含大量重复/失效/已删条目) → **111 真实工作流**（剔除 16 个 `health_report_v4.json` 旧体检兜底的幽灵条目，其磁盘 path 已不存在）；实测分布刷新为 **OK 48 / FAIL 30 / SKIP_MODEL 28 / UNKNOWN 5**。② **308 加速LORA 三件套正式入库**（08-11 抖音热舞全量 5/8/10s 已验）：`308-文生视频V1/308-图生视频V1/308_全能参考视频V2.json` 标 OK（elapsed 187.5/434.8/210.8s），其中 308_REF2VA 为原 bug 工作流修复后复验通过；注入数据来自 `results_dance_full.json`（非编造），经 `coverage_results.json` 合并入索引。③ **SKILL.md §6 修正过时说法**：「官方 Local MCP 只是壳、private test 未公开」→ Comfy MCP 已于 **2026-06-29 公测**（Claude/Codex/Hermes/Cursor/WorkBuddy 可直接调 ComfyUI 生态，依赖 Comfy Cloud 付费 GPU；本机另有 WorkBuddy `comfyui-local` 连接器）；本引擎仍不把 MCP 当核心执行路径（保留 comfy-cli 精细控制）。④ 07-workflow-index.md §3 状态快照同步刷新。⚠️ 升级核查结论：本地已是 origin/master 滚动版(7d11ec31c, 08-10)，**领先最新稳定版 v0.31.0(08-08)**，无升级可做；`git fetch` 当时网络被墙无法拉取。 |
| v1.4.0 | 2026-08-12 | **技能结构重构（用户指令：重构整个技能完整结构 + 前置 Agent 快速上手三件事）**。① 新增 **§0 Agent 快速上手**（0.1 三种通道 / 0.2 启动判断流程图 / 0.3 常用工作流查询表），让 Agent 不读 reference 即可完成「判断服务→选流→跑通」；② 全文逻辑顺排（§0 上手 → §1 路由 → §2 能力 → §3 流程 → §4 输出 → §5 references → §6 三闭环 → §7 注意 → §8 版本）；③ 修复 patch 堆叠遗留矛盾：02 启动参数 sage→pytorch-cross-attention 定稿、01 MCP「未公开」→public beta、03「§8 CHANGELOG」失效引用转正（§8 现存在）、04 过时目录(0-常用速查)与 169→111、06 308「待测」→OK 且 119/OK49→111/OK48、07 FAIL 40→30 内部矛盾；④ `tune.py` STARTUP 档对齐 pytorch-cross-attention；⑤ 进化闭环描述随结构归并到 §6。frontmatter 1.3.4→1.4.0。 |
| v1.4.3 | 2026-08-14 | **全链路体检版本同步（用户指令：深度核对每条链路）**——标题版本同步 frontmatter 1.4.3（此前版本号已前置、标题未同步）；无 SKILL 结构内容变更，实质变更见 v1.4.2。同时 `scripts/concat_firstlast.py`（首尾帧拼接去第 0 帧）确认在库。 |
| v1.4.1 | 2026-08-13 | **工作流预设参数封装收口（用户指出其他 Agent 反向解析 303 内部 ResolutionSelector / KSampler）**。① `scripts/comfy.py` 新增 `--aspect` 高层开关 + 内部 `ASPECT_MAP`（唯一真相源映射 ResolutionSelector 枚举）+ `画幅` 语义锚点，调用方禁止在 overrides 中注入 `width/height/aspect_ratio`；② SKILL.md §2/§3 与 `references/06-director-contract.md` 改写契约：只注入 prompt/seed/lora/image，工作流预设（画幅/steps/cfg/sampler/scheduler）由工作流文件自身决定；③ `references/01-executor.md` 新增「工作流预设封装」小节，明确禁止运行时 patch 采样参数，必要时另存工作流变体；④ 用户截图证实的反向解析行为被阻断，默认 B站 16:9 hero 预设不再要求调用方理解内部枚举。frontmatter 1.4.0→1.4.1。 |
| v1.4.2 | 2026-08-13 | **子图封装从「303 特例」升级为「全局铁律」（用户指令：所有工作流都应封装、不容许进子图改预设）**。① `scripts/comfy.py` 新增 `PRESET_BLOCKLIST`（width/height/aspect_ratio/megapixels/multiple/steps/cfg/sampler_name/scheduler/denoise）+ `cmd_run` 校验：调用方注入任一预设参数**直接报错退出**（不只是文档约定）；② SKILL.md §2/§3/§7 与 `references/01-executor.md`/`06-director-contract.md` 全部从「303 特定」改写为「所有工作流通用」；③ 新增全局铁律说明：子图内部参数视为预设最优值，需要不同预设应另存工作流变体而非运行时 patch。frontmatter 1.4.1→1.4.2。 |
| v1.4.3 | 2026-08-13 | **注入机制重构：废弃全局参数黑名单，改为「边界契约 + 引擎内部注入」（用户指令：禁止方式不对，不同工作流可用参数不一样，应不解析子图、外面能用的才能改）**。① 删除 `PRESET_BLOCKLIST` 及旧「展开后按 class_type 反查内部节点」的 API 注入路径；② 新增 `comfy.py inspect`——只打印顶层节点 + 各自暴露的可改参数（诚实的外层契约发现工具，不解析子图内部）；③ 新注入流程：调用方 ONLY 传子图节点暴露的参数（按真实标题 + 暴露名，先用 inspect 查），引擎 `comfy run --print-prompt` 展开后按边界参数的「类型/标签」语义映射到内部节点注入（正向text→CLIPTextEncode(Positive)、aspect_ratio→ResolutionSelector），**不读 definitions/、无全局黑名单**；未暴露的参数按该工作流契约报错；④ `--aspect` 保留为糖衣（简写→ResolutionSelector 枚举）；patched 文件改写临时目录避免污染 workflows 被索引误扫。**关键实测发现**：comfy-cli 无头展开**不采纳子图实例的 widgets_values**，故纯「只改边界 widgets_values」无法生效——引擎必须在展开后注入内部节点才能让改动落地（这也是 v1.3.0 当年必须往展开后内部节点注入的原因）。303 顶层未暴露 seed → 新方案下 303 无法直接设随机种子（接受，符合不解析子图）。frontmatter 1.4.2→1.4.3。 |
| v1.4.4 | 2026-08-14 | **启动方式前置 + 最新知识补充（用户指令：升级调优为最新版本 / 启动方式前置方便其他 Agent 快速调用）**。① 新增 §0.0「快速启动 ComfyUI（Agent 直启）」——无头工人 `start_comfyui.ps1` 复制即用（探活→无头启动→等就绪，**不开浏览器**），人类入口 bat/`launch_comfyui.ps1` 另行标注；§0.2 启动步骤同步指向无头版；② 补充最新知识态势：ComfyUI 稳定版已到 **v0.32.0**（2026-08-11，新增 LTX 2.5 / Qwen-Image 3.0·3.0 Pro / 最低 PyTorch 2.7）、comfy-cli **1.11.0+ agent-first**（管道/重定向输出默认 JSON 信封）、Comfy MCP 官方点名 **WorkBuddy**（Local MCP 仍私测）；③ 实测确认引擎 `get_api_prompt` 已前瞻解析 comfy-cli 1.13.0 的 JSON 信封（`type=="envelope" → data.prompt`），**无需改代码**；④ frontmatter / 标题 1.4.3→1.4.4。 |
| v1.4.8 | 2026-08-16 | **视频放大实测（用户指令：修 RTX-VSR+SeedVR2 测试画质上限 · 5秒视频 @MiniMax_H3_00100）**。① **RTX-VSR 修复成功**：5s×832×480 → 5s×**3328×1920**（4x→4K UHD），27.3s 处理（`quality=ULTRA`+`scale=4`），画质上限优秀（细节/纹理/边缘锐化明显），`workflow_index` test_state FAIL→OK，elapsed=27.3s；§0.3 视频放大行改推荐 RTX-VSR。② **SeedVR2 修复未成**：根因 = 老架构 `ResizeImageMaskNode`(id=111) lanczos numpy CPU OOM `Unable to allocate 92.9 MiB for shape (2160, 3760, 3)`（5s×24fps×2x 输入规模）；试 bilinear+multiplier=1.5/1.0 均 RUN_FAILED，模型加载 OK（VRAM 涨到 1.5GB）但工作流老架构（`SeedVR2Conditioning`/`Preprocess`/`PostProcessing`）与 `ResizeImageMaskNode` 在当前规模不适配。**修复路径**（未在本轮做）：用官方新架构模板 `utility_seedvr2_3b_int8_upscale_video.json`（`SeedVR2LoadDiTModel`+`SeedVR2VideoUpscaler`），已下 3B FP8 (~3.4GB) + VAE，`unet` 目录 symlink 已建（`seedvr2_3b_fp8_e4m3fn.safetensors`→`models/SEEDVR2/...`、`seedvr2_7b_int8_convrot.safetensors`→`models/diffusion_models/...`）；§0.3 视频放大行标注 FAIL 根因+新架构路径。③ FlashVSR/wan22-4 步暂未测（FlashVSR 缺 4 权重）。frontmatter 1.4.7→1.4.8。 |
| v1.4.7 | 2026-08-15 | **0-Agent常用 工作流入库 + duration(秒) 语义修正 + 引擎换算链路修复（用户指令：0-Agent常用 新增 Agent 常用工作流，305=高质量版/308=加速版 × FL2VA首尾帧/I2V单首帧，记录前置调用说明并通知其他 ComfyUI 底座调用方）**。① **0-Agent常用 4 工作流入库**：`305-FL2VA`(高质量·首尾帧)/`305-I2V`(高质量·单首帧)/`308-加速-FL2VA`(加速·首尾帧)/`308-加速-I2V`(加速·单首帧)，各含 `MiniMaxH3ImageToVideo`(105) + 1~2 个 LoadImage + `SaveVideo`(92)；暴露参数升级为 9~10 个（含 `unet_name`/`clip_name`/`vae_name`/`vae_name_1`，308 加 `lora_name`）。② **核心参数定案（用户定）**：`noise_seed`/`duration`(秒)/`height`/`width`/`first_frame`/`last_frame`/`prompt`。③ **duration(秒) 语义修正 + 换算链路修复（关键）**：实测发现这些工作流的 `value_1` 实为**秒**，经 `ComfyMathExpression`（`round(a*24)` + 17k+5 网格对齐）换算成帧数喂给 H3；原 `INPUT_ALIASES={"value_1":"length"}` 会把 5 秒直塞成 5 帧（0.2s）——**修复**：`map_to_internal` 检测到 `ComfyMathExpression` 链路时改注入 `PrimitiveFloat` 源头（秒），表达式换算；无换算链路的老工作流回落旧逻辑（帧数直塞）；`apply_overrides_boundary` 加 `duration→value_1` UI 别名归一化。④ 文档：§0.3 图生视频行指向 0-Agent常用 4 件套（默认优先 308-加速-FL2VA）、§0.4 示例改 duration(秒)+FL2VA/I2V 双模式、铁律行同步；frontmatter/标题对齐 **1.4.7**（顺带修正 frontmatter 1.4.6 与标题 v1.4.5 不一致）。⑤ 验证：4 工作流 dry-run 全过（duration=5→PrimitiveFloat=5、seed/prompt/width/height/帧注入正确、lora→LoraLoaderModelOnly）、303 回归无回归。 |
| v1.4.6 | 2026-08-15 | **写词来源铁律（用户：子 Agent 生图时没调用千问技能自己写词）**。§0.4 常用调用示例开头新增「🔴 ★ 写词来源铁律」——本引擎只执行生成不负责写词；生图 prompt 来自千问工坊、H3 prompt 来自 H3 引擎（均需技能校验通过）；禁止在示例里自行填 prompt 直接跑。 |
| v1.4.5 | 2026-08-14 | **H3 图生视频（305/308）调用闭环打通 + 前置调用示例入库（用户指令：研究 305/308 首尾帧图生视频、写入前置常用功能、默认优先 308）**。① 引擎修复三处视频工作流调用 bug（均经 dry-run 实测校验）：(a) `map_to_internal` 对 `prompt` 原硬路由 CLIPTextEncode（H3 无此节点）→ 改为无 CLIPTextEncode 时回落通用兜底（命中 H3 自身 `prompt` 输入）；(b) 新增 `INPUT_ALIASES={"value_1":"length"}`——H3 UI widget `value_1`(帧数@24fps) 展开后内部名为 `length`，精确别名映射；(c) `apply_overrides_boundary` 新增「普通顶层节点(str(id) 为独立 key)原地注入」分支——修复双 LoadImage（308 的 122 首帧/123 尾帧）被全局搜索错投、帧串号问题，子图实例(105)仍走语义路由不受影响。② §0.3 表新增 **308 图生视频为图生视频默认优先（首+尾帧+加速LoRA）**、305 标为单首帧；新增 **§0.4 常用功能调用示例（Agent 直抄）**——含 308(首尾帧)/305(单首帧)/303(对照) 三套已校验 override 契约（节点 id=105/122/123、value_1→length、帧经 image widget）。③ 实测结论：308=首+尾帧双 LoadImage、305=单首帧、308 多 `lora_name`；H3 `MiniMaxH3ImageToVideo` 输入 `length`(124≈5s,训练~124–362)、`width`/`height`(默认1344×768)、`first_frame`/`last_frame` 接 122/123。 |
