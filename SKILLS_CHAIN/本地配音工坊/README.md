# 本地配音工坊

> ⚠️ **本文档为 v0.2 时代的人读说明书，部分命令已更新。Agent 调用一律以 `SKILL.md` 为准**（v0.4.0：快速上手 + 常用音色 + --health/--batch/--json）；音色明细看 `音色说明.md`。

> 本地多引擎 AI 配音技能 · 绿色整合包路线。把你已经下载好的 TTS 引擎（**IndexTTS2 / dots.tts / PilotTTS-Studio / Chatterbox-V3 / EmotionTTS**）统一封装，一键自选引擎 + 自选音色合成 WAV。
> 全部跑在本机 GPU（RTX 4070 12G），**数据不出本机、全程离线**，各引擎自带 Python 与模型权重，无需重装依赖。

---

## 一、设计思路（为什么是现在这套）

每个引擎都是**自带 Python 3.10 + 模型权重**的绿色整合包。本技能不重装依赖、不下载模型，只写一层**薄薄的 worker** 调起引擎自带的 Python 跑合成，规避了"自装 venv 损坏 / 网络受限 / 依赖冲突"等一堆历史坑。

- `registry.py`：扫描 `D:\AITools\TTS`，按**指纹**自动识别引擎、扫描音色包建统一索引。
- `workers/worker_xxx.py`：每个引擎一个 worker，复用该引擎**已验证的调用路径**（直接 import 其官方类 / CLI）。
- `dub.py`：统一命令行入口，选引擎 + 选音色 → 调起对应引擎自带 Python 跑 worker → 校验 WAV。
- `scan.py`：往 `D:\AITools\TTS` 丢新工具 / 往音色包丢新音频后，跑一次即可重新挂载。

---

## 二、当前已挂载引擎（扫描自 `D:\AITools\TTS`）

| 引擎 | 厂商 | 状态 | 特点 / 首选场景 |
|---|---|---|---|
| **IndexTTS2** | B站 Index 团队 | ✅ 实测通过 | 情感/音色解耦 + 时长精确可控，**中文综合最稳**；视频/短剧/有声书首选 |
| **dots.tts** | 小红书 hilab | ✅ 实测通过 | 48kHz 高保真 + 音色相似度 SOTA、多语种最强；广告/精品配音/多语种 |
| **PilotTTS-Studio** | PilotTTS 团队 | ✅ 实测通过 | 说话人相似度最高(SIM 0.862) + 笑/哭/叹气副语言 + 方言；方言号/喜剧/角色配音 |
| **Chatterbox-V3** | Resemble AI | ✅ 实测通过 | **23 语种多语 TTS** + 中文精调 `zh-cmn`；零样本克隆 + 夸张度/节奏可控、自带水印；通用多语/中英混合 |
| **EmotionTTS** | EmotionTTS 整合包 | ✅ 已识别 | **编排层（非底层引擎）**：LLM 自动选情绪+匹配角色，底层仍调 IndexTTS2；长文本批量情绪化配音 |

采样率：IndexTTS2 `22050` / dots.tts `48000` / PilotTTS `24000` / Chatterbox-V3 `24000`。

---

## 三、快速开始

```bash
cd "<HOME>\.workbuddy\skills\本地配音工坊"

# 1) 扫一遍（生成 engines.json / voices.json，确认引擎就绪、音色入库）
python scan.py

# 2) 看看有哪些引擎 / 音色
python dub.py --list-engines
python dub.py --list-voices

# 3) 选引擎 + 选音色，合成一句话
python dub.py --engine indextts2 --voice 子言 --text "今天天气真好，我们去公园散步吧。" --out outputs/demo.wav
python dub.py --engine dotstts   --voice 小棠 --text "你好，这是一段测试配音。"   --out outputs/demo.wav --language zh
python dub.py --engine pilottts  --voice 御姐 --text "我真的好难过。"            --out outputs/demo.wav --emotion sad
python dub.py --engine chatterbox --voice 子言 --text "今天天气真好，我们去公园散步吧。" --out outputs/demo.wav --model v3 --language zh
python dub.py --engine chatterbox --model zh-cmn --text "这本书讲的是一个关于勇气和成长的故事。" --out outputs/demo.wav --language zh   # 用内置默认音色，无需参考音
python dub.py --engine chatterbox --text "Hello, this is a test." --out outputs/demo_en.wav --language en   # 英文，内置音色

# 4) 多角色对话配音（[角色名]: 内容 每行一条；IndexTTS2 官方原生能力，最多 20 个角色槽位）
python dub.py --engine indextts2 --multi-role 剧本.txt --roles "子言=子言,小棠=小棠" --out outputs/对话.wav
```

