# 换班交互重做：独立「发起换班」页 · 设计规格

- 日期：2026-12-12
- 状态：已确认
- 上级文档：`2026-11-30-duty-scheduling-system-design.md`、`2026-12-08-roster-calendar-redesign-design.md`、`2026-12-09-leave-apply-page-design.md`
- 范围：Web 前端。新增换班申请页，统一单对单与批量换班；移除排班页内联配对状态机与 `SwapConfirmDialog`。**不改后端、数据库与接口。**

## 1. 背景与目标

现有换班流程内嵌在排班日历页（`RosterView.vue`）：

1. **单对单**：点班次气泡「换班」→ 进入 `pairMode='swap'`，再在日历上点 B 班次 → 弹 `SwapConfirmDialog` 确认。流程隐蔽，与「请假已独立成页」的体验不一致。
2. **批量**：工具栏「批量换班」→ `pairMode='swap-batch'`，顶部 banner 引导「步骤 1 点我的班次 / 步骤 2 点对方班次」，**按点击顺序自动配对**，配对结果不可见、不可编辑、不可改配。
3. 配对期间**月份切换与工具栏按钮被禁用**（`:disabled="pairMode !== null"`），导致**无法跨月批量换班**。
4. 提交时用 `b.actual_person_id` 作为 `target_id`，但后端校验的是 `original_person_id`，存在实际已被代班/换班时 target 取错的隐患。

目标：

1. 换班（单对单 + 批量）使用**独立页面**，与请假页对齐；单对单只是「只配一对」的特例。
2. 配对关系**常驻可见、逐对可编辑**（删除 / 改配），替代按点击顺序盲配。
3. 支持**跨月**：切月不丢失已选，月份切换在配对全程可用。
4. 入口明确：工具栏「发起换班」+ 班次气泡「发起换班」（带预选）。
5. 清理排班页中的配对状态机与确认弹窗，`RosterView` 回归纯展示 + 入口。

## 2. 非目标

- 不修改 `POST /api/v1/swaps` 的契约与校验逻辑；后端已支持 `target_id + pairs[]`、单人目标、跨月（按班次校验未来可用性）。
- 不做拖拽改配（用行内下拉改配替代）；不做智能 / 一键自动配对。
- 不新增侧边导航项；换班页仅通过排班页入口进入。
- 不做草稿保存、离页拦截或提交前二次确认。
- 不改动换班列表 / 管理 UI（变更中心已展示换班记录与确认入口）。

## 3. 方案选择

| 方案 | 说明 | 结论 |
|---|---|---|
| A. 左配对面板 + 右日历 + 步骤条（合并 B 的步骤引导 + X 的自动配下一个可改配） | 新增 `SwapApplyView.vue` + `SwapCalendar.vue`，换班逻辑完全脱离 `RosterView` | **采用** |
| B. 三步向导全屏单栏 | ①选我的 → ②选对方 → ③预览，改配对需退步骤 | 不采用：批量反复调整不顺手 |
| C. 日历为主 + 底部配对抽屉 | 日历最大，但配对编辑挤在底部易忽略 | 不采用 |
| 复用 `RosterCalendar` | 给现有日历加多状态高亮 | 不采用：`RosterCalendar`/`RosterCell` 只有单一 `highlightedKeys`，改它会波及排班主页，隔离更安全（YAGNI） |

## 4. 路由与入口

### 4.1 路由

在 `web/src/router/index.ts` 的 `AppLayout` 子路由中新增：

```ts
{ path: 'swaps/apply', name: 'swap-apply', component: () => import('@/views/SwapApplyView.vue'), meta: { title: '发起换班', roles: ['operator', 'maintenance', 'director'] } }
```

- 角色与排班日历一致；后端按「班次是否属于发起人」再兜底。
- 直接访问、无 query 时默认当前月，步骤①待选。

### 4.2 查询参数

