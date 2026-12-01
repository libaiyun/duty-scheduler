# 广播电视台站值班管理系统 · 生产化设计规格

- 日期：2026-11-30
- 状态：待评审
- 上级文档：`2026-11-19-duty-scheduling-system-design.md`（第一阶段需求与业务规则）
- 本文定位：把第一阶段原型需求落地为**真实可上线的三端系统**，确定技术架构、数据模型、接口、认证、部署与测试。

> 业务规则（角色权限矩阵、请假/顶班/换班/代班细则、考勤口径、页面清单）以上级文档为准，本文只做**实现层面的确定与必要修正**，不重复全文；凡与上级文档冲突处，以本文「修订说明」为准。

---

## 1. 目标与范围

### 1.1 目标

交付一套可部署到单台云服务器的值班管理系统，同时服务三种终端：

1. **Web 端**（响应式，PC 与手机浏览器通用）——值班人员日常使用，管理角色全功能使用。
2. **微信小程序**（个人开发者发布）——值机员/检修班的高频移动场景：看班、填日志、发起与确认变更。
3. **后端 API + 数据库**——统一业务与数据源。

核心闭环：排班配置 → 排班展开 → 请假审批 → 顶班落地 → 换班/代班 → 值班日志 → 月度考勤。

### 1.2 一期范围（本规格）

- 台站/机房两级组织与机房级数据隔离
- 人员、账号、角色、权限（服务端强制）
- 班次定义、N 天循环模板（版本化）、排班展开与增量重排（含冲突待处理）
- 月历/周历排班视图（换/顶/代角标与原值班人展示）
- 请假（周历选班 + 日期范围两种方式）、顶班（指派/改派/拒绝/强制/撤销/逐班次落地）、换班、代班完整状态机
- 值班日志（含安播事故标记与平安天数）
- 操作日志（主任看本机房、管理员看全系统）
- 月度考勤表与个人考勤详情（实时计算）
- 首页驾驶舱、消息中心（站内）、个人中心
- 机房主任人员管理、机房初始化向导
- 系统管理、演示数据重置
- Web 端 + 小程序端 + Docker Compose 容器化部署

### 1.3 二期（本规格不实现，仅预留）

- 微信订阅消息推送（与消息中心统一）
- 附件上传与对象存储
- 更完善的 HTTPS / 域名方案（见 §11 风险）

### 1.4 明确不做

- 不接第三方考勤硬件、不做原生 App、不引入微服务/K8s/消息队列（单机规模无必要）。

---

## 2. 技术选型（已确认）

| 层 | 选型 | 说明 |
|---|---|---|
| 后端 | **FastAPI**（Python 3.11+，async） | REST API，OpenAPI 自动文档 |
| ORM / 迁移 | **SQLAlchemy 2.0 (async) + Alembic** | asyncpg 驱动 |
| 数据库 | **PostgreSQL 16** | 关系型、事务、行锁 |
| 定时任务 | **APScheduler**（进程内，单 worker） | 排班续展、催办；一期以单 uvicorn worker 运行 |
| Web 前端 | **Vue 3 + TypeScript + Element Plus + Pinia + Vue Router + Vite** | 一套响应式应用 |
| 小程序 | **uni-app（Vue 3 语法）** | 编译为微信小程序 |
| 小程序接入 | **腾讯云 CloudBase AnyService** | 免域名、免备案，走微信内部通道 |
| 反向代理 / 静态 | **Nginx** | 托管 Vue 产物 + 反向代理 `/api` |
| 容器编排 | **Docker Compose** | 单台云服务器 |
| 认证 | **JWT（access + refresh）+ bcrypt** | Web 账号密码；小程序 openid 绑定 |

---

## 3. 总体架构

### 3.1 部署拓扑（三容器）

