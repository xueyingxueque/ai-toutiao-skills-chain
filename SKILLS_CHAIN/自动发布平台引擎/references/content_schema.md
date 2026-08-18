# 内容输入/输出 JSON Schema · 自动发布平台引擎

> **本文件用途**：定义所有平台的 `publish_task.json` 输入规范与统一 `PublishResult` 输出结构，以及校验规则。新增平台时在 §2 矩阵加行 + §3 加 schema 段。

## 1. 顶层结构（所有平台通用）

```json
{
  "task_id": "string  // 必填，调用方生成的唯一任务ID，用于结果追溯",
  "platform": "string  // 必填，平台标识，见 §2",
  "content_type": "string  // 必填，内容类型，见各平台支持的类型",
  "scheduled_at": "string  // ★ 可选，定时发布时间（ISO8601，如 2026-08-15T20:00:00+08:00）。仅 article/video 支持；micro（微头条）不支持定时发布，禁止填写——填了也要忽略并即时发布",
  "payload": { /* 必填，平台+内容类型特化载荷，见 §3 */ },
  "options": {
    "dry_run": "boolean  // 可选，默认 false。true 时只走流程到提交前一步，不真发布",
    "timeout_seconds": "integer  // 可选，默认 300。单任务总超时",
    "screenshot_steps": "boolean  // 可选，默认 true。是否对每个关键步骤截图",
    "min_gap_seconds": "integer  // ★ 可选，发布间隔下限（秒）。调用方用它表达「不要一股脑全发」；本引擎逐条发布时须确保相邻两条时间间隔 ≥ 此值"
  }
}
```

> **★ 发布调度铁律（2026-08-15 用户硬规）**：**绝不一股脑全发**——同一批次多个成品，逐条发布，相邻两条间隔必须满足 `min_gap_seconds`（调用方给）或以下默认：**article/video ≥ 3600s（1h）**、**micro ≥ 900s（15min）**。长文章/视频支持 `scheduled_at` 定时发布错峰；微头条平台不支持定时，只能即时发布，靠间隔避免批量秒发。

## 2. 平台支持矩阵

| platform 标识 | 平台名 | 支持的 content_type | 状态 |
|--------------|--------|---------------------|------|
| `toutiao` | 今日头条（头条号） | `article` ✅ / `micro` ✅ / `video` ✅ | P0 |
| `douyin` | 抖音 | `article` / `video` | P1 |
| `xiaohongshu` | 小红书 | `image_text` / `video` | P1 |
| `qqmusic` | QQ音乐人 | `single` / `album` | P2 |
| `netease` | 网易云音乐人 | `single` / `album` | P2 |
| `qishui` | 汽水音乐人 | `single` | P2 |

> 新增平台在此表追加一行，并在 §3 新增对应 schema 段。

## 3. 平台 schema 区

### 3.1 toutiao · 头条号

#### 3.1.1 article · 头条号文章

```json
{
  "task_id": "toutiao-article-20260814-001",
  "platform": "toutiao",
  "content_type": "article",
  "scheduled_at": "2026-08-15T20:00:00+08:00", // ★ 可选，定时发布（仅 article/video 支持）
  "payload": {
    "title": "string  // 必填，5-30 字",
    "content_html": "string  // 必填，正文 HTML，图片须 base64 内联（本地路径浏览器读不到）；支持 <p><img><h2><strong><ul><li>",
    "cover_image": "string  // 可选，封面图绝对路径。留空时头条自动取正文首图作封面（实测）",
    "abstract": "string  // 可选，摘要，50-120 字",
    "tags": ["string"],      // 可选，1-5 个，每个 2-8 字；实测从「创作灵感」匹配最相关 1-2 个",
    "category": "string     // 可选，分类，如「科技」，留空走默认",
    "original": true,         // 可选，是否声明原创，默认 false（需账号已开通原创权限）",
    "disable_comment": false, // 可选，是否关闭评论，默认 false",
    "ai_disclosure": true     // ★ 可选，AI 引用标注，默认 true。false 仅内容完全非 AI 生成时用"
  },
  "options": { "dry_run": false, "timeout_seconds": 120, "min_gap_seconds": 3600 }
}
```

**校验规则**（由 `validate_payload.py` 执行）：
- title 长度 5-30 字
- content_html 非空，纯文本字数 ≥ 50
- content_html 禁止含 `<script>` / `<iframe>`
- cover_image 存在时必须是本地存在的文件
- tags 数量 1-5 个，每个 2-8 字

#### 3.1.2 micro · 微头条

```json
{
  "task_id": "toutiao-micro-20260814-001",
  "platform": "toutiao",
  "content_type": "micro",
  "// scheduled_at": "★ 微头条不支持定时发布，禁止填写此字段；多篇微头条只能即时发，靠 min_gap_seconds 间隔错开（默认 ≥900s）",
  "payload": {
    "text": "string  // 必填，正文 1-2000 字。话题直接写进文本用 #xxx# 包裹，头条自动识别为标签",
    "images": ["string"],  // 可选，图片绝对路径列表，最多 9 张（也走 base64 内联粘贴）",
    "topic": "string      // 可选，话题，如「AI资讯」（不带#号）；与文本内 #xxx# 二选一即可，勿重复",
    "location": "string    // 可选，位置，如「福州」"
  },
  "options": { "timeout_seconds": 60, "min_gap_seconds": 900 }
}
```

