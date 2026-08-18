---
name: 知识蒸馏总引擎
description: 知识蒸馏总引擎——融合女娲(蒸馏人思维)/仓颉(蒸馏书方法论)/darwin(进化任意skill)三大能力的统一蒸馏引擎。输入人名/书籍/长视频/播客/课程/模糊需求 → 自动决策蒸馏类型 → 多 Agent 深度加工 → 产出可运行 Skill + test-prompts.json → 压力测试进化闭环。触发场景：用户说「蒸馏XX」「造skill」「XX的思维方式」「做个XX视角」「拆书」「把这本书/这个视频/这个播客蒸馏成skill」「更新XX的skill」「进化这个skill」「让XX skill 更聪明」或模糊需求如「我想提升决策质量」「有没有一种思维方式能帮我看透商业本质」。产出的人物 Skill 即插即用，产出的书籍 Skill 按 RIA++ 六段结构可被真实调用，两者都带 darwin 兼容测试文件可一键接入进化。
agent_created: true
version: 0.1.0
---

# 知识蒸馏总引擎

**一句话**：一个入口，蒸馏「人 / 书 / 任意内容」，进化「任意 Skill」——三合一统一流水线。

> 融合来源：**女娲**（蒸馏人，alchaincyf/nuwa-skill，MIT）+ **仓颉**（蒸馏书，kangarooking/cangjie-skill，AGPL-3.0）+ **darwin 理念**（进化任意 skill，test-prompts 驱动）。三者方法论已深度归一为同一套「输入 → 决策 → 加工 → 输出 → 自检」引擎框架。

## 引擎架构

```
一句话需求（人名/书名/内容/进化请求/模糊困惑）
  → [决策] 类型判定
  │   ├─ 明确人名/主题 ────────────→ 蒸馏人模块（references/distill-person.md）
  │   ├─ 书籍/长视频/播客/课程/长文 → 蒸馏书模块（references/distill-book.md）
  │   ├─ 已有 skill 要进化/更新 ────→ 进化模块（references/evolve.md）
  │   └─ 模糊需求 ────────────────→ 诊断推荐（先反推蒸馏对象，再进对应模块）
  → [加工] 模块流水线（多 Agent 并行采集/提取 → 检查点 → 提炼/构造）
  → [输出] 可运行 Skill（同构产物）+ test-prompts.json（darwin 兼容格式）
  → [自检] 三重验证 + 诱饵测试 + quality_check + 诚实边界 → 通过才交付
  → [进化] 使用中经验回写 → 定期再蒸馏 → 循环
```

## 三模块统一产物（同构设计）

无论蒸馏人还是书，产出物都是**可被 Agent 真实调用的 Skill**，且共享同一骨架基因：

| 维度 | 蒸馏人（思维 Skill） | 蒸馏书（方法论 Skill） |
|---|---|---|
| 核心内容 | 心智模型 + 决策启发式 + 表达 DNA + 反模式 | R/I/A1/A2/E/B 六段（原文引用+解读+案例+触发+步骤+边界） |
| 触发机制 | frontmatter description 写明「用 X 视角」「X 会怎么看」 | A2 触发条件 → description 字段 |
| 诚实边界 | 心智模型局限 + 信息截止时间 | B 段：不适用场景 + 作者盲点 |
| 测试文件 | fidelity-scorecard 自检 | test-prompts.json（含诱饵测试） |
| 进化接口 | 同 test-prompts.json 格式 | test-prompts.json（darwin 兼容） |

## 使用步骤

### Step 1 · 入口分流（决策层）

收到输入先判类型：

| 用户输入 | 路径 |
|---|---|
| 「蒸馏芒格」「做个费曼 skill」 | 蒸馏人·直接路径 |
| 「我想提升决策质量」「需要个思维顾问」 | 蒸馏人·诊断路径（先推荐候选） |
| 「拆《穷查理宝典》」「把这本书/视频蒸馏成 skill」 | 蒸馏书 |
| 「更新 XX 的 skill」「让 XX skill 进化」 | 进化模块 |
| **「把XX做成灵魂」「造灵魂」「XX的灵魂」** | **灵魂制作器（交 `~/.workbuddy/skills/灵魂制作器/`，产出灵魂格式）** |

