# 排班日历：移动端日列表 + 日历结构修正（A+B）设计规格

## 背景

第二轮线上实测（1280 / 390 双视口）发现：

- 移动端月视图不可用：390px 下 102 个班次块中 85 个（83%）人名被截断，单格仅约 50px。
- 日历固定渲染 6 周 × 7 天 = 42 格，但部分月份只需 5 周，尾部出现**整行空白**（12 月第 6 行为 1/4–1/10，7 格全空）。
- 跨月日期淡化显示但**仍可交互**：点「1」会弹出 2027-01-01 的换班/代班/请假入口，容易误操作。

本轮只做 A（移动端日列表）+ B（日历结构），C（多班次切换/回到今天/续展确认）与 D（查找与无障碍）留后续。

## 改动一（A）：窄屏切换为「按日纵向列表」

**触发方式**：`RosterCalendar` 内维护 `isMobile = window.innerWidth < 768`，监听 `resize` 更新（与 AppLayout 判定阈值一致）。`isMobile` 为真时渲染新建的 `RosterDayList`，否则渲染现有 7 列月视图。

**RosterDayList.vue（新建）**
- props：`month`（YYYY-MM）、`items`、`myId`；emit `shift-click`，payload 与 RosterCell 一致（`{ items, shiftDefId, dutyDate, originalEvent? }`），以复用同一 popover 与操作流程。
- 只渲染**当月**日期（`month` 的 1 号至月末），不渲染上月/下月日期——移动端天然不存在跨月误点问题。
- 每天一行：
  - 行头：`日` 数字 + 星期（一…日）+ 今天徽标；周末日期数字标红；今天整行左侧高亮条 / 边框。
  - 行体：该日按 `shift_def_id` 聚合后的各班次块，纵向排列。每块显示：班次名（加粗、左侧色条用 `color`）、时段 `HH:mm-HH:mm`（跨天前缀「次日」）、**全部值班人姓名**（换行显示、不截断，我自己加粗）、角标（冲突/请假/换班/顶班/代班，取优先级最高者）。
  - 无任何班次：行体显示淡字「无排班」。
- 点击任一班次块 → emit `shift-click`（`originalEvent` 传 MouseEvent，供 popover 定位）。

**抽公共逻辑 `web/src/utils/roster.ts`（新建）**

```ts
import type { RosterItem } from '@/api/types'

/** 按 shift_def_id 聚合，并按 start_time 排序 */
export function groupByShiftDef(items: RosterItem[]): RosterItem[][] {
  const map = new Map<number, RosterItem[]>()
  for (const it of items) {
    if (!map.has(it.shift_def_id)) map.set(it.shift_def_id, [])
    map.get(it.shift_def_id)!.push(it)
  }
  return Array.from(map.values()).sort((a, b) => a[0].start_time.localeCompare(b[0].start_time))
}

/** 组内是否含我 */
export function groupHasMe(group: RosterItem[], myId: number): boolean {
  return group.some((p) => p.actual_person_id === myId)
}

/** 状态角标：冲突 > 请假 > 换班 > 顶班 > 代班 */
export function cornerMark(group: RosterItem[]): string {
  if (group.some((p) => p.status === 'conflict')) return '⚠'
  if (group.some((p) => p.status === 'leave_pending')) return '假'
  if (group.some((p) => p.mark === 'swap')) return '↔'
  if (group.some((p) => p.mark === 'cover')) return '↑'
  if (group.some((p) => p.mark === 'substitute')) return '→'
  return ''
}
```

`RosterCell.vue` 删除自身的 `groups`/`hasMe`/`cornerMark` 实现，改用上述工具（行为不变，纯提取，降低回归风险）。

## 改动二（B）：动态周数 + 跨月不可交互

**动态周数**（`RosterCalendar.vue`）

```ts
const weeks = computed(() => {
  const start = monthStart.value.startOf('week')
  const end = monthStart.value.endOf('month').endOf('week')
  const days = end.diff(start, 'day') + 1
  const n = Math.ceil(days / 7)
  return Array.from({ length: n }, (_, wi) =>
    Array.from({ length: 7 }, (_, di) => start.add(wi * 7 + di, 'day')),
  )
})
```

与 `RosterView.load()` 的加载窗口（`first.startOf('week')` ~ `endOf('month').endOf('week')`）完全一致，保证渲染范围内每个格子都有数据来源。

**跨月 chip 不可点**（`RosterCell.vue`）

`onChipClick` 开头：若 `isOutside.value` 为真则直接 `return`（不 emit）。同时给跨月 cell 的 chip 加 `title="非本月"` 与 `pointer-events: none` 的类，使其点击无响应、光标为默认。

## 非目标

- C：popover 内切换当天其他班次、「本月」→「回到今天」并滚动定位、续展二次确认与结果摘要。
- D：「只看我的班」、跳转指定日期、键盘无障碍。
- 跨月格子的视觉表现（仅禁用交互，保持现有淡化）。

## 影响面

- 新建：`web/src/components/RosterDayList.vue`、`web/src/utils/roster.ts`。
- 修改：`web/src/components/RosterCalendar.vue`（周数 + 移动端切换）、`web/src/components/RosterCell.vue`（改用公共工具 + 跨月禁点）。
- 后端零改动。

## 验收

在 1280 与 390 两个视口实测：

1. 390px：显示按日纵向列表；任一班次块人名完整、无省略号；点班次块正常弹出 popover 并可发起操作。
2. 1280px：仍为 7 列月视图；12 月只渲染 5 周，**不存在整行空白**。
3. 跨月日期（如 1 月 1–3 号）淡化显示但点击无任何反应。
4. 桌面月视图的今天高亮、周末标红、我的班加粗、角标行为与改动前一致（回归）。