| 参数 | 格式 | 说明 |
|---|---|---|
| `month` | `YYYY-MM` | 初始月份；非法或缺省时用当前月 |
| `shift` | 逗号分隔的正整数 | 初始预选「我的班次」id；仅 `original_person_id === 当前用户` 且可用的生效，其余忽略 |

### 4.3 入口改造

`RosterView.vue` 新增（对齐现有 `goLeaveApply`）：

```ts
function goSwapApply(preselect: RosterItem[] = []) {
  const ids = preselect
    .filter((it) => it.original_person_id === myId.value)
    .map((it) => it.id)
  router.push({
    name: 'swap-apply',
    query: ids.length
      ? { month: month.value, shift: ids.join(',') }
      : { month: month.value },
  })
}
```

| 位置 | 行为 |
|---|---|
| 工具栏 | 「🔄 批量换班」按钮改为「🔄 发起换班」，`@click="goSwapApply()"`；移除 `:disabled="pairMode !== null"`（该状态不再存在） |
| 班次气泡 `ShiftPopover` 的「发起换班」动作 | `onPopoverAction` 的 `case 'swap'` 改为 `goSwapApply(popoverGroup.value)`（弹层已在 `onPopoverAction` 开头关闭；不再设 `pairMode`） |

- 气泡「发起换班」动作在 `ShiftPopover.vue` 中已存在且无条件显示，本次**不改动该组件**，只改父组件的事件处理。
- 「📝 发起请假」「代班」「值班日志」等其他气泡动作与工具栏按钮保持不变。

## 5. 页面结构

### 5.1 整体

```text
┌──────────────────────────────────────────────────────────────────┐
│ ← 返回排班   发起换班     ①选我的 → ②选对方 → ③确认   ‹ 月 ›     │
├───────────────────────────────┬──────────────────────────────────┤
│ 配对面板（左，固定 ~300px）    │ 日历（右，自适应）                │
│ 对方人：[下拉选择 ▾]（步骤②）  │ 一 二 三 四 五 六 日              │
│ 行1 我·12-15 白 ⇄ 张·12-20 夜×│ … 6 行 × 7 格，全天所有人班次 …  │
│ 行2 我·12-22 白 ⇄ 待配对    × │                                  │
│ 行3 我·12-28 夜 ⇄ 待配对    × │ 图例：我的 / 对方 / 已配对 / 不可选│
│ 已配对 1/3                     │                                  │
│ [清空]            [下一步/提交]│                                  │
└───────────────────────────────┴──────────────────────────────────┘
```

- 桌面端：左右两栏，左栏固定宽度（约 300–320px），右栏自适应；`position: sticky` 使配对面板不随日历滚动丢失。
- 窄屏（≤1024px）：单列，配对面板在上、日历在下；底部操作吸底。
- 页面不出现横向滚动。

### 5.2 顶栏

- 左：「← 返回排班」文字按钮 → `router.back()`（无 `/roster` 历史时回 `/roster`）。
- 中：标题「发起换班」+ 步骤条 `① 选我的班次 → ② 选对方班次 → ③ 确认提交`，当前步骤高亮。
- 右：`‹ 上月`、`el-date-picker type="month"`、`下月 ›`、`回到本月`——**全程可用，不受步骤限制**。

### 5.3 日历（`SwapCalendar.vue`，新增）

仿 `CompactLeaveCalendar` 的轻量月网格，但展示**当日所有人的班次**（与排班日历一致），用于浏览与点选：

- `6 行 × 7 列`，周一开始；每格按 `start_time` 升序列出当天全部班次条。
- 班次条状态（由父组件传入的状态集合决定）：
  - **我的（已选）**：蓝色描边 + 浅蓝底。
  - **对方（已选）**：绿色描边 + 浅绿底（已配对）。
  - **不可选**：灰字、虚线边框、`cursor: not-allowed`、`title` 显示原因。
  - 默认：可点（是否可点由当前步骤 + 归属决定，见第 6 节）。