```
微信小程序（uni-app）
   │  wx.cloud.callContainer（微信内部通道）
   ▼
腾讯云 CloudBase AnyService ── 公网 HTTP ──┐
                                          ▼
浏览器（PC/手机） ── http://<服务器IP>/ ──► 云服务器 :80
                                          │
                    ┌─────────────────────┴─────────────────────┐
                    │            docker-compose 内部网络          │
                    │  nginx(80) ──/api──► backend(FastAPI:8000) │
                    │      │静态                 │                │
                    │      └ Vue dist            └──► postgres:16 │
                    └───────────────────────────────────────────┘
```

- 仅 `nginx` 暴露宿主机 `80` 端口；`backend` 与 `postgres` 只在 compose 内部网络可达。
- `postgres` 数据落 `docker volume`，备份用 `pg_dump` 定时导出。
- AnyService 源站配置为 `服务器公网IP:80`，请求路径 `/api/*` 由 Nginx 转发至 FastAPI。
- AnyService 自动注入 `X-WX-OPENID` / `X-WX-APPID` 等 Header，后端据此识别小程序用户。

### 3.2 单仓库结构（monorepo）

```
duty-scheduler/
├── backend/
│   ├── app/
│   │   ├── main.py                 # 应用入口、路由注册、异常处理、调度器启动
│   │   ├── core/                   # config / security / deps / permissions / errors
│   │   ├── db/                     # session / base
│   │   ├── models/                 # SQLAlchemy 模型
│   │   ├── schemas/                # Pydantic 出入参
│   │   ├── api/v1/                 # 路由：auth org users shifts templates roster
│   │   │                           #       leave coverage swaps substitutes
│   │   │                           #       duty_logs attendance messages audit dashboard system
│   │   ├── services/               # 业务核心（排班/重排/状态机/考勤/冲突检测）
│   │   ├── jobs/                   # APScheduler 任务
│   │   └── seeds/                  # 演示数据（重置用）
│   ├── alembic/
│   ├── tests/
│   ├── pyproject.toml
│   └── Dockerfile
├── web/
│   ├── src/{api,stores,router,views,components,layouts,styles,types}
│   ├── vite.config.ts
│   ├── package.json
│   └── Dockerfile
├── miniapp/
│   ├── src/{pages,api,stores,utils,static}
│   ├── manifest.json / pages.json
│   └── package.json
├── deploy/
│   ├── docker-compose.yml
│   ├── nginx/default.conf
│   ├── .env.example
│   └── backup.sh
└── docs/
```

### 3.3 后端分层与边界

- **API 层**：参数校验（Pydantic）、鉴权依赖注入、调用 service、组装响应；不写业务规则。
- **Service 层（核心）**：排班展开/重排、四类变更状态机、考勤口径、冲突检测、权限作用域校验。所有写操作在**单个数据库事务**内完成，对涉及的排班行 `SELECT ... FOR UPDATE`。
- **Models / Schemas**：ORM 与出入参分离，数据库字段不外泄。
- **Jobs**：APScheduler 每日续展排班窗口、消息催办；一期固定单 worker 运行以避免重复调度。

---

## 4. 数据模型

### 4.1 实体清单

| 表 | 说明 |
|---|---|
| `stations` | 台站 |
| `rooms` | 机房（数据隔离边界） |
| `persons` | 人员档案 + 登录账号（1:1） |
| `shift_definitions` | 班次定义（机房级） |
| `cycle_templates` | 循环模板（版本化） |
| `cycle_template_slots` | 模板格子（第 k 天 × 班次 × 人员岗位） |
| `duty_shifts` | 排班记录（一人一格，见 4.2 修订） |
| `leave_requests` | 请假单 |
| `leave_request_items` | 请假单涉及的排班行 |
| `coverages` | 顶班任务（挂在请假单下） |
| `swap_requests` / `swap_items` | 换班单与其班次配对 |
| `substitute_requests` | 代班单 |
| `duty_logs` | 值班日志 |
| `messages` | 站内消息 |
| `audit_logs` | 操作日志 |
| `holidays` | 节假日 |
| `miniapp_bind_codes` | 小程序绑定码（一次性、限时） |

