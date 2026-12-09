# 独立请假页：压缩日历 + 操作栏 · 设计规格

- 日期：2026-12-09
- 状态：已确认
- 上级文档：`2026-11-30-duty-scheduling-system-design.md`、`2026-12-08-roster-calendar-redesign-design.md`
- 取代：`2026-12-09-roster-leave-from-toolbar-design.md`（抽屉 + 排班页请假模式）
- 范围：Web 前端。新增请假申请页，移除原请假抽屉与排班页请假模式。不改后端、数据库与接口。

## 1. 背景与目标

现有请假流程在排班日历上开启「请假模式」，再用 480px 右侧抽屉承载查询与表单。问题：

1. 抽屉空间窄，日历仍保持完整排班布局，只能通过降低无关班次可见性来聚焦，信息密度低。
2. 请假状态、换班配对状态同时堆在 `RosterView.vue`，分支多、易互相干扰。
3. 移动端抽屉全屏覆盖，日历点选不可用，只能退回日期范围列表。

目标：

1. 请假申请使用**独立页面**，整页只服务请假这一件事。
2. 日历只保留本人原值班班次，用紧凑月网格展示；**同一天多个班次全部显示、可分别点选**。
3. 保留月份切换，并提供日期范围「一键加入」，允许跨月。
4. 操作栏集中承载：日期范围、已选班次、请假类型、备注、取消、提交。
5. 清理排班页与「我的请假」页中的旧抽屉和请假模式代码。

## 2. 非目标

- 不修改 `GET /api/v1/leaves/options`、`POST /api/v1/leaves` 的契约与校验逻辑。
- 不做请假审批、顶班分配（仍由主任在审批页处理）。
- 不新增侧边导航项；请假页仅通过现有入口进入。
- 不做草稿保存、离页拦截或提交前二次确认。

## 3. 方案选择

| 方案 | 说明 | 结论 |
|---|---|---|
| A. 独立页面 + 专用紧凑日历组件 | 新增 `LeaveApplyView.vue` 与 `CompactLeaveCalendar.vue`，请假逻辑完全脱离 `RosterView` | **采用** |
| B. 独立页面 + 复用 `RosterCalendar` | 给现有日历加 `compact` 模式，把 `LeaveOption` 映射成 `RosterItem` | 不采用：`RosterCell` 已混合换班/请假多种状态，伪字段易错 |
| C. 抽通用月网格 | 两个日历共用底层网格 | 不采用：当前仅两处使用且差异大，过度设计 |

## 4. 路由与入口

### 4.1 路由

在 `web/src/router/index.ts` 的 `AppLayout` 子路由中新增：

```ts
{ path: 'leaves/apply', name: 'leave-apply', component: () => import('@/views/LeaveApplyView.vue'), meta: { title: '发起请假', roles: ['operator'] } }
```

- 仅 `operator` 可进入；其他角色按现有守卫跳回默认首页。
- 直接访问、无 query 时默认当前月。

### 4.2 查询参数

| 参数 | 格式 | 说明 |
|---|---|---|
| `month` | `YYYY-MM` | 初始月份；非法或缺省时用当前月 |
| `shift` | 逗号分隔的正整数 | 初始预选班次 id；无效 id 忽略 |

### 4.3 入口改造

| 位置 | 行为 |
|---|---|
| `RosterView.vue` 工具栏「📝 发起请假」 | `router.push({ name: 'leave-apply', query: { month } })`，`month` 取当前排班页月份 |
| `ShiftPopover.vue` 的「请假」动作 | 从弹层所在班次组中取 `original_person_id === myId` 的 id，`router.push({ name: 'leave-apply', query: { month, shift: ids.join(',') } })`，并关闭弹层 |
| `LeavesView.vue` 的「发起请假」 | `router.push({ name: 'leave-apply', query: { month: 当前月 } })` |

- 气泡里的「请假」仍沿用现有 `hasMyLeaveSlot` 判断：组内没有本人原值班班次时不渲染。
- 排班页工具栏按钮仍仅 `auth.isOperator` 显示。

## 5. 页面结构

