# 设计规格索引

本目录存放各功能的设计规格文档（superpowers / brainstorming 流程产物：先设计、评审后再实现）。
按主题分组，组内按时间排列；文件名一律 `YYYY-MM-DD-<topic>-design.md`。

## 系统总体

- [广播电视台站值班管理系统 · 生产化设计规格](./2026-11-30-duty-scheduling-system-design.md) — 全局领域模型、角色权限、排班/换班/代班/请假/顶班核心规则。

## 换班（Swap）

本轮换班体验优化系列，按实现顺序：

1. [换班交互重做：独立「发起换班」页](./2026-12-12-swap-interaction-redesign-design.md) — 独立换班页的初版设计（v3 前身）。
2. [换班申请页交互重构 v3：去掉配对概念，改为等量双选](./2026-12-12-swap-apply-v3-design.md) — 三步流程、scopeIds 过滤日历、同日双班提示。提交 `e4cbbc5`、`4d70647`。
3. [变更中心换班待确认：展示换班明细](./2026-12-12-swap-detail-in-changes-design.md) — `SwapOut` 补 `initiator/target_shifts` + 前端三行明细。提交 `9a1898c`、`579f6f5`。
4. [换班页「提交后闭环」设计规格](./2026-12-12-swap-submit-done-design.md)（方向 A）— 提交后原地成功卡 + 去变更中心。提交 `32ae4f4`。
5. [换班确认页「班表前后对比」设计规格](./2026-12-13-swap-confirm-before-after-design.md)（方向 B）— 确认页按日期展示换前→换后。提交 `d3c2cc9`。

## 代班（Substitute）

- [发起代班 A+B 优化：删除手填 ID 入口 + 我发起的代班列表](./2026-12-13-substitute-ab-design.md) — 删变更中心手填 ID 卡（A）；新增我发起的代班列表 + 可取消（B）。提交 `60bb129`。

## 排班日历（Roster）

- [排班日历页面 · 重设计规格](./2026-12-08-roster-calendar-redesign-design.md)
- [排班日历：值班表导出 · 设计规格](./2026-12-09-roster-export-design.md)
- [排班日历：顶部发起请假 · 设计规格](./2026-12-09-roster-leave-from-toolbar-design.md)

## 请假（Leave）

- [独立请假页：压缩日历 + 操作栏 · 设计规格](./2026-12-09-leave-apply-page-design.md)
- [请假全流程打通：撤回审批 + 详情页 + 审批工作台 · 设计规格](./2026-12-13-leave-flow-design.md) — 新增「撤回待审批」状态、`leave_events` 时间线、单据详情页、审批台重做、待审批锁班、未读角标与消息直达。

## 人员与模板

- [人员管理重设计（按机房作用域）](./2026-12-05-personnel-management-redesign-design.md)
- [排班模板单页配置重构 · 设计](./2026-12-05-templates-single-page-redesign-design.md)
- [排班模板页 · 紧凑工作台视觉重构设计](./2026-12-05-templates-page-visual-redesign-design.md)

---

## 附：直接实现 / 修复（无独立 spec）

本轮体验优化中，以下改动较小或属 bug 修复，未经完整 spec 流程、直接实现并验收：

| 改动 | 说明 | 提交 |
| --- | --- | --- |
| 我的申请去英文状态 / 去 #ID | 换班/代班/顶班卡片中文状态映射、去除内部 ID 外露 | `de37f2e` |
| 代班 C：提交后原地成功卡 | 复用换班 A 思路到 SubstituteDialog | `96d472b` |
| 代班搭班过滤修复 | 发起代班只选自己原值班班次，不再把搭班人算入 | `be2acf3` |
| popover 找人代班按钮条件对齐 | 显示条件由 actual 改为 original，与后端校验一致 | `4f84a2d` |
| 代班 D：选人前置冲突标注 | 后端可用性接口 + 前端冲突者禁用 | `cb89383` |
