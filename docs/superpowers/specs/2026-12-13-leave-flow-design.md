# 请假全流程打通 · 设计规格

- 日期：2026-12-13
- 状态：待评审
- 上级文档：`2026-11-30-duty-scheduling-system-design.md`、`2026-12-09-leave-apply-page-design.md`
- 范围：Web 前端 + FastAPI 后端 + PostgreSQL 迁移。小程序不在本轮范围。

## 1. 背景与目标

请假链路（申请 → 审批 → 顶班 → 生效 → 回退）的后端能力已经存在，但每一步都缺一块：申请人提交后日历无反馈、主任收不到通知、审批页是英文状态和裸 ID、顶班被拒后无法改派、作废不回退干净、撤回在待顶班/已生效阶段只是"假撤回"。结果是流程"能点通"，但用户不知道进行到哪、主任不知道要处理什么、数据回退不彻底。

本轮把请假做成一条完整、可追踪、可回退的流程：

1. 申请人随时能看到单据进度和每个班次的顶班状态。
2. 主任有一个待办工作台，能审批、指派、改派、强制、撤销、处理撤回。
3. 撤回成为正式流程（新增「撤回待审批」），同意后完整回退未开始班次。
4. 所有关键节点产生站内消息，消息可直接跳到单据。
5. 待审批请假即锁定班次，换班/代班/重复请假在 UI 与后端一致拒绝。
6. 所有时间判定按班次开始时间，已开始的班次不参与任何变更。

## 2. 非目标

- 不做请假余额、额度、类型配置、附件上传。
- 不做 WebSocket / 实时推送，未读数在进入布局与切路由时刷新。
- 不做请假单自动过期（超过班次开始时间后由主任驳回或作废）。
- 不放开主任/检修班发起请假，仍只有 `operator` 可发起。
- 不改造小程序。
- 不重构换班/代班的既有交互，只补"待审批请假锁班"的可见性与校验。

## 3. 现状与断点

| 编号 | 断点 | 影响 |
|---|---|---|
| L1 | 提交请假后 `DutyShift` 不变，日历/气泡无任何标记 | 用户无法确认是否提交成功 |
| L2 | 创建请假不产生消息 | 主任只能靠首页计数或主动刷新 |
| L3 | 提交成功即跳排班页，无回执、无入口 | 闭环弱，连续申请不便 |
| L4 | "我的请假"只有状态标签，没有顶班进度；主任进入该页看到全机房单据 | 申请人不知道卡在哪，主任被误导 |
| L5 | 审批页状态为英文枚举，终态单据仍有「顶班指派」 | 不可读、可误操作 |
| L6 | 顶班任务表只有裸 ID，顶班被拒后无改派入口 | 主任必须重选，历史混乱 |
| L7 | 指派/确认/强制不校验班次是否已开始；撤销只比日期 | 可追溯修改已发生的排班 |
| L8 | 驳回无原因 | 申请人不知道为什么被拒 |
| L9 | 顶班确认卡只有"日期 班次 · 顶班"，60 天外显示"未知班次" | 顶班人不知道替谁 |
| L10 | 多班次请假逐条确认，申请人没有整体进度 | 反复确认，体验割裂 |
| L11 | 待顶班/已生效的"撤回"只发通知，状态不变，却提示已提交 | 假撤回、可重复点击 |
| L12 | 作废不通知申请人；回退不清 `mark` | 状态与日历不一致 |
| L13 | 撤销顶班允许当天已开始的班次 | 数据可被追溯修改 |
| L14 | 无未读角标；值机员首页显示全机房待办，点击被守卫弹回 | 通知无入口，越权入口误导 |

## 4. 状态机与业务规则

### 4.1 请假单状态

```
pending ──驳回──▶ rejected
   │
   ├──首次指派顶班──▶ awaiting_coverage ──所有班次 covered──▶ approved
   │                        │
   ├──撤回──▶ withdrawn     ├──申请撤回──▶ withdraw_pending
   │                        │                   ├──主任同意──▶ withdrawn
   │                        │                   ├──主任拒绝──▶ approved / awaiting_coverage
   │                        │                   └──本人撤销──▶ approved / awaiting_coverage
   │                        │
   └──（不可作废）           └──作废──▶ voided（仅 awaiting_coverage / approved）
```