### 5.1 整体

```text
┌──────────────────────────────────────────────────────────┐
│ ← 返回排班   发起请假     ‹  [2026-12]  ›   回到本月      │
├───────────────────────────────┬──────────────────────────┤
│ 紧凑月网格                     │ 日期范围 [起] - [止]      │
│ 一 二 三 四 五 六 日           │ [一键加入]                │
│ … 6 行 × 7 格 …               │ 已选班次（N）             │
│                               │  … 可滚动列表 …           │
│ 图例：可选 / 已选 / 不可请     │ 请假类型                  │
│                               │ 备注                      │
│                               │ 提示文案                  │
│                               │ [取消]      [提交请假]    │
└───────────────────────────────┴──────────────────────────┘
```

- 桌面端（>1024px）：左右两栏，左栏自适应，右栏固定 360px，`position: sticky; top: 16px`。
- ≤1024px：单列，日历在上、操作栏在下；底部按钮 `position: sticky; bottom: 0`，白底 + 上边框。
- 页面不出现横向滚动。

### 5.2 顶栏

- 左：「← 返回排班」文字按钮，返回 `/roster`。
- 中：标题「发起请假」。
- 右：`‹ 上月`、`el-date-picker type="month"`、`下月 ›`、`回到本月`。
- 切月只重新加载班次数据，不清空已选。

### 5.3 紧凑月网格（`CompactLeaveCalendar.vue`）

- `6 行 × 7 列`，周一开始，与现有排班日历一致。
- 每格：日期数字 + 当天本人班次条列表，按 `start_time` 升序。
- 格子 `min-height: 64px`（≤768px 时 56px）；高度随班次条数量自然增长，**不折叠、不省略**。
- 班次条（紧凑）：
  - 文案：`班次名` + `HH:mm-HH:mm`；≤480px 时可只显示班次名。
  - 可选：正常底色；已选：橙色描边 + 浅橙底 + 右侧 ✓；不可请：灰字、虚线边框、`cursor: not-allowed`、`title` 为后端原因。
  - 跨夜班次在时间后加 `次日`，与现有 `RosterCell` 文案一致。
- 单元格状态：今天蓝色边框；非本月日期整体降低不透明度。
- 页内图例：`可选` / `已选` / `不可请（悬停看原因）`。
- 点击：
  - 可选条：切换该 `duty_shift_id` 的选中状态。
  - 不可请条：`ElMessage.warning(原因)`，不改变选中。
  - 同一天多条班次各自独立，不整组联动。

### 5.4 操作栏

按以下顺序：

1. **日期范围**
   - 单个 `el-date-picker type="daterange"`，`value-format="YYYY-MM-DD"`，`:clearable="false"`，宽度 100%。
   - 默认值：当前可见月的 1 号至月末。
   - 用户通过顶栏切月时，范围重置为新月份的 1 号至月末；由「一键加入」触发的自动跳月不重置范围（保留用户刚选的跨月区间）。
   - 下方「一键加入」按钮；起止日期不完整或请求中时禁用。

2. **已选班次（N）**
   - 按日期、开始时间排序。
   - 每行：`MM-DD 班次名 HH:mm-HH:mm`（跨年时可显示完整日期）+ 右侧移除按钮（×）。
   - 列表区 `max-height: 240px`，内部滚动。
   - 为空时提示「尚未选择班次，可点日历或使用日期范围」。
   - 标题右侧提供「清空」文字按钮，已选为空时隐藏。

3. **请假类型**
   - `el-radio-group` + `el-radio-button`，选项：病假、事假、年假、婚假、产假、丧假、其他。默认「病假」。

4. **备注**
   - `el-input type="textarea"`，2–3 行，选填。

5. **提示**
   - `el-alert type="warning"`：「提交后进入「等待顶班」状态，主任将为这些班次分配顶班人员。」

6. **底部按钮**
   - `取消`：直接返回 `/roster`，不保存、不二次确认。
   - `提交请假`：`type="danger"`；已选为空或提交中时禁用。

## 6. 交互规则

### 6.1 日期范围「一键加入」

