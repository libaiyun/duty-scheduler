# 排班日历：顶部发起请假 · 设计规格

- 日期：2026-12-09
- 状态：已确认
- 上级文档：`2026-11-30-duty-scheduling-system-design.md`、`2026-12-08-roster-calendar-redesign-design.md`
- 范围：Web 端排班日历页（`web/src/views/RosterView.vue` 及其子组件），不改后端与数据库。

## 1. 背景与目标

当前请假入口只在班次 popover 内（需先点到含自己的班次），且弹窗只能从当前已加载月份中选择班次，无法跨月，也不展示"为何某班次不能请假"。

目标：

1. 排班日历顶部工具栏提供「发起请假」入口。
2. 请假时日历自动只保留本人参与的班次，支持直接点选班次加入请假清单。
3. 可请/不可请由后端 `GET /api/v1/leaves/options` 的真实结果决定，不可请班次置灰并说明原因。
4. 支持按日期范围跨月查班并选择。

## 2. 权限与入口

- 新增工具栏按钮「📝 发起请假」，位置在「🔄 批量换班」左侧，样式 `type="danger" plain`，`size="small"`。
- 仅 `role === 'operator'` 显示（与后端 `POST /leaves` 仅允许 operator 一致）。
- 批量换班配对模式（`pairMode !== null`）时按钮禁用。
- 班次 popover 的「请假」动作增加 operator 判断：非 operator 不渲染该项（现状是任何参与者都能看到，点击后被后端 403）。
- 两个入口打开同一个右侧抽屉；popover 入口把所点班次放入预选。
- 请假模式与换班配对互斥：进入请假模式自动 `resetPairMode()`；进入任意配对模式时若抽屉开着则关闭抽屉并退出请假模式。

## 3. 状态与数据流（RosterView）

新增状态：

| 状态 | 类型 | 说明 |
|---|---|---|
| `leaveMode` | `boolean` | 请假模式开关，控制日历过滤与点击行为 |
| `leaveSelected` | `RosterItem[]` | 已选班次（跨月保留，按 id 去重） |
| `leaveOptionsLoading` | `boolean` | options 拉取中 |
| `leaveAvailable` | `LeaveOption[]` | 当前查询范围内可请班次 |
| `leaveSkipped` | `LeaveOption[]` | 当前查询范围内不可请班次及原因 |
| `leaveRange` | `[string, string]` | 抽屉内日期范围，默认当前可见月首末日 |

打开抽屉流程：

1. `leaveMode = true`；合并预选班次到 `leaveSelected`（按 id 去重）。
2. 调用 `api.leaveOptions(monthGridStart, monthGridEnd)`，填充 available/skipped。
3. 用递增请求序号丢弃过期响应（快速翻月时防止旧结果覆盖新结果）。

关闭抽屉（点关闭、ESC、提交成功）：`leaveMode = false`，清空 `leaveSelected` / available / skipped，日历恢复全量。

月份切换：若 `leaveMode` 为真，按新月份网格范围重新拉取 options，但不清空 `leaveSelected`。

可用性映射：

- `availableIds: Set<number>`、`skippedReason: Map<number, string>`，键为 `duty_shift_id`。
- 未出现在 options 结果中的班次（如超出已查询范围）默认按"可请"处理，最终以后端提交校验为准。

提交：`api.createLeave({ leave_type, reason, shift_ids: leaveSelected.map(id) })`。成功提示「请假已提交，等待顶班」并 `load()` 刷新日历；失败保留抽屉与已选，由 axios 拦截器展示错误。

## 4. 日历联动

`RosterCalendar` / `RosterCell` 新增 props：

- `leaveMode: boolean`
- `leaveSelectedIds: Set<number>`（按 `duty_shift_id` 精确高亮已选班次，与 `highlightedKeys` 的样式复用、判断独立）
- `leaveDisabled: Map<number, string>`（本人且不可请的班次 id → 原因）

过滤规则：

- 请假模式下 `RosterView` 传给日历的 items 只保留 `original_person_id === myId` 的条目。按 `original_person_id` 判断是因为后端请假校验的是原值班人。
- 同一班次的其他人仍保留在同一 chip 中（整组展示），我的姓名加粗逻辑不变，避免误以为同事被隐藏。

