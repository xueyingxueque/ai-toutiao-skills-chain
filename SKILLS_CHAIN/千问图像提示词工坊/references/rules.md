# 千问图像提示词 · 规则引擎（单册全集）

> 本文件是技能唯一的规则来源（single source of truth），覆盖 Qwen-Image 全系（Qwen-Image / 2512 / 2.0 / 3.0）。
> 优先级：**本册 §1 硬规则最高**；任何分章与本册 §1 冲突时，以 §1 为准。
> 检测器 `scripts/check_prompt.py` 的规则编号（L/Q/N/W/S/P/T/V/A/C/I）全部对应本册 §6 表格。
> 官方案例全文见 `official-cases.zh.md`（19 条，CC BY 4.0）；社区库见 `community-prompts/`。

---

## §1 官方硬规则（通用底座，任何需求先过这一章）

### 1.1 正向结构公式（与模型解析对齐）

```
核心主体 + 动作/姿态 + 环境背景 + 文本内容 + 艺术风格 + 画质增强词
```

模型从左到右解析视觉语义，**靠前的元素获得更高视觉优先级**。写反了 = 主体被背景压过去。对应模板的 `§主体 → §动作 → §环境 → §文字 → §风格 → §画质` 六段。

### 1.2 正向唯一职责：只说"要什么"

正向 Prompt **严禁任何否定表述**（"不要模糊文字""没有二维码""无多余手指"一律写进负向）。
> 例外：英文习惯用语 `no staged lighting`（描述光线性质，非排除物体）可用；中文否定词一律禁入正向。

### 1.3 长句分隔符

英文长句用 em dash `—` 分隔"主描述 / 补充描述 / 限定条件"：`large, bright brown eyes—expressive and lively`。

### 1.4 负向三条强制规则

1. 所有排除需求只能写在这里（配合 §1.2）。
2. 语言与正向一致：正向中文为主 → 负向中文；正向英文术语为主 → 负向英文。
3. 上限 **500 字符**，按"缺陷致命度"排序，最致命写最前。

### 1.5 负向官方模板

中文：`低分辨率，低画质，肢体畸形，手指畸形，画面过饱和，蜡像感，人脸无细节，过度光滑，画面具有AI感，构图混乱，文字模糊，扭曲，多余元素，不符合透视关系`
英文：`low resolution, low quality, deformed limbs, malformed fingers, oversaturated, waxlike face, no facial details, overly smooth, AI-generated look, bad composition, blurred text, distorted text, extra elements, bad perspective`

场景专属补充（模板后追加，**最多 5 个**）：

| 场景 | 追加 |
|---|---|
| 人物写真 | `，大小眼，五官歪斜，表情僵硬，皮肤瑕疵，过度磨皮` |
| 工业/电商产品 | `，产品变形，比例失调，纹理错误，支撑结构不明确，倒影失真` |
| 文字密集版面 | `，文字重叠，文字偏移，文字旋转过度，字符缺失，行高异常` |
| 多视角一致性 | `，视角偏差，比例不一致，光照方向不一致，特征缺失` |
| 写实人像（防塑料/防油腻） | `，塑料皮肤，油光满面，假光泽，磨皮美颜感，瓷娃娃感` |

### 1.6 `size` 格式与分辨率

- 格式固定 `宽*高`，分隔符**必须是半角星号 `*`**；`x`/`X`/`×` 一律报错。
- 像素总数区间：`512*512`（262,144）~ `2048*2048`（4,194,304），单边不单独限。

**百炼 API（qwen-image / 2.0）**

| 比例 | 分辨率 |
|---|---|
| 1:1 | `2048*2048` |
| 16:9 | `2688*1536` |
| 9:16 | `1536*2688` |
| 4:3 | `2368*1728` |
| 3:4 | `1728*2368` |

**本地 diffusers（官方 README 映射表）**

| 比例 | 宽×高 |
|---|---|
| 1:1 | `1328*1328` |
| 16:9 | `1664*928` |
| 9:16 | `928*1664` |
| 4:3 | `1472*1104` |
| 3:4 | `1104*1472` |
| 3:2 | `1584*1056` |
| 2:3 | `1056*1584` |

### 1.7 长度上限

