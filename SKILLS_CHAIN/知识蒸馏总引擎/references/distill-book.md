# 模块二 · 蒸馏书（仓颉方法论 RIA-TV++，完整操作规范）

> 来源：cangjie-skill（kangarooking，AGPL-3.0）。目标：把一本书/长视频/播客/课程蒸馏成一组**原子化、可被 Agent 真实调用**的 Skills。「书」泛指一切长内容：书籍、长视频转写、播客文字稿、课程、访谈、长文。
> 边界：✅ 方法论/决策框架/清单/原则/概念体系；❌ 书摘/读后感/作者人设扮演（那是蒸馏人模块）。

## 流水线总览（RIA-TV++）

```
阶段 0: Adler 整书理解     → BOOK_OVERVIEW.md
阶段 1: 5 Agent 并行提取   → 候选方法论单元池（candidates/）
阶段 1.5: 三重验证筛选     → verified.md（用户轻确认）
阶段 2: RIA++ 构造 skill   → 每个 skill 的 SKILL.md
阶段 3: Zettelkasten 链接  → INDEX.md + GLOSSARY.md
阶段 4: 压力测试(darwin 兼容) → test-prompts.json + 回炉淘汰
阶段 5: 交付              → DIGEST.md + 安装
```

## 输入要求（必须确认）

1. **内容文本来源**：PDF/EPUB/TXT/字幕/转写稿路径。**不要凭记忆蒸馏**——没文本就停下来问
2. **元信息**：书名+作者+出版年（视频：标题+UP 主+发布时间）
3. **首次试点**：先蒸馏 1 份验证流程再批量
4. 非书籍字段映射：章节→时间戳/分P/集数/讲次，保证可追溯

## 输出结构

```
books/<book-slug>/
├── PIPELINE_STATE.md    # 断点续跑状态（每阶段更新）
├── BOOK_OVERVIEW.md     # 阶段0: 主旨/骨架/术语/批判
├── verified.md          # 阶段1.5: 通过单元+理由
├── INDEX.md             # 阶段3: 总览+引用图(mermaid)
├── GLOSSARY.md          # 阶段3: 共享术语词典
├── DIGEST.md            # 阶段5: 面向读者精华长文
├── candidates/          # 阶段1 原始候选池(审计)
├── rejected/            # 淘汰单元+原因(审计)
└── <skill-slug>/ SKILL.md + test-prompts.json + test-results.md
```

**断点续跑**：开始前查 PIPELINE_STATE.md，存在则从记录阶段续跑，不从头来。每完成一阶段更新它。

## 阶段 0 · Adler 整书理解

四步：结构（这本书整体在说什么？）→ 解释（作者怎么架构？）→ 批判（哪些有问题？）→ 应用（哪些对我有用？）。按 `templates/BOOK_OVERVIEW.md.template` 填充。**给用户确认骨架**再进阶段 1。

## 阶段 1 · 5 Agent 并行提取

一次 spawn 5 个 Task（并行；不支持则串行，产出格式不变），各自独立读书独立输出到 `candidates/<type>.md`：

| Agent | 用 extractors/ 的 prompt | 产出 |
|---|---|---|
| 框架提取器 | framework-extractor.md | 决策框架/思维模型 |
| 原则提取器 | principle-extractor.md | 原则/清单/规则 |
| 案例提取器 | case-extractor.md | 作者亲用实例 |
| 反例提取器 | counter-example-extractor.md | 书中警告的失败模式 |
| 术语提取器 | glossary-extractor.md | 关键概念词典 |

长文本按 extractors 内分块策略处理。

## 阶段 1.5 · 三重验证筛选

对每个候选单元：
- **V1 跨域**：书中 ≥2 独立段落佐证？
- **V2 预测力**：能回答书里没明说的新问题？
- **V3 独特性**：不是聪明人都会说的常识？

通过 → verified.md；不通过 → rejected/（附原因，允许捞回）。**用户轻确认 ★**：展示「通过 N 个 + 淘汰 M 个」列表，确认再进阶段 2（最耗时阶段，避免返工）。

## 阶段 2 · RIA++ 构造

按 `templates/SKILL.md.template`，每单元一个 Skill，六段齐全：
- **R (Reading)**：原文引用 ≤150 字/段（英文 ≤100 词）
- **I (Interpretation)**：自己话重写方法论骨架
- **A1 (Past Application)**：书中案例
- **A2 (Future Trigger)** ★：用户什么情境需要 → 填 description
- **E (Execution)**：1-2-3 可执行步骤
- **B (Boundary)**：何时不适用 + 作者盲点（来自阶段 0 批判）

## 阶段 3 · Zettelkasten 链接

找 skill 间关系（依赖/对比/组合）→ 每个 SKILL.md 末尾补「相关 skills」+ 回填 A2 区分 → 生成 INDEX.md（mermaid 引用图）→ candidates/glossary.md 整理成共享 GLOSSARY.md。

## 阶段 4 · 压力测试（darwin 兼容）

每 Skill：设计 5-10 条测试 prompt → `templates/test-prompts.json.template` 格式 → 至少 3 类：**应调用 / 不应调用(诱饵) / 边界模糊**；诱饵至少 1 条是同书兄弟 Skill 场景（跨 Skill 混淆测试）→ 独立 Agent 盲测 → 对照预期统计 → **未过回炉阶段 2**，不做表面修补 → 结果写 test-results.md。

## 阶段 5 · 交付

生成 DIGEST.md（不读全书看精华）→ 问安装位置（用户级/项目级）→ 复制安装（没有这步产出无法被调用）→ 告知用户「可喂进化模块一键进化」。

## 质量红线（违反阻止输出）

1. 每 Skill 必须通过全部三重验证
2. 六段 R/I/A1/A2/E/B 必须齐全
3. 引用 ≤150 字/段（英文 ≤100 词）
4. test-prompts.json 必须含诱饵，其中 1 条同书兄弟 Skill 场景
5. description 必须写明 trigger 条件

## 调用惯例

永远先试点 1 本（除非明确批量）；阶段间主动汇报；不凭记忆拆书；保留审计轨迹；随时可续跑。
