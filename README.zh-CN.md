<p align="center">
  <img src="assets/app-icon.png" width="96" height="96" alt="NumIntegrity Checker App Icon" />
</p>

<h1 align="center">NumIntegrity Checker</h1>

<p align="center">
  <strong>学术文献数字分布与随机数统计取证自检工具</strong><br/>
  <sub>100% 本地离线 · 六大开源级统计取证引擎 · PDF / Word / Excel / CSV / 粘贴自测 · Win11 Fluent 桌面软件</sub>
</p>

<p align="center">
  <a href="README.md">English</a> &nbsp;|&nbsp; <strong>简体中文</strong>
</p>

<p align="center">
  <a href="https://github.com/JOA0O/num-integrity-checker/releases"><img src="https://img.shields.io/badge/release-v1.0.0-0F2942?style=flat-square" alt="Release v1.0.0" /></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square" alt="Python 3.10+" />
  <a href="docs/BENCHMARK.md"><img src="https://img.shields.io/badge/Bench--20_准确率-100%25_(20%2F20)-2E7D32?style=flat-square" alt="Benchmark 100%" /></a>
  <a href="docs/BENCHMARK.md"><img src="https://img.shields.io/badge/真实数据误报率-0.0%25-059669?style=flat-square" alt="FPR 0%" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MITNC--1.1-475569?style=flat-square" alt="License: MITNC-1.1" /></a>
</p>

---