点击行为（`RosterView.onShiftClick` 增加分支）：

- 请假模式下不再打开 popover。
- 从点击的 group 中取出我的条目（`original_person_id === myId`）：
  - 若条目在 `leaveDisabled` 中：`ElMessage.warning(原因)`，不选中。
  - 否则切换选中：已选则移除，未选则加入，并即时更新 `leaveSelected`。
- 已选 chip 使用橙色高亮（与现有 `highlighted` 样式一致）。
- 不可请 chip 增加 `.leave-disabled` 样式：降低不透明度、灰化边框、`cursor: not-allowed`，`title` 显示原因。

日历不因请假模式改变布局、周起始或班次排序。

## 5. 抽屉内容

组件：由 `LeaveDialog.vue` 重命名改造为 `LeaveDrawer.vue`（Git 重命名，保留原逻辑骨架），使用 `el-drawer`：

- `direction="rtl"`，桌面端 `size="480px"`，视口 `<768px` 时 `size="100%"`。
- 关闭时不销毁内部状态由父组件统一重置。

内容从上到下：

1. 标题「请假申请」，副标题「日历仅显示你的班次，可直接点选」。
2. **按日期范围查找**：起止日期选择（默认当前可见月首末日）+「查询」按钮。查询调用 `api.leaveOptions(from, to)`，结果分两组：
   - 可请班次：复选框列表（日期、班次、时间），勾选状态与 `leaveSelected` 双向同步。
   - 不可请班次：灰字列表，展示班次信息 + 原因，不可勾选。
3. **已选清单**：chips 展示日期、班次名、时间，可点击 × 移除；为空时显示「尚未选择班次」。
4. **请假类型**：单选按钮组，沿用现有类型（病假/事假/年假/婚假/产假/丧假/其他）。
5. **备注**：textarea，选填。
6. 底部：提示条「提交后进入等待顶班状态」+「取消」「提交请假」按钮；已选为空时提交禁用。

## 6. 边界与错误

- 当前月无本人班次：日历正常显示空月，抽屉提示「本月暂无你的班次」，可改用日期范围查询。
- 已请假（`leave_pending`）、已顶班（`covered`）、已开始、存在待确认/生效变更的班次：置灰并显示后端原因。
- 跨月已选班次在切换月份后保留，chips 不丢失。
- 提交时若班次状态已被他人变更：后端返回 409，抽屉保持打开，已选保留，用户可移除后重提。
- 移动端抽屉全宽覆盖日历，日历点选不可用，此时以日期范围列表选班为准（不做额外交互）。

## 7. 涉及文件

| 文件 | 改动 |
|---|---|
| `web/src/views/RosterView.vue` | 工具栏按钮、请假模式状态、options 拉取、点击分支、互斥逻辑 |
| `web/src/components/LeaveDialog.vue` → `LeaveDrawer.vue` | 改为抽屉形态，接入 options 数据与日历联动选择 |
| `web/src/components/RosterCalendar.vue` | 透传新 props |
| `web/src/components/RosterCell.vue` | 置灰与已选样式、点击不阻断 |
| `web/src/components/ShiftPopover.vue` | 请假动作增加 operator 判断 |

无后端、数据库、迁移改动。

## 8. 验证要点

1. operator 可见顶部按钮，director/admin/maintenance 不可见；popover 内请假项同样仅 operator 可见。
2. 请假模式日历隐藏无关班次；多人班次保留同事姓名并加粗本人。
3. 点击可请班次加入/移除，chips 与日历高亮同步；点击不可请班次弹出原因且不选中。
4. 日期范围查询可跨月，可请/不可请分组正确。
5. 与批量换班、单对单换班互斥，不会同时进入两种模式。
6. 提交成功后抽屉关闭、日历刷新，再次打开抽屉时已提交班次进入「不可请班次」；「假」角标在主任安排顶班、排班行置为 `leave_pending` 后出现（现有后端行为）；提交失败保留已选。
7. `npm run build` 通过。