### 4.2 排班记录建模修订（重要）

上级文档将 `DutyShift` 描述为"某机房某天某班次的实例"，但班次可要求多人（如每班 2 人）。为使请假/换班/顶班/考勤直接作用于"某人的某岗位"，本规格把排班记录定义为**一人一格**：

- 唯一键：`(room_id, duty_date, shift_def_id, slot_index)`。
- UI 按 `(duty_date, shift_def_id)` 聚合展示，体验与上级文档一致。
- 上级文档中"`DutyShift.status = covered` 计请假"等价于"该人的排班行 `status = covered` 且归属某请假单"。

### 4.3 关键表结构（字段级）

**persons**
`id, room_id(nullable，admin 可空), name, employee_no, role(operator|maintenance|director|admin), phone, status(active|disabled), username(unique,nullable), password_hash, openid(unique,nullable), created_at, updated_at`

**shift_definitions**
`id, room_id, name, start_time(time), end_time(time), cross_midnight(bool,由 end<=start 推导), required_count(int>=1), color, status(active|disabled), created_at`

**cycle_templates**
`id, room_id, version(int), cycle_days(int>=1), effective_from(date), status(active|archived), created_by, created_at`

**cycle_template_slots**
`id, template_id, day_index(1..cycle_days), shift_def_id, person_id, slot_index`

**duty_shifts**（一人一格）
`id, room_id, duty_date(date,按开始日归属), shift_def_id, slot_index,
 shift_name(snapshot), start_time(snapshot), end_time(snapshot), required_count(snapshot), color(snapshot),
 template_id(来源版本), original_person_id, actual_person_id,
 status(scheduled|leave_pending|covered|conflict),
 mark(none|swap|cover|substitute),
 leave_request_id(nullable), coverage_id(nullable), swap_request_id(nullable), substitute_request_id(nullable),
 conflict_reason(nullable), created_at, updated_at`
唯一：`(room_id, duty_date, shift_def_id, slot_index)`
> `status=covered` **专指被顶班（请假补位）覆盖**；换班/代班生效只改 `actual_person` 与 `mark`，`status` 保持 `scheduled`。`leave_pending` 仅出现在请假待顶班期间。

**leave_requests**
`id, room_id, person_id, leave_type, reason, date_from, date_to,
 status(pending|awaiting_coverage|approved|rejected|withdrawn|voided),
 created_at, approved_by, approved_at`

**leave_request_items**：`leave_request_id, duty_shift_id`

**coverages**（顶班任务）
`id, leave_request_id, duty_shift_id, assignee_id, assigned_by, forced(bool),
 status(pending|effective|rejected|revoked), created_at, confirmed_at`

**swap_requests**：`id, room_id, initiator_id, target_id, status(pending|effective|rejected|director_rejected|cancelled), created_at, confirmed_at`
**swap_items**：`swap_request_id, initiator_shift_id, target_shift_id`

**substitute_requests**（代班）
`id, room_id, requester_id, substitute_id, duty_shift_id, status(pending|effective|rejected|cancelled), created_at, confirmed_at`

**duty_logs**
`id, duty_shift_id(unique), room_id, author_id, conclusion(normal|abnormal), equipment_status, issues_handling, handover, remark, has_broadcast_incident(bool), created_at, updated_at`

**messages**：`id, person_id, type, title, content, ref_type, ref_id, is_read, created_at`
**audit_logs**：`id, room_id(nullable), actor_id, action, target_type, target_id, detail(jsonb), created_at`
**holidays**：`id, holiday_date, name, type`
**miniapp_bind_codes**：`id, person_id, code, expires_at, used(bool)`

### 4.4 建模原则（承接上级文档并落地）

