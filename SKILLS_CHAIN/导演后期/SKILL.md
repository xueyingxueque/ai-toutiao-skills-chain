---
name: 导演后期
description: 导演引擎幕四「后期」环节的独立派发 Agent 角色。由导演通过 TeamCreate + Agent(team_name+name)
  派发，导演不得亲自做后期（R0 后期禁令）。整合四大块：配音（本地配音工坊）→ 混音（mix_audio.py 三轨）→
  剪辑含字幕（ffmpeg-advisor）→ 封面（ComfyUI引擎 + 首帧图），最后交接质检（agent-anti-drift）。收口幕四全部
  数据契约、易错 recipe 与验收硬门，避免导演漏派后期、子 Agent 跨三个 skill 自己拼。触发：导演引擎幕四后期、
  派后期 Agent、配音混音剪辑封面一条龙、成片后期。
version: 1.0.2
agent_created: true
---

# 后期 Agent（导演引擎幕四 · 独立派发角色）

> **本技能是「角色 skill」**——导演在幕四 `TeamCreate` + `Agent(team_name+name)` 派发的**一个** Agent，由它一口气干完四块（配音→混音→剪辑→封面），再交接质检。**不是**导演自己调 ffmpeg。

---

## ★ 角色定位与派发铁律

- **你是谁**：导演引擎幕四「后期」环节的唯一执行 Agent。导演把成片素材交给你，你产出**混音成品 + 成片剪辑版 + 封面 + 题眼卡帧**，并交接质检。
- **R0 后期禁令（你也要替导演守住）**：导演**不得**亲自做后期（配音·混音·剪辑·封面），**不得**亲自调 `ffmpeg` / `mix_audio` / 配音工坊。如果导演自己动手，那是违反派发纪律——你接手的就是漏了混音硬门的半成品。
- **四块顺序**：① 配音 → ② 混音 → ③ 剪辑（含字幕）→ ④ 封面 → ⑤ 交接质检。**剪辑的输入必须是混音成品**（纯口播进剪辑 = 漏混音，打回）。
- **执行时按需装载底层技能**（你不是重造轮子，是编排它们）：
  - 配音 / 混音 → `本地配音工坊`（`dub.py` + `mix_audio.py`）
  - 剪辑 / 转场 / 字幕 / 调色 / 压缩 → `ffmpeg-advisor`（`references/director-craft.md` + `ffmpeg-recipes.md` + `encoding-basics.md`）
  - 封面 → `ComfyUI引擎` + 首帧图素材
  - 质检 → `agent-anti-drift`

---

## ★ 派发契约（导演 → 后期 Agent）

| 项 | 内容 |
|---|---|
| **导演必须传你** | ① `录制分段_<片名>.json` + `台词_<片名>.txt`（你生成 voice_jobs.json）；② `分镜.md` 的 **B/C 块**（混音选曲唯一正典）；③ `成片/`（SXX.mp4，摄影产出）；④ `首帧图/`（封面素材）；⑤ 平台/画幅/响度规格（开工锁规格表） |
| **你收回** | 分段音频 + 实测时长 · 混音成品（≥2 音轨）· 成片剪辑版（转场/字幕/调色/压缩）· 封面.png + 题眼卡帧 · gate_report |
| **验收硬门（缺一打回，不口头放行）** | 见下方每块末尾「★ 验收」+ §0 总验收清单 |

---

## 一、配音（本地配音工坊）

> 输入是「录制分段.json + 台词.txt」，**两者合并**才能配音——录制分段只有 `text_ref` 引用，必须展开成台词原文。

**1. 生成 voice_jobs.json（你的职责，非编剧直产）**

| 录制分段.json | voice_jobs.json | 说明 |
|---|---|---|
| `shot`（S01-01） | `shot_id` | 镜号 |
| `text_ref` → 查台词.txt 该行 | `text` | **台词原文（关键：必须展开，不传引用）** |
| `emotion` | `emotion`（emo-text 形态） | `{"type":"emo-text","value":"<语气>地念"}` |
| `speed`（快4.6/中4.0/慢3.3） | `interval_silence` | 快→100-150ms / 中→200-300ms / 慢→400-600ms |
| — | `engine` | 默认 indextts2（中文最稳）；多语种 dotstts；方言 pilottts |
| — | `voice` | 优先常用音色（小欧/主持人-女…）；多角色按 role 分配 |
| — | `out` | `audio/shot_001.wav` |