| 环境 | 正向上限 | 负向上限 |
|---|---|---|
| 百炼 API | **800 字符**（中英文均 1 字符计） | 500 |
| 本地 diffusers | 不设硬限（token 上限由引擎处理），**细节完整性优先** | 建议 ≤500 |
| Qwen Image 3.0 | 官方称至 **4.5K token**，可写长简报 | 500 内 |

> ⚠️ **不确定环境时优先按 local 口径写「完整细节」，并在交付说明标注目标环境——绝不主动压缩到 800。**
> 只有目标环境**明确锁定百炼 API** 时才须 ≤800 字符；压缩原则：保特征重复段、删冗余修饰（§5 案例 B）。

### 1.8 生成参数（引擎侧注入，不进提示词）

> ⚠️ **本技能只产出「提示词」。本表参数是生成引擎在请求体里注入的，不是结构化提示词模板的字段**——Agent 交付物里一律不写这些。列在此仅作调用方/引擎侧的取值口径参考。各案例模板里出现的 `参数：size=…/steps=…` 行同理，是给引擎侧的推荐注入值，不要抄进提示词。

| 参数 | 作用 | 说明 |
|---|---|---|
| `size` | 输出分辨率 | 见 §1.6 |
| `num_inference_steps` | 细节打磨 | 越高越细，耗时线性增 |
| `true_cfg_scale` | Prompt 遵循度 | 越低越自由、越高越死守；**硬上限 7.0**，超则畸变 |

通用起手：`steps=50`，`cfg=4.0`。场景表：

| 场景 | steps | cfg | seed | 要点 |
|---|---|---|---|---|
| 概念/草图 | 30–40 | 3.0–5.0 | 不固定 | 留创意空间 |
| 艺术插画 | 40–50 | 3.0–5.0 | 可固定 | 平衡 |
| 商业海报/广告 | 50–60 | 4.0–6.0 | 固定 | 文本/构图/色彩准 |
| 产品/电商 | 50–60 | 4.0–6.0 | 固定 | 结构材质还原 |
| 精细文本/多字体 | 60–80 | 5.0–7.0 | 固定 | 文本精度优先 |
| 多视角技术图 | 60–80 | 5.0–7.0 | 固定 | 一致性/透视 |

`prompt_extend`（API 专有）：默认会智能扩写；当画面冒出你没要的装饰文字时设 `prompt_extend=false` 严格按原文执行。

> ⚠️ **加速 LoRA（Lightning/Turbo）参数域（v0.3.4 蒸馏自社区实测，多源一致）——与上表全步数口径完全不同，勿混用**：
>
> | 加速 LoRA | steps（**= LoRA 文件名里的 nsteps**） | cfg | 采样器 | 要点 |
> |---|---|---|---|---|
> | Lightning 8 步版 | **8** | **1.0** | euler / simple | 画质几乎无损（50步94.1 vs 8步92.7）；低显存首选 |
> | Lightning 4 步版（2512 官方） | **4** | **1.0** | euler / simple | 速度再翻倍 |
> | Turbo 2 步版（社区 Wuli） | **2** | **1.0** | AuraFlow（shift≈3.0） | 偶尔大小眼，急出片才用 |
>
> **三条铁律**：
> 1. **steps = LoRA 名里的 nsteps**（8 步版=8、4 步版=4），不是随便填——按 50/60/70 跑加速 LoRA 会**严重过度去噪 → 糊/塑料/结构崩**。
> 2. **cfg 一律 1.0**（蒸馏 LoRA 特性；高 cfg 反而过拟合出伪影）。
> 3. **⚠️ cfg=1.0 时负向提示词基本失效**（类似 Flux）——防塑料/防畸形的约束必须**写进正向**，负向指望不上。
> 4. 加速 LoRA 对底模精度敏感：FP8 效果差就换 BF16 原精度。
> 5. 不确定是否挂加速 LoRA 时：**默认按全步数口径给（steps 50/70 + cfg 4/6），并在交付说明注明「若挂了 Lightning/Turbo LoRA，参数改 steps=nsteps/cfg=1.0」**。

### 1.9 降 AI 味（2512 特性）