1. **只存班次不存出勤**：考勤实时计算，不落库。
2. **请假与顶班绑定闭环**：顶班任务挂请假单，逐班次落地，排班不留空位。
3. **模板只增不改**：每次修改生成新版本，旧版本归档；排班记录挂来源模板版本。
4. **班次定义落库快照**：`duty_shifts` 保存班次名称/时间/人数/颜色快照，改定义只影响新生效日及之后排班。
5. **跨天班次记在开始日**：晚班 20:00–次日 08:00 归属于开始日。

### 4.5 时间与时区

- 数据库时间戳统一存 **UTC**（`timestamptz`）。
- 业务日期（排班日、考勤月）按 **Asia/Shanghai** 归属。
- 后端进程与调度器时区固定 `Asia/Shanghai` 用于日期运算。

---

## 5. 认证与身份

### 5.1 Web 端

- `POST /api/v1/auth/login`（username + password，bcrypt 校验）→ 返回 access token（短时效）与 refresh token。
- `POST /api/v1/auth/refresh` 刷新；`POST /api/v1/auth/logout`。
- `POST /api/v1/auth/change-password`。

### 5.2 小程序端

- 小程序启动 `wx.cloud.init` 后，所有业务请求经 `wx.cloud.callContainer` 携带 `X-WX-OPENID`。
- `POST /api/v1/auth/miniapp/login`：后端读 `X-WX-OPENID`；若已绑定 `persons.openid` 则直接签发 JWT；未绑定返回 `unbound` 状态。
- **绑定流程**：
  1. Web「个人中心 → 绑定小程序」调 `POST /api/v1/auth/miniapp/bind-code` 生成 6 位一次性绑定码（5 分钟有效）。
  2. 小程序输入绑定码调 `POST /api/v1/auth/miniapp/bind {code}`，后端校验绑定码有效 → 写入 `persons.openid` → 签发 JWT。
- 绑定后小程序免密自动登录。

### 5.3 JWT 与权限

- JWT 载荷含 `person_id, role, room_id, exp`。
- 统一依赖：解析 token → 加载人员 → 校验 `status=active` → 按 `role + room_id` 判定作用域。
- 越权返回 `403`；前端菜单隐藏仅作提示，服务端为准。

---

## 6. 权限（服务端强制）

| 功能 | operator | maintenance | director | admin |
|---|---|---|---|---|
| 排班查看 | 本人+本机房 | 本机房 | 本机房 | 跨机房 |
| 排班配置（班次/模板/重排） | — | — | ✔ | — |
| 请假申请 | ✔ | — | — | — |
| 请假审批/作废 | — | — | ✔ | — |
| 发起换班 / 对方确认 | ✔ | — | — | — |
| 发起代班 | ✔ | — | — | — |
| 代班对方确认 | ✔ | ✔ | ✔ | — |
| 顶班被指派人确认 | — | ✔ | ✔ | — |
| 指派顶班（强制/改派/撤销） | — | — | ✔ | — |
| 变更驳回/撤销 | — | — | ✔ | — |
| 填写值班日志 | 当班时 | 当班时 | 当班时/可代填 | — |
| 机房月度考勤表 | ✔ | ✔ | ✔ | ✔ |
| 操作日志查看 | — | — | 本机房 | 全系统 |
| 本机房人员管理 | — | — | ✔ | — |
| 全站台站/机房/账号管理 | — | — | — | ✔ |
| 重置演示数据 | — | — | — | ✔ |

作用域：`director` 限本人 `room_id`；`admin` 不受 `room_id` 限制（`room_id` 可空）；`operator/maintenance` 读本机房、写仅限本人单据。

---

## 7. 核心业务实现（状态机与规则）

### 7.1 排班展开与重排

- 展开公式：`day_index = ((duty_date - effective_from) mod cycle_days) + 1`。
- 默认展开 90 天；`POST /api/v1/roster/extend` 手动续展；APScheduler 每日自动续展至未来 90 天。
- **重排**：按自然键 `(room_id, duty_date, shift_def_id, slot_index)` 增量对账：
  - 新模板有、原排班无 → 新建；
  - 两边都有且无冲突 → 就地更新（改人 + 刷新快照）；
  - 原排班有、新模板无 → 无业务引用则删除，否则保留并标 `conflict`。