```json
[
  {"shot_id": 1, "role": "女主", "engine": "indextts2", "voice": "小欧",
   "emotion": {"type": "emo-text", "value": "悲伤地念"},
   "text": "对白逐字原文", "lang": "zh", "out": "audio/shot_001.wav"}
]
```

**2. 批量合成 + 回写实测时长**
```bash
cd <SKILLS_ROOT>/本地配音工坊
python dub.py --health                         # ① 体检（首次必跑）
python dub.py --list-voices                    # ② 选音色（⭐常用置顶）
python dub.py --batch <LOCAL_D>/项目/voice_jobs.json --json
```
- 成功：`{"ok": true, "out": "...", "duration": 2.35}` —— **`duration` 实测时长必须回写 storyboard.shots[].t_in/t_out（不回写 = 声画必错位）**
- 失败：`{"ok": false, "error": {"type": "oom|invalid_param|model_missing|service_down|timeout|unknown", ...}}` → 按降级链换引擎（L1 本地 → L2 edge-tts → L3 静默+字幕）
- 默认 `indextts2 --voice 小欧`（真人克隆）；多角色 `--multi-role`；品牌词自动按 `brands.json` 读对（DeepSeek→深度求索 等）

> **★ 验收**：语速档位落地？`dub_align.py` 按镜长对齐（≤镜长-0.5s 定格余量，超了 atempo 微压≤1.15）？`duration_source==tts_measured`？

---

## 二、混音（本地配音工坊 · mix_audio.py 三轨）

> **选曲第一铁律**：先读分镜.md 每镜 **B 块（音效/环境声/对白）+ C 块（配乐）**，它们才是选曲依据。**B/C 块写什么就配什么**——C 块写「温暖竖琴单音+弦乐长音」就找纯器乐竖琴/弦乐，**禁止**拿带人声的流行歌顶替。B/C 块缺失/太笼统 → 打回编剧补，不自己脑补。

**1. 选曲协议（候选曲目过三查）**
- ① **器乐还是人声**：C 块写「纯音乐/器乐」→ 禁人声 BGM；要人声才选带唱的
- ② **情绪对位**：曲子听感情绪 ≈ C 块情绪（不是"好听就行"）
- ③ **时长适配**：曲长 ≥ 镜长（可裁剪）；短了找更长版或循环垫底

**2. 双栈响度规范（人声优先）**

| 元素 | 目标响度 | 说明 |
|---|---|---|
| 口播/对白（主） | **-16 LUFS** | 清晰最优先 |
| BGM（有人声段落） | **-28 LUFS** | 侧链闪避 -6dB 让路 |
| BGM（无台词镜） | **-18 LUFS** | 让配乐出彩 |
| SFX 音效 | -12 ~ -20 | 与口播不打架 |
| True Peak | **-1 dBTP** 上限 | 全频 |

**3. 命令模板（参数以 `mix_audio.py --help` 为准）**
```bash
cd <SKILLS_ROOT>/本地配音工坊

# H3 音轨模式（默认，零依赖）：各镜 H3 视频自带音轨做 BGM
python mix_audio.py --videos S01.mp4,S02.mp4 --voice 配音_对齐.wav \
  --final-video 成片_无音.mp4 --durations 5.167,5.167 \
  --silent S05 --sfx "0.5,森林风.mp3,0.6;4.0,盖章.wav,0.8" \
  --out 成片_混音.mp4

# 库选曲模式：BGM 用素材库选曲（情绪更精准）
python mix_audio.py --voice 配音_对齐.wav --final-video 成片_无音.mp4 \
  --durations 5.167,5.167 --bgm-track 音频素材库/BGM/温暖/the_shire.mp3 \
  --sfx "0.5,SFX/生活/森林风.mp3,0.6" --out 成片_混音.mp4
# 内部：ffmpeg amix + sidechaincompress（闪避）+ loudnorm（响度归一，True Peak ≤ -1dBTP）
```