`no staged lighting` / `casual snapshot` / `natural tones`；设备质感 `iPhone snapshot` / `smartphone camera`；环境光 `soft even ambient lighting`；人物微动作与真实杂物；材质细节必写（毛孔/发丝/布料纹理/纸张颗粒）。

### 1.10 颜色控制：hex 色值

社区实测 Qwen 能准确还原 hex（官方案例均用自然语言，未声明支持）。推荐：`[物体] 颜色为 #HEX（色名）` —— hex 给模型、色名兜底。例：`background color #0a0e17 (deep ink navy)`。

---

## §2 文字渲染（最强项，也最易写错）

### 2.1 硬规则一：英文双引号包裹

所有需清晰渲染的内容——中/英/数字/标点/表情/公式单位——**必须用英文双引号 `" "` 包裹**。这是模型区分"画面描述"与"需精准渲染文本"的唯一标识。
**禁止替代品**：中文双引号 `""`、单引号、书名号、任何括号。用错引号文本理解误差 +30%。

### 2.2 硬规则二：五要素顺序（不可调换）

| 序 | 要素 | 要求 | 示例 |
|---|---|---|---|
| 1 | 位置 | 精准到载体区域 | `画面顶部居中`、`黑板左侧` |
| 2 | 内容 | 英文双引号包裹的真实文本 | `"通义千问"` |
| 3 | 字体细节 | 字体/字号/颜色/字重/描边 | `28号粗体宋体，红色，白描边` |
| 4 | 载体呈现 | 物理载体与工艺 | `绿色黑板白色粉笔手写` |
| 5 | 空间关系 | 与周围元素层级/位置逻辑 | `logo 下方水平排列` |

口诀：**位置 → 内容 → 字体 → 载体 → 关系**。

### 2.3 多段文字：分块描述

不同位置文字块拆成**独立描述单元**，每块各自走五要素，不挤一句。复杂多行在提示词最前加强化前缀：`with the words clearly visible:` / `with the following text clearly rendered:`。长行明确指定换行点。

### 2.4 多语言：按区域分，不按行混

中文标题一区、英文说明另一区；不要中英同排一行。同框确需中英，拆成两个相邻文本块分别描述（同引号内混排高风险）。

### 2.5 六条避坑

做：①每块单独指定对齐（居中/左/右，**勿两端对齐**）；②长行拆多行；③复杂多行加强化前缀。
不做：④不用全角特殊字符（用半角 `$ @ - ()`）；⑤同段不混语言；⑥不给文字加无关修饰（只留五要素）。

### 2.6 文字翻车修复（不重生成整图）

1. 走 Qwen-Image-Edit：以首图为底，**完整重复原文本五要素** + 精准编辑指令（如"修正对齐，补齐缺失字符"）+ "保持其他元素一致"约束。
2. 提参：`steps` 70–80，`cfg` 5.0–6.0。
3. 固定 seed 沿用原图。

---

## §3 权重调节 · 多视角一致性 · 参考图编辑

### 3.1 权重语法（兼容 SD 括号写法，底层为注意力缩放）

| 格式 | 作用 | 倍数 |
|---|---|---|
| `(关键词)` | 提升 | 1.1× |
| `((关键词))` | 嵌套提升 | 1.21× |
| `(关键词:倍数)` | 精确设定 | 按值（推荐） |
| `[关键词]` | 降低 | ~0.9× |
| `[[关键词]]` | 嵌套降低 | ~0.81× |

三条铁律：① 数值 **强化 ≤1.3、弱化 ≥0.8**，越界被忽略甚至反向；② 括号须把主体包住 `(red sports car:1.2)`，裸 `red sports car:1.2` 修饰对象漂移；③ 加权紧跟所修饰主体，整句仍守 §1.1 语序。
> 权重是微调工具，救不回结构性描述缺失。

### 3.2 多视角（无官方自动排版语法）

标准视角词：`front view` / `side view` / `back view` / `three-quarter view` / `top view` / `bottom view`。网格：`2x2 grid layout, four images of the same object from different angles:`。