- **冲突检测**（命中即标 `conflict`，重排不自动改人）：存在待审批/顶班待确认/已生效的请假；存在待确认或已生效的换班/代班/顶班；已填写值班日志；属于"有排班无模板"且已有业务引用。
- 历史日期（`duty_date < 今天`）的排班只读，重排完全不动。

### 7.2 请假状态机

```
pending ──驳回──► rejected
   │
   ├──撤回（直接）──► withdrawn
   │
   └──安排顶班──► awaiting_coverage ──全部班次补位完成──► approved
                        │
                        ├──作废──► voided
                        └──申请人撤回（主任确认）──► withdrawn
```

- 仅 `operator` 发起；`pending` 阶段申请人可直接撤回；`awaiting_coverage/approved` 撤回需主任确认；作废仅主任且仅对 `awaiting_coverage/approved`。
- **逐班次落地**：某班次顶班生效 → 立即替换该排班行（`actual_person=顶班人, status=covered, mark=cover, original_person` 记请假）→ 请假单全部班次补位后才 `approved`。
- **回退规则（撤回/作废共用）**：仅回退未开始班次——撤销其顶班任务（→`revoked`），排班行恢复 `scheduled`、`actual_person=original_person`；已开始/已结束班次保持原样。

### 7.3 顶班任务状态机

```
pending ──被指派人确认──► effective
   │           （主任强制生效也直接► effective，需通过冲突校验）
   ├──被指派人拒绝──► rejected ──主任改派──► pending
   └──撤销（仅班次开始前）──► revoked
```

- 候选人：本机房、未停用的**非值机员**（maintenance / director）。
- 每条任务绑定一个待补位班次；改派不限次数；强制生效 `forced=true` 仍须通过时段冲突校验。
- `effective` 仅可在班次开始前撤销；顶班人只能发起撤销申请，主任确认后执行。

### 7.4 换班状态机

```
pending ──对方确认──► effective ──撤销（任一方发起+对方确认 / 主任直接）──► cancelled（回滚互换）
   ├──对方拒绝──► rejected
   └──主任驳回──► director_rejected（回滚）
```

- 双方班次数量相等、非同一班次；不得已在对方所选班次中。
- 仅对"本人的、未来未开始、无请假、无生效中变更"的班次发起。
- 对方确认即生效：两条排班行 `actual_person` 互换、`mark=swap`、通知主任。

### 7.5 代班状态机

```
pending ──对方确认──► effective ──撤销（同换班）──► cancelled
   ├──对方拒绝──► rejected
   └──发起人取消──► cancelled
```

- 代班人：本机房任意在职角色；在所代班次时段无请假、无时段重叠的值班/生效变更。
- 生效即 `actual_person=代班人`、`mark=substitute`；不审批，向主任发知会消息。

### 7.6 冲突判定统一口径

- **时段重叠**：候选人已有值班/生效顶班/请假（含待审批/顶班待确认/已生效）与目标班次时段重叠 → 禁止。
- **当天不重叠连班**：仅提示，不阻止（换班/代班/顶班统一口径）。

### 7.7 考勤（实时计算）

- 一行一人，覆盖本机房全部人员（含已停用）。
- 列：人员、角色、各班次值班次数（按机房班次定义动态生成）、请假、顶班、代班。
- 计数按"班次（次）"：
  - 值班次数 = 该人作为 `actual_person` 的排班行按班次类型计数；
  - 顶班次数记顶班人；代班次数记代班人；被顶/被代者不计；
  - 请假次数 = 该人作为 `original_person` 且 `status=covered` 的排班行数（逐班次实时计算，`leave_pending` 不计）。

### 7.8 值班日志与平安天数

