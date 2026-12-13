# 发起代班 A+B 优化：删除手填 ID 入口 + 我发起的代班列表

日期：2026-12-13
状态：已确认（用户拍板：删除发起代班卡、不加引导按钮；取消范围=待确认+已生效）
影响：`web/src/views/ChangesView.vue`（前端单文件；后端零改动）

## 背景
发起代班存在两个入口：排班日历 `SubstituteDialog`（可视化选人，较好）与变更中心「我的申请」里的「发起代班」卡（代班人需**手填人员 ID**，反人类）。且我发起的代班在 UI 上看不见（`otherSubs` 未渲染）、取消不了（`cancelSubstitute` 未接 UI）。

## 改动
**A · 删除变更中心发起代班卡**：移除「我的申请」tab 的「发起代班」`el-card`（含"代班人ID"`el-input-number` 与"查工号填 ID"提示），连带删除仅它使用的 `form` ref、`createSub()`、`myShifts` 及 `load()` 中对 `myShifts` 的计算。发起代班统一走排班日历 `SubstituteDialog`。

**B · 我发起的代班列表 + 可取消**：「我的申请」tab 新增「我发起的代班」卡。
- 数据源 `mySubs = substitutes.filter(s => s.requester_id === myId)`（**精确过滤我是申请人**；后端 `GET /substitutes` 返回本 room 全部单，不能用 `substitute_id !== myId`，会混入他人单）。
- 每行：`{shiftLabel(duty_shift_id)} · 代班人 {personName(substitute_id)}` + 中文状态标签 + 取消按钮。
- 人名 `personName(id)`：新增 `persons` 列表（`api.persons()`）做 id→name 映射，回退"该同事"，不暴露 #ID。
- 中文状态 `SUB_STATUS`：pending→待确认、effective→已生效、rejected→已拒绝、cancelled→已取消。
- 取消 `cancelSub(id)`：调 `api.cancelSubstitute` 后 `load()`；pending 显示「取消」、effective 显示「撤销代班」（后端 cancel 对 effective 会回滚班次），rejected/cancelled 不显示按钮。

## 范围外（后续可选）
- C 代班提交后闭环（成功态 + 去变更中心）。
- D 选人时前置标注代班人该时段是否有空（需后端可用性数据）。

## 验证
1. 变更中心「我的申请」不再有「发起代班」卡，无手填 ID 输入框。
2. 「我发起的代班」卡渲染我作为 requester 的单，显示班次 + 代班人姓名 + 中文状态，无 `#ID`、无英文状态。
3. pending 可「取消」、effective 可「撤销代班」，点击后状态翻转、列表刷新。
4. `cd web && npm run build` 通过；后端零改动无需重建。