**三重特征重复法（一致性核心）**：
1. 核心特征（颜色/纹理/材质/结构/logo 位置）在每个视角**逐字重写**，禁止 `the same`/"同上"/"如前"替代（`the SAME red car` 仅为强调，不能替代重复）。
2. 光照与环境写死同一方向/强度/色/背景。
3. 参考图衔接：首视角图作参考图输入 Edit 续作，偏差可压到 5° 内。

收尾一致性句（必加）：
```
all images have the same exposure, consistent light direction, no distortion, no perspective shift, uniform size and scale
```
参数：`steps=60~80`，`cfg=5.0~7.0`，固定 seed；负向追加视角/比例/光照/特征一致性词。专用 LoRA（本地已加载才写）：开头加 `<sks>` + `multiple-angles-lora`。

> ⚠️ **能力边界（v0.3.3 蒸馏自社区/官方，多源验证）——纯文生图无法可靠做「人物三视图/多面板并排」**：
> 1. **排版不可控**：Qwen-Image 无自动多视角并排语法。`front/side/back view` 并列时模型可能理解成"三个独立画面"而非"并排三面板"——排版乱、漏面板、重叠。
> 2. **脸会漂移**：纯文生图无特征锁定机制，三个面板同一张脸的高保真（90%+）**只来自参考图/编辑（img2img）**，文生图做不到。
> 3. **指令过载失败率高**：布局+逐件服装+姿势+一致性塞一个 prompt → 多条件控制失败概率高（社区实测建议简洁 prompt 打底、逐步迭代）。
>
> **正确工作流（人物一致性）**：
> - **分步 img2img（最稳）**：① 文生图先出「正面全身」作身份锚点 → ② 复用该图 Edit 出「背面」 → ③ 复用出「面部特写」 → ④ 拼图。每步 prompt 只写**锚点描述 + 单一目标变化**（如 `same person as input image, same makeup and hairstyle, turn around showing back view, consistent lighting`），不重新定义一切。
> - **多图联合编辑**（Qwen-Image-Edit-Plus/2511）：输入 1~3 张参考图，prompt `same character from input images, front view, side view, back view, consistent hairstyle and outfit` → 一次出多视角。
> - **锁身份开关**：Edit 节点 `Preserve Identity`（默认开）+ `Identity Strength 0.7~0.9`。
> - **文生图单张三视图**：仅作概念探索，接受脸漂移/排版乱，不用于"病理级一致性"需求。

### 3.3 参考图编辑（Qwen-Image-Edit）

固定骨架：`[完整重复原图核心特征] + [本次精确改动指令] + [一致性约束]`。三段缺一不可。局部擦除：`移除选区内的多余文字，用与背景相同的纹理、颜色填充该区域，保持光影和细节一致性`。参数 `steps=70~80`，`cfg=5.0~6.0`，沿用原图 seed。

---

## §4 摄影镜头语言（写实/风格化精度增强）

> 只增强表达精度，不改 §1 结构公式/负向/参数；冲突以 §1 为准。每层挑 1~2 关键参数，写实图 80~200 词。

五层框架：**主体 → 环境 → 光线 → 技术 → 风格**。

- **光线方向**：`Rembrandt lighting` / `butterfly lighting` / `split lighting` / `loop lighting` / `side lighting` / `backlight` / `volumetric light`。给"方向+效果特征"更听话。
- **光质色温**：`hard light`/`soft light`/`diffused light`/`rim light`/`hair light`；暖 `warm golden tones`、冷 `cool blue tones`、混 `mixed color temperature`。
- **机位焦距景深**：`eye-level`/`low-angle`/`high-angle`/`top-down`；`wide-angle`/`telephoto (85–135mm)`/`50mm`；`shallow DOF (f/1.4–2.8)`/`deep DOF (f/8+)`。
- **胶片模拟**：`shot on Kodak Portra 400` / `Fuji Velvia 50` / `Ilford HP5` / `Cinestill 800T`。
- **皮肤质感与防塑料（写实人像关键，实测多源验证）**：
  - 正向纹理锚点（**选 1~2 个即可，勿堆砌**）：`visible skin pores` / `natural skin texture` / `subsurface scattering` / `soft matte finish` / `film grain`。胶片颗粒尤其对 Euler 采样有效——靠噪点伪造纹理，抵消默认光滑。
  - ⚠️ **`photorealistic` 是塑料感触发词**：模型"过度努力"反而输出塑料皮。写实人像优先 `raw photo, unretouched, analog film, film grain`。
  - ⚠️ **「均匀柔和大面积柔光」是塑料感温床**：全脸同亮=磨皮证照感。必须给受光面/暗部/局部高光：`soft diffused light with highlight on T-zone and natural shadow transitions`。
  - 防塑料负向词（进 negative）：`plastic skin, smooth skin, airbrushed, waxy skin, oily skin, fake glow, doll-like, beauty filter, over-smooth, retouched`。
  - 参数：人像 `cfg` 别过高（>6 越塑料）；ComfyUI 采样器 `Bong_Tangent` 保纹理。
  - **勿写 `ugly skin`/`bad skin`**——会连带删掉纹理；写微瑕疵 `slight skin imperfections` 反而更真实。