- `LeaveStatus` 新增 `withdraw_pending = "withdraw_pending"`。
- 撤回被拒绝或本人撤销时，恢复状态由数据推导：
  ```
  all_covered(items) ? approved : awaiting_coverage
  ```
- 终态 `rejected / withdrawn / voided` 不再接受任何变更。
- 主任作废只允许 `awaiting_coverage / approved`；`withdraw_pending` 走同意/拒绝撤回。

### 4.2 操作矩阵

| 当前状态 | 操作者 | 操作 | 结果 | 副作用 |
|---|---|---|---|---|
| pending | 申请人 | 撤回 | withdrawn | 通知主任 |
| pending | 主任 | 驳回（原因必填） | rejected | 通知申请人（含原因） |
| pending | 主任 | 指派顶班 | awaiting_coverage | 班次 `leave_pending`，通知顶班人 |
| awaiting_coverage | 主任 | 继续指派 | awaiting_coverage | 同上 |
| awaiting_coverage | 主任 | 改派 | awaiting_coverage | 复用顶班行，通知新顶班人 |
| awaiting_coverage | 主任 | 作废 | voided | 回退未开始班次，通知申请人 |
| awaiting_coverage | 申请人 | 申请撤回 | withdraw_pending | 通知主任 |
| awaiting_coverage | 主任 | 强制生效某班次 | 可能 → approved | 通知顶班人/申请人 |
| approved | 主任 | 撤销某班次顶班 | awaiting_coverage | 通知原顶班人 |
| approved | 主任 | 作废 | voided | 回退未开始班次，通知申请人 |
| approved | 申请人 | 申请撤回 | withdraw_pending | 通知主任 |
| withdraw_pending | 主任 | 同意撤回 | withdrawn | 回退未开始班次，通知申请人 |
| withdraw_pending | 主任 | 拒绝撤回 | approved / awaiting_coverage | 通知申请人 |
| withdraw_pending | 申请人 | 撤销撤回申请 | approved / awaiting_coverage | — |

### 4.3 班次锁定

- `pending / awaiting_coverage / approved` 的请假班次，禁止：
  - 再次发起请假（`leave_options` 标记"已存在请假"）。
  - 发起换班（`swap.create` 已校验，补前端置灰与原因）。
  - 发起代班（`substitute.create` 已校验，补前端置灰与原因）。
- 待审批在日历上显示为浅灰虚线「假」角标（`title="请假待审批"`），不改变 `DutyShift.status`。
- 已进入 `awaiting_coverage / approved` 后，班次本身已是 `leave_pending / covered`，沿用现有红色「假」与「顶班中」展示。

### 4.4 时间规则

统一使用 `Asia/Shanghai`，`started(ds) = now >= datetime.combine(ds.duty_date, ds.start_time)`。

| 操作 | 规则 |
|---|---|
| 发起请假 | 沿用 `leave_options`：已开始/已结束不可请 |
| 指派顶班 | 已开始禁止，409「班次已开始，不可指派顶班」 |
| 确认顶班 / 强制生效 | 已开始禁止，409「班次已开始，不可确认/强制」 |
| 撤销顶班 | 已开始禁止（替换原来的 `duty_date < today` 判断） |
| 拒绝顶班 | 允许（拒绝不改变排班事实） |
| 撤回 / 作废 | 允许；回退只处理未开始班次，已开始班次保留实际顶班人 |

## 5. 数据模型与迁移

### 5.1 表变更

| 表 | 变更 |
|---|---|
| `leave_requests` | 新增 `reject_reason VARCHAR(200) NULL` |
| `leave_requests.status` | 枚举 `leavestatus` 增加 `withdraw_pending` |
| `leave_events`（新） | `id SERIAL PK`、`leave_id INT NOT NULL (index)`、`type VARCHAR(30) NOT NULL`、`actor_id INT NULL`、`note VARCHAR(200) NULL`、`created_at TIMESTAMPTZ NOT NULL DEFAULT now()` |