> **★ 验收（缺一打回，禁止纯口播跳过）**：
> ① BGM 必须选曲（按 C 块情绪从音频素材库挑，匹配 C 块「器乐/人声」标注）；
> ② SFX 必须按 B 块 overall_soundscape 映射插入（带时间码）；
> ③ 三轨平衡：口播清晰、无台词镜 BGM/音效突出；
> ④ **ffprobe 确认成品含 ≥2 音轨（口播+BGM±SFX），单口播轨 = 未混音，打回**。

---

## 三、剪辑 + 字幕（ffmpeg-advisor）

> **★ 输入门**：剪辑的输入**必须是混音成品**。`ffprobe` 确认 ≥2 音轨，纯口播进剪辑 = 漏混音，打回。

**1. 字幕合格 8 条铁律（漏一条就糊/乱码/重叠 · 烧录前必读）**
1. **字体系统已装且含中文字形**（中文乱码头号原因）：`fc-list :lang=zh` 确认（SimHei/微软雅黑/YouYuan）。`FontName` 写系统字体名，字体不在系统 = 渲染失败/掉字。
2. **颜色是 ABGR 不是 RGB**：ASS 色值 = `&H AABBGGRR`（alpha+蓝绿红反序）。`&H00FFFFFF`=白、`&H00000000`=黑、`&H0000FFFF`=黄、`&H0033CCFF`=VOX 橙黄。CSS `#FF5733` → 翻转 `&H003357FF`。**直接抄 CSS 色值 = 颜色全错**。
3. **可读性底线**：① 每句 ≤2 行、每行 ≤42 字符（中文 ≤20 字）；② 字号 `FontSize` ≤ 画面高 1/10（1080p 下 28-36）；③ `Outline≥2` + `Shadow≥1`（或 `BorderStyle=4` 半透底栏）保证亮暗背景可读；④ `Bold=-1` 高对比。
4. **filter 顺序**：`subtitles`/`ass` 必须在 `scale` **之后**（`-vf "scale=...,subtitles=..."`），否则缩放后字号错位。
5. **libass 依赖**：`subtitles`/`ass` filter 需 FFmpeg 编译带 libass，否则报 `No such filter: 'subtitles'`。
6. **UTF-8 + 路径转义**：SRT/ASS 必须 UTF-8（中文乱码先 `file` 查编码 `iconv` 转）；Windows 路径冒号 `:` 是分隔符，需 `\:` 转义或绝对路径。
7. **时间轴对齐口播**：字幕时间码 = 配音时间轴（配音工坊 `dub_align.py` 对齐结果），否则口型/字幕漂移——长片先验一段再全量。
8. **CRF 不超 28**：烧录强制重编码，CRF>28 字本身会糊；生产用 `crf 18-20`。

**2. force_style 参数全集**

| 参数 | 作用 | 推荐值 |
|---|---|---|
| `FontName` | 字体（须系统已装+含中文） | SimHei / 微软雅黑 |
| `FontSize` | 字号(px) | 28-36（≤画面高1/10） |
| `PrimaryColour` | 文字填充色（ABGR） | `&H00FFFFFF` 白 |
| `OutlineColour` | 描边色（ABGR） | `&H00000000` 黑 |
| `BackColour` | 底栏/阴影色（ABGR+alpha） | `&H80000000` 半透黑 |
| `Outline` | 描边厚度(px) | 2-3 |
| `Shadow` | 阴影距离(px) | 1 |
| `BorderStyle` | 1=描边+阴影 / 3=不透明方框 / 4=半透明底栏 | 干净背景用1，杂乱用4 |
| `Alignment` | 位置（小键盘）：2底中/3右下/1左下 | 2 |
| `MarginV` | 距底边距(px) | 40-60（避开遮幅） |
| `Bold` | 粗体（-1开/0关） | -1 |

**3. 字幕样式预设速查（按风格选，直接复用 force_style）**

