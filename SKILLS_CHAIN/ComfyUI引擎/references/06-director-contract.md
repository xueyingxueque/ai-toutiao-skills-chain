# 06 · 导演引擎对接（G-01/G-03/G-04 映射与调用）

> 本引擎 = 本机**统一生图生视频执行底座**；Agent导演引擎 = 上层编排（剧本/分镜/质检决策），调用本引擎出图/出视频。
> 本篇是「导演引擎 G 编号 → 本引擎工作流」的映射契约 + 调用/回写协议（衔接 `04-extensibility.md` §5 边界声明）。
> 权威语言规范 = 本文件（06-director-contract，G-01 生视频 / G-03 生图映射与调用）。原导演引擎 `11-gen-engine-contract.md` 已并入本文件。

---

## 1. G 映射表（导演引擎需求 → 本引擎工作流）

工作流文件根：`<COMFYUI_ROOT>/user/default/workflows/`；完整清单按本引擎 `workflow_index.json` 查（READY 优先）。

| 导演引擎 G | 需求 | 工作流文件 | 实测（2026-08-09 全量测试） |
|---|---|---|---|
| **G-03** 生图·质量王 | 写实 / 中文文字 / 角色参考图 | `1-图像生成/1-文生图/303-2512文生图.json` | ✅ OK 39s/张 |
| **G-03** 生图·快通道 | 批量 / LoRA 风格化 | `…/299-ZIT-INT8-文生图.json`（批量版 `299-ZIT-INT8-批量文生图.json`） | ✅ OK 12s/张（批量 284s） |
| **G-03** 生图·Klein | 图编 / 换脸 / 重绘 / 外扩等 9 模式 | `…/flux.2-klein-9B工作台.json` | ✅ OK 3s |
| **G-01** 生视频·文生 | 文生视频（短剧 / 舞蹈 / 连续） | `2-视频生成/MiniMaxH3-视频流/文生视频/305_h3_文生视频.json` | ✅ OK；92s@冒烟降档 / **222s@10s竖屏(4步512×896)** |
| **G-01** 生视频·图生(首尾帧) | 关键帧/定妆图生成动态（FL2VA·首+尾帧） | **`0-Agent常用/308-加速-FL2VA.json`**（加速默认优先）/ `0-Agent常用/305-FL2VA.json`（高质量） | ✅ 链路校验（**默认优先** 308-加速-FL2VA）；核心参数 duration(秒)/prompt/noise_seed/width/height/first_frame/last_frame，见 SKILL §0.4 |
| **G-01** 生视频·图生(单首帧) | 单图推进微动态（I2V·仅首帧） | **`0-Agent常用/308-加速-I2V.json`**（加速）/ `0-Agent常用/305-I2V.json`（高质量） | ✅ 链路校验；核心参数同上，只传首帧（305-I2V 用 114、308-I2V 用 122） |
| **G-01** 生视频·参考 | 多图参考锁角色（REF2VA 类） | `…/MiniMaxH3-视频流/全能参考/306_3图参考视频.json`（307 同系） | ✅ OK 132s（307: 48s） |
| **G-01** 生视频·加速LORA | 4步极速预览/快出（308 turbo） | `…/MiniMaxH3-视频流/308-加速LORA/308-文生视频V1.json`（+图生视频V1/全能参考V2） | ✅ OK（steps=8 + turbo LoRA 0.7，08-11 抖音热舞全量验证） |
| **G-04** 图生视频 | 图片转视频（推进 / 微动态） | `…/数字人导演台/302-图片转视频.json` | ⚠️ FAIL（400 参数，LoadAudio 已修待重测） |
| 放大·视频 | 动态镜头求稳（FlashVSR） | `…/视频放大-FlashVSR.json` | ⚠️ FAIL（模型下载网络超时） |
| 放大·视频 | 快 / 保真（RTX VSR） | `…/视频放大-RTX-VSR.json` | ⚠️ FAIL（4K 视频显存不足；图片版 OK 3s） |
| 放大·图片 | 快 / 保真（RTX VSR） | `…/图片放大-RTX-VSR.json` | ✅ OK 3s |
| 放大·图片 | 极致画质（SeedVR2） | `…/图片放大-SeedVR2.json` | ✅ OK 27s |
| 后处理 | 补帧 / 调色 / 拼接 | 05 后处理链（RIFE / LUT / ffmpeg） | — |