`leave_events.type` 取值：

```
submit / reject / withdraw / withdraw_request / withdraw_agree / withdraw_reject
withdraw_cancel / void / assign / reassign / confirm / force / revoke
coverage_reject / approved
```

### 5.2 ORM

- `app/models/entities.py` 新增 `LeaveEvent`。
- `LeaveRequest` 增加 `reject_reason`。
- `app/models/enums.py` 的 `LeaveStatus` 增加 `withdraw_pending`。
- `app/models/__init__.py` 导出 `LeaveEvent`。

### 5.3 迁移 `b1a5e11e0003_leave_flow.py`

```
revision = "b1a5e11e0003"
down_revision = "b1a5e11e0002"
```

- 枚举新增值使用 autocommit 块，避免事务限制：

```python
with op.get_context().autocommit_block():
    op.execute("ALTER TYPE leavestatus ADD VALUE IF NOT EXISTS 'withdraw_pending'")
```

- `op.add_column("leave_requests", sa.Column("reject_reason", sa.String(200), nullable=True))`
- `op.create_table("leave_events", ...)` + `op.create_index("ix_leave_events_leave_id", "leave_events", ["leave_id"])`
- downgrade：删表、删列；枚举值不回退（PostgreSQL 不支持直接删除枚举值，注释说明）。

## 6. 后端接口

### 6.1 请假列表 `GET /leaves`

- 查询参数新增 `status: str | None`（逗号分隔，如 `pending,awaiting_coverage`）。
- `LeaveOut` 增加：
  - `person_name: str`
  - `total_shifts: int`
  - `covered_shifts: int`
  - `reject_reason: str | None`
- 角色可见范围不变：operator 仅本人；director 本机房；admin 全部。
- 列表使用批量查询（请假单、明细、班次、人员），避免逐单 N+1。

### 6.2 请假详情 `GET /leaves/{leave_id}`（新增）

返回 `LeaveDetailOut`：

```text
LeaveDetailOut
  id / person_id / person_name / leave_type / reason
  date_from / date_to / status / reject_reason
  approved_at / created_at
  total_shifts / covered_shifts
  items: LeaveItemDetailOut[]
  events: LeaveEventOut[]

LeaveItemDetailOut
  duty_shift_id / duty_date / shift_name / start_time / end_time
  started: bool
  coverage_id: int | None
  coverage_status: str | None      # pending / effective / rejected / revoked
  assignee_id: int | None
  assignee_name: str | None
  forced: bool

LeaveEventOut
  id / type / actor_id / actor_name / note / created_at
```

- 每个班次取该班次最新一条 `Coverage`（按 id 倒序取第一条）。
- 事件按 `created_at, id` 升序。
- 权限：申请人本人、本机房主任、admin；其他 403。

### 6.3 驳回 `POST /leaves/{leave_id}/reject`

- 请求体 `{ "reason": "string" }`，去除首尾空白后长度 1–200，否则 400。
- 仅 `pending` 可驳回。
- 写入 `reject_reason`、`approved_by = actor.id`、事件 `reject`，通知申请人（含原因）。

### 6.4 撤回

| 接口 | 权限 | 行为 |
|---|---|---|
| `POST /leaves/{id}/withdraw` | 申请人 | pending → withdrawn；awaiting/approved → withdraw_pending |
| `POST /leaves/{id}/withdraw/agree` | 主任 | withdraw_pending → 回退 + withdrawn |
| `POST /leaves/{id}/withdraw/reject` | 主任 | withdraw_pending → 推导状态 |
| `POST /leaves/{id}/withdraw/cancel` | 申请人 | withdraw_pending → 推导状态 |

