# 渲染通道能力矩阵与路由决策

> 本机 = Windows / RTX 4070 SUPER 12GB。**零成本优先**是硬约束。
> 本文件是「制片主任」的账本：哪条产线能干什么、多快、多贵、挂了怎么办。

## 一、通道总表

| ID | 通道 | 执行器（本机技能） | 擅长 | 画面来源 | 成本 | 速度 | 一致性 | 可靠度 |
|---|---|---|---|---|---|---|---|---|
| CH-A | **HyperFrames 动效** | `hyperframes-kepu-skill` | 知识科普/图文动画/竖屏讲解 | HTML+CSS+GSAP | 免费 | 快 | N/A | ★★★★★ |
| CH-B | **Remotion 程序化** | `remotion-video-toolkit` | 数据可视化/字幕动画/模板化批产 | React 代码 | 免费 | 中 | N/A | ★★★★☆ |
| CH-C | **白板手绘** | `白板手绘动画` | 教学讲解/流式笔迹/SRT驱动 | 图片→笔迹动画 | 免费 | 中 | N/A | ★★★★☆ |
| CH-D | **AI 生图叙事** | `AI生图总引擎`（融合 299/303/Klein 9 模式）/ 原 `生图工作台`/`文生图MCN` | AI 原创画面/故事插画 | Flux/Qwen/Z-Image | 免费(本机GPU) | 慢 | 中(靠锚点) | ★★★★☆ |
| CH-E | **AI 视频生成** | `comfyui`(Wan2.2 T2V/I2V/VACE) | 短剧/动态镜头/运镜 | Wan2.2 | 免费(本机GPU) | 很慢 | 中高(I2V) | ★★★☆☆ |
| CH-F | **云端视频** | `kling-cli`(可灵) | 高画质/复杂运镜/赶时间 | 可灵 API | 付费 | 中 | 高 | ★★★★☆ |
| CH-G | **素材混剪** | `openmontage-cn-video` / `douyin-pro`混剪层 | 二创/高光提取/实拍剪辑 | 已有素材 | 免费 | 快 | N/A | ★★★★☆ |
| CH-H | **音乐 MV** | `DK-音乐MV制作` | 歌曲配画/节奏卡点 | 生成式分镜+HyperFrames | 免费 | 中 | 中 | ★★★★☆ |
| CH-I | **口播/数字人** | `本地配音工坊` + `douyin-pro`渲染层 | 真人感口播/人设出镜 | 数字人/静图+口型 | 免费 | 中 | 高 | ★★★☆☆ |
| CH-Z | **兜底幻灯** | `ffmpeg` 直出 | 任何降级终点 | 图片轮播+Ken Burns | 免费 | 极快 | N/A | ★★★★★ |

## 二、配音（TTS）通道

| 层 | 引擎 | 技能 | 特点 | 触发条件 |
|---|---|---|---|---|
| L1 | IndexTTS2 / dots.tts / PilotTTS / Chatterbox-V3 / EmotionTTS | `本地配音工坊` | 本机GPU离线，情感/音色克隆 | 默认首选 |
| L2 | edge-tts | 系统 | 免费在线，音色标准 | L1 不可用 |
| L3 | 静默 + 强字幕 | ffmpeg | 保交付 | L2 也挂 |

> **实测时长回写**：TTS 出音后必须 `ffprobe` 取真实时长回写 `storyboard.shots[].t_in/t_out`。
> 不回写 = 声画必错位。这是最高频的翻车点。

## 三、路由决策树（执行顺序不可乱）

```
[Step 1] 硬约束过滤
  读 memory/capability-matrix.json
  剔除：status=degraded 的通道、缺失依赖的通道、无 API Key 的付费通道
  → available[]

[Step 2] 一致性需求分级
  固定角色反复出镜        → HIGH
  同系列/同主播/同IP      → MEDIUM
  无人物或人物无所谓      → NONE

[Step 3] 内容类型主路由
  知识/科普/清单/观点     → CH-A（首选）│ CH-B（需数据图表时）
  数据报告/榜单/图表      → CH-B
  教学/流程/手写感        → CH-C
  故事/小说/剧情/短剧     → CH-D→CH-E（图生视频）│ 预算允许 CH-F
  真人口播/人设IP         → CH-I
  已有实拍/下载素材       → CH-G
  歌曲/音乐               → CH-H
  拿不准                  → CH-A（免费+最稳）

[Step 4] 成本闸门
  budget=free       → 仅 CH-A/B/C/D/E/G/H/I/Z
  budget=low        → +CH-F（限 ≤5 个镜头用可灵）
  budget=unlimited  → 全开，按画质优先

[Step 5] 风格与锚点注入
  把 anchors.style.anchor 前置注入所有生图/生视频提示词
  把 anchors.style.negative 全局追加为负面约束
  平台差异按 kb/jimeng/平台提示词映射库.md 调整
```

## 四、降级链（Fallback Chain）

**画面线**
```
CH-E(AI视频) ──失败/超时──> CH-D(AI生图+Ken Burns) ──失败──> CH-A(图文动效) ──失败──> CH-Z(纯字幕卡)
CH-F(云端)   ──失败/无Key─> CH-E ──> CH-D ──> CH-Z
CH-A         ──失败──────> CH-B ──> CH-Z
CH-G(混剪)   ──素材缺失──> 用可用片段补 + CH-Z 填空
```

**配音线**：L1 本地 → L2 edge-tts → L3 静默+字幕

**触发降级的条件**（任一命中即降）：
- 单镜渲染超时（AI视频 >10min / 生图 >3min）
- 连续 2 次生成结果 QC-L2 不过（画面崩坏/角色不符）
- 显存 OOM
- 依赖服务无响应（ComfyUI 端口不通等）

**降级必须记录**：`fallback_chain_used: ["ch_e_timeout", "ch_d_used"]` 写进片场日志，
供 E4 能力矩阵自更新使用。

## 五、成本与耗时经验值（随实测更新）

| 通道 | 单镜耗时 | 60s 成片总耗时 | 直接成本 |
|---|---|---|---|
| CH-A HyperFrames | ~10s/镜 | 8–15 min | ¥0 |
| CH-B Remotion | ~20s/镜 | 15–25 min | ¥0 |
| CH-C 白板手绘 | ~40s/镜 | 20–35 min | ¥0 |
| CH-D 生图 | 30–90s/张 | 25–40 min | ¥0（电费） |
| CH-E Wan2.2 I2V | 5–12 min/镜 | 60–150 min | ¥0（电费） |
| CH-F 可灵 | 2–5 min/镜 | 20–40 min | ~¥1.2/5s |
| CH-G 混剪 | — | 10–20 min | ¥0 |
| CH-Z 兜底 | — | 2–5 min | ¥0 |

> 这张表的数字**必须随每次实测更新**到 `memory/capability-matrix.json`，
> 初值只是先验估计，跑够 5 次后用实测中位数替换。

## 六、通道选择常见误判（写进来防再犯）

| 误判 | 后果 | 正解 |
|---|---|---|
| 知识科普非要用 AI 生视频 | 慢 10 倍，画面还不如图文清晰 | 知识类 CH-A 就是最优解 |
| 60s 剧情片全用 CH-E | 跑 2 小时还可能崩 | 关键镜用 CH-E，过渡镜用 CH-D+运镜模拟 |
| 有实拍素材还去 AI 生成 | 真实感倒退 | 有素材优先 CH-G |
| 数据类内容用生图 | 数字必错乱 | 数据一律 CH-B 代码渲染 |
| 默认调云端付费 | 烧钱 | 违反 R6 铁律，除非用户明确要画质 |
