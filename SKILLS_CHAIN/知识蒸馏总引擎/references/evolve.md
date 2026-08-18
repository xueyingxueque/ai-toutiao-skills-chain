# 模块三 · 进化（darwin 理念：进化任意 Skill）

> darwin-skill 本体未安装，本模块按「进化任意 Skill」的核心理念自研实现：**test-prompts 驱动 + 诱饵测试 + 经验回写 + 定期审查**的完整进化闭环。任何由本引擎产出（或兼容 test-prompts.json 格式）的 Skill 都能接入。

## 进化闭环

```
Skill 使用中
  → 收集信号（正确触发/误触发/漏触发/用户纠正/新场景）
  → 提炼改进点（改 description？补触发词？改步骤？补边界？）
  → 回归测试（跑 test-prompts.json：应调用必须仍触发，诱饵必须仍不触发）
  → 更新 Skill（改完必复测）
  → 记录进化日志（改了啥/为什么/结果）
```

## 信号收集（触发进化的时机）

| 信号 | 示例 | 优先级 |
|---|---|---|
| 用户纠正决策 | 「这个场景不该触发这个 skill」 | P0 立即沉淀 |
| 误触发 | 诱饵测试没过 / 用户说「我没想用它」 | P0 |
| 漏触发 | 用户意图匹配但 skill 没被调用（description 没写对） | P1 |
| 新场景 | 用户用出新用途，现有步骤不覆盖 | P1 |
| 步骤过时 | 命令/API/路径变更导致失效 | P1 |
| 命令失败后的替代路径 | 工具调用失败后找到的 Plan B | P2 |

## 改进动作（按信号选择）

| 问题 | 改哪里 |
|---|---|
| 该触发没触发 | frontmatter description 补触发词/场景描述 |
| 不该触发却触发 | description 加 NOT for 声明；加边界 |
| 步骤失效/过时 | 更新 SKILL.md 步骤或 references |
| 新场景未覆盖 | 补步骤/补 reference/补边界 |
| 踩过的新坑 | 第 2 次出现必须写回对应 SKILL/reference（hermes 纪律） |

## 回归测试（每次改动必做）

1. 读该 Skill 的 `test-prompts.json`
2. 逐条核对：应调用 → 现在的 description 仍能命中？诱饵 → 仍被排除？
3. 没过 → 回炉改 description/边界，不许表面修补
4. 结果写 `test-results.md`

## test-prompts.json 格式（darwin 兼容，与蒸馏书模块共用）

```json
{
  "skill": "<skill-name>",
  "version": "0.1.0",
  "tests": [
    {"prompt": "用 X 的视角分析……", "expect": "invoke",  "note": "应调用"},
    {"prompt": "帮我写个工作总结",    "expect": "reject",  "note": "诱饵：无关场景"},
    {"prompt": "X 会怎么看待 Y 这个新产品", "expect": "invoke", "note": "边界模糊但应命中"}
  ]
}
```

- `expect` 三值：`invoke`（应触发）/ `reject`（不应触发，诱饵）/ `ambiguous`（模糊，记录判断）
- 诱饵测试至少 1 条必须是「同主题兄弟 Skill 的场景」（跨 Skill 混淆测试）

## 定期审查（每 3-5 天）

1. 读最近 5 天 memory 日志
2. 识别重复模式：哪些操作反复出现？哪些错误重复踩？
3. 检查现有 Skill 是否覆盖；未覆盖 → 评估创建；过时 → 更新
4. 审查结果摘要更新到项目 MEMORY.md

## 与 hermes 纪律的衔接

- 错误第 2 次出现 → 写回 SKILL/reference，不许只记日志
- 用户纠正决策 → 立即沉淀（decision-cards），标 user_corrected
- 模板连用 3 次成功 → 升为默认模板
- 累计 10 次生产 → 横向复盘

## 本引擎自身的进化

- 每次蒸馏/进化任务后复盘：流程可标准化步骤 → 写回 distill-person / distill-book / evolve
- 新坑第 2 次出现 → 补进对应模块 reference
- 版本迭代 → 更新 frontmatter version + 记录变更