- 非本月日期降低不透明度；今天蓝色边框。
- 点击单个班次条 → 向父组件 emit 该 `RosterItem`（emit `select`）。一天多人多班各自独立，不整组联动。
- 切月只重新加载数据，**不影响 `mine / pairs / targetId` 状态**。

### 5.4 配对面板（左栏，在 `SwapApplyView.vue` 内）

按步骤显示：

**步骤① 选我的班次**
- 提示：「点日历上你自己的班次，可多选」。
- 已选列表：每行 `MM-DD 班次名` + 右侧 × 移除。
- 底部：`已选 N 个` + `[下一步]`（N≥1 可用）。

**步骤② 选对方班次**
- 对方人下拉：本机房 `active` 人员、排除自己；默认空。**选定后锁定**，只有该人的班次可点（其他人置灰）。也可直接在日历上点某个对方班次，自动把对方人锁定为其 `original_person_id`。
- 已选列表：每行 `我·MM-DD 班次 ⇄ 对方·MM-DD 班次` + × 移除整对。
  - 未配对的「我的班次」行右侧显示「待配对」。
  - 点 `⇄` 可打开下拉，把该对方班次**改配**给另一个未配对的「我的班次」（替代拖拽，见 6.3）。
- 底部：`已配对 X / N` + `[上一步]` `[下一步]`（全部配满才可用）。

**步骤③ 确认提交**
- 只读预览最终配对清单（与步骤②列表一致，不可编辑）。
- 对方人、配对数展示。
- 底部：`[上一步]` `[提交换班]`。

## 6. 交互规则

### 6.1 步骤① 选我的班次

- 可点条件：`item.original_person_id === myId` 且该班次**可用**（见 6.4）。
- 点击：若未选则加入 `mine[]`；若已选则移除（toggle）。
- 已在 `mine[]` 中的班次在日历高亮为「我的」。
- `query.shift` 预选在首次月份数据加载后执行一次，仅命中可用且归属本人的班次；置 `preselectApplied` 避免切月重复。
- 进入步骤②后不可再增删「我的班次」（需回步骤①）。

### 6.2 步骤② 选对方班次

- 对方人未选时：点任一**可用**的、`original_person_id !== myId` 的班次 → 锁定对方人为其 `original_person_id`，并将该班次作为第一个对方班次（配给下一个未配对的我的班次）。
- 对方人已锁定后：
  - 只有 `original_person_id === targetId` 且可用的班次可点；其他人的班次不可点（悬停提示「对方人已锁定为 XXX」）。
  - 点对方班次 → **自动配给「下一个未配对的我的班次」**（X 模型）。
  - 若所有「我的班次」已配满，再点对方班次 → `ElMessage.warning('已全部配对，如需调整请先移除或改配')`，不新增。
  - 点已选的对方班次 → 取消该配对（其「我的班次」回到未配对）。
- 对方人下拉切换：若已有对方班次，切换前 `ElMessageBox` 确认「切换对方人将清空已配对的对方班次，是否继续？」确认后清空 `pairs` 的对方侧（保留 `mine[]`），`targetId` 更新。

### 6.3 改配（替代拖拽）

- 行内 `⇄` 点击 → 弹出下拉（`el-select` 或小浮层），选项为当前**未配对的我的班次** + 当前已配的我的班次（用于互换）。
- 选定后：将该对方班次重新关联到所选「我的班次」；若目标我的班次已有对方，则两者交换对方班次。
- 保证不变量：每个「我的班次」至多配一个对方班次、反之亦然；1:1。

### 6.4 班次可用性（前端置灰，后端兜底）

前端将班次标记为不可选（置灰 + 原因 title），命中任一：

- 已结束：`now >= duty_date + end_time`（跨夜班按 `end_time <= start_time` 则 +1 天，与后端 `_valid_shift` 一致）。
- `item.status !== 'scheduled'`（含 `leave_pending` / `covered` / `conflict`）。
- `item.leave_request_id` 或 `item.coverage_id` 非空，或 `item.mark !== 'none'`（已有换班/顶班/代班标记）。

