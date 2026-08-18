# 本地配音工坊 · 错误处理手册（对接导演引擎 v2.0 幕五配音 · 工具 Agent）

> 定位：失败分类 + 修复命令的权威手册。对接导演引擎 `12-engine-onboarding.md` §3.3 统一错误枚举；
> dub.py 已按本表实现 `_classify_error()`（--json 输出 error{type,reason,fix}）。
> 纪律：新踩坑第 2 次出现必须补进本表（hermes 纪律）。

## 1. 统一错误枚举（导演引擎契约）

| type | 含义 | fix 方向 | dub.py 识别信号 |
|---|---|---|---|
| `oom` | 显存/内存不足 | 加 `--device cuda --fp16` / 缩短文本 / 换小模型 / 关其它占显存进程 | "out of memory" / "cuda error: out of memory" / "torch.cuda.oom" |
| `invalid_param` | 参数非法（含枚举不匹配） | 对照 SKILL.md 参数速查修正 | assert / invalid / ValueError / TypeError / unknown argument |
| `model_missing` | 缺模型/权重/参考音频 | `--health` 体检；确认 D:\AITools\TTS 下权重存在 | FileNotFoundError / no such file / 找不到 / 不存在 |
| `service_down` | 依赖服务未启动/环境异常 | 检查 GPU 驱动/CUDA；`--health` 看 serve 状态 | connection refused / CUDA driver / libcuda |
| `timeout` | 合成超时 | 缩短文本 / `--fast` 降档 / 换降级引擎 | timeout / timed out |
| `unknown` | 其他 | 记录现场（引擎输出），人工排查 | 兜底 |

导演引擎收到 error → 按降级链换引擎（L1 本地 5 引擎 → L2 edge-tts → L3 静默+字幕）；
连续失败 3 次 → 导演引擎 capability-matrix 标 `degraded`。

## 2. 各引擎典型失败模式与修复

### IndexTTS2（22050Hz，中文最稳）
| 现象 | 分类 | 修复 |
|---|---|---|
| CUDA out of memory（长文本/多角色） | oom | 加 `--fp16`；`--max-mel-tokens 1500` 调低；多角色减少角色数 |
| 首段失败 FileNotFoundError | model_missing | `--health` 看 ready；确认 `nj-win-index-tts2\app\python\checkpoints` 权重齐全 |
| 复读/结巴 | invalid_param | `--repetition-penalty` 调高（10→12+） |
| 多角色报"剧本角色未配置" | invalid_param | `--roles` 必须覆盖剧本全部 `[角色名]`；角色名去空格 |

### dots.tts（48000Hz，多语种）
| 现象 | 分类 | 修复 |
|---|---|---|
| language 不识别（写中文名） | invalid_param | 用 ISO 代码（zh/en/ja/ko）或自动归一（chinese→zh） |
| 音色不像/太亮 | invalid_param | `--speaker-scale` 1.5→1.8 提相似度；`--guidance-scale` >2 更亮 |
| 速度慢 | timeout | `--num-steps 10`→8；`--fast` |
| 找不到 dots-tts-soar | model_missing | `--model dots-tts-mf` 或 `--health` 检查模型清单 |

### PilotTTS（24000Hz，方言/副语言）
| 现象 | 分类 | 修复 |
|---|---|---|
| emotion 枚举不识别 | invalid_param | 用 `--list-voices`/SKILL.md 枚举：happy/sad/angry/surprise/fear/disgust/serious/concern/blue/disdain/neutral/psychology/unknown |
| 副语言标签原样读出 | invalid_param | 确认文本内嵌 `<|LAUGH|>`/`<|CRY|>`/`<|SIGH|>` 格式正确 |
| 方言输出不准 | invalid_param | `--language zh` 外指定方言名 |

### Chatterbox-V3（24000Hz，中英混说）
| 现象 | 分类 | 修复 |
|---|---|---|
| 夸张度过高抢拍 | invalid_param | 夸张度↑ 时同步降 `--cfg-weight`（0.5→0.4） |
| 中英混说语言乱 | invalid_param | 中文精调用 `--model zh-cmn`；通用多语用 `--model v3` |
| 无参考音报错 | invalid_param | chatterbox 可省略 ref/voice（内置 conds.pt 音色），确认未误传空 ref |

## 3. 对接失败回写示例（导演引擎视角）

```json
{"ok": false, "out": "<LOCAL_D>/.../shot_003.wav",
 "error": {"type": "oom", "reason": "CUDA out of memory",
           "fix": "加 --device cuda --fp16 或缩短文本/换小模型"}}
```
→ 导演引擎：按 `type` 查降级链；`oom` 先降档重试，仍失败换 L2 edge-tts。

## 4. 排障三板斧
1. `python dub.py --health`：确认引擎 ready / 音色可解析 / 服务状态
2. `python dub.py --dry-run --engine <id> ...`：确认参数与命令构造无误（不真合成）
3. 看引擎原生输出（dub.py 会打印引擎 stdout/stderr 尾部 2000 字符）