**校验规则**：
- text 长度 1-2000 字，不能为纯空白
- images 数量 0-9 张，文件必须存在
- topic 长度 ≤ 20 字

#### 3.1.3 video · 头条号视频（发布流程已验证）

```json
{
  "task_id": "toutiao-video-20260814-001",
  "platform": "toutiao",
  "content_type": "video",
  "scheduled_at": "2026-08-15T21:00:00+08:00", // ★ 可选，定时发布（仅 article/video 支持）
  "payload": {
    "video_path": "string  // 必填，视频文件绝对路径，支持 mp4/mov",
    "title": "string  // 必填，5-30 字",
    "description": "string  // 可选，视频描述，≤ 200 字",
    "cover_image": "string  // 可选，封面图绝对路径。视频封面不会自动生成，建议提供（详见 guide §视频封面处理）",
    "tags": ["string"],      // 可选，1-5 个",
    "topic": "#头条视频激励企划#", // ★ 建议必带（2026-08-14 用户要求：参与激励）。缺失→校验 warning，发布步骤仍尝试填入；平台无此话题联想→warning 不阻断",
    "category": "string",    // 可选，分类",
    "original": true          // 可选，是否声明原创"
  },
  "options": { "timeout_seconds": 600, "min_gap_seconds": 3600 }
}
```

**校验规则**：
- video_path 文件必须存在，扩展名 `.mp4`/`.mov`，大小 ≤ 4GB
- title 5-30 字
- topic 缺失仅 warning（非硬错），见 §3.1.3 说明
- 注：视频时长 3 秒-60 分钟为平台物理限制，校验器无法读文件时长，由发布时平台自行拦截

### 3.2 douyin · 抖音（P1，预留 schema）

```json
{
  "task_id": "douyin-video-...",
  "platform": "douyin",
  "content_type": "video",
  "payload": {
    "video_path": "string",
    "title": "string  // 抖音文案，≤ 55 字",
    "cover_image": "string",
    "topics": ["string"],
    "music_id": "string  // 可选，BGM ID",
    "location": "string",
    "allow_download": true,
    "allow_duet": true,
    "allow_comment": true
  }
}
```

> 详细 schema 待 P1 阶段补全。

### 3.3 xiaohongshu · 小红书（P1，预留 schema）

```json
{
  "task_id": "xhs-...",
  "platform": "xiaohongshu",
  "content_type": "image_text",
  "payload": {
    "title": "string  // ≤ 20 字",
    "text": "string  // ≤ 1000 字",
    "images": ["string  // 必填，1-9 张"],
    "cover_index": 0,
    "topics": ["string"],
    "location": "string"
  }
}
```

> 详细 schema 待 P1 阶段补全。

## 4. PublishResult 输出结构

所有平台所有 content_type 发布结果统一为此结构（`publish_result.py` 生成）：

```json
{
  "task_id": "string  // 对应输入 task_id",
  "success": "boolean  // true=发布成功，false=失败",
  "platform": "string",
  "content_type": "string",
  "post_id": "string | null  // 平台返回作品ID，失败为 null",
  "post_url": "string | null  // 作品访问URL；★ 视频类一律 null（8/14 铁律10：审核期取不到 URL，不获取），失败为 null",
  "published_at": "ISO 8601 string | null  // 发布时间，失败为 null",
  "screenshot": "string | null  // 成功/失败截图绝对路径（见 SKILL.md 铁律 8 目录约定）",
  "error": {
    "code": "string  // 错误码，见 architecture.md §5.1",
    "message": "string  // 人类可读错误描述",
    "step": "string  // 失败发生的步骤",
    "stack": "string | null  // 仅 UNKNOWN_ERROR 时含完整堆栈"
  } | null,
  "warnings": ["string  // 非致命警告，如「封面未设置，使用默认截帧」「video topic 缺失」"],
  "duration_seconds": "number  // 总耗时"
}
```

## 5. 字段类型约定

| 类型 | 说明 |
|------|------|
| `string` | UTF-8 字符串 |
| `boolean` | true/false |
| `integer` | 整数 |
| `number` | 浮点数 |
| `["string"]` | 字符串数组 |
| 绝对路径 | 一律盘符开头，如 `<LOCAL_D>/path/to/file.mp4`，禁止 `/d/` 写法 |

## 6. 校验规则汇总

发布前由 `scripts/validate_payload.py` 统一校验（硬错返回 `PAYLOAD_INVALID` 不进发布流程；软问题进 `warnings`）：

1. **顶层必填**：task_id / platform / content_type / payload
2. **platform 合法**：在 §2 矩阵中
3. **content_type 合法**：该 platform 支持的类型
4. **payload 字段**：按对应 schema 校验必填项、长度、格式（见 §3 各段）
5. **文件存在性**：所有路径字段指向的文件必须存在
6. **超时配置**：options.timeout_seconds 在 30-3600 之间
7. **video topic**：缺失仅 warning（非硬错），见 §3.1.3

---

> 新增平台：§2 矩阵加行 + §3 加 schema 段 + `assets/examples/` 加示例 JSON + `validate_payload.py` 的 `VALIDATORS` 注册。