- **参考摄影师**（必须"人名+一句特征"兜底）：`Annie Leibovitz` / `Peter Lindbergh` / `Steve McCurry` / `Sebastião Salgado` / `Wes Anderson` / `Roger Deakins`。
- **特殊技法**（按需）：`double exposure`/`long exposure`/`light painting`/`tilt-shift`/`fisheye`/`anamorphic lens`。
- 平台专属语法（MJ `--ar`、SD embedding）**不适用 Qwen**，一律不写。

---

## §5 场景模板与完整案例

> 用法：选骨架填空 → 对照案例校准颗粒度 → 跑检测器。所有模板过 §1 结构公式与长度限制。

### 5.1 骨架模板

**人像/写实**
```
[年龄+人种+五官]，[发型发丝]，[服装材质颜色]，[表情姿态]，
[场景与陈设]，[光线方向+光质+色温]，[机位+焦距+景深]，[胶片/照片质感]，[氛围]
```
**产品/电商**
```
[产品+材质表面]，置于[台面/背景]，[布光]，[机位+景深]，[比例参照]，[品牌调性]，商业广告级质感
```
**风光**
```
[地点+地质]，[时段+天气]，[前中背景层次]，广角大景深，[光质方向]，[色彩风格]，[胶片/画意]
```
**时尚**
```
[模特+表情+服装+妆发]，[场地]，[动感姿态]，[布光]，[构成]，[杂志美学]，[参考风格+特征兜底]
```
**文字密集图（海报/信息图/报纸/UI/分镜）**
```
Create one [画幅] [成品类型] titled "[标题]".
[信息层级：分区/侧栏/表格/图解]
[文本块1：位置 + "内容" + 字体 + 载体 + 空间关系]
[文本块2：同上]
[视觉约束：构图/材质/光线/色彩/渲染]
[语言与可读性：指定语种，小字清晰，禁伪文字]
[画幅], [精度词 print-sharp detail / publication-ready]
```
**多视图/一致性**
```
[N]x[M] grid layout, [数量] images of the same [主体] from different angles, uniform lighting and consistent details:
top left: [视角] of the same [主体], [核心特征完整重复], [统一背景];
...
all images have the same exposure, consistent light direction, no distortion, no perspective shift, uniform size and scale
```

### 5.2 完整实测案例（可直接改写复用）

**案例 A · 含多段文本的商业海报**（中文版）
```
珠宝品牌宣传海报，风格高端商业摄影，留白构图，画面底部黑色横向矩形横幅，横幅两行居中文字：第一行"璀璨永恒"白色毛笔书法字体，第二行"ETERNAL SPARKLE"银色无衬线字体；右上角银色菱形品牌logo；背景黑色渐变带细微纹理；主体中央钻石戒指，铂金戒托，圆形明亮式切割；光从左上照射，戒指下柔和阴影；整体黑白调，高级典雅；居中排版，文字清晰可读、对比良好
```
负向：`low resolution, low quality, deformed layout, distorted text, blurred text, misplaced elements, oversaturated, waxlike face, bad composition, extra elements, bad perspective`
参数：`size=1728*2368`(3:4)｜`steps=60`｜`cfg=5.0`｜固定 seed
有效点：两行文字五要素齐备；主体/光/色调/构图按官方语序。