> ⚠️ **路径注意**：用户重排过 workflows 目录，H3 系在 `MiniMaxH3-视频流/`（不是旧的 `04-文生视频/`）。G 映射以 `workflow_index.json` 当前绝对路径为准。

---

## 2. 调用协议（导演引擎幕四标准路径）

### 2.1 单条生成

```bash
cd <SKILLS_ROOT>/ComfyUI引擎/scripts
python comfy.py health   # 路由 Step1：ComfyUI 服务通？显存余量？

python comfy.py inspect --workflow "<COMFYUI_ROOT>/user/default/workflows/1-图像生成/1-文生图/303-2512文生图.json"   # 先查该工作流暴露了哪些可改参数
python comfy.py run --workflow "<COMFYUI_ROOT>/user/default/workflows/1-图像生成/1-文生图/303-2512文生图.json" \
  --aspect 16:9 \
  --overrides '{"B站UP（程序员萝卜）":{"text":"<正向提示词>","text_1":"<负向提示词>","aspect_ratio":"16:9 (Widescreen)"}}' \
  --output-dir <out> --timeout 4000 [--dry-run]
```

- **overrides 定位（边界契约）**：调用方 ONLY 传「子图节点暴露的可改参数」——先用 `inspect` 查某工作流暴露了哪些（如 303 暴露 `text/text_1/aspect_ratio/megapixels`），按子图节点**真实标题**（如 `B站UP（程序员萝卜）`）+ 这些暴露名注入；**绝不传内部节点 id / ResolutionSelector 枚举 / KSampler 的 steps/cfg**。引擎展开后按边界参数的类型/标签语义落到内部节点（正向text→CLIPTextEncode(Positive)），**不读 definitions/、无全局参数黑名单**；未暴露的参数按该工作流契约报错。
- **★ 子图封装铁律（所有工作流通用）**：调用方不解析子图内部；只传外层暴露参数（**不同工作流暴露不同**）。需要不同预设应**在 ComfyUI 提升为暴露参数或另存工作流变体**，不要运行时 patch 内部节点。
- **生视频超时（2026-08-15 实测修订）**：H3 305 I2V 5s（124 帧@24fps）在 4070S 12GB 实际 **15-25min/段**（非早期估的 7min）；`--timeout` 必须 **≥4000**（900/2400 会 wrapper 提前超时，后端任务继续跑但拿不到结果）。批量多段逐段提交，勿同时压队列。
- **链式真连续**：段间「尾帧 → 下段首帧」串行跑，段间 `comfy.py free` 释放显存（G-01 连续舞 / G-04 长视频）
- **画幅 / 预设变体**：画幅统一由 `--aspect` 传入（引擎内部映射到 ResolutionSelector 枚举，调用方不拼内部枚举）；如工作流需要不同预设（快慢档/横竖屏），**在 ComfyUI 中提升为暴露参数或另存为专用工作流变体**，不要运行时 patch 内部节点

### 2.2 批量

- 当前 `--batch shots.json` 为**声明态（待实测，cmd_run 尚无 batch 分支）**——稳定路径 = **导演引擎侧循环逐条 `run`**（串行 + 段间 `free`），不依赖未实现参数
- shots.json 目标格式（引擎实现后）：`[{"workflow":"…json","overrides":{…},"output_dir":"…"}, …]`

---

## 3. 回写协议（对齐导演引擎 §0 统一错误枚举）

- **成功**：stdout `{"status":"success","prompt_id":"…","outputs":[{"file":"…","node_id":"9","type":"image|video"}],"elapsed_s":42}`；产物已落 `--output-dir`
- **失败**：`error{type, reason, fix}`（本引擎枚举：`NO_COMFY_CLI` / `NO_OUTPUTS` / `OOM` / `MODEL_MISSING` / `NODE_MISSING` / `TIMEOUT` / `SERVER_DOWN` / `RUN_FAILED` 等）；导演引擎侧映射为统一枚举 `oom / invalid_param / model_missing / service_down / timeout / unknown`
- **实测时长必回写**：导演引擎用 `elapsed_s` + ffprobe 实测更新 storyboard `t_in/t_out`（防声画错位——最高频翻车点）