- 回退统一调用 `rollback_unstarted(db, leave)`：撤销未开始班次的 `pending/effective` Coverage，班次恢复 `scheduled`、`actual_person_id = original_person_id`、`leave_request_id = None`、`coverage_id = None`、`mark = none`。
- `withdraw` 在 pending 时直接置为 withdrawn，写 `withdraw` 事件并通知主任；在 awaiting/approved 时置为 withdraw_pending，写 `withdraw_request` 事件并通知主任。
- 对 `withdraw_pending` 重复调用 `withdraw` 返回 409「撤回申请处理中」；`agree / reject / cancel` 仅接受 `withdraw_pending`，其余状态 409。
- 同意/拒绝/撤销分别写 `withdraw_agree / withdraw_reject / withdraw_cancel` 事件。
- 所有分支写 `write_audit`。

### 6.5 作废 `POST /leaves/{id}/void`

- 允许 `awaiting_coverage / approved`。
- `rollback_unstarted` 后置 `voided`，事件 `void`，通知申请人。
- 不再接受 `withdraw_pending`（由同意撤回处理）。

### 6.6 顶班指派 `POST /leaves/{id}/coverages/batch-assign`

- 每个班次校验：
  1. 班次属于该请假单；
  2. 班次未开始；
  3. 已存在 `pending/effective` Coverage → 失败「该班次已有顶班任务」；
  4. 候选人无时间冲突；
  5. 若存在该班次的历史 `rejected/revoked` Coverage，复用该行（更新 `assignee_id / assigned_by / forced / confirmed_at=null / status=pending`），不再新增行。
- 成功后：班次 `status=leave_pending`、`leave_request_id=leave.id`、请假单 `awaiting_coverage`。
- 写 `assign` 事件，通知顶班人。
- 失败项返回 `{ duty_shift_id, duty_date, shift_name, reason }`，便于前端定位。

### 6.7 顶班确认 / 拒绝 / 强制 / 撤销

- `confirm`：仅被指派人（或强制单的主任）可确认；校验未开始；落地后：
  - 班次 `covered`、`mark=cover`、`actual_person_id=assignee`；
  - 若请假单所有班次均 covered → `approved`，`approved_at=now`、`approved_by=该 Coverage 的 assigned_by`，事件 `confirm` + `approved`，通知申请人「请假已通过」；
  - 否则事件 `confirm`，通知申请人「x 月 x 日班次已由某某顶班，还剩 N 个班次待指派」。
  - 通知主任时使用 `ref_type="leave", ref_id=leave.id`。
- `reject`：校验状态；写 `coverage_reject` 事件；通知主任（`ref_type="leave"`）。
- `force`：校验未开始与状态；落地；写 `force` 事件；通知顶班人。
- `revoke`：校验未开始与 `effective`；班次回到 `leave_pending`、`mark=none`、`actual_person_id=original`；请假单 `approved → awaiting_coverage`；写 `revoke` 事件；通知原顶班人。

### 6.8 顶班候选 `GET /leaves/{id}/coverage-candidates`

- 跳过 `covered` 或已开始的班次。
- 返回项增加 `coverage`：

```text
coverage: { id, assignee_id, assignee_name, status, forced } | null
```

- 候选人排序沿用冲突优先、30 天顶班次数。

### 6.9 `CoverageOut` 扩展

所有返回 Coverage 的接口（`coverages/mine`、`leaves/{id}/coverages`、confirm/reject/force/revoke/reassign）统一返回扩展字段：

```text
id / leave_request_id / duty_shift_id / assignee_id / assigned_by / forced / status / confirmed_at
duty_date / shift_name / start_time / end_time
leave_person_name / leave_type
```

- 由服务层组装 DTO，前端不再依赖 60 天 roster 反查班次。

### 6.10 排班接口

- `RosterItemOut` 增加 `leave_status: str | None`、`leave_id: int | None`。
- `roster` 与 `conflicts` 接口在返回前批量查询活动请假：
  ```
  LeaveRequest.status IN (pending, awaiting_coverage, approved)
  JOIN LeaveRequestItem ON leave_request_id
  WHERE duty_shift_id IN (当前页班次)
  ```