**多角色剧本格式**（`--multi-role` 指向的文件）：

```text
[子言]: 你好，请问你是哪位？
[小棠]: 我是小棠，今天天气真好，一起出去走走吧。
[子言]: 好啊，正好我也想晒晒太阳。
```

- 每行一条 `[角色名]: 内容`；不带角色标记的行会续到上一句。
- `--roles "角色名=音色别名或路径,角色名2=..."` 里，等号右边可以是音色包别名（`子言`/`小棠`…）或任意 wav 路径。
- 剧本里出现的每个角色都要在 `--roles` 里配置，否则会报错提示。
- 输出为逐段合成后拼接的单条 WAV（要求各角色参考音采样率一致，全部 22050Hz 时无问题）。

> 第一次合成会加载模型（约 30~90 秒），属正常；之后同进程内更快。
> 嫌每次冷启动慢？见下方 **「七、运行加速」** 一节——开个常驻服务后，批量合成/反复试音秒级出声。
> 不想挑音色，直接给参考音频：`python dub.py --engine indextts2 --ref <LOCAL_D>/xxx/ref.wav --text "..." --out out.wav`

---

## 四、命令参考（`dub.py`）

| 参数 | 说明 |
|---|---|
| `--list-engines` | 列出已识别引擎与就绪状态 |
| `--list-voices` | 列出音色包所有音色（别名/性别/时长/场景） |
| `--engine <id>` | `indextts2` / `dotstts` / `pilottts` / `chatterbox` / `emotiontts` |
| `--voice <别名>` | 用音色包里的某个音色（如 `子言` `小棠` `御姐`），自动解析参考音频 |
| `--ref <wav>` | 直接指定参考音频（跳过 `--voice`） |
| `--text "<文本>"` / `--text-file <文件>` | 要合成的文本（长文本用文件） |
| `--multi-role <剧本>` | 多角色对话剧本（`[角色名]: 内容` 每行一条，仅 IndexTTS2） |
| `--roles "角色=音色或路径,..."` | 多角色映射：剧本角色名 → 音色包别名或 wav 路径 |
| `--out <path>` | 输出 WAV 路径，默认 `output/dub.wav` |
| `--device` | `cuda` / `cpu`（默认自动） |
| `--fp16` | IndexTTS2 开 fp16 省显存（略降质） |
| `--serve` | 启动指定引擎的持久化服务（模型只加载一次，之后合成秒级复用） |
| `--stop-serve` | 停止该引擎的持久化服务 |
| `--no-serve` | 强制一次性子进程，即使服务在运行也不复用 |
| `--port` | `--serve` 时指定端口（默认按引擎分配） |
| `--fast` | 加速预设：降 beam/步数换速度（质量略降，默认高质量不动） |

**情感 / 风格控制（按引擎）**

