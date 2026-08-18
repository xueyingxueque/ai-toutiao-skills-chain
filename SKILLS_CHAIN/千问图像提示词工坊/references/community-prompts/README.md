# 社区实战提示词库（Community Prompts Library）

> 来源：[YouMind-OpenLab/ai-image-prompts-skill](https://github.com/YouMind-OpenLab/ai-image-prompts-skill)（MIT 许可，2026-08-07 快照）
> 本库是**通用模型**社区提示词（模型无关，natural language 写法），与官方知识库（`official-cases.zh.md`，Qwen 官方案例）互补。

## 数据规模

**21,801 条**社区实战提示词，11 个分类：

| 文件 | 分类 | 条数 |
|------|------|------|
| social-media-post.json | 社交媒体帖图 | 9,416 |
| product-marketing.json | 产品营销图 | 5,512 |
| profile-avatar.json | 头像/个人资料 | 1,936 |
| others.json | 未分类 | 1,087 |
| poster-flyer.json | 海报/传单 | 935 |
| game-asset.json | 游戏资产 | 685 |
| comic-storyboard.json | 漫画/分镜 | 636 |
| infographic-edu-visual.json | 信息图/教育视觉 | 590 |
| ecommerce-main-image.json | 电商主图 | 559 |
| app-web-design.json | App/Web 设计 | 228 |
| youtube-thumbnail.json | YouTube 缩略图 | 217 |

## 数据结构

```json
{
  "id": 30211,
  "content": "English prompt text...",
  "title": "Prompt title",
  "description": "What this prompt creates",
  "sourceMedia": ["https://cms-assets.youmind.com/...jpg"],
  "needReferenceImages": false
}
```

- `content`：完整提示词（英文），可直接用于生成
- `sourceMedia`：样例图 URL（YouMind CDN，外链，需联网查看）
- `needReferenceImages`：true 表示该提示词需要参考图（img2img 场景）

## 检索方法（Token 优化，禁止全量加载）

**禁止整读 JSON 文件**（最大的 21MB）。一律用 Grep 检索：

```
# 按关键词搜某分类
Grep "keyword" references/community-prompts/poster-flyer.json

# 跨分类搜
Grep "keyword" references/community-prompts/*.json
```

分类匹配信号：
- 头像/人物 → `profile-avatar.json`
- 社交媒体帖 → `social-media-post.json`
- 产品营销/广告 → `product-marketing.json`
- 海报/传单/活动 → `poster-flyer.json`
- 信息图/图表/教育 → `infographic-edu-visual.json`
- 游戏/角色/精灵 → `game-asset.json`
- 漫画/分镜/漫画书 → `comic-storyboard.json`
- 电商主图/商品图 → `ecommerce-main-image.json`
- App/UI/网页 → `app-web-design.json`
- YouTube/视频封面 → `youtube-thumbnail.json`
- 无明确匹配 → `others.json` 或多分类并行搜

## 与官方知识库的分工

| | 官方知识库（official-cases.zh.md） | 社区库（community-prompts/） |
|---|---|---|
| 来源 | Qwen 官方案例重构（19 条） | 社区实战（21,801 条） |
| 质量 | 已核验、Qwen 专属 | 海量、模型无关 |
| 用途 | 结构参考、Qwen 写法示范 | 灵感参考、风格/场景覆盖 |

**使用顺序**：先官方库（保 Qwen 规则）→ 缺场景/要灵感时再搜社区库 → 社区库提示词**必须按 Qwen 规则适配**（字数≤800、文字渲染引号、负面词模板）后才能直接用于 Qwen。

## 更新方法

```bash
node scripts/setup.js --force   # 强制从 GitHub 拉最新（社区每日更新）
node scripts/setup.js --check   # 过期(>24h)才拉
```

> ⚠️ 大文件走 raw.githubusercontent.com；jsDelivr 对 >20MB 文件限流 403。
