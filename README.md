# 脉宽（pulsewide）

模块级可综合 Verilog · PWM 周期/占空/死区观测栈。

- 观测页 http://127.0.0.1:8300
- 控制面 http://127.0.0.1:13300
- `docker compose up -d --build`
- 页面只展示可读摘要与表格，不出现原始结构包。

## 终局并读 · 双裁决口径

综合晒单挂出锁存风险提示时，终局并读支持两种可切换、可持久化的裁决口径（策略轴目录 `policies/synth_veto`、`policies/synth_waveok`）：

| 口径 | 轴名 | 裁决规则 | 带风险样本 |
| --- | --- | --- | --- |
| 风险一票否决（默认） | `synth_veto` | 波形巡检、占空对照均通过，**且**综合晒单无锁存风险，才亮绿 | 即使波形/占空齐整也一律判灭 |
| 通关只认波形与占空 | `synth_waveok` | 只核对波形巡检与占空对照两处；晒单风险提示不单独灭灯 | 波形/占空齐即亮绿 |

口径以原子写（临时文件 + `replace`）落到 `data/runs/verdict_policy.json`；新进程冷启动读取同一文件并按同一口径裁决（策略轴 `wrap_hold`）。状态文件缺失或损坏时回退默认 `synth_veto`。

三种切换方式（切换后带风险样本的终局灯态立即对调）：

- 观测页「终局并读」页点击两张口径卡（等价 `POST /api/verdict/policy`，body `{"mode":"synth_waveok"}`）；
- 命令行：`python3 -m harness.verdict_policy set synth_waveok`（`get` 查看当前口径）；
- 前端矩阵同时列出每套样本在两种口径下的灯态与当前口径灯，便于一屏对照。

## 六套证据样本（`data/fixtures/cases/`）

每套样本由 `case.json` + `wave.trace`（可逐拍重算的 0/1 电平串）+ `duty.txt`（窗口电平与期望占空）+ `synth.log`（综合晒单摘录）构成，结论不写在 `case.json` 里，一律由证据推导：

| 样本 | 类别 | 波形巡检 | 占空对照 | 晒单风险 | `synth_veto` | `synth_waveok` |
| --- | --- | --- | --- | --- | --- | --- |
| `risk_latch` | 带风险·轻锁存（焦点样本） | ✓ 16 拍×2 圈，每圈 6 高 | ✓ 20 周期窗实测 10 | 轻（wording 钩） | 判灭 | 亮绿 |
| `risk_heavy_a` | 带风险·重锁存组 1 | ✓ 12 拍×3 圈每圈 4 高 | ✓ | 重（`$_DLATCH`×3 + inferred） | 判灭 | 亮绿 |
| `risk_heavy_b` | 带风险·重锁存组 2 | ✓ 8 拍×4 圈每圈 3 高 | ✓ | 重（`$dlatch`/`$_dlatch`×5） | 判灭 | 亮绿 |
| `green_all` | 综合全绿对照 | ✓ | ✓ | 无（`SYNTH_PASS`） | 亮绿 | 亮绿 |
| `duty_bad` | 反向负样本·仅弄坏占空 | ✓ | ✗ 实测 15，越带 8–14 且≠期望 10 | 无 | 判灭 | 判灭 |
| `wave_bad` | 反向负样本·仅弄坏波形 | ✗ 实际每圈 4 高≠规格 6 | ✓ | 无 | 判灭 | 判灭 |

风险标志由生产同款解析钩 `harness/synth_parse.latch_hit` 从 `synth.log` 推导（与 `scripts/run_synth.sh` 的 grep 判据一致），并区分 light/heavy；钩处于残缺态（既无 `SYNTH_PASS` 又无任何锁存证据）时按风险 fail-closed（`severity=incomplete`），缺日志按 `unknown` 处置——不存在硬编码风险标签。

**邻路隔离**：`data/fixtures/slot_a_line`（私有签名 `A_HIGH`）与 `slot_b_line`（`B_HIGH`）是两路已收妥的干净会话。`harness/dual_slot.py` 用双线程并发独立读取两路 `marks.txt` 结算各自通关灯；旁路灯数据不经过裁决内核与口径状态，切换口径不会串灭邻路。验收用临时副本注入单路损坏验证「只灭本路」，并对正式 marks 做字节级前后比对。

## 两道独立交付检查

```sh
scripts/acceptance.sh                 # 纯标准库验收器，退出码 0/1 即结论
scripts/acceptance.sh --http          # 追加对 http://127.0.0.1:13300 的真实 HTTP 端到端复核
python3 -m unittest discover -s tests -v   # 6 个契约/真理表/持久化/残缺钩/全量验收测试
cd frontend && npm run build          # 观测页生产构建（Vite）
```

- **检查一 · 风险实情对齐与双口径裁决**：样本数 ≥ 4、五类齐备、重险组 ≥ 2；验收器内另写一套独立重算函数（`indep_wave/indep_duty/indep_report_risk`）与裁决引擎逐项比对；六套样本按真理表逐套断言；在 veto→wave 切换前后分别断言主样本与全表灯态对调/一致；冷启动用独立子进程读盘重裁焦点样本。
- **检查二 · 波形可核验与晒单/终局表述一致**：三个风险样本的波形均可按 `wave.trace` 逐圈重算高拍数与上升/下降沿（不是只看 PASS 标签）；`/api/synth`、`/api/suite`、`/api/verdict` 与前端「综合晒单」页表述条、「终局并读」板共用 `sample_cases.snapshot()["wording"]` 同一对象，API 层断言两句完全相等，jsdom 真实挂载点击亦验证一致。
- 验收报告同时可在观测页「终局并读」点击「运行交付双检」触发（`POST /api/verdict/acceptance`），页面渲染每组逐项 ✓/✗ 与明细。

## 新增/改动的代码入口

- `harness/verdict_policy.py` — 口径元数据、别名归一、原子持久化、双口径真理表裁决（CLI：`get`/`set`）。
- `harness/sample_cases.py` — 样本柜加载、波形/占空/晒单三项证据核验、双口径矩阵、晒单页与终局页同源 wording、快照计数。
- `harness/acceptance_check.py` — 两道独立检查 + 邻路隔离 + 冷启动探针 + 可选 HTTP 复核，中文文本报告。
- `harness/dual_slot.py` — 单路独立读标记、双线程并发取灯、24 轮压测与临时副本隔离验证支持。
- `harness/suite.py` — 综合/合取视图挂载样本板与同源 wording，新增口径切换视图与验收视图（旧端点契约不变）。
- `backend/app/main.py` — 新增 `GET /api/verdict`、`POST /api/verdict/policy`、`POST /api/verdict/acceptance`、`GET /api/neighbor/lights`。
- `frontend/src/App.jsx`、`frontend/src/styles.css` — 终局裁决板（口径卡/六行矩阵/灯芯片/验收报告）、双路旁路灯面板、综合晒单同源表述条。

> 本机验证时曾在 `/tmp` 用户态解压 iverilog 11.0 / yosys 0.23 / libtcl 用于跑通既有 RTL 脚本；这些只是本机验证工具链，容器化交付仍由 `Dockerfile.api` 安装 iverilog/yosys，无需上述 `/tmp` 路径。