- 填写人：该班次 `actual_person`；主任可代填任意班次。
- 时限：班次开始后至结束后 24 小时内可填，超时只读。
- 平安天数：自最近一条 `has_broadcast_incident=true` 日志次日（或系统启用日）起算。

### 7.10 消息触发

站内消息在以下事件产生：待我确认（换班/代班/顶班）、审批结果与作废通知、变更知会（发给主任）、顶班被拒绝请改派、顶班待确认催办、撤销/撤回申请（发给主任）、系统通知。支持标记已读/全部已读，`ref_type + ref_id` 用于跳转关联业务页。

### 7.11 并发控制

- 所有影响排班行的写操作在单事务内对该行 `SELECT ... FOR UPDATE`。
- 顶班/换班/代班生效前重新校验目标行状态，冲突则回滚并返回明确错误码。

---

## 8. API 设计（REST，前缀 `/api/v1`）

> 统一响应：成功 `{data}`；失败 `{error:{code,message,details?}}`。分页 `?page&page_size`。

**认证**
`POST /auth/login` · `POST /auth/refresh` · `POST /auth/logout` · `POST /auth/change-password` · `POST /auth/miniapp/login` · `POST /auth/miniapp/bind` · `POST /auth/miniapp/bind-code`

**组织**
`GET/POST /stations` · `PATCH /stations/{id}` · `GET/POST /rooms` · `PATCH /rooms/{id}`

**人员**
`GET /persons?room_id=` · `POST /persons` · `PATCH /persons/{id}` · `POST /persons/{id}/disable` · `POST /persons/{id}/enable`

**班次定义**
`GET/POST /shifts` · `PATCH /shifts/{id}` · `POST /shifts/{id}/disable`

**循环模板**
`GET /templates?room_id=` · `POST /templates`（新建版本+生效日） · `GET /templates/{id}` · `POST /templates/{id}/apply`（触发重排，返回冲突清单）

**排班**
`GET /roster?room_id=&from=&to=` · `POST /roster/extend` · `GET /roster/conflicts` · `POST /roster/conflicts/{duty_shift_id}/resolve`

**请假**
`POST /leaves` · `GET /leaves` · `GET /leaves/{id}` · `POST /leaves/{id}/withdraw` · `POST /leaves/{id}/reject` · `POST /leaves/{id}/void` · `GET /leaves/{id}/coverage-candidates`

**顶班**
`POST /leaves/{id}/coverages/batch-assign` · `PATCH /coverages/{id}/reassign` · `POST /coverages/{id}/confirm` · `POST /coverages/{id}/reject` · `POST /coverages/{id}/force` · `POST /coverages/{id}/revoke`

**换班**
`POST /swaps` · `GET /swaps` · `POST /swaps/{id}/confirm` · `POST /swaps/{id}/reject` · `POST /swaps/{id}/director-reject` · `POST /swaps/{id}/cancel`

**代班**
`POST /substitutes` · `GET /substitutes` · `POST /substitutes/{id}/confirm` · `POST /substitutes/{id}/reject` · `POST /substitutes/{id}/cancel`

**值班日志**
`GET /duty-logs` · `POST /duty-logs` · `GET /duty-logs/{id}` · `PATCH /duty-logs/{id}`

**考勤**
`GET /attendance/monthly?room_id=&year=&month=` · `GET /attendance/person/{person_id}?year=&month=`

**消息**
`GET /messages` · `POST /messages/{id}/read` · `POST /messages/read-all`

**操作日志**
`GET /audit-logs?room_id=&action=&actor_id=&from=&to=`

**驾驶舱**
`GET /dashboard`

**系统**
`GET/POST /holidays` · `POST /system/reset-demo`（admin）

---

## 9. 前端设计

### 9.1 Web（Vue 3 + Element Plus，响应式）