1. 校验起止日期完整且 `from <= to`。
2. 调用 `api.leaveOptions(from, to)`（独立于当前可见月，允许跨月）。
3. 将返回的 `available` 按 `duty_shift_id` 去重追加到已选；**不替换**已选。
4. 提示结果：
   - 有加入：`已加入 N 个班次`；若 `skipped.length > 0`，追加 `，M 个不可请已跳过`。
   - 无加入且有跳过：`该范围内没有可请班次（原因：…）`，原因取第一条。
   - 完全没有班次：`该范围内没有你的班次`。
5. 若 `from` 所在月不是当前显示月，日历自动切到该月并重新加载；已选保持不变。
6. 不限制范围天数（提交使用 `shift_ids`，后端按班次校验）。

### 6.2 预选参数

- 首次月份数据加载完成后执行一次预选，置 `preselectApplied` 标志避免切月重复执行。
- 对 `query.shift` 中每个 id：
  - 命中 `available`：加入已选。
  - 命中 `skipped`：不加入，汇总提示一次，如 `1 个班次不可请假：已存在请假`。
  - 未命中：忽略（可能不是本人班次或不在该月网格范围）。

### 6.3 提交

- 请求体：`{ leave_type, reason: 备注.trim() || leave_type, shift_ids: 已选 id 列表 }`。
- 成功：`ElMessage.success('请假已提交，等待顶班')`，`router.push({ name: 'roster' })`。
- 失败：停留在本页，保留已选、类型、备注；错误提示由 axios 拦截器统一展示。
- 提交中按钮 loading，禁止重复提交。

### 6.4 月份切换

- 顶栏切月：
  1. 重新拉取新月份可见网格范围（周首至周末）的 options。
  2. 日期范围重置为新月份 1 号至月末。
  3. 已选不清空。
- 快速连续切月使用递增请求序号丢弃过期响应，避免旧结果覆盖新结果。
- 自动跳月（6.1 第 5 步）只执行第 1 步。

## 7. 状态与数据流（`LeaveApplyView.vue`）

| 状态 | 类型 | 说明 |
|---|---|---|
| `month` | `string` (`YYYY-MM`) | 当前显示月份 |
| `available` | `LeaveOption[]` | 当前网格范围内可请班次 |
| `skipped` | `LeaveOption[]` | 当前网格范围内不可请班次及原因 |
| `selected` | `LeavePick[]` | 已选班次，跨月保留，按 `duty_shift_id` 去重 |
| `range` | `[string, string] \| null` | 日期范围 |
| `leaveType` | `string` | 默认「病假」 |
| `remark` | `string` | 备注 |
| `loading` | `boolean` | 月份数据加载中 |
| `rangeLoading` | `boolean` | 一键加入请求中 |
| `submitting` | `boolean` | 提交中 |
| `preselectApplied` | `boolean` | 预选是否已执行 |

派生数据：

- `selectedIds: Set<number>`，供日历高亮。
- `dayMap: Map<string, { available: LeaveOption[]; skipped: LeaveOption[] }>`，按 `duty_date` 分组。
- `selectedCount`。

加载流程：

1. `onMounted`：解析 query → 初始化 `month`、`range` → `loadMonth()` → 应用预选。
2. `loadMonth()`：
   - 计算 `startOf('week')` 到 `endOf('month').endOf('week')`。
   - `api.leaveOptions(start, end)`，填充 `available` / `skipped`。
   - 请求序号与当前序号不一致时丢弃响应。
3. 选中/移除只改 `selected`，不触发请求。
4. `duty_shift_id` 是唯一键；同一天多班次互不影响。

## 8. 边界与错误

- 本月无本人班次：月网格正常显示，仅日期无班次条；操作栏提示可通过日期范围跨月选择。
- 后端返回的不可请原因直接展示，不在前端重复判断（已开始/已存在请假/已有待确认换班/已有生效中变更）。
- 已选班次在切换月份后保留；已选列表可移除不在当前月的班次。
- 预选命中不可请班次：提示原因且不选中。
- 一键加入范围内没有任何本人班次：提示且不改变已选。
- 提交时班次状态已变化（409）：停留本页，保留已选，用户可移除后重提。
- 快速切月或连续一键加入：以最后一次请求结果为准。
- 直接访问 URL：`month` 非法用当前月；`shift` 非法项忽略，不报错。