- 同一班次命中多条时优先级：`approved > awaiting_coverage > pending`。

### 6.11 未读数 `GET /messages/unread-count`（新增）

- 返回 `{ "count": int }`，仅统计当前用户未读消息。

## 7. 前端页面与交互

### 7.1 路由

| 路由 | 说明 |
|---|---|
| `/leaves/:id`（新增，`leave-detail`） | 请假单详情，角色 `operator / director / admin` |

- 申请人、主任从"我的请假"列表、审批台、消息中心进入同一详情页。
- 路由守卫沿用 `meta.roles`。

### 7.2 请假单详情 `LeaveDetailView.vue`

**桌面（>1024px）**：顶部状态条 + 两栏。

```text
┌───────────────────────────────────────────────────────────┐
│ ← 返回       请假单 #123         [待顶班]  已顶班 2/3      │
│ 提交 ✓ ── 审批/顶班 ● ── 生效 ○                            │
├──────────────────────────────────┬────────────────────────┤
│ 班次明细                          │ 基本信息                │
│ 12-16 中班 08:00-16:00            │ 申请人 李白云           │
│   顶班 陈磊 · 待确认   [改派]      │ 类型 病假               │
│ 12-17 中班 08:00-16:00            │ 起止 12-16 ~ 12-17      │
│   未指派 [选人]                    │ 原因 …                  │
│                                  │ 提交 2026-12-13 10:20   │
│ 时间线                            │ 驳回原因（红框，若有）   │
│ 12-13 10:20 提交                  │ ─────────────────       │
│ 12-13 10:35 指派 陈磊             │ [操作按钮区]            │
└──────────────────────────────────┴────────────────────────┘
```

- 窄屏单列：状态条 → 基本信息 → 班次明细 → 时间线 → 底部吸底操作按钮。
- 状态条三节点：提交、审批/顶班、生效；终态（驳回/撤回/作废）整体转为灰色并显示终态文案。
- 班次明细每行展示日期、班次、时间；状态文案：未指派 / 待确认 / 已确认 / 被拒绝 / 已撤销 / 已开始（不可变更）。
- 时间线按事件渲染中文文案与操作人；无事件时显示「暂无记录」。

**操作按钮**

| 角色 | 状态 | 按钮 |
|---|---|---|
| 申请人 | pending | 撤回 |
| 申请人 | awaiting_coverage / approved | 申请撤回（二次确认） |
| 申请人 | withdraw_pending | 撤销撤回申请 + 提示「等待主任处理」 |
| 主任 | pending | 驳回（弹窗填原因，必填）、开始指派 |
| 主任 | awaiting_coverage | 指派 / 改派 / 强制生效 / 撤销顶班 / 作废 |
| 主任 | approved | 撤销顶班 / 作废 |
| 主任 | withdraw_pending | 同意撤回 / 拒绝撤回 |

**指派交互**

- 每个未覆盖班次一行候选人下拉：`姓名（30天顶班 N 次，冲突/节假日）`；冲突候选人禁用。
- 已存在 `rejected` 顶班时，行内显示「被拒绝」+「改派」按钮（PATCH reassign）。
- 「其余班次都指派给」：选择一个候选人 + 按钮，把当前所有未指派班次一次性 batch-assign；失败项按 `日期 班次：原因` 逐条提示。
- 指派成功后刷新详情，不关闭页面。

### 7.3 审批台 `ApprovalView.vue` 重做

- 顶部三个筛选 chip：待审批（pending）、待顶班（awaiting_coverage，含撤回待审批）、已处理（approved/rejected/withdrawn/voided），默认「待审批」；chip 上显示数量。- 桌面表格列：单号、申请人、日期范围、班次进度（`已覆盖/总数`）、状态（中文 Tag）、提交时间。整行点击进入详情。
- 行内保留快捷操作：待审批 → 驳回；待顶班 → 查看详情（指派在详情页完成）。
- 窄屏（≤768px）切换为卡片列表：申请人 + 状态 Tag、日期范围、`已覆盖/总数`、提交时间；整卡点击进详情。
- 空态按筛选给不同文案。
- 移除原抽屉与裸 ID 的顶班任务表。

