# Step H（ch26-30 全局一致性）修复回执

- 修复臂：周期检查修复臂（Edit 在手，全程 Edit 落改，零整文件重写）
- 事实底：`chapters/global-consistency-ch26-30.json`（V1-V5 全部以该件为准）
- 日期：2026-12-21
- 范围纪律：只修 5 条，零顺带润色；判定件（verdict/experience/defat/compliance）未碰；指纹刷新留编排层 L5 批量

## 改前基线

| 章 | hanzi_prose | sha256_8 | 带区间 | 带内 |
| --- | --- | --- | --- | --- |
| ch026 | 4120 | cc833b4f | 4104-4598 | 是 |
| ch028 | 4193 | 29476782 | 4104-4598 | 是 |
| ch030 | 3352 | 5183386c | 3200-3456 | 是 |

## V1（major）ch026 26.2 L20：身份域 10 端点回指错锚

- 锚定串（改前逐字，盘上摘抄）：`场景先代入。第 23 章表 23-1 盘点过身份域的 10 个端点，其中用户、应用、令牌三类数据的读取是管理后台最常见的查询需求。`
- 新串（改后逐字）：`场景先代入。第 24 章导览盘点过身份平台的面目：租户域三表与 11 个业务路由，其中用户、应用、令牌三类数据的读取是管理后台最常见的查询需求。`
- 处置依据：检查件 fix_suggestion 首选路线；「租户域三表/11 个业务路由」与 ch30 六站点名第 1 站（清单 24-1 至 24-3、表 24-4）同轨
- 结果：count 4137（带内）/ gate exit 0 / format ✅ exit 0

## V5（minor）ch026 26.3 L61：幂等释义补章号回指

- 锚定串（改前逐字）：`同一参数重发多少次，读数都不变，这是幂等的含义。`
- 新串（改后逐字）：`同一参数重发多少次，读数都不变，这是第 18 章立过的幂等的含义。`
- 处置依据：EP003 回指纪律，同批 ch27 27.7「沿第 18 章 18.3 节口径」为合规样；幂等性 first_chapter=18
- 结果：与 V1 同章合并计数（4137 带内）/ gate exit 0 / format ✅ exit 0

## V2（major）+ V4（minor）ch030 30.2 L3：ch29 交付物误述 + 「两仓」词面歧义（同段并修）

- 锚定串（改前逐字）：`第 29 章以容器形态交付身份平台：清单 29-1 与清单 29-2 给出两仓 Dockerfile，后者 EXPOSE 5107，四发探针逐项通过，部署对勾见表 29-1。`
- 新串（改后逐字）：`第 29 章以容器形态交付随书仓查询 server：清单 29-1 为随书仓 Dockerfile，saas 冻结仓 Dockerfile 作对照摘录（清单 29-2，EXPOSE 5107），四发探针逐项通过（等价构式实测），部署对勾见表 29-1。`
- 处置依据：检查件 V2 fix_suggestion（如实表述：实测容器化的是随书仓查询 server，saas Dockerfile 为对照摘录未实测）+ V4 fix_suggestion（同段顺改）；「等价构式实测」承接 ch29 申报，身份平台容器化零量化数字
- 结果：count 3369（带内 3200-3456）/ gate exit 0 / format ✅ exit 0

## V4（minor）ch030 30.2 第 6 站 L27：「两仓 Dockerfile」口径对齐

- 锚定串（改前逐字）：`清单 29-1 与清单 29-2 分别给出两仓 Dockerfile，后者 EXPOSE 5107；`
- 新串（改后逐字）：`清单 29-1 与清单 29-2 分别给出随书仓与冻结仓 Dockerfile，后者 EXPOSE 5107；`
- 处置依据：检查件 fix_suggestion「随书仓与冻结仓 Dockerfile」；DIM-6（lab 5207/saas 5107）语义未动
- 结果：与 V2 同章合并计数（3369 带内）/ gate exit 0 / format ✅ exit 0

## V3（minor）ch028 28.5 L55：四段/五段章内分叉归一

- 锚定串（改前逐字）：`一次跑完 STAGE-0 至 STAGE-4 五段，读数打印 stdout`
- 新串（改后逐字）：`一次跑完 STAGE-0 至 STAGE-4 五段，其中 STAGE-0 为环境点验段，不计入实测四段，读数打印 stdout`
- 处置依据：检查件 fix_suggestion 单点最小修；28.1/28.6 的「四段实测」未动（与回执四段命名对齐）
- 结果：count 4208（带内 4104-4598）/ gate exit 0 / format ❌（见下节，存量问题非本次引入）

## 改后终态

| 章 | hanzi_prose | sha256_8 | 带内 | gate | format |
| --- | --- | --- | --- | --- | --- |
| ch026 | 4137 | 7b11c0ca | 是 | exit 0 | ✅ |
| ch028 | 4208 | e025e0da | 是 | exit 0 | ❌ 存量 |
| ch030 | 3369 | c9478799 | 是 | exit 0 | ✅ |

## 上报事项：ch028 format_checker 存量失败（非本臂引入，未修）

- 现象：行 59（清单 28-1 围栏行）`[invalid_source_path]`——source 值为 `saas-identity-platform-fastapi @ v0.1.9-20261102 冻结快照 src/saas_identity_platform_fastapi/app.py`，不符合 `code/` 或 `lab/` 仓内相对路径格式
- 实证：对 `git show HEAD` 版本复跑 format_checker，同一行同一错误，exit 1——改前存量
- 未修原因：该行属清单题行（锁定面禁触碰），且超出本臂 V1-V5 范围；对照 ch26 清单 26-2 的 `source="code/saas-identity-platform-fastapi/..."` 合规格式，修法应为编排层统一裁决（可能涉 format_checker 规则上线晚于本章产出的批次债，ch29 冻结仓摘录清单或有同款，宜全书普查）
- 附带：ch028 `prose_em_dash=3` 为改前既有读数（基线即 3），本臂未增减

## 零命中声明

- 各章冻结词面（版本三点/清单题行/表题行/存档收束行/verbatim 引文）、加粗收束行：未触碰
- 其他章（含 ch029）：零改动；ch028 仅 V3 一处插入（git diff 1 file changed, 1 insertion(+), 1 deletion(-)）
- ch029 29.6「五段编排」补注（检查件可选项）不在本臂范围，留编排层裁量
