# 12 · 引擎对接导演引擎规划（Engine Onboarding 标准）

> **定位**：导演引擎 v2.0 = 创作决策层；生成引擎 = 执行层。本文件定义**任何生成引擎接入导演引擎生态的统一标准**——
> 新引擎即插即用，导演引擎核心零改动。配套：`00-specialties-index.md`（S-A 双池登记 + S-T 归属速查）、`导演-视觉`（S-T 工具语法池，`skills/导演-视觉/`）、项目根 `<ENGINE_ROOT>/导演引擎重构拆分清单_2026-08-08.md`。
> **权威口径**：本文件与项目根同名规划文档一致，改动以本文件/引擎侧为准，项目根副本定期同步。
> **2026-08-13 拆分后**：S-T 池已迁【导演-视觉】技能；新引擎接入契约在导演-视觉技能维护，不再登记于本引擎 11 号（已删）。

---

## 0. 一句话

**导演引擎说"拍什么"（分镜包），生成引擎说"怎么生成"（自己域内的加工）——双方只通过分镜包 + 回写协议通信。**

> **📌 派发目标快速索引**：导演引擎幕四派发的【后期 Agent】是**独立 skill**（`skills/导演后期/`），整合配音/混音/剪辑·字幕/封面四块 + 验收——新会话派发前先 `Skill: 导演后期` 装载。角色→skill 全量登记见 **§9**。

---

## 1. 生成引擎的定义与职责边界

**职责**：把导演引擎分镜包里的字段，按**自己的语言**加工成成品（MP4 / WAV / PNG / SRT）。

**三条边界（越界即不合格）**：
1. ❌ 不做创作决策——不写剧本、不分镜、不排节奏、不选景别（那是导演引擎的活）；
2. ❌ 不做质检——不判断"成片好不好看"（QC 归导演引擎）；
3. ❌ 不依赖导演引擎内部——生成引擎必须可独立运行（给输入就能出成品）。

**必备能力（输入→决策→加工→输出→自检）**：
- 输入解析：定义自己语言的输入格式（提示词/参数），能解析导演引擎给的提示词文件
- 决策：自己域内的参数档位（如 H3 的 512/768 显存档位、配音的引擎选型）
- 加工：调用底层（h3_gen.py / dub.py 这类统一入口）
- 输出：成品 + 元信息（时长/分辨率/fps/耗时）
- 自检：失败自动分类 + 修复建议

---

## 2. 生成引擎标准骨架（Skill 模板）

```
<引擎名>/
├── SKILL.md          # frontmatter 必含：name / description(定位+触发词) / version / agent_created:true
├── references/
│   ├── <引擎名>-prompt.md    # 自己的输入语言规范（提示词格式/参数速查）
│   └── error-handling.md     # 失败分类 + 修复命令
├── scripts/          # 生成器统一 CLI 入口（可被导演引擎直接调用）
└── memory/           # 本域实测经验（参数 vs 结果，hermes 纪律）
```

**统一入口要求**（导演引擎调用约定）：
- 提供 `--health`（体检依赖是否就绪）、`--dry-run`（只验输入不真正生成）
- 输出默认人类可读 + `--json` 可选；成品路径明确回写
- **版本纪律**：frontmatter version + 变更历史，任何改动同步

---

## 3. 对接协议（导演引擎 ↔ 生成引擎）

### 3.1 输入：分镜包字段消费表

导演引擎产出 `shoot_package/`（storyboard.json + prompts/ + subtitle.srt + shoot_manifest.json），各引擎消费对应字段：