---

## 4. 模式覆盖边界（诚实标注）

| 状态 | 工作流 |
|---|---|
| ✅ OK·实测跑通 | 303 文生图 / 299 文生图（含批量）/ Klein 工作台 / H3 文生·图生·306 三图参考·307 / 短剧流 / 266 LTX 文生 / Wan2.2 T2V / Animate 动作迁移×4 / 283 2D转360 / SAM3 图·视频抠图 / RTX-VSR·SeedVR2 图放大 / ReActor 换脸 / 数字人 V6·V8·V9 |
| ⚠️ 待界面调参 | 302-图片转视频（400 参数，LoadAudio 已修待重测）、LTX 图生/导演系、动作迁移 255-300 系、视频放大 4 件套（显存/下载/参数） |
| ✅ 实测跑通 | **H3 REF2VA 专用工作流（305_h3_全能参考视频 / 308_全能参考视频V2）**——2026-08-11 抖音热舞全量实测 6 组合（5/8/10s × 305/308）全部 ✅ 跑通（含此前 RUN_FAILED 的 308_REF2VA，经 comfy.py 覆盖注入路由修复后整批复验通过）；**FL2VA（首尾帧）仍 ⬜ 未就绪**（导演引擎暂用「链式 I2V」替代真连续）；306 三图参考仍可作 REF2VA 类替代 |

---

## 5. 实测基线（2026-08-12 全量重扫 · 111 工作流 / 实跑 OK 48；核心耗时见下表）

权威基线 = `workflow_index.json`（`test_state==OK` 的条目），本节只摘常用核心：

| 工作流 | 耗时 | 备注 |
|---|---|---|
| 303-2512文生图 | 39s/张 | 中文文字最强 · 常用 |
| 299-ZIT-INT8-文生图 | 12s/张 | 快通道 · 常用 |
| flux.2-klein-9B工作台 | 3s | 单节点全家桶 |
| 305_h3_文生视频 | 92s(冒烟降档) / **222s(10s竖屏4步512×896)** | 常用核心 · H3 采样参数见下 |
| 305_h3_图生视频 | 78s | 常用核心 |
| 306_3图参考视频 | 132s | 参考图锁角色（REF2VA 类替代） |
| MiniMaxH3单场景短剧流V1 | 394s | 数字人短剧 |
| 266-LTX23-INT8-文生视频 | 112s | LTX 快档 |
| wan2_2_14B_T2V _加速 | 349s | Wan2.2 T2V |
| 283-2D转360视频 | 148s | 360 工具 |
| 273-SAM3视频抠图 | 169s | 视频抠图 |
| 图片放大-RTX-VSR | 3s | 放大快通道 |
| 图片放大-SeedVR2 | 27s | 极致画质 |

### H3 采样调参要点（2026-08-10 实测 + 全网调研 · 12GB 卡 · 两条路径）

> ⚠️ **核心：H3 有两条路径，steps 天差地别**
> - **路径A 基础版（305/307/全能参考）**：INT8 基础蒸馏模型，官方默认 **steps=20**。**不带 LoRA 时 4 步会糊**（实测：4步512×896 画质差，20步清晰）→ 不挂 LoRA 必须 15-20 步。
> - **路径B 308 加速 LORA 版**：加载 `minimax_h3_fl2v_lightx2v_turbo_4step_v0.1_comfy`（Kijai lightx2v FL2V 蒸馏 v0.1 预览，~1.3GB，**无需自定义节点**，直接 LoraLoaderModelOnly 直挂）→ **steps=4（LoRA 设计值）/ 本机实测 8 步达标**（2026-08-11 大魔王实测：4 步画质差，308 工作流已改 steps=8，8s≈6min）。这是「4步」的来源，不是基础模型。

