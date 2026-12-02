# 婚庆策划执行平台

策划师、新人、供应商三方协作完成婚礼方案的提案设计、预算审核、流程编排和现场执行调度，确保每个环节按时落地。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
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
│   ├── app/procurement/         密封采购：开标、代班定标交接、授权凭证、签约核验
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   ├── app/store.py          内存数据仓库（含跨模块事务 edit_many）与示例数据
│   └── tests/test_procurement.py 代班定标领域规则与 HTTP 接口测试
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
| 婚礼方案 | `proposal` | 方案书 | 婚礼主题、场地类型、宾客规模 |
| 场地面审 | `venue` | 场地记录 | 场地名称、可用档期、容纳人数 |
| 供应商报价 | `vendor_quote` | 报价单 | 供应商名称、服务品类、单价明细 |
| 流程彩排 | `runway` | 彩排记录 | 彩排日期、参与人员、环节时长 |
| 费用管控 | `cost_control` | 支出记录 | 费用项目、预算额度、实际支出 |
| 宾客名册 | `guest_list` | 宾客信息 | 宾客姓名、关系分类、席位安排 |
| 仪式流程 | `ceremony_flow` | 流程环节 | 环节名称、预定时间、负责人选 |
| 餐饮桌次 | `catering` | 宴席方案 | 菜单套餐、桌数安排、忌口清单 |
| 布置工程 | `decoration` | 布置方案 | 设计效果、材料清单、搭建日期 |
| 礼服试穿 | `dress_fitting` | 试穿记录 | 礼服款式、尺码修改、试穿日期 |
| 妆发造型 | `makeup` | 造型方案 | 化妆师、发型设计、试妆日期 |
| 摄影录像 | `photo_video` | 拍摄计划 | 摄影师、拍摄清单、取景地点 |
| 演出节目 | `entertainment` | 节目单 | 节目类型、表演时长、演员名单 |
| 婚车调度 | `transport` | 车辆安排 | 车辆型号、司机安排、接送路线 |
| 应急预案 | `emergency` | 应急方案 | 风险场景、备选方案、联系人 |
| 排期统筹 | `rehearsal_schedule` | 时间节点 | 任务名称、开始时间、截止时间 |
| 合同管理 | `contract` | 服务合同 | 签约方、服务内容、合同金额 |
| 善后收尾 | `post_wedding` | 收尾记录 | 归还事项、结算金额、完成日期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 密封采购与代班定标（app/procurement）

供应商报价在开标前密封，开标时由当班/代班采购人接续定标，合同管理凭定标授权凭证发起签约。
前端入口为「密封采购定标」页（`/procurement`），后端固定前缀 `/api/procurement`。

- **密封只读**：未到开标时刻，任何人都取不到报价金额；普通采购（无定标资格）开标后也只能
  查看标段与供应商交件时间，金额按资格遮蔽。
- **定标资格来自授权**：定标权来自当班委托或负责人签发的代班任命；未取得资格的人不能发起
  定标或签约，越权使用受理号的签约申请一律拒绝。
- **受理号 → 生效**：定标申请先受理并发放受理号（尚未生效、不能签约），由实际有资格的人
  确认后才生效并生成定标授权凭证。
- **代班交接两种办理方式**：负责人签发代班任命时，可允许原当班人仅办结本人这笔已受理事务，
  也可在任命时收回该受理号、由同样获授权的接班人接管。
- **唯一生效定标**：一个标段同时只允许一笔办理中申请、最终只有一个生效定标；原人和接班人
  选不同供应商不得各出合同。
- **凭证核验签约**：签约时凭定标授权凭证核验供应商、报价范围（金额）与授权状态；受理号未
  生效或已收回时不能单开合同。
- **历史不可重写**：历史签约保留实际定标人与当时采购范围，后续换班不会重写旧定标。

示例数据含已开标的标段 V15（甲已拿到 A 的受理号但未生效）与未开标的 V16，
`app/procurement/clock.py` 提供可冻结时钟用于复现开标前/后的判断。

### 测试

```bash
cd backend
.venv/bin/python tests/test_procurement.py   # 22 个领域规则 + HTTP 接口用例
```