| 生成引擎 | 消费 storyboard 字段 | 导演引擎生成的提示词文件 | 语言要点 |
|---|---|---|---|
| MiniMaxH3视频引擎 | `shots[].visual` + `anchors` + `<d>` 对白 | `prompts/h3_prompt.txt` | 三字段（画面+环境声+配乐），环境声必写 |
| 本地配音工坊 | `shots[].script` + `voice{role,emotion}` | `prompts/voice_jobs.json` | engine/voice/emotion/text 四要素；**voice 优先常用音色**（小欧等，见【本地配音工坊】音色说明） |
| Qwen-Image 生图 | `shots[].visual.prompt` + `anchors.style/negative` | `prompts/image_prompt.txt` | 锚点→内容→镜头→风格→物理→负面 |
| ffmpeg 剪辑合成 | `subtitle.srt` + `shoot_manifest.json` + 素材路径 | — | 时间轴对齐/字幕/卡点 |
| 表情包引擎（素材） | `shots[].stickers[]`（anchor/scale/opacity/enter/exit/show/reason） | plan.json（贴图方案，由视觉 Agent 产出） | ffmpeg overlay 合成到帧/视频；回写 file_path+实测尺寸 |

> 新引擎建好后在【导演-视觉】技能 `references/specialties/` **登记自己的消费字段 + 提示词文件格式**。

### 3.2 输出：回写协议（必须遵守）

成功回写（写回 storyboard + production-log）：
```json
{"ok": true, "file_path": "<LOCAL_D>/.../shot_001.mp4",
 "duration": 5.2, "width": 768, "height": 512, "fps": 24, "cost_time_s": 95}
```
- **`duration` 实测时长必回**——导演引擎拿它回写 `t_in/t_out`，不回写 = 声画必错位（最高频翻车点）。

失败回写：
```json
{"ok": false, "error": {"type": "oom", "reason": "显存不足", "fix": "降档 512×512 或减帧数"}}
```

### 3.3 错误协议：统一错误类型枚举

| type | 含义 | fix 方向 |
|---|---|---|
| `oom` | 显存/内存不足 | 降档（分辨率/帧数/步数） |
| `invalid_param` | 参数非法（含枚举不匹配） | 对照语言规范修正参数 |
| `model_missing` | 缺模型/权重 | 对照模型清单安装 |
| `service_down` | 依赖服务未启动（如 ComfyUI 端口不通） | 启动服务命令 |
| `timeout` | 超时 | 降档重试或换降级引擎 |
| `unknown` | 其他 | 记录现场，人工排查 |

导演引擎收到 `error` → 按降级链换引擎；连续失败 3 次 → capability-matrix 标 `degraded`。

---

## 4. 新引擎接入流程（6 步）

1. **建骨架**：按 §2 模板建 Skill（SKILL.md + references + scripts + memory）
2. **定义语言**：写自己的输入格式规范（提示词/参数），保证 `--health`/`--dry-run` 可用
3. **登记契约**：在【导演-视觉】技能 `references/specialties/` 补一节（消费字段/提示词文件/调用/回写）
4. **更新路由**：【导演-视觉】Step1-5 路由表加行；SKILL.md 路由决策树 Step3 落点补引擎；导演-视觉索引补行
5. **实测对接**：导演引擎出一条真实小样的分镜包 → 新引擎消费 → 回写 → QC 通过
6. **沉淀**：capability-matrix 记健康度与实测耗时；production-log 记一次生产；版本变更

> 导演引擎 v2.0 幕四只认「分镜包 + 引擎 ID」——**新引擎接入 = 纯登记动作，不动导演引擎核心**。

---

## 5. 参数命名映射建议（统一约定，减少对接摩擦）

导演引擎分镜字段 → 生成引擎 CLI 参数的通用命名（新引擎尽量对齐）：

| 分镜字段 | 通用参数 | 说明 |
|---|---|---|
| visual.prompt | `--prompt` | 所有引擎统一收提示词文本 |
| 规格 | `--width --height --length --steps --fps` | length=帧数 |
| 参考素材 | `--first-frame --last-frame --ref-images --ref-videos --ref-audios` | 一致性锚点落地 |
| 输出 | `--out <路径>` / `--prefix <名前缀>` | 成品落点 |
| 模式 | `--mode <枚举>` | 各引擎自己的模式枚举 |
| 自检 | `--dry-run` / `--health` | 对接验收用 |