#### 路径A · 基础版（305/307/全能参考，不带 LoRA）
- **steps**：**20（质量底线）**。可降到 15（社区平衡档，快 ~25%）/12（轻降质）。**<8 不可（糊）**，除非挂 Turbo LoRA。
- **sampler**：`res_multistep`（官方默认）/ `euler`；**scheduler 保持 `simple`**。
- **分辨率**：**512×896 竖屏（0.46MP）生成 + RTX VSR 放大**（低分辨率出片后放大补细节，比强制 native 大分辨率划算）；576×1024 重 28%、1280×736 重 3.7×（单段 7min），非必要不用。
- **duration**：→ 帧数 = `max(5, round(d*24))` snap 17 网格；**5s≈124帧、10s≈243帧**。5s=310s、10s≈600s（20步512×896）。
- **慢/糊自查**：糊 → steps <15 → 恢复 20；慢 → 分辨率>1MP / duration>10s / 20步大分辨率。
- 305 已调优（steps20/512×896），备份 `305_h3_文生视频.json.bak_20260810`。

#### 路径B · 308 加速 LORA 版（加速版 · 本机实测 steps=8 达标）
- **核心参数**（取自 `308-文生视频V1.json` 实测 + 社区共识 · 2026-08-10 全网蒸馏 + 本机 2026-08-11 实测）：
  - **steps**：**本机 8 步达标**（大魔王实测：4 步画质差，改 8 步后 8s≈6min 画质可接受）；社区共识「试镜头 4 / 成片 6-8」（larryvrh 本人 + 网易/腾讯/微博多源：「6 到 8 步才是当前画质的舒适区」；4 步「明显偏软」，且 InfoQ/Reddit 反馈人体结构、运动 Anomaly 可能退化）
  - **LoRA strength = 0.7**（308 工作流实测值；Kijai 建议 0.75，社区 larryvrh v4 建议 1.0——lightx2v 版偏低更自然）
  - **sampler = `res_multistep`**（308 工作流实测）；Kijai 测试建议 `er_sde` / `sa_solver`（社区 turbo 推荐）
  - **scheduler = `simple`**（固定）
  - 模型链：`minimax_h3_fl2va_pruned_int8_convrot`（INT8 基础）+ `LoraLoaderModelOnly` 加载 turbo LoRA
- **速度（本机 4070S 12GB 实测 2026-08-10 · 统一 pytorch-cross-attention 档）**：308 4 步 5s ≈ **250-260s**（冷加载首跑 246.7s / 换 seed warm 256.8s），出片 124 帧@24.8fps 正常（非黑帧 mean≈102-109）；对比 305 基础版 20 步 5s（sage warm 676s）→ turbo 提速 ≈ **2.6×**（非社区传 5×：那是纯采样步数比，12GB 卡 + VAE 解码 + 注意力后端摊薄提速）。社区 RTX 5090（大显存）4 步 48s 仅供参考。⚠️ 早前「预估 60-90s」低估约 4×，已修正为实测值。**测耗时务必换 seed 避开 ComfyUI 结果缓存**（同 prompt+同 seed+同 duration 会秒回缓存）。⚠️ 2026-08-11 抖音热舞全量实测（pytorch 后端·工作流原生分辨率·同中文提示词）刷新了本行旧数：308_T2V 8步 5s=**187.5s** / 305_T2V 20步 5s=**899s** → T2V 提速 ≈**4.8×**（旧「sage warm 676s / 2.6×」为旧后端估计，以下全量实测表为准）。
- **全量实测基线（2026-08-11 · 抖音热舞 · 18 视频 · 中文三字段 T2V/I2V + 六段式 REF2VA 提示词 · comfy.py 修复后统一 API 展开+精确注入 · 段间 `comfy.py free`）**：本机实测生成耗时（s，端到端 wall time，含 comfy.py 调用+采样+VAE 解码）：

  | 模式 | 305(20步) 5/8/10s | 308(8步) 5/8/10s | 308 提速 |
  |---|---|---|---|
  | T2V | 899 / 1823 / 2753 | 188 / 345 / 484 | ≈4.8–5.7× |
  | I2V | 957 / 1933 / 2909 | 435 / 838 / 1276 | ≈2.2–2.3× |
  | REF2VA | 450 / 826 / 1201 | 211 / 364 / 508 | ≈2.1–2.4× |

  **（分钟换算）** 305_T2V≈15/30/46 · 308_T2V≈3.1/5.8/8.1 · 305_I2V≈16/32/49 · 308_I2V≈7.3/14/21 · 305_REF2VA≈7.5/14/20 · 308_REF2VA≈3.5/6.1/8.5（单位 min，按 5/8/10s 顺序）。

  **场景推荐（基于上表实测，本机 4070S 12GB）**：
  - **快预览 / 分镜试拍 / 运镜验证**：上 **308(8步)**，T2V 最快（5s≈3min / 10s≈8min）。先出小样定运镜，再上 305 成片。
  - **成片 / 画质优先（舞蹈·短剧·连续运动）**：上 **305(20步)**——T2V/I2V 运动更稳、人体结构更准（10s T2V≈46min / I2V≈49min，单段可接受；多段批量需排期）。
  - **锁角色多图参考（REF2VA）**：角色一致性要求高时上 REF2VA；**308_REF2VA 最快（5s≈3.5min / 10s≈8.5min）**，质量够用优先 308，成片级再上 305（10s≈20min）。
  - **单图动态 / 定妆图推进**：用 I2V；308_I2V 10s≈21min、305_I2V 10s≈49min。
  - **节奏参考**：308 全系单段 ≤9min（10s 内），适合交互式快速迭代；305 单段 7.5–49min，适合后台批量排产。
  - ⚠️ **305_T2V 10s≈46min 是单机最慢项**，长连续多段务必串行 + 段间 `comfy.py free`，并预留显存（空闲约 3.4GB）。

  ffprobe 实测视频时长 5.17 / 8.0 / 10.12s（与设定 5/8/10s 一致）；产物体积 1.1–3.9MB。308 提速随模式差异显著：**T2V 最突出**（305 T2V 20 步极慢，2753s@10s），I2V/REF2VA 约 2.3×（305 这两条 20 步本就不算慢）。⚠️ 旧「跑酷 1027.7s / 239.9s / 4.3×」为 bug 期占位数据，已作废，以上表为准。**中文提示词画面还原度 > 英文**（大魔王实测，本机 H3 用中文版，字段名保留英文）。
