# 统一分镜 DSL（storyboard.json）

> **唯一数据契约**。上游任何输入形态、下游任何渲染通道，中间只有它。
> 改这个文件 = 改所有产线的接口，慎重。

## 一、完整 Schema

```jsonc
{
  "schema_version": "1.0",

  "meta": {
    "title": "字符串，项目名",
    "logline": "20字内一句话主题",
    "tone": ["调性关键词", "最多3个"],
    "platform": "douyin | xhs | wechat_channel | bilibili | kuaishou | generic",
    "aspect": "9:16 | 16:9 | 1:1 | 4:5",
    "resolution": [1080, 1920],
    "fps": 30,
    "total_duration": 58.4,          // 秒，必须 = Σ shots[].duration
    "render_channel": "S-T-07",        // 主通道 ID，见 ComfyUI引擎 references/06-director-contract.md
    "fallback_chain": ["S-T-05", "S-T-13"],
    "budget": "free | low | unlimited",
    "created_at": "ISO8601"
  },

  "anchors": {
    "characters": [{
      "id": "C1",
      "name": "角色名",
      "anchor": "≥5个视觉特征的原句，跨镜原样复用，不许改写",
      "voice": { "engine": "indextts2", "timbre": "音色ID", "baseline_emotion": "平静" },
      "arc": "角色在本片中的情绪变化：疲惫→怀疑→释然"
    }],
    "scenes": [{
      "id": "S1",
      "anchor": "地点+时间+光源+关键陈设的原句",
      "continuity": ["该场景必须保持的元素：桌上的马克杯"]
    }],
    "style": {
      "anchor": "画风+色调+镜头质感+参照，如：电影感，浅景深，冷青色调，柯达胶片颗粒",
      "negative": "卡通，3D渲染，畸变手指，多余肢体，文字水印，低分辨率",
      "reference_director": "可选，风格特征描述（引用 kb/jimeng/风格模板库.md，不点名真人导演）"
    },
    "lighting": { "anchor": "主光/辅光/轮廓光描述", "mood": "high-key | low-key | natural" },
    "audio": {
      "bgm": { "mood": "低频悬念", "bpm": 90, "path": "可选，已选定的BGM文件" },
      "mix": { "voice_db": 0, "bgm_db": -18, "sfx_db": -12 }
    }
  },

  "shots": [{
    "id": 1,
    "mode": "chain_i2v | fl2va",   // ★ 编剧 A 块模式标注转填——链式 I2V / FL2VA，决定提示词模板
    "t_in": 0.0,
    "t_out": 3.2,
    "duration": 3.2,                 // = t_out - t_in
    "duration_source": "estimated | tts_measured",   // ★ 必须最终为 tts_measured

    "script": "本镜口播文案原文",

    "voice": {
      "speaker": "C1 | narrator",
      "emotion": "设问·压低",
      "speed": 1.0,
      "pause_after": 0.2,
      "audio_path": "03_assets/audio/shot_001.wav",   // 渲染后回填
      "measured_duration": 3.18                        // 渲染后回填，用于回写时间轴
    },

    "visual": {
      "scene_ref": "S1",
      "characters_in_frame": ["C1"],
      "shot_size": "大远景|远景|全景|中景|中近景|近景|特写|大特写",
      "camera": "运镜描述+速度+时长，如「缓慢推镜，2秒，匀速」，一镜只给一个运镜",
      "angle": "平视 | 俯拍 | 仰拍 | 过肩 | 主观视角",
      "composition": "中心构图 | 三分法·主体偏左 | 对角线 | 框中框",
      "content": "本镜画面发生了什么（动作/表情/事件），一句话",
      "physics": "可选，命中物理规则时注入，见 kb/jimeng/物理规则引擎.md",
      "prompt": "最终提示词（★ 由【千问图像提示词工坊】（生图）/【MiniMaxH3视频引擎】（生视频）产出后回写引用，禁止自行拼词）",
      "asset_path": "03_assets/images/shot_001.png",   // 渲染后回填
      "clip_path": "03_assets/clips/shot_001.mp4"      // 视频通道回填
    },

    "audio": {
      "bgm_cue": "本镜BGM动作：进入 | 保持 | 推高 | 收 | 静默",
      "sfx": ["键盘单击", "开门声"]
    },

    "subtitle": {
      "text": "字幕文本，可与 script 不同（更短更抓眼）",
      "style": "default | bold_yellow | highlight_key",
      "keywords": ["需高亮的关键词"]
    },

    "transition": "硬切 | 淡入淡出 | 甩镜 | 叠化 | 遮罩擦除",

    "purpose": "本镜的叙事目的（为什么需要这一镜）。evolve.py 提炼结构骨架时读它",
    "notes": "导演备注，给人看的自由文本"
  }],

  "qc": {
    "L1_technical": null, "L2_consistency": null,
    "L3_narrative": null, "L4_platform": null
  }
}
```

## 二、字段硬约束（校验器强制）