### 7.4 我的请假 `LeavesView.vue`

- 列：类型、起止、班次进度（`已顶班 2/3`）、状态（中文）、提交时间、操作。
- 整行点击进入详情。
- 操作按状态：
  - pending → 撤回（直接生效）
  - awaiting_coverage / approved → 申请撤回（提示"需主任同意"）
  - withdraw_pending → 撤销撤回申请
- 主任访问该页时，标题仍为「我的请假」，但列表返回本机房单据；在页头增加说明「主任可见本机房全部请假，审批请前往审批台」。不新增主任专属列表。

### 7.5 发起请假提交后

- 成功后跳转 `/leaves/{新单 id}`，详情页顶部提示「已提交，等待主任审批」。
- 失败停留原页，保留已选、类型、备注。

### 7.6 日历、气泡、换班、代班

- `RosterCell` / `RosterDayList`：`leave_status === 'pending'` 时显示浅灰虚线「假」角标，`title="请假待审批"`；不覆盖已有冲突/换班/顶班角标的优先级（冲突 > 待审批假 > 请假 > 换班 > 顶班 > 代班）。
- `ShiftPopover`：
  - 人员行显示「请假待审批」/「请假中」；
  - 存在活动请假时，换班、代班、请假三个动作全部置灰，hover 提示「该班次有请假待审批/处理中，暂不可变更」；
  - `canRequestLeave` 判断叠加 `!leave_status`。
- `SwapApplyView`：`isAvailable` 增加 `leave_status` 为空；不可选原因追加「该班次有请假待审批」。
- `SubstituteDialog`：由气泡入口控制；提交失败按后端 409 文案展示。

### 7.7 变更中心 `ChangesView.vue`

- 顶班待确认卡片改为：
  ```
  12-16 中班 08:00-16:00 · 替 李白云（病假）
  ```
  数据来自扩展后的 `CoverageOut`；不再用 60 天 roster 反查，移除"未知班次"。
- 确认/拒绝逻辑不变。

### 7.8 消息与角标

- `AppLayout`：
  - 进入布局时与每次路由切换后请求 `GET /messages/unread-count`；
  - 侧边栏「消息中心」右侧显示未读数字 badge；
  - 顶栏增加「🔔 消息」按钮（带 badge），点击进入 `/messages`。
- `MessagesView` 点击跳转：
  - `ref_type === 'leave'` → `/leaves/{ref_id}`
  - `ref_type === 'coverage'` → `/changes`
  - `swap / substitute` → `/changes`
- 主任侧的顶班确认/拒绝消息改为 `ref_type="leave"`，可直达单据。

### 7.9 首页 `DashboardView.vue`

- 「待审批请假」「待顶班班次」两块仅 `auth.isDirector` 显示；值机员不再看到全机房数字与失效入口。
- 其余待办保持不变。

### 7.10 共享状态文案

新增 `web/src/utils/leave.ts`：

- `LEAVE_STATUS_TEXT`：pending 待审批 / awaiting_coverage 待顶班 / withdraw_pending 撤回待审批 / approved 已生效 / rejected 已驳回 / withdrawn 已撤回 / voided 已作废
- `LEAVE_STATUS_TAG`：对应 Element Plus Tag 类型
- `COVERAGE_STATUS_TEXT`：pending 待确认 / effective 已确认 / rejected 被拒绝 / revoked 已撤销
- `EVENT_TEXT`：事件类型 → 中文文案

## 8. 通知清单