## 9. 清理旧实现

| 文件 | 清理内容 |
|---|---|
| `web/src/components/LeaveDrawer.vue` | **删除文件** |
| `web/src/views/RosterView.vue` | 移除 `leaveMode`、`leaveDialogVisible`、`leaveSelected`、`leaveAvailable`、`leaveSkipped`、`leaveOptionsLoading`、`leaveSubmitting`、`leaveRangeFrom/To`、`leaveReqSeq`、`calendarItems`、`leaveSelectedIds`、`leaveDisabledMap`、`monthGridRange`、`toLeavePick`、`fetchLeaveOptions`、`openLeaveDrawer`、`closeLeaveDrawer`、`toggleLeavePick`、`submitLeave`、`watch(leaveDialogVisible)`、`onShiftClick` 的请假分支、月份监听中的请假逻辑；移除 `LeaveDrawer` 引用与模板；工具栏按钮改为路由跳转；`ShiftPopover` 的 `leave` 动作改为路由跳转 |
| `web/src/views/LeavesView.vue` | 移除 `LeaveDrawer` 引用、创建请假相关状态与函数；「发起请假」按钮改为路由跳转 |
| `web/src/components/RosterCalendar.vue` | 移除 `leaveMode`、`leaveSelectedIds`、`leaveDisabled` props 与透传 |
| `web/src/components/RosterCell.vue` | 移除请假相关 props、`isLeaveSelected`、`leaveDisabledReason`、相关样式与 `chipTitle` 中的请假原因逻辑 |

保留：`LeaveOption`、`LeavePick` 类型，`api.leaveOptions`、`api.createLeave`，`ShiftPopover` 的 `canRequestLeave` 与 `hasMyLeaveSlot` 判断。

## 10. 涉及文件

| 文件 | 改动 |
|---|---|
| `web/src/views/LeaveApplyView.vue` | 新增：页面编排、月份加载、范围一键加入、预选、提交 |
| `web/src/components/CompactLeaveCalendar.vue` | 新增：紧凑月网格，消费 `LeaveOption` |
| `web/src/router/index.ts` | 新增 `leave-apply` 路由 |
| `web/src/views/RosterView.vue` | 入口改跳转，清理请假模式 |
| `web/src/views/LeavesView.vue` | 入口改跳转，清理抽屉 |
| `web/src/components/RosterCalendar.vue` | 移除请假 props |
| `web/src/components/RosterCell.vue` | 移除请假逻辑与样式 |
| `web/src/components/LeaveDrawer.vue` | 删除 |

## 11. 验收标准

1. operator 从排班页工具栏进入请假页，月份与排班页一致。
2. 从班次气泡进入，月份一致；该班次可请时已预选，不可请时提示原因。
3. 请假页日历只显示本人原值班班次；同一天多个班次全部显示，可分别选中/取消。
4. 不可请班次灰显，悬停显示原因，点击弹出原因且不选中。
5. 日期范围一键加入：追加去重、提示加入与跳过数量；跨月时日历跳到起始月且范围不被重置。
6. 已选班次可单条移除、可清空；切月后已选保留。
7. 提交成功后返回排班日历并提示「请假已提交，等待顶班」；失败停留本页且保留已选。
8. 直接访问 `/leaves/apply` 默认当前月；非法 query 不报错。
9. ≤1024px 单列布局，底部按钮吸底，无横向滚动。
10. 旧请假抽屉及排班页请假模式代码清理干净，无残留引用。
11. `npm run build`（含 `vue-tsc --noEmit`）通过。

## 12. 验证方式

项目无前端单元测试框架，采用：

1. `cd web && npm run build` 确认类型检查与构建通过。
2. 本地 `npm run dev` 手工走查第 11 节场景；可在浏览器中切换桌面/窄屏视口。
3. 后端接口不变，无需迁移或部署脚本变更。
