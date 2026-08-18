# PIPELINE_STATE.md · 断点续跑状态

## 状态：已完成（全部 5 阶段）

- [x] 阶段0 主题理解 → OVERVIEW.md
- [x] 阶段1 素材调研+候选提取 → research/SOURCES.md + research/candidates/candidate-units.md
- [x] 阶段1.5 三重验证 → verified.md（7/7 通过，无淘汰）
- [x] 阶段2 构造 Skill → anti-xiegao-guard/SKILL.md
- [x] 阶段3 链接 → INDEX.md + GLOSSARY.md
- [x] 阶段4 压力测试 → anti-xiegao-guard/test-prompts.json
- [x] 阶段5 交付 → DIGEST.md

## 后续可选
- 盲测 test-prompts.json 并回写 test-results.md
- 安装到用户级 ~/.workbuddy/skills/ 或项目级
- 使用反馈后喂进化模块（hermes 纪律）

## 产出结构
```
distill-anti-xiegao/
├── PIPELINE_STATE.md
├── OVERVIEW.md
├── verified.md
├── INDEX.md
├── GLOSSARY.md
├── DIGEST.md
├── research/
│   ├── SOURCES.md
│   └── candidates/candidate-units.md
├── rejected/          # 空（无淘汰）
└── anti-xiegao-guard/
    ├── SKILL.md
    └── test-prompts.json
```
