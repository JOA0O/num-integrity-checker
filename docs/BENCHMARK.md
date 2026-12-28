# 基准测试报告（`NumIntegrity-Bench-20`）

**NumIntegrity-Bench-20** 是一套 100% 本地离线、固定随机种子、一键可复现的 20 场景统计取证基准测试（`benchmarks/run_benchmark.py`），用于同步验证工具的**高异常检出率**与**真实科研数据零误报能力**。

## 核心实测指标

| 指标 | 实测结果 |
|---|---|
| **离线单元测试**（`tests/test_core.py`） | **12 / 12 全部通过**（`0.19 s`） |
| **Bench-20 精准准确率** | **20 / 20 (100.0%)**（`0.14 s`） |
| **异常识别精确率 / 召回率** | **100.0% / 100.0%** |
| **真实科研数据误报率（FPR）** | **0.0% (0 / 6)** |
| **0/5 临床修约精准分流** | **1 / 1（判为 `ROUNDING_BIAS` 而非高危）** |

## 20 场景逐项明细

| 编号 | 场景类别 | 预期结论 | 实测结论 | 风险分 | 状态 |
|---|---|---|---|---:|:---:|
| `B01_genuine_lognormal` | 真实跨数量级对数正态数据（$n=180$） | `NORMAL` | `NORMAL` | 0 | PASS |
| `B02_genuine_narrow_temp` | 真实人体体温 `36.1–37.8°C`（本福特门控 + 生日悖论去误报） | `NORMAL` | `NORMAL` | 0 | PASS |
| `B03_genuine_monotonic_dose` | 真实单调递增剂量-效应曲线（$n=64$） | `NORMAL` | `NORMAL` | 0 | PASS |
| `B04_genuine_rct_baseline` | 真实随机对照 RCT Table 1（8 项变量，$n=40$） | `NORMAL` | `NORMAL` | 0 | PASS |
| `B05_genuine_integer_scores` | 真实整数评分量表（$n=12$，GRIM/GRIMMER 合法） | `NORMAL` | `NORMAL` | 0 | PASS |
| `B06_genuine_noisy_prose` | 含噪论文正文（`Fe3O4`/`IL-6`/`37°C`/年份/参考文献 + 合法 NHST） | `NORMAL` | `NORMAL` | 0 | PASS |
| `B07_benign_05_rounding` | 临床 0/5 凑整修约（`0`/`5` 占 46%，其余 8 位均匀） | `ROUNDING_BIAS` | `ROUNDING_BIAS` | 15 | PASS |
| `B08_human_terminal_bias` | 人类心理偏好（偏爱 `{2,3,7,8}`、回避 `{0,5,9}`） | `HIGH_ANOMALY` / `SUSPICIOUS` | `HIGH_ANOMALY` | 42 | PASS |
| `B09_benford_uniform_fake` | 伪造跨数量级均匀首位分布（本福特 + 尾数弧检出） | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 38 | PASS |
| `B10_gambler_fallacy_seq` | 人类赌徒谬误伪随机（回避重复 + 过度交替） | `HIGH_ANOMALY` / `SUSPICIOUS` | `HIGH_ANOMALY` | 36 | PASS |
| `B11_poker_excess_distinct` | 4 位组内刻意避免重复牌型（Knuth 扑克检验） | `HIGH_ANOMALY` / `SUSPICIOUS` | `HIGH_ANOMALY` | 36 | PASS |
| `B12_exact_column_clone` | 表格两列完全复制粘贴 | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 84 | PASS |
| `B13_constant_shift_clone` | Excel 拖拉恒定平移（`Col B = Col A + 2.35`） | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 48 | PASS |
| `B14_scaled_column_clone` | 固定倍率缩放伪造列（`Col B = 1.18 × Col A`） | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 48 | PASS |
| `B15_uniform_cv_papermill` | 论文工厂固定 ~8% CV 造假表（12 组） | `HIGH_ANOMALY` / `SUSPICIOUS` | `HIGH_ANOMALY` | 42 | PASS |
| `B16_grim_impossible` | 整数评分表（$n=7$）GRIM 均值不可能 | `HIGH_ANOMALY` / `SUSPICIOUS` | `HIGH_ANOMALY` | 42 | PASS |
| `B17_grimmer_impossible_sd` | 整数评分表（$n=8$）GRIMMER 方差奇偶矛盾 | `HIGH_ANOMALY` / `SUSPICIOUS` | `HIGH_ANOMALY` | 42 | PASS |
| `B18_carlisle_too_similar` | RCT 基线表组间均值过度相似（Carlisle $p_{\text{sim}}<0.001$） | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 92 | PASS |
| `B19_statcheck_decision_err` | 行内 `t`/`F` 检验重算 $p$ 值跨越 `0.05` 显著性边界 | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 42 | PASS |
| `B20_mixed_docx_manuscript` | 混合噪声 Word 全稿：精准隔离 `Table 1=NORMAL` 与 `Table 2=HIGH_ANOMALY` | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 84 | PASS |

## 一键本地复现

```bash
python tests/test_core.py
python benchmarks/run_benchmark.py
```