- **IndexTTS2**：`--emo-text "悲伤地念"`（自然语言情感）｜`--emo-audio <参考音>`（情感参考）｜`--emo-vector 0.1,0.2,...`（8维向量）｜`--emo-alpha 1.0`（强度）
- **dots.tts**：`--prompt-text "参考音频的转写文本"`（提升相似度）｜`--language zh/en/ja...`｜`--num-steps 10`｜`--speaker-scale 1.5`｜`--guidance-scale 1.2`
- **PilotTTS**：`--emotion happy/sad/angry/surprise/fear/disgust/serious/concern/blue/disdain/neutral/psychology/unknown`｜副语言直接在文本里写标签如 `太好笑了<|LAUGH|>我真的忍不住`
- **Chatterbox-V3**：`--model v3`（通用多语 23 语种）｜`--model zh-cmn`（中文精调）｜`--language zh/en/ja/ko/...`（ISO 代码，默认 `zh`）｜`--exaggeration 0.5`（情绪夸张度 0.25-2.0）｜`--cfg-weight 0.5`（节奏/CFG 权重 0.2-1.0）｜`--temperature 0.8`（随机性）｜`--seed 0`（0=随机）。**可省略 `--ref`/`--voice`**，此时用内置默认音色 `conds.pt` 合成。
- **EmotionTTS**：编排层，需用它本身启动的 WebUI/服务；本技能直接对接底层引擎（见下）

