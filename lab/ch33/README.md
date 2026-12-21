# ch33 CI 门禁 lab

第 33 章（CI 实测章）的验证工程：给 `.github/workflows/ci.yml` 提供一个
可被真实检查、也可被真实打破的最小守护面，并完成红灯→绿灯宿主侧实测。

## 文件

- `../.github/workflows/ci.yml` —— CI 流水线交付件（本 lab 的守护对象）
- `gate_demo.py` —— 被守护模块：JSON-RPC 2.0 错误负载构造器 + 请求 id
  规范化。零第三方依赖，单文件可跑（lab 口径，非包）。
- `tests/` —— pytest 最小测试面（6 用例），`conftest.py` 做 sys.path
  注入（ch21 conftest 同款手法）。
- `.gitignore` —— `_work/`、`__pycache__/` 等过程件不入库。
- `_work/` —— 红灯→绿灯实测过程件（违例注入脚本 + 三轮原始读数），
  **不入库**；正式件有且仅有上面三件 + 本 README。

## ci.yml 门禁语义

六步全串行，Step 4-6 为阻塞级（任一非零退出码即 fail 整个 job）：

| Step | 动作 | 门 | 阻塞级 |
|------|------|----|--------|
| 1 | checkout | — | 否（前置） |
| 2 | setup-python 3.10.11 钉版 | — | 否（前置） |
| 3 | pip 安装钉版工具链 ruff==0.15.21 / mypy==1.20.2 / pytest==9.2.0 [RUFF-PIN] | — | 是（装不到钉版必须显式失败，禁静默换版） |
| 4 | `ruff check lab/ch33` | lint | 是 |
| 5 | `mypy lab/ch33` | type | 是 |
| 6 | `python -X utf8 -m pytest lab/ch33/tests -v` | behavior | 是 |

顺序刻意先 lint 后 type 后 behavior：最快反馈在前，前者红了后者不必跑。

**门禁范围=lab/ch33，非全仓**（如实口径）：2026-12-21 全仓首轮基线实测
ruff=167 错（E402 126 处为各章 lab「sys.path 注入」单文件交付模式的
系统性产物）、mypy=exit 2（ch03/ch06 同名 smoke_test.py 模块名冲突）、
pytest collect=exit 2（ch21 测试面依赖本机 embedded-postgres:54321 与
冻结 tag src 绝对路径，不具备 CI 可移植性）。全仓门禁化是后续工程，
**禁止把本 yml 误读为全仓绿**。

## 本地等效复跑方法

本机无 Docker/容器（验物在案），GitHub Actions 无法本地实跑（禁装 act）。
宿主侧等效运行 = 在仓根按 ci.yml 步骤顺序逐条执行：

```bash
# Step 3 前置：确认工具链版本（须与钉版一致，不符先如实记录再装钉版）
python --version          # 3.10.11
ruff --version            # 0.15.21
mypy --version            # 1.20.2
python -m pytest --version  # 9.2.0

# Step 4/5/6（仓根执行，范围与 ci.yml 完全一致）
ruff check lab/ch33; echo exit=$?
mypy lab/ch33; echo exit=$?
python -X utf8 -m pytest lab/ch33/tests -v; echo exit=$?
```

三轮全 exit 0 = 绿（完整红灯→绿灯实测过程与读数见
`output/xr-know-027/_work/receipts/ch33-ci-receipt.txt`）。

红灯复现（教学演示用，只在 `_work/redgreen/` 临时副本里做，
绝不碰正式件）：

```bash
python -X utf8 lab/ch33/_work/inject_violations.py          # 注入三处违例
# 复跑上面 Step 4/5/6，期望三道门各自 exit 1（F401 / arg-type / 断言失败）
python -X utf8 lab/ch33/_work/inject_violations.py --restore  # 修复，复跑全绿
```

## 版本口径备注

- Python 3.10.11 = 书稿口径钉版（`python` 即 Python310）。
- ruff 0.15.21 / mypy 1.20.2 实测在 anaconda3 基环境（Python 3.11.7 宿主），
  版本与 [RUFF-PIN] 钉版逐字一致；CI 侧由 setup-python 3.10.11 + pip
  钉版安装提供等价工具链。
- pytest 9.2.0：宿主两套环境（Python310 / anaconda3）实测一致；
  ch21 conftest 的 pytest==9.1.1 冻结口径属 ch21 本地 venv 事务，不约束 CI。

## 实测回执

`output/xr-know-027/_work/receipts/ch33-ci-receipt.txt`（2026-12-21 宿主侧
等效运行，非 Actions 实跑——口径已在回执内如实申报）。