- **布局**：PC 使用左侧导航 + 主内容；窄屏折叠为顶部/底部导航。公共布局按角色渲染菜单。
- **状态**：Pinia 管理 `auth`（token/身份）、`org`（当前机房上下文）、`messages`（未读数）。
- **请求**：Axios 封装，自动附带 token、401 触发刷新或跳登录、统一错误提示。
- **页面（对应上级文档第 10 节）**：
  - 公共：登录、首页驾驶舱、排班日历（月/周）、值班日志、我的请假、变更中心、统计、消息中心、个人中心。
  - 主任：排班配置、审批与顶班、人员管理、操作日志、初始化向导。
  - 管理员：系统管理（台站机房/全站账号/节假日/全系统日志）、重置演示数据。
- **排班日历交互**：点本人班次进入"选择对方班次"态再点他人班次发起换班；异常角标「换/顶/代」与悬停原值班人；`leave_pending` 原值班人灰显「请假中·待顶班」。
- **请假弹窗**：默认周历选班（翻周/全选本周/清空），可切日期范围（自动展开本人班次、可取消个别、跳过并标注原因）。
- **响应式断点**：≥1024px 桌面布局；<768px 移动布局。

### 9.2 小程序（uni-app）

- **页面**：登录/绑定、首页（我的近期班次 + 待办）、排班日历（本人视图）、值班日志（填写/详情）、请假（发起 + 列表 + 撤回）、变更中心（待我确认/我的申请）、消息中心、个人中心。
- **网络层**：封装 `wx.cloud.callContainer`，固定 Header `X-WX-SERVICE: tcbanyservice`、`X-AnyService-Name: <服务标识>`；统一注入 JWT。
- **仅面向值机员/检修班/主任的移动高频功能**，管理配置类不在小程序实现。
- **不实现**：订阅消息（二期）、附件。

---

## 10. 部署与运维

### 10.1 容器

- `deploy/docker-compose.yml`：`nginx` + `backend` + `postgres`，自定义 bridge 网络，`postgres` 挂载命名 volume。
- `nginx/default.conf`：`root` 指向 Vue 构建产物；`location /api/ { proxy_pass http://backend:8000; }`；gzip 开启；静态资源长缓存 + `index.html` 不缓存。
- `backend/Dockerfile`：多阶段，安装依赖 → 运行 `alembic upgrade head` 后 `uvicorn` 单 worker 启动。
- **构建 Web**：CI/本地 `npm run build` 产出 `dist`，随 nginx 镜像或 volume 挂载提供。

### 10.2 配置

`deploy/.env.example` 列出：`POSTGRES_*`、`DATABASE_URL`、`JWT_SECRET`、`JWT_EXPIRE_MINUTES`、`WX_APPID`、`WX_APPSECRET`、`ANYSERVICE_SHARED_SECRET`、`TZ=Asia/Shanghai`。

### 10.3 上线步骤

1. 服务器安装 Docker 与 Compose。
2. 配置 `.env`（含数据库密码、JWT 密钥、小程序 AppID/Secret、AnyService 凭证）。
3. `docker compose up -d --build`；后端自动迁移。
4. 云开发控制台创建 AnyService 服务，源站填 `公网IP:80`，开启访问凭证并同步到 `.env`。
5. 小程序后台配置 AppID；小程序内 `wx.cloud.init({env})`。
6. 首次可选执行演示数据种子。

### 10.4 备份

`deploy/backup.sh`：`pg_dump` 每日导出到宿主机目录，保留 14 天；建议同步到对象存储（二期）。

### 10.5 健康检查

`GET /api/v1/health` 返回服务与数据库连通状态，供 Nginx/监控探活。

---

## 11. 安全与风险