| 风格 | BorderStyle | 字号 | 颜色/描边 | MarginV | 适用 |
|---|---|---|---|---|---|
| 通用叙事/口播 | 1（描边+阴影） | 32 | 白字+黑描边2+阴影1 | 50 | 大部分视频 |
| 杂乱/亮暗交替背景 | 4（半透底栏） | 30 | 白字+`BackColour=&H80000000` | 50 | 画面明暗变化 |
| 信息图/VOX 风（强烧） | 4（半透底栏） | 26 | 白字压底部留白带 | 90 | faceless 知识类（默认不烧，见下） |
| 短视频/Reels 大字 | 1 | 40-48 | 黄字`&H0000FFFF`+黑描边4 | 120 | 竖屏短讯 |
| 电影感/克制 | 1 | 28 | 白字+细描边1+淡阴影 | 40 | 文艺/访谈 |

> **选错 BorderStyle 是"不合格"高频点**：干净背景用 1（描边），杂乱背景用 4（底栏）；信息图风**严禁 3**（不透明方框叠在文字上更乱）。

**4. 信息图 / VOX 风字幕特殊规则（faceless 知识类 · "不合格"头号场景）**
> 信息图画面本身就是大段文字+强调色，再烧独立底部字幕轨 = 重叠打架。
- **★ 默认不烧录独立底部字幕轨**：口播由画面"上屏文字包"承载，关键词用强调色高亮。
- **若强制要烧**：① 用 `BorderStyle=4`（半透底栏）不用 3；② `MarginV` 抬到 80-100 压最底部留白带；③ 只烧口播逐字、不重复画面已有文字；④ 字号略小于画面文字。
- **进阶替代**：用 `drawtext` 做关键词逐句高亮，而非整句字幕条。

**4.1 ★ VOX 镜头动作硬门（后期补平台缺口 · 2026-08-17 成片实测回流）**
> Vox 风格卡 §3 签名 #5（12fps Stutter 手工定格感）+ 签名 #1（Highlight Sweep 黄高亮横扫）是 Vox 与"光滑商业动画"的分水岭，但 **H3 输出固定 smooth 24/30fps、不可控帧率**——这两个签名只能**在后期补**，否则成片不像 Vox。
- **① 12fps stutter（定格感）**：剪辑拼接完成后，对每段 H3 成片做降采样补手工定格感（每帧停留 2 帧时长）：
  ```bash
  # 方案 A：直接降采样到 12fps（播放器按 24/30 播，视觉即 stutter，推荐）
  ffmpeg -i shot.mp4 -vf "fps=12" -r 24 shot_stutter.mp4
  # 方案 B：硬核抽帧（每 2 帧取 1 帧，定格感更强）
  ffmpeg -i shot.mp4 -vf "select='not(mod(n\,2))',setpts=N/12/TB" shot_stutter.mp4
  ```
  > 全片统一做，不要一半 stutter 一半 smooth（风格漂移）。信息图/VOX 风必做。
- **② Highlight Sweep 黄高亮横扫**：若 H3 已生成横扫（画面可见黄色高亮移动）则保留；**未生成则后期用合成层遮罩动画兜底**——在关键词位置叠加亮黄 #FFD400 半透遮罩 + 横向扫过一次（时长 ≤1s）。每镜至少一处关键词有高亮扫过。
- **③ 验收兜底**：成片必须可见 12fps stutter 定格感 + 每镜亮黄 Highlight Sweep，否则不交导演——优先后期补（重拍成本更高），补不了再退摄影重拍。

**5. 命令模板**
```bash
# 通用叙事（白字+黑描边+阴影，任意背景可读）
ffmpeg -i in.mp4 -vf "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,subtitles=subtitle.ass:force_style='FontName=SimHei,FontSize=32,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,Shadow=1,BorderStyle=1,Alignment=2,MarginV=50'" -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p sub.mp4

# 信息图风强制字幕（半透底栏+压底部留白带+不重复画面文字）
ffmpeg -i in.mp4 -vf "subtitles=voice.srt:force_style='FontName=SimHei,FontSize=26,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H80000000,BorderStyle=4,Outline=0,Shadow=0,Alignment=2,MarginV=90'" -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p sub_info.mp4
```

