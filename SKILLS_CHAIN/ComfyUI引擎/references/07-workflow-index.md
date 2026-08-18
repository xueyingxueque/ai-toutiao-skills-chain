# 07 · 工作流索引与动态同步（workflow_index.json）

> 调用方（comfy.py 路由 / 导演引擎 G 映射）**唯一权威来源** = 本引擎根目录 `workflow_index.json`。
> 它回答三个问题：① 某个意图该用哪个工作流 ② 该工作流当前能不能跑 ③ 实测多久/缺什么。

---

## 1. 索引字段说明

每条工作流记录：

| 字段 | 含义 |
|---|---|
| `name` / `path` | 文件名 / 绝对路径（`<COMFYUI_ROOT>/user/default/workflows/...`） |
| `state` | **静态体检**（节点/模型三态）：`READY` / `NEED_MODEL` / `NEED_PLUGIN` / `BLOCKED` |
| `test_state` | **实测状态**（全量冒烟，权威）：`OK`（真出过片）/ `FAIL`（提交或执行失败）/ `SKIP_MODEL`（缺模型未测）/ `UNKNOWN`（没测过） |
| `elapsed_s` | 实测耗时（秒，OK 时才有意义；3s 多为轻量/缓存输出） |
| `test_error` | 失败原因（截断 120 字，查完整看 comfy_scan/coverage_results.json） |
| `定位` / `场景` | 意图描述（调用方选工作流的依据；按路径推断，可手动矫正） |
| `models` / `missing_nodes` | 静态体检引用/缺失（补模型或插件的依据） |

**状态判断优先级（调用方 comfy.py 路由）**：`test_state==OK` 优先于 `state==READY`（READY 只是静态可加载，不等于实测可跑）。

---

## 2. 动态同步流程（工作流会变，索引必须能刷新）

**什么时候要同步**：① 用户新增/调整了工作流 ② 用户测试通了一个之前 FAIL/UNKNOWN 的工作流 ③ 补了模型/插件。

**执行**（引擎 scripts 目录）：

```bash
cd <SKILLS_ROOT>/ComfyUI引擎/scripts
python gen_workflow_index.py    # ① 重扫工作流目录 + 本地模型库（静态，可选）
python sync_workflow_index.py   # ② 合并测试结果（动态，必跑）
```

`sync_workflow_index.py` 数据源：
- `<ENGINE_ROOT>/comfy_scan/coverage_results.json` —— 全量冒烟测试结果（`<ENGINE_ROOT>/comfy_scan/coverage_smoke.py` 产出；**累积追加**，脚本自动按 path 取最新）
- `<ENGINE_ROOT>/comfy_scan/health_report_v4.json` —— 静态体检
- 没有测试记录的工作流 → `test_state=UNKNOWN`

**用户侧测试流**（协作闭环）：
1. 用户在 ComfyUI 界面 / `coverage_smoke.py` 测试某个 FAIL/UNKNOWN 工作流
2. 测试通过 → 更新 `<ENGINE_ROOT>/comfy_scan/coverage_results.json`（重跑 coverage 或手动改该条 status=OK）
3. 跑 `sync_workflow_index.py` → 索引刷新 → 导演引擎/其他调用方立刻读到新状态

---

## 3. 当前状态快照（2026-08-12 重扫 + 同步，gen+sync+幽灵清理）

- 测试分布：**OK 48 / FAIL 30 / SKIP_MODEL 28 / UNKNOWN 5**（111 全部，均磁盘真实存在）
- 静态分布：READY 33 / NEED_MODEL 66 / BLOCKED 16 / NEED_PLUGIN 1（**索引已于 2026-08-15 重扫合并 0-Agent常用 5 件套**：303 文生图副本 + 305-FL2VA/I2V + 308-加速-FL2VA/I2V；H3 4 件 missing_models 为默认示例图（运行时被 overrides 覆盖，非真缺）；剔除 16 个已删/改名的幽灵条目）

**核心可用（OK，直接调用）**：
- 生图：303-2512 文生图（39s）、299-ZIT 快通道（12s）、flux.2-klein 工作台（3s）、303 姿势迁移/多图编辑/高清重绘、228 多角度、283 全景
- 生视频：**305 H3 文生（92s）/图生（78s）/306 三图参考（132s）/307**、**308 加速LORA 文生(188s)/图生(435s)/REF2VA(211s)（8步 Turbo，08-11 抖音热舞全量 5/8/10s 已验，原 REF2VA bug 已修）**、短剧流（394s）、266 LTX 文生（112s）、Wan2.2 T2V（349s）、Animate 动作迁移×4、283 2D转360、SAM3 视频抠图（注：`308_无限长视频.json` 尚未实测，UNKNOWN）
- 后处理：RTX-VSR 图放大、SeedVR2 图放大、283 视频转图片、ReActor 换脸

**缺模型（SKIP_MODEL 30）**：补模型后重测 → 同步 → 转 OK（常见：LTX Q6_K GGUF/Sulphur LoRA、vitpose onnx、lightx2v、InfiniteTalk、PID 放大模型等，明细看每条 `models` 字段）

**失败（FAIL 30）**：多为参数深坑（LTX 图生/导演系、动作迁移 255-300 系）、生成超时（提交成功 >420s）、模型下载网络超时（CatVTON/FlashVSR/SAM）、显存不足（视频放大 4K）——这些**别在正式流程里直接用**，等用户测通再同步。

---

## 4. 注意事项

- **索引是"已知状态"，不是"永远正确"**：工作流一调整，静态 state 会变（gen 重扫），实测要重测（sync 刷新）。调用方必须每次读索引，不要缓存旧判断。
- **test_state=FAIL 不代表永远不能用**：很多是冒烟参数（分辨率/步数降档）或环境（缺模型/网络），用户修复后同步即可转 OK。
- **路径变化**：用户重排过 workflows 目录（如 `04-文生视频/` → `MiniMaxH3-视频流/`），索引以**当前绝对路径**为准；导演引擎 06 契约的 G 映射也要跟着索引校验（见 `06-director-contract.md` §5 校验流程）。