- ⚠️ **运镜教训（2026-08-11 大魔王反馈「画面运镜很差」）**：单镜「中远景横移跟拍」运镜太弱 → 成熟范本写法 = **多镜硬切 + 时间码 + 机位高度 + 运镜目标 + 物理细节（视差/水花/物理规律）**。范本：腾讯实测动作片（`<ENGINE_ROOT>/成熟作品提示词范本_腾讯动作片_20260810.txt`）+ 官方 Vaporwave 模板（308 默认）。**一镜一运镜不叠；运镜=运动类型+幅度+速度+目标 自然嵌入**（base-en.txt §4.3）。
- **质量取舍**：4 步「明显偏软」(larryvrh 本人语)，运动/Anatomy 可能退化(InfoQ/Reddit 用户反馈)；**正式成片必上 6-8 步**（网易/腾讯/微博共识）。**v0.1 是预览版，FL2V 质量优先，Ref2V 蒸馏在路上**。
- **社区来源**：comfyui-wiki.com(2026-08-07 lightx2v FL2V)、Kijai/MiniMax-H3_comfy（comfy 转换版）、larryvrh/MiniMax-H3-Turbo-Lora（v4 替代版，需 ComfyUI-MiniMax-H3-Turbo 自定义节点 + strength 1.0 + 6-8步）。
- ⚠️ **308 vs larryvrh v4 区别**：308 用 `LoraLoaderModelOnly` 直挂，**无需自定义节点**；larryvrh v4 需 `ComfyUI-MiniMax-H3-Turbo` 节点 + Turbo Sampler + strength 1.0 + 6-8步。

> 更新纪律：每次真实出片「参数 vs 结果」写回 `memory/`；新工作流跑通 → **`sync_workflow_index.py` 合并测试状态 + 本表补实测耗时**（动态同步，见 `07-workflow-index.md`）。

---

## 6. G 映射校验流程（工作流会变，映射要跟索引走）

1. 每次调度前：读 `workflow_index.json` 找 G 对应意图（`定位`/`场景` 匹配）且 `test_state==OK` 的工作流。
2. 路径以索引 `path` 字段为准（用户重排目录后 gen+sync 刷新）。
3. 首选工作流 FAIL/缺模型 → 用同定位的 OK 替代（如 G-01 参考：306 替代 FL2VA）。
4. 用户测通新工作流 → `sync_workflow_index.py` → 本契约无需手改（G 表是意图映射，索引是状态真相）。