**NumIntegrity Checker** 是一款专为**科研作者投稿前自测**与**期刊编辑部科研诚信初筛**设计的 **100% 本地离线** 统计学取证工具（与参考文献撤稿核查工具 **[Ref Integrity Checker](https://github.com/JOA0O/ref-integrity-checker)** 组成双引擎科研诚信自检套件）。

工具融合了国际科研诚信与随机数检测领域的代表性开源框架（`benford.analysis`、`pybenford`、`scrutiny`/`scrutipy`、`statcheck`、Carlisle 基线检验与 NIST SP 800-22 / Knuth 行为随机性检验），自动剔除论文正文中的年份、引文标号、DOI、化学式（`Fe3O4`/`IL-6`）及实验常规条件（`37 °C`/`24 h`），按**每张表/每个工作表/正文/全篇**多粒度执行六大统计检验，并交付 **5-Sheet 彩色 Excel 明细表**、**配高清分布图 Word 报告**、**JSON** 与 **免安装 Win11 Fluent 桌面软件**。

---

## 系统架构图

![NumIntegrity Checker 中文架构图](docs/architecture.zh.svg)

---

## 六大取证引擎与内置抗误报设计

| 引擎 | 核心检验方法 | 参考开源项目与文献 | 内置抗误报护栏 |
|---|---|---|---|
| **1. 末位数字均匀性** | 精确蒙特卡洛多项 $\chi^2$（5000 次）、归一化香农熵、人类偏置指数（`{2,3,7,8}` vs `{0,5,9}`）、0/5 聚集比 | Mosimann (1995); Bolland (2016) | **自动分离良性「0/5 修约聚集」**（0/5 偏高但其余 8 位均匀时不判高危）；小样本整数均值（如 $k/12$）自动免检 |
| **2. 本福特定律 + 尾数弧** | 首位（1–9）、次位（0–9）、前两位（10–99）、有限样本修正 Nigrini MAD、Kuiper $V$、**尾数弧 $L^2$**、求和检验 | `benford.analysis` (R); `pybenford`; Nigrini | **跨数量级适用性门控**：体温、pH、百分比、Likert 1–10 等窄跨度数据自动跳过，彻底杜绝乱报 |
| **3. 序列随机性套件** | 末位 Wald–Wolfowitz 游程、Knuth **升降游程**、**4 位扑克检验**、**间隔离散度（Gap CV）**、相邻同尾数重复回避率、滞后一阶自相关 | NIST SP 800-22; Knuth TAOCP Vol. 2 | **作用于末位数字**：真实单调递增的剂量-效应曲线或时间曲线 **0% 误报** |
| **4. 多位重复与列克隆** | 多位小数碰撞检验 + 表格两两列扫描：**全等克隆**、**恒定平移（`Col B = Col A + c`）**、**等比缩放（`×k`）** | 论文工厂 Excel 拖拉取证 | **生日悖论离散分辨率基线**自动扣除窄区间自然碰撞；排除等差/等比梯度轴 |
| **5. Mean±SD / CV / GRIM(MER)** | 恒定变异系数（CV）检测、多位小数 SD 重复率、精确 **GRIM** 与 **GRIMMER**（整数均值与方差奇偶校验） | `scrutiny` (R); `scrutipy`; Brown & Heathers; Anaya | 仅在显式整数评分表或手动指定 `--force-grim-n` 时触发，兼容样本/总体 SD 与奇进偶舍/四舍五入 |
| **6. Carlisle 基线 + `statcheck`** | 随机对照表组间均值 Welch $t$ / ANOVA 与 Stouffer 联合 $Z$ 检验；正文 `t`/`F`/`χ²`/`r` 统计量重算 $p$ 值 + 0.05 卡尺检验 | Carlisle (2017); `statcheck` | 精准预警「过度相似」基线表（$p_{\text{sim}}<0.001$），绝不误伤正常结局差异显著表 |

---

## 公开可复现基准测试（`NumIntegrity-Bench-20`）

详见 **[基准测试报告 (docs/BENCHMARK.md)](docs/BENCHMARK.md)**（[English](docs/BENCHMARK.en.md)）：

- **离线单元测试 (`tests/test_core.py`)**：**12 / 12 全部通过** (`0.19 s`)
- **Bench-20 综合准确率**：**20 / 20 (100.0%)** (`0.14 s`)
- **异常识别精确率 / 召回率**：**100.0% / 100.0%**
- **真实科研数据误报率 (FPR)**：**0.0% (0 / 6)**
- **0/5 临床修约精准分流**：准确判为 `ROUNDING_BIAS` 而非 `HIGH_ANOMALY`

---

## 快速上手

### 方式一：双击免安装 Windows EXE
从 **[GitHub Releases](https://github.com/JOA0O/num-integrity-checker/releases)** 下载 `NumIntegrityChecker-v1.0.0-win64.exe`（约 60.5 MB，100% 离线，冷启动 ~1.6 秒）：
- **论文与表格批检**：直接拖入 `.pdf` / `.docx` / `.xlsx` / `.csv` / `.tsv` / `.txt` 文件或整个目录，点击「运行六引擎检测」，右侧面板即时呈现交互式末位数字与本福特分布图，并自动生成 Excel + Word 报告。
- **快速粘贴自测**：直接复制 Excel 一列数字或论文某张表格粘贴进去，内置 5 套对照样例一键对比，毫秒级出图。

### 方式二：命令行 / Python 源码运行
```bash
git clone https://github.com/JOA0O/num-integrity-checker.git
cd num-integrity-checker
pip install -r requirements.txt

# 启动现代 Win11 Fluent 桌面界面
cd frontend && npm install && npm run build && cd ..
python desktop_app.py

# 启动轻量 Tkinter 桌面界面
python gui_app.py

# 命令行核查单篇论文或批量目录
python check_digits.py "paper.pdf"
python check_digits.py "./manuscripts" -o "./audit_out" --recursive --charts
```

> 完整 CLI 参数与报告结构请见 **[使用指南 (docs/USAGE.md)](docs/USAGE.md)**（[English](docs/USAGE.en.md)）。

---

## 学术合规声明

> 本工具输出的所有统计指标均属于**辅助自检与初筛风险信号**，绝不等同于学术不端认定。合理的仪器分辨率限制、常规临床修约规则、物理边界或衍生公式换算都可能导致分布偏离随机假设。请务必对照原始未修约实验记录进行人工核验。

## 许可协议

采用 **[MIT + No Capture License (MITNC-1.1)](LICENSE)** 协议发布 — Copyright © 2026 JOA0O.
