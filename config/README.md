# config/

Heavy 线产出、Light 线消费的**纯数据**目录。

## params.json

由 `heavy/search/` 搜出的参数覆盖值。**没有这个文件时，代码默认值生效**——
这是保证向后兼容的关键。

### 加载顺序

```
代码默认值  →  config/params.json  →  环境变量  →  CLI 参数
```

### 格式

```json
{
  "_meta": {
    "generated_by": "heavy/search/tpe_bo.py",
    "generated_at": "2026-12-06",
    "eval_set": "golden-v2 (n=320)",
    "baseline": "hand-tuned"
  },
  "ANCHOR_MIN_LINES": 48,
  "MAX_DETAIL_BYTES": 24000,
  "step_run_budget": 8000
}
```

`_meta` 是给人看的溯源信息，加载时忽略。

### 支持的键

见 `pap/config.py` 的 `OVERRIDABLE`。不在表里的键会被**忽略并告警**，
防止拼错键名静默失效（这是本项目的经典错误形状，见 ERR-023）。
