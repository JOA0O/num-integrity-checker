# 使用指南

## 1. 免安装 Windows 桌面版（推荐）

从 [GitHub Releases](https://github.com/JOA0O/num-integrity-checker/releases) 下载 `NumIntegrityChecker-v1.0.0-win64.exe` 双击运行（约 1.6 秒冷启动，100% 离线）：

- **论文与表格批检**：直接拖入 `.pdf` / `.docx` / `.xlsx` / `.csv` / `.tsv` / `.txt` / `.md` 文件或文件夹，可选填写每组样本量 `n`，点击「运行六引擎检测」，右侧面板即时渲染交互式末位数字与本福特（首位/次位）分布图。
- **快速粘贴自测**：直接从 Excel/Word 复制一列数字、CSV 表格、`Mean ± SD` 或正文统计片段粘贴进去，毫秒级反馈；内置 5 套对照样例一键体验。
- **EXE 命令行静默模式**：
  ```powershell
  .\NumIntegrityChecker-v1.0.0-win64.exe --cli "paper.pdf" -o ".\audit_out" --charts
  ```

## 2. Python 命令行参数

```bash
python check_digits.py <文件或目录> [选项]
python check_digits.py --paste "12.34 15.67 ..." [选项]
```

| 参数 | 说明 | 默认值 |
|---|---|---|
| `-o, --output DIR` | Excel / Word / JSON / PNG 报告输出目录 | 输入路径旁 `num_audit_out` |
| `-r, --recursive` | 批检文件夹时递归扫描子目录 | 关闭 |
| `--n-hint INT` | 指定每组样本量 $N$（辅助 Carlisle 基线与 GRIM 校验） | 自动解析表头 `n=...` |
| `--force-grim-n INT` | 强制在指定整数样本量 $N$ 下运行 GRIM/GRIMMER | 关闭 |
| `--sensitivity {relaxed,standard,strict}` | 异常评分灵敏度 | `standard` |
| `--no-strict-filter` | 关闭正文常规实验条件（`37°C`/`24h`）与小整数过滤 | 默认开启严格去噪 |
| `--n-sim INT` | 蒙特卡洛精确多项检验模拟次数 | `5000` |
| `--charts` | 除 Word 内嵌图外另存独立高清 PNG 分布图 | 关闭 |
| `--json-only` | 仅输出 JSON 明细（跳过 Excel 和 Word） | 关闭 |

## 3. 交付报告结构

- **5-Sheet 彩色 Excel 明细表（`.xlsx`）**：
  1. `检测总览`：文档级与全局风险统计汇总
  2. `单元评估明细`：逐表 / 逐工作表 / 正文 / 全篇风险分、五级判定与六引擎关键指标
  3. `数字分布频率表`：末位（0–9）、本福特首位（1–9）与次位（0–9）完整分布表
  4. `异常证据与统计自洽`：列克隆/平移、GRIM/GRIMMER 矛盾、恒定 CV、Carlisle 基线与 `statcheck` 统计量不符逐条证据
  5. `噪声过滤审计台账`：所有被自动过滤的年份、引文、DOI、化学式与常规条件逐条可追溯
- **配图 Word 取证报告（`.docx`）**：概览表、各单元综合结论表、重点单元高清双联分布图及非指控性良性成因自检建议。
- **结构化 JSON（`.json`）**：供桌面端历史记录重载或自动化流水线消费。

## 4. 从源码构建 Windows EXE

```bash
pip install -r requirements.txt pyinstaller
cd frontend && npm install && npm run build && cd ..
pyinstaller --noconfirm --clean NumIntegrityChecker.spec
```