**案例 B · 工业产品四视图（一致性）**
```
2x2 grid layout, four images of the same wireless headset from different angles, uniform lighting and consistent details:
top left: front view of the same wireless headset, matte white body, round ear cups, white headband with black adjustment strap, gray logo outside ear cups, pure white studio wall;
top right: side view of the same wireless headset, matte white body, round ear cups, white headband with black adjustment strap, gray logo outside ear cups, pure white studio wall;
bottom left: back view of the same wireless headset, matte white body, round ear cups, white headband with black adjustment strap, gray logo outside ear cups, pure white studio wall;
bottom right: top view of the same wireless headset, matte white body, round ear cups, white headband with black adjustment strap, gray logo outside ear cups, pure white studio wall;
all images have the same exposure, consistent light direction, no distortion, no perspective shift, uniform size and scale
```
负向：`low resolution, low quality, deformed headset, inconsistent proportions, inconsistent lighting, distorted details, blurred edges, deformed parts, missing elements, extra elements, perspective deviation, angle deviation`
参数：`size=2048*2048`(1:1)｜`steps=70`｜`cfg=6.0`｜固定 seed
有效点：四段逐字重复核心特征，无简略指代；末尾统一约束。偏长，走 API 前先跑检测器确认字符数，压缩时**保特征重复段**。

**案例 C · 中英混排 + 沿曲线排版**
```
科技主题横幅，蓝色渐变电路板背景，中央发光线条脑图；文字沿脑图边缘：上部中文"人工智能未来"沿曲线排列，发光浅蓝无衬线粗体；下部英文"ARTIFICIAL INTELLIGENCE FUTURE"沿同曲线，发光浅蓝无衬线粗体；左下角白色小logo；极简科技感；文字清晰可读、布局平衡、与背景完美融合
```
负向：`low resolution, low quality, distorted text, blurred text, misplaced text, overlapping text, incorrect line spacing, deformed layout, oversaturated, bad composition, extra elements, bad perspective`
参数：`size=2688*1536`(16:9)｜`steps=70`｜`cfg=5.5`｜固定 seed
有效点：中英分区（上/下），字体描述一致保视觉统一，明确排列路径。

### 5.3 官方案例库索引（19 条全文见 `official-cases.zh.md`）

| 分类 | 覆盖 | 典型 |
|---|---|---|
| 长篇信息设计 | 高密度多版块出版物 | #1 九宫格知识图谱 |
| 排版与出版 | 小字/公式/批注/多语言 | #4 代数几何论文、#5 周日报纸 |
| 界面与世界知识 | 界面模拟/嵌套 UI/知识图解 | #2 四层嵌套界面、#10 直播导播台 |
| 写实摄影与材质 | 皮肤/毛发/纸张/织物 | #7 未磨皮窗边人像 |
| 参考图编辑与修复 | 修复/改写/图版化 | #8 水墨鹰图修复、#11 昆虫照转研究图版 |

检索：Grep `official-cases.zh.md` 搜分类名或场景词。**案例编号 1–15、17–20，没有 #16**——引用别编造。

---

## §6 排障与检测器规则总表

### 6.1 症状 → 病因 → 处方

**文字扭曲/偏移/缺字符**：引号用错→改英文双引号；五要素不全→补；多段挤一句→拆；长行未拆→指定换行；两端对齐→改居中/左右；参数偏低→steps 60–80、cfg 5–7；仍瑕疵→Edit 局部修，固定 seed。
**多余文字**：负向最前加 `文字/文本/字符` 或更准 `乱码/模糊文字`；关 `prompt_extend=false`；Edit 局部擦除；或无文字参考图约束。
**权重无效**：查数值（强化≤1.3/弱≥0.8）；查括号包裹；提 cfg 5–6；加 `highly detailed`；回描述本身补细节。
**多视角不一致**：特征逐字重复；光照写死统一；基准参考图 Edit；steps 70–80；本地已加载才上 `<sks>` LoRA。

### 6.2 检测器规则总表（`scripts/check_prompt.py`）

等级：**BLOCK** 必改（退出码 1）｜**WARN** 高概率掉精度（除非有理由否则改）｜**INFO** 可选优化。