> 注：`RosterItem` 未暴露待确认但未生效的 `swap_request_id` / `substitute_request_id`，前端无法提前置灰这类班次，由后端提交时 409 兜底（见 6.6 / §8）。

后端为最终校验来源；提交时若状态变化返回 409，前端按 6.6 处理。

### 6.5 提交

- 仅步骤③可提交；前置：`mine[]` 非空、`targetId` 已选、全部 1:1 配满。
- 请求：`api.createSwap(targetId, pairs)`，其中
  - `targetId` = 对方班次的 `original_person_id`（**修正**当前用 `actual_person_id` 的隐患）。
  - `pairs` = `mine[]` 与对应对方班次映射成 `{ initiator_shift_id: mineItem.id, target_shift_id: theirItem.id }[]`。
- 成功：`ElMessage.success('换班申请已提交，等待对方确认')`，`router.back()`（回排班日历）。
- 失败：停留本页，保留所有已选与配对；错误由 axios 拦截器统一提示（含 409 重复/冲突/不可用），可修正后重提。
- 提交中按钮 loading，禁止重复提交。

### 6.6 月份切换与跨月

- 顶栏切月：重新拉取新月份可见网格范围（周首至月末周末）的排班数据 `api.roster(from, to)`；`mine[] / pairs / targetId` 保持不变。
- 快速连续切月用递增请求序号丢弃过期响应。
- 已选 / 已配对但不在当前可见月的班次，仍在左侧配对面板中展示并可移除。

## 7. 状态与数据流（`SwapApplyView.vue`）

| 状态 | 类型 | 说明 |
|---|---|---|
| `month` | `string` (`YYYY-MM`) | 当前显示月份 |
| `items` | `RosterItem[]` | 当前网格范围内全部排班 |
| `step` | `'mine' \| 'theirs' \| 'confirm'` | 当前步骤 |
| `mine` | `RosterItem[]` | 已选「我的班次」，跨月保留，按 id 去重 |
| `targetId` | `number \| null` | 对方人 id（步骤②锁定） |
| `pairs` | `{ mineId: number; theirId: number }[]` | 已配对关系；未配对的 mineId 不在此列 |
| `loading` | `boolean` | 月份数据加载中 |
| `submitting` | `boolean` | 提交中 |
| `preselectApplied` | `boolean` | 预选是否已执行 |

派生数据：

- `mineIds: Set<number>`、`theirIds: Set<number>`（由 `pairs` 取 `theirId`）、`pairedMineIds`。
- `disabledIds: Set<number>`，按 6.4 计算，传日历置灰。
- `unmatchedMine`：`mine` 中不在 `pairs` 的项，供改配下拉与「下一个未配对」使用。
- `allPaired: boolean`、`pairCount`。

加载流程：

1. `onMounted`：解析 query → 初始化 `month` → `loadMonth()` → 应用预选。
2. `loadMonth()`：计算 `startOf('week')` 至 `endOf('month').endOf('week')` → `api.roster(from, to)` → 填充 `items`；请求序号不一致时丢弃。
3. 点选 / 配对只改本地状态，不触发请求。
4. `RosterItem.id` 是唯一键。

## 8. 边界与错误

- 本月无本人班次：日历正常显示（其他人班次可见），步骤①提示「本月没有你的班次，可切月选择」。
- 预选 id 不属于本人或不可用：忽略，不报错。
- 对方人下拉为空（机房仅自己一人）：步骤②提示「暂无可换班对象」。
- 配满前进入步骤③：按钮禁用，行内标红未配对行。
- 提交 409（该班次已有待确认换班 / 已有待确认代班 / 已有请假 / 班次不可用 / 与自己重叠）：停留本页保留已选，提示后端原因，用户移除冲突项后重提。
- 切月后已选班次不在当前视图：左侧面板仍展示，可移除；日历不显示但不丢失。
- 直接访问 URL：`month` 非法用当前月；`shift` 非法项忽略。

