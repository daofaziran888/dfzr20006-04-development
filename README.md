# 矿山安全监察管理平台

安监员、矿长和技术专家组共同管理矿山登记、井下巡检与隐患整改，确保每一座矿山从开工到闭坑全程合规运行。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 矿山登记 | `mine_register` | 矿山 | 矿山名称、开采矿种、设计产能 |
| 证照管理 | `license_mgr` | 许可证 | 证照类型、发证机关、有效期至 |
| 井巷设计 | `shaft_plan` | 巷道方案 | 巷道类型、断面尺寸、支护方式 |
| 通风系统 | `ventilation` | 通风方案 | 风量设计、风机型号、风路长度 |
| 瓦斯监测 | `gas_monitor` | 监测记录 | 监测位置、瓦斯浓度、一氧化碳 |
| 巡检计划 | `inspect_plan` | 巡检任务 | 巡检区域、巡检项目、计划日期 |
| 巡检记录 | `inspect_log` | 检查结果 | 检查点位、检查项目、检查结论 |
| 隐患整改 | `hazard_rectify` | 隐患单 | 隐患描述、风险等级、整改措施 |
| 整改验收 | `rectify_verify` | 验收记录 | 对应隐患、验收日期、验收结论 |
| 应急预案 | `emergency_plan` | 预案方案 | 预案类型、响应等级、指挥架构 |
| 演练记录 | `drill_record` | 演练活动 | 演练日期、参演人数、演练科目 |
| 设备检测 | `equip_inspect` | 检测记录 | 设备名称、检测标准、检测结果 |
| 班前会管理 | `foreman_shift` | 班前记录 | 当班班次、出勤人数、作业面 |
| 事故上报 | `accident_log` | 事故记录 | 事故类型、发生时间、伤亡人数 |
| 安全培训 | `training_safe` | 培训记录 | 培训主题、培训讲师、参训人次 |
| 环境影响 | `env_impact` | 环评记录 | 影响因子、监测频率、达标状况 |
| 闭坑审查 | `closure_audit` | 闭坑方案 | 闭坑范围、回填方案、复垦面积 |
| 物资供应 | `supply_chain` | 物资申请 | 物资名称、规格型号、申请数量 |

## 环评代核（技术专家组入口）

技术专家组在 `技术专家组 → 环评代核`（前端 `/eia_acceptance`）办理达标复测材料的
环评代核，不在18个通用模块里另开模块，避免改变看板与岗位模块契约。
后端逻辑在 `backend/app/services/eia_acceptance.py`，接口前缀 `/api/eia/`。

- **复核权限**：`eia_delegation`，只对登记时的「矿山 + 监测因子 + 受托人」生效。
  其他矿山、粉尘材料或非受托人签字一律驳回；权限撤销后在途提交作废，
  且不得再给新批次代核。
- **受理意见**：`eia_acceptance`，同一批次只采纳一份有效意见；第二名签字人
  重复提交会记为「已替代」并返回原受理结果（`/api/eia/acceptances/lookup`）。
  已采用的意见冻结签字人与委托范围（`委托范围` / `adopted_scope`）供追溯。
  撤回后保留追溯，但闭坑采用结论转为「待重核」。
- **闭坑前置核验**：`POST /api/eia/closures/{id}/verify` 实际核对矿山、监测因子、
  授权人与签发资格，结论回写 `env_remediation`（环境影响补正待办）。
  `closure_audit` 的「审核闭坑」动作在未通过前置核验前会被拒绝。
- **补正待办**：`POST /api/eia/remediations/{id}/resubmit` 让缺件重新交验，
  再次走前置核验。
- **重开签字页**：`POST /api/eia/delegations/{id}/reopen` 只承接原矿山与监测因子，
  生成独立批次，用于撤销后处理下一批；旧权限保持「已撤销」。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`；纯前端保留
  `frontend/src/domain/<模块>.ts`，负责各模块的业务逻辑。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