| 时机 | 收件人 | ref |
|---|---|---|
| 提交请假 | 本机房主任 | leave |
| 驳回请假 | 申请人 | leave |
| 指派顶班 | 顶班人 | coverage |
| 顶班确认 | 主任 | leave |
| 顶班拒绝 | 主任 | leave |
| 强制生效 | 顶班人 | coverage |
| 撤销顶班 | 原顶班人 | coverage |
| 全部班次覆盖 | 申请人 | leave |
| 申请撤回 | 主任 | leave |
| 同意撤回 | 申请人 | leave |
| 拒绝撤回 | 申请人 | leave |
| 作废 | 申请人 | leave |

- 所有消息标题、正文使用中文，正文包含日期、班次、姓名等可读信息，不出现裸 ID。

## 9. 一致性与错误处理

- 指派/确认/强制/撤销全部校验 `started`，已开始返回 409。
- 复用 `rejected/revoked` Coverage 行，避免同一班次堆积多条顶班记录；历史通过 `leave_events` 追溯。
- `rollback_unstarted` 同时清 `mark=none`、`coverage_id=None`、`leave_request_id=None`，保证日历不残留"顶班中"。
- 回退时若班次已被换班/代班占用（理论上被锁班阻止），跳过该班次并在事件 note 中记录「班次已开始/已变更，未回退」。
- 所有状态变更先校验再写入；非法状态统一 409 + 中文提示。
- `withdraw_pending` 期间禁止再指派（`batch-assign` 校验请假单状态必须是 `pending/awaiting_coverage`）。
- 详情页与操作接口对同一单据的并发操作以状态校验兜底，后到者返回 409。

## 10. 权限

| 能力 | operator | maintenance | director | admin |
|---|---|---|---|---|
| 发起请假 | ✓ | — | — | — |
| 查看本人请假详情 | ✓ | — | — | — |
| 查看本机房请假详情 | — | — | ✓ | ✓ |
| 审批 / 指派 / 改派 / 强制 / 撤销 | — | — | ✓ | — |
| 驳回 / 作废 / 处理撤回 | — | — | ✓ | — |
| 确认 / 拒绝顶班 | 被指派人 | 被指派人 | 被指派人 | — |

## 11. 涉及文件

### 后端

| 文件 | 改动 |
|---|---|
| `app/models/enums.py` | `LeaveStatus.withdraw_pending` |
| `app/models/entities.py` | `LeaveRequest.reject_reason`、新增 `LeaveEvent` |
| `app/models/__init__.py` | 导出 `LeaveEvent` |
| `app/schemas/leave.py` | 列表/详情/驳回/撤回 schema |
| `app/schemas/coverage.py` | `CoverageOut` 扩展、候选返回 coverage、失败项补日期班次 |
| `app/schemas/roster.py` | `leave_status / leave_id` |
| `app/services/leave.py` | `log_event`、通知、撤回/驳回/作废、回退清 mark |
| `app/services/coverage.py` | 时间校验、复用顶班行、事件、通知与 ref 调整 |
| `app/api/v1/leave.py` | 详情、驳回原因、撤回四接口、列表过滤与聚合字段 |
| `app/api/v1/coverage.py` | 候选/顶班 DTO、失败项 |
| `app/api/v1/roster.py` | 活动请假批量附加 |
| `app/api/v1/messages.py` | `unread-count` |
| `alembic/versions/b1a5e11e0003_leave_flow.py` | 新增迁移 |
| `tests/test_leave.py`、`tests/test_coverage.py` | 新增用例 |

### 前端

| 文件 | 改动 |
|---|---|
| `src/api/types.ts` | `LeaveOut / LeaveDetail / LeaveEvent / CoverageOut / RosterItem / ShiftCandidates` |
| `src/api/endpoints.ts` | 详情、撤回、驳回原因、未读数 |
| `src/router/index.ts` | `leave-detail` 路由 |
| `src/views/LeaveDetailView.vue` | 新增 |
| `src/views/ApprovalView.vue` | 重做 |
| `src/views/LeavesView.vue` | 进度、状态、操作、整行跳转 |
| `src/views/LeaveApplyView.vue` | 提交后进详情 |
| `src/views/ChangesView.vue` | 顶班卡文案 |
| `src/views/DashboardView.vue` | 待办按角色显示 |
| `src/views/MessagesView.vue` | 跳转规则 |
| `src/views/SwapApplyView.vue` | 待审批请假不可选 |
| `src/components/RosterCell.vue`、`RosterDayList.vue` | 待审批「假」角标 |
| `src/components/ShiftPopover.vue` | 状态与动作置灰 |
| `src/layouts/AppLayout.vue` | 未读角标与铃铛 |
| `src/utils/leave.ts` | 新增状态/事件文案 |