---

## 6. 对接验收 Checklist（新引擎上线前必过）

- [ ] SKILL.md frontmatter 完整（name/description 触发词/version/agent_created）
- [ ] 语言规范已登记进【导演-视觉】技能（S-T 池，2026-08-14 并入导演-视觉）
- [ ] `--dry-run` / `--health` 可用
- [ ] 成功回写含**实测 duration**；失败回写含 `error{type, reason, fix}`
- [ ] 导演引擎路由决策树 + §5 索引已更新
- [ ] 一条真实小样全链路跑通（分镜包 → 引擎 → 回写 → QC）

---

## 7. 示例：Qwen-Image 生图引擎对接演示（走一遍 §4 流程）

**Step 1-2** 建引擎骨架 + 定义语言（提示词拼接顺序：锚点原句→内容→镜头参数→风格→物理→负面）。

**Step 3** 登记契约（11 号补一节）：
```
Qwen-Image 生图：消费 shots[].visual.prompt + anchors.style/negative
→ 生成 prompts/image_prompt.txt（每镜一段）
→ 调用：python gen.py --prompt "..." --width 1080 --height 1920 --out images/shot_001.png
→ 回写：{file_path, width, height, cost_time_s}
```

**Step 4** 更新路由：【导演-视觉】Qwen 行「执行器」列改为 `Qwen-Image 生图`；路由 Step3「AI 原创画面叙事 → Qwen 生图 → H3 图生视频」。

**Step 5** 实测：导演引擎对 8 镜漫剧分镜包生成 image_prompt.txt → Qwen 出 8 张 1080×1920 → 画风校验 → 交 H3 做 I2V。

**Step 6** 沉淀：capability-matrix 记 `ch_d: {status: ok, avg_cost: 45s/img}`；production-log 记一次。

---

## 8. 维护纪律

- 导演引擎幕四只认「分镜包 + 引擎 ID」——对接是登记制，不是改核制
- 引擎语言升级（如 H3 新模式）→ 同步更新【MiniMaxH3视频引擎】技能
- 对接踩坑第 2 次出现 → 写进本文件对应章节（hermes 纪律）
- 本文件与项目根 `<ENGINE_ROOT>/生成引擎对接导演引擎规划_2026-08-08.md` 同内容，**改动以引擎侧为准**，项目根副本定期同步

---

## 9. 派发目标登记（导演 → 子 Agent Role → Skill）

导演引擎在四幕里派发的子 Agent，**不是生成引擎**（见 §3.1，那是执行层），而是"收口多引擎的总装角色"。登记在此，新会话一眼可见派发目标 skill 文件：

| 派发角色 | 目标 Skill | 路径 | 整合来源 | 派发纪律 |
|---|---|---|---|---|
| **【后期 Agent】**（幕四 POST） | 导演后期 | `skills/导演后期/SKILL.md` | 本地配音工坊（配音/混音）+ ffmpeg-advisor（剪辑/字幕）+ ComfyUI引擎（封面）+ agent-anti-drift（质检） | **必须派发，导演禁自做**（R0 后期禁令）；硬门与流程见 导演引擎 SKILL.md 幕四 + 导演后期 SKILL.md |
| 读本 Agent（幕一 READ） | 导演-读本 | `skills/导演-读本/SKILL.md` | — | 必须派发 |
| 编剧 Agent（幕二 PLAN） | 导演-编剧 | `skills/导演-编剧/SKILL.md` | — | 必须派发 |
| 摄影 Agent（幕三 SHOOT） | 导演-视觉 | `skills/导演-视觉/SKILL.md` | H3 / Qwen-Image / ComfyUI 引擎 | 必须派发 |

> 新增派发角色时：在此补一行 + 同步 导演引擎 SKILL.md 能力地图 / 调度清单 / R0 派发铁律。
> 生成引擎（执行层，H3/配音/ffmpeg/Qwen/表情包）仍按 §3.1 登记，二者不要混。