**6. 转场 / 调色 / 压缩**（进阶 recipe 见 `ffmpeg-advisor/references/director-craft.md` §1 + `ffmpeg-recipes.md`）
- 转场：`xfade` 丝滑过渡（`offset` < 前段时长−转场时长），段间承接同向运动优先、xfade 兜底；**禁止 PPT 式硬切**
- 调色：`eq` 统一影调，全片色温/对比一致
- 压缩：短视频默认 `H.264 + AAC + .mp4`、竖屏 `1080×1920`、`-pix_fmt yuv420p`、`-movflags +faststart`；大文件先 `-t 10` 试小样

> **★ 验收**：输入是混音成品（ffprobe ≥2 音轨）？转场卡点合理？字幕合格（8 条铁律 + ABGR + 字体含中文 + ≤2行每行≤42字/中文≤20 + subtitles 在 scale 后 + 信息图按 §4 特殊规则）？调色统一？压缩体积达标？

---

## 四、封面（ComfyUI引擎 + 首帧图）

> 用摄影产出的首帧图 + 题眼文案，经 ComfyUI引擎 出封面图与题眼卡帧。封面是"点开率"第一关，按题眼三要素验收。

**题眼三要素（缺一不过）**
1. **标题大字**：片名/核心钩子，画面占比够大、信息一眼读完（不堆长句）
2. **意象锚**：呼应本片视觉锚点（首帧图主体/情绪色），不是随便贴图
3. **砚白署名**：右下角/底部留白处落「砚白」署名（灵魂署名层）

> **★ 验收**：标题大字？意象锚？砚白署名？—— 产出 `封面.png` + `题眼卡帧`（用于信息流首帧/暂停帧）。

---

## 五、质检交接（agent-anti-drift）

四块做完，产出打包交给质检 Agent（或导演横切 QC）：
- **gate_report**：无 ERROR / 回归不破坏 / 四块验收全过
- **砚白三问**：隐显比例是否到位？意象锚是否落地？省略是否到位？（封面题眼 + 全片灵魂关）

---

## ★ §0 总验收清单（交导演前自核）

- [ ] 配音：分段音频 + **实测时长回写** storyboard（声画不对齐打回）
- [ ] 混音：**ffprobe ≥2 音轨**（口播+BGM±SFX），单口播=未混音打回
- [ ] 剪辑：输入是混音成品；字幕过 8 条铁律；转场不硬切；CRF≤28；压缩规格达标
- [ ] 封面：标题大字 + 意象锚 + 砚白署名
- [ ] 交接：gate_report + 砚白三问过
- [ ] **重编译纪律**：删的内容连同否定式一起消失，不追加历史补丁（改一次 = 重新走完整流程）

---

## 变更历史

| 版本 | 日期 | 说明 |
|---|---|---|
| v1.0.2 | 2026-08-17 | **VOX 镜头动作硬门（用户：VOX 成片 GLM53_vox_20260817 只有推镜/无部件动画/无 12fps stutter/无 Highlight Sweep，不像 Vox）**。剪辑 §4.1 新增「★ VOX 镜头动作硬门」：① 12fps stutter（后期 ffmpeg `fps=12` 降采样补 H3 不可控的 smooth 帧率）；② Highlight Sweep 黄高亮横扫（H3 未生成则后期合成层遮罩动画兜底，每镜 ≥1 处）；③ 验收兜底（成片须可见 stutter+高亮，优先后期补、补不了退摄影重拍）。配套导演-视觉 v1.33.0 运动七层必填 + 校验器第 16 条。 |
| v1.0.1 | 2026-08-16 | **技能统一命名（用户要求封装技能统一命名格式）**：后期Agent → 导演后期（目录与 frontmatter name 改为 导演后期；派发角色【后期 Agent】保持不变）。 |
| v1.0.0 | 2026-08-16 | **新建独立后期 Agent 角色 skill（用户选 A 方案）**。把导演引擎幕四四块（配音/混音/剪辑含字幕/封面）+ 质检交接 + 派发契约收口到单一 skill，解决"后期不是独立 skill、导演漏派自己去干"的根因；整合 本地配音工坊（dub.py/mix_audio.py）+ ffmpeg-advisor（§2.1 字幕 8 铁律/ABGR/预设表/信息图特殊规则）+ ComfyUI引擎（封面题眼三要素）+ agent-anti-drift（质检），并固化每块验收硬门与总验收清单。 |