## 12. 验收标准

1. 值机员提交请假后跳转详情页，顶部显示「已提交，等待主任审批」，状态为待审批；返回日历，该班次显示浅灰虚线「假」角标。
2. 主任首页/侧边栏出现未读消息，点击进入详情；审批台「待审批」计数 +1。
3. 待审批请假所在班次，在气泡、换班页、代班入口均不可再发起变更，并显示原因。
4. 主任驳回必须填写原因；申请人收到含原因的消息，详情页展示驳回原因，班次角标消失。
5. 主任指派顶班：顶班人收到消息；顶班人在变更中心看到「日期 班次 时间 · 替 某某（类型）」并可确认/拒绝。
6. 顶班人拒绝后，主任收到消息（可直达单据），详情页该班次显示「被拒绝」并可改派；改派不新增重复顶班行。
7. 全部班次确认后，请假单变「已生效」，申请人收到「请假已通过」；日历显示「顶班中」，考勤计入请假。
8. 申请人对已生效请假点「申请撤回」→ 状态「撤回待审批」，主任收到消息；主任同意后状态「已撤回」、未开始班次回退、日历角标清除、无「顶班中」残留；拒绝后恢复「已生效」。
9. 主任作废请假后，申请人收到消息，未开始班次回退且 `mark` 清空。
10. 已开始的班次不可再指派/确认/强制/撤销，操作返回中文 409。
11. 详情页时间线完整呈现提交、驳回/指派、确认/拒绝、撤回、作废等事件及操作人。
12. 窄屏（390px）下审批台为卡片列表、详情页单列且底部操作吸底，无横向滚动。
13. 值机员首页不再出现「待审批请假 / 待顶班班次」入口。
14. 后端新增用例通过；`pytest -q` 不劣于基线（8 failed / 54 passed）；`npm run build` 通过。

## 13. 验证方式

1. 后端：`cd backend && pytest -q tests/test_leave.py tests/test_coverage.py` 全绿；全量对比基线。
2. 前端：`cd web && npm run build`（含 `vue-tsc --noEmit`）。
3. 本地迁移：在测试库执行 `alembic upgrade head`，确认枚举、列、表与索引。
4. 线上验收：
   - 用脚本在服务端生成 QA 账号（值机员 / 主任 / 顶班人，随机密码，不经 shell 明文传输），并造 QA 班次；
   - 按第 12 节 1–13 逐条走查，桌面 1280、移动端 390 双视口截图存档；
   - 结束后运行清理脚本删除 QA 账号、请假单、顶班、事件与班次。
5. 部署：
   - 前端 `npm run build` 后按既有流程同步 `deploy_webdist`；
   - 后端 `git pull --ff-only` 后 `docker compose up -d --build backend`，确认迁移日志 `b1a5e11e0003`。

## 14. 风险与取舍

| 风险 | 处理 |
|---|---|
| PostgreSQL 枚举新增值在事务中不可用 | 使用 `autocommit_block`，迁移中不插入使用新值的行 |
| 撤回同意后部分班次已开始 | 只回退未开始班次，已执行班次保留顶班事实，详情页标注 |
| 复用 Coverage 行导致历史被覆盖 | 完整历史放入 `leave_events`，Coverage 只保留当前有效记录 |
| 未读数使用轮询式刷新，存在延迟 | 进入布局与切路由刷新，足够覆盖当前使用强度；不引入 WebSocket |
| 审批台重做范围较大 | 保留原有确认/拒绝/强制/撤销 API，仅重组页面与详情页，降低回归面 |