> **灵魂专项路由**：凡用户意图是"造一个有灵魂的人格/角色/原创作者"，**一律路由到灵魂制作器**——蒸馏人模块的 Phase 3 构建也改用灵魂制作器（见 distill-person.md 顶部标注），产出 9 层灵魂格式而非 -perspective 格式。

**分流后加载对应模块 reference 并严格按其流程执行**（distill-person.md / distill-book.md / evolve.md 是详细操作规程，SKILL.md 只做路由与红线）。

### Step 2 · 执行模块流程（加工层）

- **蒸馏人**：Phase 0 澄清/诊断 → 0.5 建目录（自包含铁律）→ 1 六 Agent 并行采集（著作/对话/表达/他者/决策/时间线；黑名单：知乎/公众号/百度百科）→ 1.5 调研检查点 → 2 框架提炼（心智模型三重验证 3-7 个 + 决策启发式 5-10 条 + 表达 DNA）→ 2.5 提炼确认 → 3 构建（按 skill-template.md）→ 4 质检（quality_check.py 六项）→ 5 交付
- **蒸馏书**：阶段 0 Adler 整书理解 → 阶段 1 五 extractor 并行提取 → 1.5 三重验证筛选（跨域/预测力/独特性）→ 阶段 2 RIA++ 构造 → 3 Zettelkasten 链接（INDEX/GLOSSARY）→ 4 压力测试（诱饵必含同书兄弟 skill）→ 5 交付（DIGEST + 安装）
- **进化**：见 evolve.md —— 用 test-prompts.json 驱动 + 经验回写 + 用户纠正立即沉淀

### Step 3 · 质量红线（违反则阻止输出）

1. 每个产出 Skill 必须通过全部验证（人：三重验证心智模型；书：三重验证单元）
2. 必须带诚实边界（人的局限 / 书的 B 段），宁可 60 分诚实不造假 90 分
3. 必须带 test-prompts.json 且含诱饵测试（至少 1 条同主题兄弟 Skill 混淆场景）
4. description 必须写明触发条件，不许只写「一个关于 X 的 skill」
5. 调研/提取结果必须落盘保留审计轨迹（research/ candidates/ rejected/），Skill 必须自包含

### Step 4 · 交付与进化（输出 + 自检层）

- 交付位置：用户级 `~/.workbuddy/skills/<skill-name>/`（或项目级）
- 交付时告知用户：「已产出，test-prompts.json 可喂进化模块一键进化」
- 每次使用后按 hermes 纪律把经验写回引擎 memory；错误第 2 次出现必须补进对应模块 reference

## 工具脚本（scripts/）

| 脚本 | 来源 | 用途 |
|---|---|---|
| `download_subtitles.sh` | 女娲 | YouTube 字幕下载（人工优先→中→英→自动） |
| `srt_to_transcript.py` | 女娲 | SRT 清洗为纯文本 |
| `merge_research.py` | 女娲 | 调研摘要合并（Phase 1.5 检查点） |
| `quality_check.py` | 女娲 | 人物 Skill 六项质检（Phase 4） |
| `generate_star_history.py` | 仓颉 | GitHub star 历史生成 |

## 边界（什么时候不用本引擎）

- 单纯的书摘/读后感/内容总结 → 不是蒸馏，直接回答即可
- 作者人设角色扮演（纯娱乐聊天）→ 蒸馏人模块产出的是「思维顾问」非「扮演者」
- 一次只蒸馏一个对象；批量蒸馏需用户明确要求
- 没有文本源的「拆书」→ 停下来向用户要文本，不凭记忆蒸馏

## 生态关联

- **灵魂制作器**：人格蒸馏产出「灵魂」时路由到它（`~/.workbuddy/skills/灵魂制作器/`）——蒸馏人的采集/提炼能力本引擎保留，构建/登记委托灵魂制作器（9 层灵魂格式 + 生命档案 + soul-test）
- **MiniMaxH3视频引擎**：本引擎的姊妹引擎——它蒸馏领域知识出片，本引擎蒸馏任何内容出 Skill
- **hermes-learning-loop**：进化模块的纪律载体（经验→沉淀→改进闭环）

## 自检与维护

- 每次蒸馏完成后复盘：本次流程有无可标准化步骤？写回本引擎
- 模型/工具脚本变更 → 更新对应 reference
- 新踩坑 → 补进 distill-person / distill-book / evolve
- 版本迭代 → 更新 frontmatter version + 记录变更
