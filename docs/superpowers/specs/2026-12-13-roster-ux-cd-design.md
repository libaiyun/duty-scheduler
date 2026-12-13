# 排班日历 C+D：回到今天、续展确认、只看我的班、跳转日期、键盘操作

## 背景

第二轮评估遗留项。C 只做「回到今天」与「续展确认」，**明确不做**气泡内切换当天其他班次。D 做「只看我的班」「跳转日期」「键盘可操作」。

已核实：后端 `POST /roster/extend` 返回 `{"created": <新增班次数>}`，可用于结果摘要。

## 改动一（C）：回到今天

- 工具栏按钮文案由「本月」改为「今天」。
- 点击行为：`month` 置为当月 → `await nextTick()` → 滚动定位到今天：
  - 桌面：`document.querySelector('.cell.today')`
  - 窄屏：`document.querySelector('.day-row.today')`
  - `scrollIntoView({ behavior: 'smooth', block: 'center' })`
- 若已在当月，同样执行滚动（解决「点了没反应」）。

## 改动二（C）：续展 90 天二次确认 + 结果摘要

`extendRoster()`：

1. `ElMessageBox.confirm`：
   - 标题「续展未来 90 天」
   - 正文「将按排班模板生成未来 90 天的班次；已存在的日期会跳过，可能产生冲突需要处理。继续？」
   - 确认按钮「继续续展」，取消即返回。
2. 调 `api.extendRoster()`，取返回的 `created`。
3. `await load()` 刷新日历后提示：
   - `已续展：新增 ${created} 个班次`
   - 若 `conflictCount > 0` 追加 `，当前有 ${conflictCount} 个冲突待处理`（`ElMessage.success`；有冲突时用 `ElMessage.warning`）。

`endpoints.ts` 的 `extendRoster` 补类型：`.then((r) => r.data as { created: number })`。

## 改动三（D）：只看我的班

- 工具栏新增开关：`el-switch` + 文案「只看我的班」（绑定 `onlyMine`）。
- `RosterView` 增加 `visibleItems = computed(() => onlyMine.value ? items.value.filter((i) => i.actual_person_id === myId.value) : items.value)`，传给 `RosterCalendar`。
- `conflictCount` / `conflictDays` 仍基于**全量** `items`，开关不影响冲突按钮。
- 开关仅影响展示，不持久化。

## 改动四（D）：跳转日期 + 短暂高亮

- 工具栏新增 `el-date-picker`（`type="date"`、`value-format="YYYY-MM-DD"`、占位「跳转日期」、宽 140px）。
- 选中日期 `d` 后：
  1. `month.value = d.slice(0, 7)`（跨月时触发 `load`）。
  2. `await nextTick()`；若跨月则等 `load` 完成（用 `await load()` 显式刷新，避免 watch 竞态）。
  3. 滚动到 `[data-date="${d}"]` 并居中。
  4. 高亮 2 秒后清除：
     - 桌面：`highlightedKeys = new Set(items.filter(i => i.duty_date === d).map(i => `${d}-${i.shift_def_id}`))`（复用 RosterCell 已有脉冲动画）。
     - 窄屏：`RosterDayList` 新增 prop `highlightDate?: string`，行匹配时加 `flash` 类（同款脉冲动画）。

滚动定位抽为 `scrollToDate(dateStr: string)`：`document.querySelector(`[data-date="${dateStr}"]`)?.scrollIntoView(...)`。

## 改动五（D）：键盘可操作

- `RosterCell` 的 chip：`role="button"`、`:tabindex="isOutside ? -1 : 0"`、`@keydown.enter.prevent` 与 `@keydown.space.prevent` 触发 `onChipClick(group, $event)`。
- `RosterDayList` 的 block：同样 `role="button" tabindex="0"` + Enter/空格触发。
- 焦点样式：`.chip:focus-visible` / `.block:focus-visible` 加 2px 蓝色描边。
- 定位兼容：`RosterView.onShiftClick` 改为优先用触发元素 `rect` 计算气泡位置：
  ```ts
  const t = ev.currentTarget as HTMLElement | null
  const r = t?.getBoundingClientRect()
  const anchorX = r ? r.left : ev.clientX
  const anchorY = r ? r.bottom : ev.clientY
  ```
  键盘触发无有效坐标时也能正常弹出（鼠标行为变为「在班次块下方弹出」，可接受）。

## 影响面

- 修改：`RosterView.vue`（工具栏、滚动、续展确认、onlyMine、跳转、高亮、定位）、`RosterCell.vue`（data-date、键盘、焦点样式）、`RosterDayList.vue`（data-date、highlightDate、键盘、焦点样式）、`RosterCalendar.vue`（透传 highlightDate）、`api/endpoints.ts`（extend 返回类型）。
- 后端零改动。

## 验收

1280 与 390 双视口：

1. 点「今天」能切到当月并滚动到今天（含已在当月时）。
2. 点「续展 90 天」弹确认框；确认后提示「已续展：新增 N 个班次」，有冲突时追加冲突数。
3. 打开「只看我的班」后只剩我的班次；关闭恢复；冲突计数不变。
4. 选一个跨月日期，日历切到该月并滚动定位、目标日高亮约 2 秒。
5. 用 Tab 聚焦班次块、Enter 打开气泡；气泡位置正常不溢出。