> 以上每个引擎的**全部可调参数（采样、步数、情感、节奏、种子等）**见 **[五、完整参数参考](#五完整参数参考专业调参--5-引擎)**，含官方默认值与调参技巧。

> 语言参数小提示：dots.tts 的语言解析依赖 `langcodes`，本机未装 `language_data` 包，**只认 ISO 代码**（`zh`/`en`/`ja`…），不认中文名。`dub.py` 已做归一——你写 `--language chinese` 会自动转成 `zh`。

---

## 五、完整参数参考（专业调参 · 5 引擎）

每个引擎的 worker 都已透传官方**全部可调参数**。以下参数均可直接加在 `dub.py` 命令后面 —— 按引擎 id 自动过滤，不会误传到别的引擎。共享采样参数（`--temperature`/`--top-p`/`--top-k`/`--repetition-penalty`）不写时各引擎套用自己的官方默认值，写了就覆盖。

### 5.1 IndexTTS2（零样本克隆 + 情感解耦 + 时长可控，输出 22050 Hz）

| 参数 | 含义 | 取值 / 官方默认 | 调参建议 |
|---|---|---|---|
| `--device` / `--fp16` | 设备 / 半精度 | cuda（自动） / 关 | 显存紧开 `--fp16` |
| `--emo-text` | 自然语言情感 | 如 `"悲伤地念"` | 最省事，直接写情绪 |
| `--emo-audio` | 情感参考音 | wav 路径 | 想复刻某段音频的情绪 |
| `--emo-vector` | 8 维情感向量 | 逗号分隔 | `[happy,angry,sad,afraid,disgusted,melancholic,surprised,calm]` |
| `--emo-alpha` | 情感强度 | 0~1，默认 1.0 | 调低更克制 |
| `--max-tokens` | 每段最大 token | 默认 120 | 长句调大防截断 |
| `--top-p` / `--top-k` / `--temperature` | 采样 | 0.8 / 30 / 0.8 | 想更稳：降 temp、升 top_k |
| `--num-beams` | beam 数 | 默认 3（确定性） | 配 `--use-random` 关闭走纯随机 |
| `--repetition-penalty` | 重复惩罚 | 默认 10.0 | 出现复读词调高 |
| `--max-mel-tokens` | 单段 mel 上限 | 默认 1500 | 一般不动 |
| `--interval-silence` | 句间静音 (ms) | 默认 200 | 调大换气更明显 |
| `--more-segment-before` | 前瞻段数 | 默认 0 | 长句连贯性 |
| `--use-random` | 随机采样开关 | 关 | 开 → 放弃 beam，更自然但易飘 |

### 5.2 dots.tts（全连续自回归 · 48 kHz · 高保真，输出 48000 Hz）

| 参数 | 含义 | 取值 / 官方默认 | 调参建议 |
|---|---|---|---|
| `--model` | 权重变体 | `dots-tts-soar`（最佳 SIM）/ `dots-tts-mf`（MeanFlow NFE=4） | soar 最像原声 |
| `--prompt-text` | 参考音转写 | 文本 | 给转写相似度 ↑ |
| `--language` | 语种 | none / auto_detect / EN / ZH / 中文名… | 写 `chinese` 自动转 `zh` |
| `--num-steps` | 扩散步数 | 10~32，默认 10 | 质量↑步数↑但更慢 |
| `--guidance-scale` | 引导强度 | 默认 1.2（CLI） | >2 放大能量 / 更亮 |
| `--speaker-scale` | 说话人相似度 | 默认 1.5 | 想更像原声调高 |
| `--precision` | 精度 | bfloat16 / float16 | 默认 bfloat16 |
| `--max-len` | 最大音频 patch | 默认 500 | 长文本调大 |
| `--normalize-text` | 文本归一化 | 关 | 开 → 去标点 / 数字标准化 |
| `--ode-method` | ODE 求解器 | euler（默认）/ midpoint / … | midpoint 更稳 |

### 5.3 PilotTTS（相似度榜首 SIM 0.862 + 副语言 + 方言，输出 24000 Hz）

| 参数 | 含义 | 取值 / 官方默认 | 调参建议 |
|---|---|---|---|
| `--emotion` | 情感标签 | `happy/sad/angry/surprise/fear/disgust/serious/concern/blue/disdain/neutral/psychology/unknown` | 逗号分隔可叠加（嵌套标签） |
| `--language` | 语种 | zh（默认）/ en / 方言代码 | — |
| `--top-p` / `--top-k` / `--temperature` | 采样 | 0.95 / base=1·instruct=20 / 1.0 | 默认即官方推荐；想更稳降 temp |

> 副语言直接在文本写标签：`太好笑了<|LAUGH|>`（笑）、`<|CRY|>`（哭）、`<|SIGH|>`（叹气）。

### 5.4 Chatterbox-V3（通用多语 + 中文精调 + 内置水印，输出 24000 Hz）

| 参数 | 含义 | 取值 / 官方默认 | 调参建议 |
|---|---|---|---|
| `--model` | 权重 | `v3`（23 语种通用）/ `zh-cmn`（中文精调） | — |
| `--language` | 语种 ISO | zh / en / ja / ko / … | 默认 zh |
| `--exaggeration` | 情绪夸张度 | 0.25~2.0，默认 0.5 | 叙事 0.25-0.35 / 对话 0.4-0.6 / 故事 0.65-0.85 / 角色 0.9-1.2 |
| `--cfg-weight` | 节奏 / CFG 权重 | 0.2~1.0，默认 0.5 | 夸张度↑时降 cfg 防抢拍 |
| `--temperature` | 随机性 | 0.05~5.0，默认 0.8 | — |
| `--min-p` | 最小概率阈值 | 0~1，默认 0.05 | 过滤低概率噪声 |
| `--top-p` | 核采样 | 0~1，默认 1.0 | — |
| `--repetition-penalty` | 重复惩罚 | 1~2，默认 1.2 | 复读时调高 |
| `--seed` | 随机种子 | 0=随机 | 固定值可复现 |

### 5.5 EmotionTTS（编排层）

不直接对接，用其自带 WebUI。底层 = IndexTTS2，参数同 5.1。

---

## 六、品牌名词典（DeepSeek 等专有名词读对）

TTS 引擎对 **DeepSeek / ChatGPT / RTX / B站** 这类品牌名几乎必读错（行业实测 5 款主流 TTS 专有名词错误率 29%~57%）。根因在文本正则化(TN)阶段——引擎不知道品牌方定义的读法。本技能用业界公认的 **"定义权"注入层** 解决：文本进入引擎前，把品牌 token 替换成"读得对的表达"（官方中文名 / 同音替换 Trick），**不侵入任何引擎、5 引擎通用**。

**开箱即用**：技能已内置 `brands.json`（**167 条**常见品牌词，覆盖 AI 模型/公司、硬件、科技巨头、App、编程语言、协议等，含 DeepSeek、ChatGPT、Qwen、NVIDIA、RTX、B站、Python、CUDA、GPT-4o…）。合成时自动生效：

```bash
# 默认 zh 模式（中文读法）：DeepSeek → 深度求索，ChatGPT → 拆特吉皮提
python dub.py --engine indextts2 --voice 小雨 \
  --text "DeepSeek 发布了新模型，ChatGPT 和 GPT-4o 也要跟进" --out out.wav
# 终端会打印：[品牌词] DeepSeek→深度求索，ChatGPT→拆特吉皮提，GPT-4o→吉皮提四欧

# en 模式（英文读法，适合英文配音）：DeepSeek→DeepSeek，ChatGPT→Chat G P T
python dub.py --engine chatterbox --model v3 --text "..." --out out.wav --brand-mode en

# off 模式（不替换，原样交给引擎）
python dub.py --engine dotstts --voice 小棠 --text "..." --out out.wav --brand-mode off
```

**多角色也生效**：剧本文本进入引擎前同样替换，无需额外操作。

**自己加品牌**（编辑 `brands.json`，热更新，下次合成自动生效）：

```json
{
  "DeepSeek": {"zh": "深度求索", "en": "DeepSeek"},
  "小米SU7":  {"zh": "小米苏七", "en": "Xiaomi SU7"}
}
```

- `zh`：中文配音用读法（有官方中文名用官方名，如 英伟达/NVIDIA、哔哩哔哩/Bilibili；没有的音译，如 拆特吉皮提/ChatGPT）。
- `en`：英文配音用读法（多为逐字母，如 Chat G P T）。
- 匹配规则：ASCII 品牌大小写不敏感、按词边界匹配（不会误替单词里的字母）；长词条优先（先替 `GPT-4o` 再替 `GPT`）。

**同步进 IndexTTS2 原生 glossary**（可选）：IndexTTS2 引擎自身在 normalize 阶段会套用 `glossary.yaml`，直接跑它的 WebUI 也能读对。一行命令把 `brands.json` 合并进该文件：

```bash
python dub.py --sync-glossary
```

> 经 `dub.py` 统一入口合成时，品牌替换已由 `lexicon.py` 预处理覆盖全引擎，上面的 `--sync-glossary` 仅作为 IndexTTS2 原生路径的补充，二者不冲突（预处理已替换的 token 不会被 glossary 二次匹配）。

---

## 七、运行加速（持久化服务 + 加速预设）

**痛点**：默认每次 `dub.py` 合成都会起一个全新子进程，重新 import torch + 重新加载模型（IndexTTS2 约 **90 秒**）。绝大多数时间花在"加载"而非"合成"——连续合成多条、或反复改参数试音时尤其折磨。

**解法一：持久化服务（`--serve`）——模型只加载一次，后续秒级复用。**
由 dub.py 用引擎自带 Python 拉起一个常驻进程，模型常驻内存；之后所有合成请求都复用它，**省去重复加载**。

```bash
# 1) 先开一个常驻服务（首次仍要加载模型，约 30~90s，之后就快了）
python dub.py --engine indextts2 --serve
#   可加 --device cuda / --fp16 预载；EmotionTTS 是编排层不支持

# 2) 之后正常合成，dub.py 会自动路由到这个服务（终端会打 [路由] 复用持久化服务）
python dub.py --engine indextts2 --voice 子言 --text "第一条" --out outputs/a.wav
python dub.py --engine indextts2 --voice 小棠 --text "第二条" --out outputs/b.wav

# 3) 用完关掉
python dub.py --engine indextts2 --stop-serve
# 想强制走一次性子进程（不复用服务）：加 --no-serve
```

- 服务按引擎隔离（indextts2 8731 / dotstts 8732 / pilottts 8733 / chatterbox 8734），互不干扰。
- 换**加载期参数**（device/fp16/model/precision/emotion 等）会自动加载新模型并缓存复用（如 PilotTTS 情感/非情感两套权重）。其余参数（text/ref/temperature/num_steps…）是每次请求级别，不触发重载。
- 服务崩了/关了也不怕：dub.py 发现没服务就自动退回一次性子进程，功能不中断。
- 后台常驻，重启电脑后需重新 `--serve`。

**解法二：`--fast` 加速预设——降 beam/步数换速度（按需开，默认高质量不动）。**
默认参数优先保质量（IndexTTS2 `num_beams=3`、dots.tts `num_steps=10`）。想更快可加 `--fast`：

```bash
python dub.py --engine indextts2 --voice 子言 --text "..." --out out.wav --fast
#   indextts2: num_beams 3→2、max_mel_tokens 1500→1200
#   dotstts:   num_steps 10→8
```

- `--fast` 仅在**你没显式改过对应参数**时才套用，尊重你的手动覆盖（比如你已设 `--num-beams 5`，就不会被它改回 2）。
- 降 beam/步数会让确定性略降、随机性略升——批量快速试音、草稿阶段很香；出成品前去掉 `--fast` 即可回到高质量。

**其他调优经验（来自联网调研，已内置）**
- 显存碎片：`serve.py` 已设 `PYTORCH_CUDA_ALLOC_CONF=max_split_size_mb:32`，减少 OOM / 提升稳定性。
- IndexTTS2 想再快：除 `--fast` 外，可试 `--fp16`（省显存，略降质）、`--use-random`（关 beam 走纯随机，更自然但易飘）。
- 更深的加速（FlashAttention-2 / PagedKV / TensorRT）收益大但会改动绿色包内部结构，**不建议在绿色包上动**；当前路线靠"持久化服务"已解决最大瓶颈（重复加载）。

> 实测：常驻服务下，第 2 条及之后的合成基本是"推理时间"（数秒级），相比每次冷启动省下约 90 秒加载开销——批量配音/反复试音体验质变。

---

## 八、引擎选型指南（什么场景用什么）

| 维度 | IndexTTS2 | dots.tts | PilotTTS | Chatterbox-V3 | EmotionTTS |
|---|---|---|---|---|---|
| **一句话定位** | 中文综合最稳 | 高保真多语种 | 相似度最高+方言 | 通用多语+中文精调 | AI 情绪导演 |
| **情感控制** | 解耦：参考音/自然语言/向量 + **时长可控** | 仅参考音 + prompt_text | 情感标签 + **副语言(笑/哭/叹气)** | 夸张度/节奏/温度连续可调 | LLM 自动选情绪 |
| **多语种** | 中文为主 | **强（中/英/日/韩…）48k** | 中 + 方言 | **23 语种(含中/英/日/韩/法/西…)** | 取决于底层 |
| **音色相似度** | 高 | **SOTA 最像** | **SIM 0.862 榜首** | 高（零样本克隆） | 同底层 |
| **首选场景** | 视频/短剧/有声书 | 广告/精品/多语种 | 方言号/喜剧/角色 | **中英混说/多语种/通用配音** | 长文本批量情绪播客 |

**经验判断（直接给结论）：**
- 做**中文视频/短剧/有声书**且要稳、要能控时长 → **IndexTTS2**。
- 要**最像原声、最高保真、还得多语种**（比如英文广告、日配）→ **dots.tts**（48k 听起来最干净）。
- 做**方言号、喜剧、带笑/哭/叹气等副语言、或要极致相似度** → **PilotTTS**。
- 做**中英混说、或一大段多语种、或想要"通用型"零样本克隆**（不挑参考音也能出声，自带水印防滥用）→ **Chatterbox-V3**（`v3` 通用 / `zh-cmn` 中文更地道）。
- 有一大段文本、想**让 AI 自动判断每句情绪并匹配角色** → 用 **EmotionTTS** 自己的界面（它底层也是 IndexTTS2）。

**和开源同行的粗略对比**（CosyVoice3 / F5-TTS / Qwen3-TTS / Fish-Speech / Spark-TTS）：这几家都能本地跑、质量也在快速逼近，但**部署链路更碎、依赖更娇贵**；你这几个整合包是"开箱即用"的 Windows 绿色版，胜在省心、不踩环境坑。日常产出直接上表三选一即可，不需要再折腾开源版。

---

## 九、音色与场景

完整对照表见 **[音色场景表.md](音色场景表.md)**（由 `scan.py` 自动生成）。

首选 6 个精品音色（规范命名，已人工精修场景）：

| 别名 | 性别 | 风格 | 推荐场景 |
|---|---|---|---|
| 小棠 | 女 | 明快·元气满满 | 单人播客 / 活泼解说 / 电商口播 |
| 小昊 | 男 | 醇厚·稳重低沉 | 双人播客 / 深度解读 / 新闻评论 |
| 小雨 | 女 | 知性·沉稳清晰 | 科普解说 / 教程 / 职场 |
| 思思 | 女 | 温柔·娓娓道来 | 情感电台 / 助眠 / 有声书 |
| 明宇 | 男 | 清朗·温润悦耳 | 新闻播报 / 资讯口播 / 商务 |
| 子言 | 男 | 深沉·磁性入耳 | 情感短片 / 纪录片旁白 / 广告 |

> 音色包里还有大量**文件名即转写文本**的对话句音频，最适合给 dots.tts 当 `prompt_text`（克隆更准）。过长(>15s)的音频（如 `原唱`/`樱桃`/`素材声音御姐`）不宜做参考音，已标记 `recommended:false`。

---

## 十、扩展：往文件夹丢新工具即挂载

**加配音工具**：把新的绿色整合包整个文件夹丢进 `D:\AITools\TTS`（如 `D:\AITools\TTS\MyNewTTS`）。

1. 在 `registry.py` 的 `FINGERPRINTS` 加一条指纹（`probe` 特征文件 + 自带 `python` 路径 + `worker` 脚本 + 采样率/特性）。
2. 在 `workers/` 写 `worker_xxxx.py`，复用该引擎官方调用路径（参考现有三个 worker 的写法：设离线环境变量 + 加 sys.path + import 官方类 + 合成写 WAV）。
3. 跑 `python scan.py`，新引擎即出现在 `--list-engines`。

**加音色**：把参考音频（5~15s 清晰单人）丢进 `D:\AITools\TTS\音色包`，跑 `python scan.py` 即入库。
- 命名规范 `名字_风格`（如 `小棠_明快·元气满满.wav`）会被自动识别为精品音色。
- 需要微调场景/性别，编辑 `voice_tags.json`（优先级高于自动规则）。

---

## 十一、目录结构

```
本地配音工坊/
├── SKILL.md            # 技能说明（给 Agent）
├── README.md           # 技术文档（给用户）
├── 功能说明书_大白话版.md  # 功能说明书（大白话版，零基础也能看）
├── registry.py         # 引擎指纹 + 音色索引注册层
├── scan.py             # 扫描器：生成 engines.json / voices.json
├── dub.py              # 统一命令行入口（选引擎+音色→合成）
├── voice_tags.json     # 音色场景人工精修
├── voices.json         # 音色索引（自动生成）
├── engines.json        # 引擎索引（自动生成）
├── 音色场景表.md        # 音色→场景对照表（自动生成）
├── workers/
│   ├── worker_indextts2.py
│   ├── worker_dotstts.py
│   ├── worker_pilottts.py
│   └── worker_chatterbox.py
├── outputs/            # 生成的配音 wav
└── voices/             # （旧）用户音色库，现统一用 D:\AITools\TTS\音色包
```

> 注：早期 GPT-SoVITS 旧架构的 `install.py` / `serve*.py` / `dub_server.py` / `config.json` / `engines/` / `voices/` / `requirements.gptsovits.win.txt` / `fetch_emotiontts.py` 等残留，已统一归档到 `_deprecated_20260803/`（确认无用后可删）。当前统一流程以 **registry + workers + dub.py** 为准。

---

## 十二、故障排查

- **`[警告] 引擎未就绪`**：检查该引擎目录下自带的 Python（`app/python/build_venv/python.exe` 等）和权重是否在位；跑 `scan.py` 看 `unknown_dirs`。
- **合成失败、日志里报网络/下载**：本技能已强制离线（`HF_HUB_OFFLINE=1` 等）并清掉代理。若某引擎仍想联网，自行设置 `http_proxy`/`https_proxy` 后重跑。
- **显存不足**：一次只跑一个引擎；dots.tts 的 soar/mf 模型较大（各 ~4GB+），建议关闭其他占显存程序。
- **参考音太长/太短**：克隆最佳 5~15s；过长会被 PilotTTS/各引擎裁剪，过短(<?3s)可能不稳。