| 规则 | 说明 |
|---|---|
| `meta.total_duration` ≈ Σ`shots[].duration` | 误差 <0.5s |
| `shots[].duration` == `t_out - t_in` | 误差 <0.01s |
| `shots[0].beat` == `"hook"` 且 `duration` ≤3.0 | 黄金三秒铁律 |
| 每个 `characters_in_frame` 中的 id 必须存在于 `anchors.characters` | 防止凭空出现角色 |
| `visual.prompt` 必须包含对应角色的 `anchor` 原句子串 | 防止跨镜变脸 |
| ★ `visual.prompt` 必须由【千问图像提示词工坊】/【MiniMaxH3视频引擎】产出 | **禁止自行拼词**——生图必走千问工坊，生视频必走 H3 引擎；storyboard 只记录技能产出词 |
| `visual.prompt` 必须以 `anchors.style.negative` 结尾 | 全局负面约束 |
| 交付前所有 `duration_source` 必须 == `"tts_measured"` | 防声画错位 |
| `t_in` 单调递增且首镜 `t_in`==0 | 时间轴连续 |
| 同一 `scene_ref` 的连续镜头不得跨越轴线 | 防越轴（人工判断，校验器只警告） |

## 三、提示词拼接顺序（不可调换）

```
[角色锚点原句] + [场景锚点原句] + [本镜内容] + [景别·运镜·角度·构图]
+ [风格锚点] + [物理规则（如命中）] + [负面约束]
```

**示例**：
```
28岁亚洲男性，黑色圆框眼镜，深灰色连帽卫衣，短寸黑发，左手腕黑色运动手环，
深夜出租屋，单人书桌，双显示器冷光，窗外城市霓虹虚化，
他盯着屏幕，手指悬停在键盘上方未落下，眉头微皱，
中近景，缓慢推镜2秒匀速，平视，三分法构图主体偏左，
电影感，浅景深，冷青色调，柯达胶片颗粒，
--no 卡通，3D渲染，畸变手指，多余肢体，文字水印，低分辨率
```

## 四、人类可读分镜表（storyboard.md）

除 JSON 外，**必须同时输出一份给人看的表格**，用户看这个来提意见：

| # | 时间 | Beat | 口播 | 景别 | 运镜 | 画面 | 字幕 | 转场 |
|---|---|---|---|---|---|---|---|---|
| 1 | 00:00–00:03 | hook | 你以为程序员在写代码？ | 中近景 | 缓慢推镜2s | 小林盯屏，手指悬停 | 你以为程序员在写代码？ | 硬切 |

## 五、最小可用示例（board_only 模式可直接产出）

```json
{
  "schema_version": "1.0",
  "meta": {"title":"测试","platform":"douyin","aspect":"9:16","resolution":[1080,1920],
           "fps":30,"total_duration":6.0,"render_channel":"S-T-07","fallback_chain":["S-T-13"],"budget":"free"},
  "anchors": {"characters":[],"scenes":[{"id":"S1","anchor":"纯色深蓝背景"}],
              "style":{"anchor":"极简科技感","negative":"杂乱，水印"}},
  "shots": [
    {"id":1,"beat":"hook","t_in":0,"t_out":3,"duration":3,"duration_source":"estimated",
     "script":"三秒钩子文案","voice":{"speaker":"narrator","emotion":"设问"},
     "visual":{"scene_ref":"S1","characters_in_frame":[],"shot_size":"全景",
               "camera":"静止","content":"标题爆炸式入场","prompt":"..."},
     "subtitle":{"text":"三秒钩子文案","style":"bold_yellow"},"transition":"硬切"},
    {"id":2,"beat":"payoff","t_in":3,"t_out":6,"duration":3,"duration_source":"estimated",
     "script":"落点文案","voice":{"speaker":"narrator","emotion":"肯定"},
     "visual":{"scene_ref":"S1","characters_in_frame":[],"shot_size":"全景",
               "camera":"静止","content":"结论文字","prompt":"..."},
     "subtitle":{"text":"落点文案","style":"default"},"transition":"淡出"}
  ],
  "qc": {"L1_technical":null,"L2_consistency":null,"L3_narrative":null,"L4_platform":null}
}
```

## 六、字段的岗位归属（谁负责填哪块）

DSL 不只是数据结构，它是**剧组的责任分工表**。每个字段都有主人，
点名时 `crew_check.py` 就是按这张表倒查"谁的活没干"。岗位详情见 `13-crew-roles.md`。

| 字段块 | 负责岗位 |
|---|---|
| `meta.logline` `shots[].script` `beat` | 01 编剧 |
| `meta.tone` `platform` `render_channel` `fallback_chain` | 02 导演 |
| `visual.shot_size` `camera` `angle` `composition` `content` | 03 分镜师 |
| `visual.prompt`（镜头参数段）· 渲染调用 | 04 摄像师 DP |
| `anchors.lighting` | 05 灯光师 |
| `voice.audio_path` `measured_duration` · `duration_source` | 06 录音师 |
| `production-log.jsonl`（外部文件） | 07 场记 |
| `characters[].voice` `arc` · `shots[].voice.emotion` `speed` | 08 演员 |
| `characters[].anchor` · `scenes[].anchor` `continuity` | 09 美术服化道 |
| `t_in` `t_out` `duration` · `transition` | 10 剪辑师 |
| `style.anchor`（色调部分） | 11 调色师 |
| `anchors.audio` · `shots[].audio.bgm_cue` `sfx` | 12 音效配乐 |
| `shots[].subtitle` | 13 字幕师 |
| `visual.physics` | 14 特效 VFX |
| `anchors` 全部锚点 · `style.negative` | 15 一致性总监 |
| `visual.prompt` 最终拼接顺序与语法 | 16 提示词工程师 |

> **空字段 = 缺岗**，不是"这次不需要"。真不需要就在 `intake.json` 的 `crew_waived` 里写明理由（R10）。
