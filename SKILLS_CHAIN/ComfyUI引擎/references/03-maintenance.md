# 03 · 维护引擎（一等公民）

> 目标：ComfyUI **自动升级 + 安全回滚 + 健康自检**，杜绝「更新即崩」。

## 1. 本体更新
- 本机 git 版：`git pull`（ComfyUI 目录）+ 重启；或 `comfy update`（**待本机实测**，失败回退 git pull）。
- **更新前必打 Snapshot**（见下）。
- **2026-08-10 升级实录**：本地 `v0.30.0-4`(commit `9a9fdb1`) → `origin/master` `7d11ec31c`（领先 v0.31.0 的 10 提交，滚动开发版）。torch 2.9.1+cu130 满足 master 的 pytorch≥2.7 要求，升后 24s 启动正常无回归。回滚锚点 `9a9fdb1` 已留。
- **2026-08-14 升级实录**：本地 `origin/master` `7d11ec31c`(08-10 滚动) → **`v0.32.0`**(tag `c2bcbecd8`, 2026-08-11 稳定版)。操作：`git fetch --tags` + `git checkout v0.32.0`(detached HEAD) + pip 升级 frontend/aimdo/kitchen/templates（frontend 1.48.7→**1.49.6**、kitchen 0.2.28→0.2.31、templates 0.11.37→**0.11.41** 及 core/json/media-assets 拆分包同步）。18s 启动正常，节点库 4296（较 v0.31.0 的 4288 新增 8），版本告警全消（required frontend 1.48.7/installed 1.49.6、required templates 0.11.39/installed 0.11.41），引擎 inspect 兼容无回归。**回滚锚点 = `7d11ec31c`**。⚠️ comfy-cli 1.13.0 **无 CLI snapshot 子命令**，无头环境回滚依赖 git 锚点 + pip 依赖记录。
- **稳定版 vs 滚动版策略**：最新稳定版 **v0.32.0**(2026-08-11，新增 LTX 2.5 原生支持 / Qwen-Image 3.0·3.0 Pro 节点 / 最低 PyTorch 2.7 / MiniMax-H3 VAE 优化)；上一稳定版 `v0.31.0`(2026-08-07，含 H3 全部修复)为已验证安全目标；`origin/master` 滚动版额外含 H3 VAE 优化(#15446)/Qwen3.0 等未发布改动，H3 出片有红利但属开发版、有小概率回归——选滚动版**须先留回滚锚点**再 `git pull`。本机当前 = **v0.32.0**(2026-08-11 稳定版, commit c2bcbecd8, detached HEAD)；上游更新 tag 已到 v0.33.x（未采用）。
- **⚠️ 升级后必做：pip 依赖同步**（2026-08-10 踩坑实证，用户原话「为什么更新版本时其他配套插件没一起更」）。`git pull` 只更新主仓库 **git 文件**，**不碰 venv 里任何 pip 包**。前端 `comfyui-frontend-package`、官方扩展 `comfy-aimdo`/`comfy-kitchen`/`comfyui-workflow-templates`(+`*-core`/`*-json`/`*-media-*` 拆分包) 都不会自动升级，升后启动会弹「Frontend outdated / X is lower than the required version」版本告警。**升后必同步依赖**：
  `pip install --upgrade comfyui-frontend-package comfy-aimdo comfy-kitchen comfyui-workflow-templates`
  （**升级元包 `comfyui-workflow-templates` 即可拉动拆分包到兼容版，勿单独升级拆分包**——会触发 pip 依赖冲突提示且元包仍锁旧版）。重启后用 `/system_stats` 核对 `required_frontend_version` / `installed_templates_version` 是否达标（本机实测：frontend 1.47.12→1.48.7、aimdo 0.4.11→0.4.13、kitchen 0.2.26→0.2.28、templates 0.11.27→0.11.37，告警全消）。
- 一键方案：`comfy update`（**待本机实测**）会同时处理本体+依赖，失败回退上面的手动 pip 同步。

### 1.1 · v0.31.0+ async offload / pinned memory 默认开（2025-12 起 NVIDIA 全卡 · 2026-08-10 蒸馏）
- **官方默认变更**：[PR #10953](https://github.com/comfyanonymous/ComfyUI/issues/10953)（2025-11-27 merged）启用 async offload 默认；pinned memory 同期默认。官方 blog（https://blog.comfy.org/p/new-comfyui-optimizations-for-nvidia）称采样速度可提升 10-50%（**前提：模型权重不能完全装进 VRAM**）。
- **本机观测 · H3 慢源合理解释**：v0.30→v0.31.0 升级后 H3 305_5s 慢 2.2 倍（用户升级前 5 分钟 → 升级后 676s warm）。社区 issue #11081 有同反馈："text2image first run almost twice as long / Wan text encoder takes way longer with async offload turned on"（text encoder 后修）。本机 H3 INT8 模型 12GB 装得下 → async offload 无显著收益但有 offload stream 调度开销 → 与官方"模型装得下时无收益"吻合。
- **可用 flag**：`--disable-async-offload` / `--disable-pinned-memory`（社区 SECourses 建议 pinned memory 修 bug 前关掉避 OOM）。
- **本机策略**：统一档保留 async offload 默认开（大模型 Flux/12B 装不下时是必需兜底，关掉 Flux OOM 风险高）；**如要追 H3 速度 → 专项测 `--disable-async-offload` 后 Flux 是否 OOM 再定**（待实测）。

## 2. Snapshot 快照回滚（系统时光机）
- ComfyUI-Manager **Snapshot**：更新/装节点前拍快照，出问题一键回滚。
- 命令：`comfy node snapshot`（若支持）；或 Manager 前端 Snapshot 面板。
- **纪律：任何 `git pull` / `comfy node update-all` / 装节点前先快照。**

## 3. 节点更新
- `comfy node update-all`（批量，**待本机实测**）；或 Manager "Update All"。
- 不活跃节点标记 → 评估替换，不盲目更。
- 装节点：`comfy node install <registry-id>`（registry-only，2026 新 UI 默认禁 git）。

## 4. 缺失补齐
- 红点 / `comfy run --print-prompt` 报错 → 识别缺失节点 → registry 安装。
- 缺插件反查：`comfy node deps-in-workflow --workflow=X.png` / `/object_info` 的 `python_module` 字段 + `extension-node-map.json` 离线反查包名。
- 模型缺失 → 百度网盘 / HuggingFace 补；**GGUF↔int8 量化互换免下载**优先。

## 5. 健康检查
- 启动：`/system_stats` VRAM 探测 + `object_info` 节点数 + 红点循环告警。
- 运行：超时阈值（Wan2.2 ~2000s / 生图 120-180s）；连续生成后 `comfy free` 释放显存。

## 6. 安全策略
- **registry-only**：禁 git clone 第三方（防供应链风险）。
- 每月审计插件清单，移除弃用/冲突节点。
- 已知坑：Manager 4.2.x 启动自动 `pip install` 节点依赖可能卡死（如 nvidia-vfx 源码编译），根治=`user/__manager/config.ini` 关自动装依赖，按需手动装。

## 7. 维护日历
- 每周自检：本体/节点更新检查 + 红点清理 + 模型库体检；变更写入本引擎 CHANGELOG（SKILL.md §8 版本记录）。