1. **Web 端现为 HTTP（无域名无证书）**：登录凭据明文传输。一期建议仅在受控网络/内网或配合 VPN 使用；二期引入 HTTPS（自签证书需客户端信任，或接入 Cloudflare Tunnel/域名）。**此为已知取舍，需在验收时知悉。**
2. **AnyService 源站暴露公网**：启用 AnyService「源站访问凭证」，后端对 `/api/v1/auth/miniapp/*` 校验 `x-anyservice-authorization`，防止小程序通道被直接绕过滥用。
3. **接口限流**：登录与绑定码接口做基础频率限制，防爆破。
4. **密码策略**：bcrypt 哈希；主任新增人员时设置初始密码，首次登录建议改密。
5. **越权**：全部在服务端校验 `role + room_id + 单据归属`。
6. **单 worker 约束**：APScheduler 依赖单进程，扩容多 worker 时需改为独立调度容器（二期）。

---

## 12. 测试策略

- **单元/服务测试（pytest）**：
  - 排班展开公式与 90 天窗口；模板版本化与快照不被改写。
  - 重排对账四分支 + 冲突检测四项命中。
  - 请假/顶班/换班/代班四类状态机的合法与非法迁移。
  - 考勤计数口径（含已停用、逐班次实时、回退后不计）。
  - 权限作用域与越权（跨机房、跨角色、非本人单据）。
  - 并发顶班同一岗位仅一个生效（行锁验证）。
- **接口测试**：关键链路用 httpx + 测试库（事务回滚或独立 schema）。
- **前端**：关键交互冒烟（登录、日历发起换班、请假选班、顶班确认）；不追求全覆盖。
- **验收**：对照上级文档第 13 节 20 条验收标准逐条核对（在真实后端下复验）。

---

## 13. 验收标准（生产化补充）

在满足上级文档第 13 节全部验收项基础上，追加：

1. 三端可用：Web 响应式在 PC 与手机浏览器均可完成主要操作；小程序经 AnyService 正常调用后端。
2. 机房隔离在服务端成立：构造越权请求返回 403，且不泄露他机房任何数据。
3. 请假→顶班逐班次落地：每确认一条顶班，排班即时出现「顶」标记；全部补位后请假单才 `approved`。
4. 并发安全：同时对同一班次发起两条顶班，仅一条生效，另一条因行锁/状态校验失败并给出明确提示。
5. 考勤口径与上级文档第 9 节一致，撤回/作废后仅未开始班次回退且不计请假。
6. 部署可复现：从空服务器按 §10.3 步骤一键起服务，迁移成功，`/api/v1/health` 正常。
7. 小程序绑定闭环：Web 生成绑定码 → 小程序输入 → 免密自动登录成功。

---

## 14. 修订说明（相对上级文档）

| 项 | 上级文档 | 本规格 | 原因 |
|---|---|---|---|
| 排班记录粒度 | `DutyShift` 视为某机房某天某班次实例 | 改为**一人一格** `(room_id,date,shift_def,slot)` | 支持每班多人，请假/换班/顶班/考勤直接作用于个人岗位 |
| 出勤统计 | 已明确实时计算 | 沿用 | 无双份数据 |
| 通知 | 预留小程序 | 一期站内消息，二期订阅消息 | 分期交付 |
| 附件 | 预留在二期之外 | 一期不做 | 范围控制 |

其余业务规则、权限矩阵、页面清单、统计口径与上级文档保持一致。

---

## 15. 决策记录

| 事项 | 决策 |
|---|---|
| 域名与备案 | 不做。小程序经 AnyService 内部通道接入，Web 端用 `http://<IP>/` 直接访问。 |
| Web 端 HTTPS | 一期确定为 **HTTP 受控使用**（内网/信任网络），不接受公网任意暴露登录；二期以 Cloudflare Tunnel 或自有域名升级 HTTPS。已在 §11 记为已知取舍。 |
| AnyService 服务标识 | 部署时统一取 `duty-scheduler`，写入 `.env` 的 `ANYSERVICE_SERVICE_NAME` 与小程序 Header，仓库内保持一致。 |
| 小程序发布主体 | 个人开发者；开发阶段用「不校验合法域名」联调，正式发布依赖 AnyService 通道（不受合法域名限制）。 |
| 二期内容 | 微信订阅消息、附件上传/对象存储、HTTPS 升级。 |