## 9. 清理旧实现

| 文件 | 清理内容 |
|---|---|
| `web/src/components/SwapConfirmDialog.vue` | **删除文件**（不再被引用） |
| `web/src/views/RosterView.vue` | 移除 `pairMode` / `PairMode` 类型、`swapA`、`swapBatchMine`、`swapBatchTheirs`、`batchStep`、`swapPairs`、`swapDialogVisible`、`highlightedKeys`（纯换班相关，冲突高亮走 `conflictDays`）、`pairModeBanner`、`resetPairMode`、`startBatchSwap`、`finishBatchMine`、`cancelPairMode`、`onSwapConfirm`、`onShiftClick` 与 `onKeydown` 中的 `pairMode` 分支；移除模板中的 pair banner 与 `SwapConfirmDialog`；`highlightedKeys` 的模板绑定改为空 Set（或把 `RosterCalendar` 的该 prop 改为可选）；工具栏按钮改跳转并去掉 `pairMode` 禁用；`ShiftPopover` 的 `swap` 动作改跳转；月份按钮去掉 `pairMode` 禁用 |
| `web/src/components/ShiftPopover.vue` | 无需改动（「发起换班」动作已存在，仅 emit，行为由父组件处理） |

保留：`api.createSwap`、`SwapOut` 类型、`SubstituteDialog` 与代班流程、请假流程。

## 10. 涉及文件

| 文件 | 改动 |
|---|---|
| `web/src/views/SwapApplyView.vue` | 新增：页面编排、步骤、配对状态、日历加载、预选、提交 |
| `web/src/components/SwapCalendar.vue` | 新增：月网格，消费 `RosterItem`，多状态高亮 + 单条点选 |
| `web/src/router/index.ts` | 新增 `swap-apply` 路由 |
| `web/src/views/RosterView.vue` | 入口改跳转，清理配对状态机与弹窗 |
| `web/src/components/SwapConfirmDialog.vue` | 删除 |
| `web/src/components/ShiftPopover.vue` | 无需改动 |

## 11. 验收标准

1. 排班页工具栏「发起换班」进入新页，月份与排班页一致，默认步骤①。
2. 从班次气泡「发起换班」进入：本人该班次可用时已预选并高亮，不可用时忽略并（若全部不可用）提示。
3. 步骤①可多选自己的班次、可取消；非本人班次不可点。
4. 步骤②选对方人后，仅该人的班次可点，其他人置灰提示；点对方班次自动配给下一个未配对的我的班次。
5. 配对清单逐行可见；可删单对、可改配（⇄ 下拉）；1:1 配满才能进步骤③。
6. 跨月：切月不丢失已选/已配对，可在不同月份选我的班次与对方班次完成批量换班。
7. 不可选班次（已结束 / 已有请假换班代班 / 非 scheduled）置灰，悬停显示原因。
8. 提交成功返回排班日历并提示；失败（含 409）停留本页保留已选。
9. `target_id` 取对方班次的 `original_person_id`，而非 `actual_person_id`。
10. 旧 `pairMode` 状态机、banner、`SwapConfirmDialog` 清理干净，无残留引用；排班页月份切换不再被禁用。
11. `npm run build`（含 `vue-tsc --noEmit`）通过。

## 12. 验证方式

项目无前端单元测试框架，采用：

1. `cd web && npm run build` 确认类型检查与构建通过。
2. 本地 `npm run dev` 手工走查第 11 节场景，重点覆盖：单对单（气泡预选 → 提交）、批量跨月（选 2 我的 → 切月 → 选对方 → 改配 → 提交）、对方人锁定、不可选置灰、409 冲突提示。
3. 后端接口与数据不变，无需迁移或部署脚本变更。
