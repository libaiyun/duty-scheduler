# 排班日历缺陷修复（A+B）设计规格

## 背景

排班日历全流程走查 + 代码审查发现若干缺陷，按严重度分级。本轮打包修复 **A（功能缺陷）+ B（操作反馈与前置）**，明确**排除**请假页班次格补姓名、值班日志接跳转（改为移除该死按钮）、以及 P3 细节打磨（popover 下溢出 / 图例 / 移动端，留后续）。

冲突按钮经讨论定位为「主任处理冲突的入口」，采用**弹窗处理**而非跳转独立页（后端单条 resolve、冲突量少、不离开日历上下文、无需新建页面）。

## 改动一：移除 popover「值班日志」死按钮

`ShiftPopover.vue` 的「值班日志」操作当前只 `ElMessage.info('值班日志入口')`、不跳转，是死入口。按用户决定**移除该按钮**：

- 删除 `actions` 中 `list.push({ kind:'log', ... })`。
- 删除 `RosterView.onPopoverAction` 的 `case 'log'`。
- 别人的班（无本人班次）popover 变为纯信息展示（日期/班次/值班人），无操作按钮；`actions` 为空时不渲染 `.actions` 区。值班日志页仍走主菜单 `/logs` 进入。

## 改动二：冲突按钮 → 冲突处理弹窗

`⚠ 冲突 N` 按钮当前无 click，是死按钮。后端冲突处理接口现成（`GET /roster/conflicts`、`POST /roster/conflicts/{id}/resolve`，仅主任，`keep`/`apply`）。

- 按钮改名 **`⚠ 处理冲突 N`**，`@click` 打开冲突处理弹窗。
- 新建 `web/src/components/ConflictDialog.vue`（与 SubstituteDialog 同模式：`v-model:visible`，emit `close`/`resolved`）：
  - 打开时 `api.rosterConflicts()` 加载冲突列表（不传 roomId，后端 `resolve_room` 默认本人机房）。
  - 每条冲突一行：`日期 + 班次名 + 时段 + 值班人(person_name)`，下方红字 `conflict_reason`。
  - 每条两个操作：**「保留原班」(keep)**、**「按模板重排」(apply)**。
    - keep：`resolveConflict(id,'keep')`，直接处理。
    - apply：二次确认（提示「将按模板重新分配当天人员，可能影响该天其他班次」）后 `resolveConflict(id,'apply')`。
  - 处理成功：从列表移除该条 + `emit('resolved')`；列表空时显示「没有待处理冲突」。
- `RosterView` 集成 `<ConflictDialog v-model:visible @resolved="load">`；`load` 后 `conflictCount` 刷新，归 0 时按钮消失。

## 改动三：导出值班表补成功提示

`exportRoster` 下载成功后 `ElMessage.success('值班表已导出')`（当前静默下载、无任何反馈）。

## 改动四：过去班次前置禁用操作

`ShiftPopover.hasMyActiveSlot` 增加「班次未结束」判断：取 `first` 的 `duty_date + end_time`（`end_time <= start_time` 跨天则 +1 天），早于当前时刻即视为已结束。已结束的班不再显示换班/代班/请假按钮（与后端「已结束」拦截口径前置对齐）。

## 非目标

- 请假页班次格补姓名（用户明确排除）。
- 值班日志接跳转（用户决定移除按钮）。
- popover 防下溢出、图例/文案统一、换班页搭班人、请假页步骤指引、移动端实测（P3，后续批次）。
- 冲突处理独立页（选弹窗）。

## 影响面

- 前端：`RosterView.vue`（冲突弹窗集成、导出提示、移除 log case）、`ShiftPopover.vue`（移除日志按钮、过去班禁用）、新建 `ConflictDialog.vue`。
- 后端零改动（冲突接口现成）。

## 验收

1. 点自己的班 popover 无「值班日志」按钮；别人的班 popover 纯信息、无操作按钮。
2. 主任账号「⚠ 处理冲突 N」点击弹出冲突列表，keep/apply 处理后该条移除、日历刷新、计数减少，归 0 按钮消失。
3. 导出后出现「值班表已导出」toast。
4. 过去的班 popover 不显示换班/代班/请假。
