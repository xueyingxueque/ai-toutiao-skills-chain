# AI 头条副业技能链（ai-toutiao-skills-chain）

![skills](https://img.shields.io/badge/本仓技能-7-blue)
![engine](https://img.shields.io/badge/AI今日头条副业引擎-v6.6-green)
![dispatch](https://img.shields.io/badge/dispatch-TeamCreate%20专家团-orange)
![topic](https://img.shields.io/badge/topic-agent--skills-9cf)
![video-engine](https://img.shields.io/badge/视频引擎-agent--director--engine-lightgrey)

> 砚白 · 题眼：技能不是"像卡兹克"，技能就是卡兹克——一个先用过、再讲给你听的门童。

---

## 这是什么

一个 **Agent Skill 创库**（Agent Skills 开放标准集合仓库）：把「AI 头条 / 微头条 / 公众号」内容生产的技能，按社区标准打包，装到任意 WorkBuddy 实例即可复用。

说实话，这套东西我前后跑了**不下 50 次自动化任务**，才把它磨成今天这条流水线。**本仓 7 个技能**，加上依赖的视频引擎仓库 **8 个技能**，加起来 **15 个打工人**——你只管定方向，剩下的活它自己干。

> **灵魂不提供**：卡兹克灵魂 / 砚白灵魂 / 编剧子灵魂-漫长漫才 这三个「人格」技能**不随本仓开源**（作者意愿，不白送灵魂 IP）。写作生产的人格层需你自备卡兹克灵魂；视频引擎的人格层随 `agent-director-engine` 仓库自行解决。你拿到的是「会干活的打工人」，不是「会写稿的灵魂」。

它解决的事很朴素：普通人用 AI 不是用不起来，是用不深、用不赚钱。大家都在"试 AI"，没人在"靠 AI 打工"。这条链路就是一台**一人公司内容工厂**——你当老板，Agent 当打工人，从抓素材到发头条，全自动。

我把引擎比喻成**门口引路的门童**：它在前头探路，你跟着走就行，不用自己摸黑。每个技能就是它的一个同事，各管一摊，谁该干啥写死在流程里，不抢活、不漏活。

> 本仓库是「一人公司（OPC）内容工厂」的生产线源码，**脱敏后开源分享**。技能本身不含账号与本地偏好——装到任意 WorkBuddy 实例即可复用，别人也能用，你也能送人。

### 遵循的 Skill 标准

本创库按社区 Agent Skills 开放标准组织（参考 [agentskills.help 规范](https://agentskills.help/zh/docs/spec) 与 Anthropic SKILL.md 规范）：

- **每个技能一个文件夹**，核心是 `SKILL.md`——带 `name`（小写连字符）+ `description`（说明做什么+何时用）的 YAML frontmatter；
- **渐进式披露**：复杂技能用 `references/`（文档）、`scripts/`（可执行）、`assets/`（模板）拆分，Agent 按需加载，不撑爆上下文；
- **一个 Skill 一职责**：不把"采集+写作+发布"塞进一个技能；
- **集合仓库用根 README 做索引**，并打 `agent-skills` topic 便于发现。

---

## 一、技能链路架构

```mermaid
flowchart TD
    ROOT["AI今日头条副业引擎 v6.6（总控·专家团派遣）"]

    ROOT --> S1["① 素材采集"]
    ROOT --> S2["② 选题炼金"]
    ROOT --> S3["③④ 写作生产 v1.1.0（需自备卡兹克灵魂）"]
    ROOT --> S5["⑤ 合规质检"]
    ROOT --> S7["⑦ 视觉 / 视频"]
    ROOT --> S9["⑨ 自动发布平台引擎"]

    S7 ==>|外部依赖·独立仓库| DIR["agent-director-engine（视频引擎全家桶）"]
    click DIR "https://github.com/xueyingxueque/agent-director-engine" _blank

    DV["本地配音工坊 v0.5.1（配音后端）"] -.供导演后期.-> DIR

    KD["anti-xiegao-guard（反洗稿技能）"] -.供写作/质检参考.-> S3
    KD -.供写作/质检参考.-> S5
```

**调度模型（v6.6 关键升级）**：全流程统一走 TeamCreate 专家团模式——开工 `TeamCreate` 建「AI头条今日生产专家团」，所有执行环节（①②③④⑤⑦⑨）子 Agent 作为团队成员派遣（`name` + `team_name` 必填），后台跑、完成自动通知，验收后 `shutdown_request` + `TeamDelete` 优雅解散。唯一例外：⑥ 总装 HTML 由总指挥自己做。

**关于视频引擎（⑦）**：导演引擎及其子技能、ComfyUI、千问生图、知识蒸馏**不住在本仓**——它们有独立仓库 [`agent-director-engine`](https://github.com/xueyingxueque/agent-director-engine)，本仓只**链接调用**，不重复维护。翻译一下：**一套视频引擎，全网只用一份**，头条流水线只管伸手去调。

---

## 二、本仓技能清单（7 个打工人）

| 技能 | 版本 | 角色 | 关键依赖 |
|---|---|---|---|
| AI今日头条副业引擎 | v6.6 | 总控·九环节流水线调度（工头） | 全部子技能 |
| 素材采集 | v1.0.0 | ① WebSearch 抓 AI 资讯（侦察兵） | — |
| 选题炼金 | v1.0.0 | ② 四基因筛 + 8 维打分（选品师） | — |
| 写作生产 | v1.1.0 | ③④ 母稿 + 长文/微头条 + 自洗三遍 | **需自备卡兹克灵魂** |
| 合规质检 | v1.0.0 | ⑤ 三道门脱敏 + 质量闸（纪委） | — |
| 自动发布平台引擎 | 最新 | ⑨ 头条/抖音/小红书发布调度 | 浏览器 CDP |
| 本地配音工坊 | v0.5.1 | TTS 分段配音 + 混音（供导演后期调用） | 导演引擎仓库 |

> ⚠️ **灵魂不随本仓提供**：卡兹克灵魂 / 砚白灵魂 / 编剧子灵魂-漫长漫才 已移出公开仓（作者不白送人格 IP）。`写作生产` 跑之前请自备卡兹克灵魂并装入技能目录；视频引擎的人格层由 `agent-director-engine` 自行解决。
>
> 另有 `projects/distill-anti-xiegao/anti-xiegao-guard/`——由知识蒸馏总引擎沉淀的可运行反洗稿技能，供写作/质检参考（详情见下「目录结构」）。

---

## 三、外部依赖（不住本仓 · 见 [`agent-director-engine`](https://github.com/xueyingxueque/agent-director-engine)）

视频环节（⑦）全家桶在独立仓库维护，**本仓不重复上传**：

| 技能 | 版本 | 在本仓链路中的角色 |
|---|---|---|
| Agent导演引擎 | v4.19.3 | ⑦ 视频总控·四幕+后期禁令 |
| 导演-读本 | v1.6.0 | 幕一 归一化 intake |
| 导演-编剧 | v4.26.1 | 幕二 分镜/台词（VOX 五场景） |
| 导演-视觉 | v1.34.1 | 幕三 出图/视频（FL2VA/链式 I2V） |
| 导演后期 | v1.0.2 | 幕四 配音/混音/剪辑/封面 |
| ComfyUI引擎 | v1.4.8 | 本地 ComfyUI 出图/出视频 |
| 千问图像提示词工坊 | v0.3.6 | Qwen 生图结构化提示词 + 静态检测 |
| 知识蒸馏总引擎 | v0.1.0 | 领域知识 → 可运行 Skill |

---

## 四、安装（两步克隆 + 三步还原）

1. 克隆本仓（头条流水线）+ 视频引擎仓（⑦ 依赖）：
   ```bash
   git clone https://github.com/xueyingxueque/ai-toutiao-skills-chain.git
   git clone https://github.com/xueyingxueque/agent-director-engine.git
   ```
2. 把 `ai-toutiao-skills-chain/SKILLS_CHAIN/` 下各技能目录，连同 `agent-director-engine/skills/` 下所需技能，复制到 WorkBuddy 技能目录：
   - 用户级：`<HOME>/.workbuddy/skills/`
   - 或项目级：`<WORKSPACE>/.workbuddy/skills/`
3. `projects/distill-anti-xiegao/anti-xiegao-guard/` 同样复制到 skills 目录即可被调用。
4. 按下方「占位符还原」把技能内的 `<XXX>` 改成你本机的实际路径。
5. **灵魂自备**：本仓不含任何「灵魂」人格技能。若要跑 `写作生产` 的人格层，请自行准备卡兹克灵魂并放入技能目录；视频引擎人格层由 `agent-director-engine` 负责。

> 别漏第 4 步——路径不还原，技能就是个不会动的壳。本地还得先部署好依赖：ComfyUI（含 303 文生图工作流）、千问生图后端、配音后端、浏览器 CDP（发布用）。这些依赖的安装说明在 [`agent-director-engine`](https://github.com/xueyingxueque/agent-director-engine) 仓库内。

---

## 五、占位符还原（脱敏说明）

原技能含本机绝对路径，已统一替换为以下占位符，**使用前请按需还原**：

| 占位符 | 原值（示例） | 含义 |
|---|---|---|
| `<WORKSPACE>` | `D:/AI天选打工人` | 你的项目根目录 |
| `<ENGINE_ROOT>` | `D:/Agent引擎` | Agent导演引擎根目录 |
| `<SKILLS_ROOT>` | `C:/Users/Administrator/.workbuddy/skills` | WorkBuddy 技能目录 |
| `<COMFYUI_ROOT>` | `D:/AITools/ComfyUI` | 本机 ComfyUI 安装目录 |
| `<LOCAL_D>` | `D:/` | 本机 D 盘根（示例/临时路径） |
| `<HOME>` | `C:/Users/Administrator` | 用户主目录 |

> 已排除的内容：`config_accounts.yaml`（账号配置）、各技能 `memory/`（运行日志）、`*_backup_*` / `_deprecated_*` / `_archive/`（废弃快照）、`community-prompts/`（第三方样例）、本地配音工坊的 `_deprecated_20260803`（1.1G 废弃引擎）、`outputs/segments/音频/audio`（运行产物）。
>
> 一句话：你拿到的是**干净的技能**，不是我的电脑备份。账号、日志、翻车现场全剔了。

---

## 六、目录结构

```
ai-toutiao-skills-chain/
├── README.md
├── .gitignore
├── SKILLS_CHAIN/              # 本仓 7 个技能（脱敏后，不含灵魂）
│   ├── AI今日头条副业引擎/
│   ├── 素材采集/ 选题炼金/
│   ├── 写作生产/ 合规质检/
│   └── 自动发布平台引擎/ 本地配音工坊/
└── projects/
    └── distill-anti-xiegao/    # 知识蒸馏产物（洗稿最新解决方案调研 → 反洗稿技能）
        ├── OVERVIEW.md / DIGEST.md / INDEX.md / GLOSSARY.md
        ├── research/           # 网络调研素材与候选单元
        ├── anti-xiegao-guard/  # 可运行反洗稿技能（SKILL.md + test-prompts.json）
        └── 测试-*.md            # 自洗三遍协议实测长文样例

# 外部依赖（不在本仓，见 agent-director-engine）
agent-director-engine/
└── skills/                     # Agent导演引擎 + 4 子技能 + ComfyUI + 千问 + 知识蒸馏 + 视频风格库
                                 # （含视频引擎所需人格层；本仓不提供灵魂）
```

---

## 七、核心特性速览

- **原创自洗三遍协议**（写作生产 v1.1.0 硬闸门）：事实洗 / 表达洗 / 骨架洗，防洗稿侵权，findings 无声明即打回。说白了——**先自己抄自己三遍，再把最不像的那版发出去**，平台都挑不出毛病。
- **VOX 风格 + 卡兹克 IP**（视频）：两份正典锁死风格与 IP，源头一次不漂移。风格这玩意，漂一次就全废，所以从根上焊死。
- **首尾帧连续**（导演引擎 v4.19.3）：FL2VA 双锁（人物/手绘/VOX 优先）与链式 I2V 兜底（纯物镜），邻接像素 MAE 校验。翻译一下：**前一秒和后一秒接得上，不像抽风**。
- **R0 后期禁令**：导演禁自做后期，必须独立派发【后期 Agent】。一个人又导又剪，迟早崩，所以拆开。
- **反洗稿**：由知识蒸馏总引擎从网络调研沉淀为 `anti-xiegao-guard` 技能——**别人抄你的，你也有刀**。

---

## 八、它适合谁 / 不适合谁

**适合**：想靠 AI 做头条/微头条/公众号内容、又不想自己写写剪剪盯数据的人；已经用 WorkBuddy、想直接复用成熟流水线的团队。

**不适合**：指望装完就躺赚、不看数据不调方向的——这条链路把执行替你干了，但**定方向、拍板、审美纠偏还是你的活**。你当老板，不是当甩手掌柜。

---

> 砚白 · 题眼：让 AI 替你打工，你当老板。
> 技能即打工人，链路即工厂——装上，开干。