| 代码 | 等级 | 检查项 | 触发条件 |
|---|---|---|---|
| L001 | BLOCK | 正向超长 | 超目标上限（api 800 / v3 4.5K token / local 宽松） |
| L002 | WARN | 缺负向 | 未提供 negative |
| L003 | BLOCK | 负向超长 | 负向 > 500 字符 |
| L004 | WARN | 负向过弱 | 未含官方模板核心项（低分辨率/低画质/畸形/AI感） |
| Q001 | BLOCK | 引号类型错误 | 中文双引号「" "」或成对单引号包裹疑似渲染文本 |
| Q002 | BLOCK | 引号未闭合 | 英文双引号数量为奇数 |
| Q003 | WARN | 单块文本过长 | 单引号块 > 40 字符未说明换行 |
| Q004 | WARN | 同块中英混排 | 单引号块内同时含 CJK 与拉丁字母 |
| Q005 | WARN | 五要素缺失 | 有引号文本但缺位置/字体/载体/空间关系词 |
| N001 | BLOCK | 正向含否定 | 中文否定词（不要/没有/不含/避免/禁止）或 without/avoid/exclude/don't |
| N002 | WARN | 疑似软否定 | `no …`/`not …`/去掉/移除（`no staged lighting` 白名单放行） |
| W001 | BLOCK | 权重越界 | `(kw:x)` 中 x>1.3 或 x<0.8 |
| W002 | BLOCK | 裸权重 | `词:1.2` 未被括号包裹 |
| W003 | WARN | 嵌套过深 | 括号嵌套超 2 层 |
| S001 | BLOCK(api)/WARN | size 分隔符错 | 用 `x`/`X`/`×` 而非 `*` |
| S002 | BLOCK | size 越界 | 像素总数不在 512²~2048² |
| S003 | INFO | size 非推荐值 | 不在官方推荐分辨率表 |
| P001 | WARN | 步数异常 | steps < 20 或 > 80 |
| P002 | BLOCK | 引导系数越界 | cfg > 7.0 或 < 1.0 |
| T001 | WARN | 文字场景参数偏低 | 多块引号文本但 steps<60 或 cfg<5.0 |
| V001 | WARN | 多视角缺一致性约束 | ≥2 视角词但无统一光照/收尾句 |
| V002 | WARN | 多视角简略指代 | 出现 `同上`/`as above`/`same as before` |
| V003 | INFO | 人物多视角提示 img2img | 人物+≥2 视角词 → 纯文生图多面板并排/同一张脸不可靠，优先参考图 Edit 分步生成 |
| A001 | WARN | 模糊形容词 | 好看/高级感/大气/beautiful/stunning/masterpiece |
| A002 | WARN | 全角特殊字符 | 正向含全角 ＄＠（） |
| A003 | WARN | 人像缺皮肤纹理锚点 | 检出人像/特写词但正向无 pores/skin texture/film grain 等 → 默认输出磨皮塑料皮 |
| A004 | WARN | 负向缺防塑料词 | 人像场景负向无 plastic skin/oily/油光/塑料皮肤 等 → 油腻感高发 |
| C001 | WARN | 中英语言不一致 | 正向中文主而负向英文（或反之） |
| I001 | INFO | 缺质量锚定 | 未检出画质/风格/摄影锚定词 |
| I002 | INFO | 建议固定 seed | 文字密集/多视角且未提供 seed；**仅在显式传入参数时检查**（Agent 不输出 seed） |

### 6.3 检测器用法约定

- **交付前必跑一次，BLOCK 清零才算完成**。
- WARN 可保留，但交付说明写清理由（如 `no staged lighting` 触发 N002 属官方用法，保留）。
- `--json` 输出结构化结果，便于 Agent 自动迭代：读 `issues[].code` → 定位修复条 → 改写 → 复检。
- **参数类规则 S001~S003 / P001~P002 / T001 / I002 仅在显式传入 `--size`/`--steps`/`--cfg`/`--seed` 时生效**；纯提示词模式（Agent 只出词、不传参数）不触发，符合「参数不由 Agent 控制」的边界。
- 检测器是**静态语法检查**，不判创意好坏与语义合理——过检 ≠ 出好图，构图内容质量仍靠本章方法论。
