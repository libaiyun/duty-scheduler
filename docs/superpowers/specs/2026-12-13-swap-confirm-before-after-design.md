# 换班确认页「班表前后对比」设计规格

- 日期：2026-12-13
- 状态：已批准（范围=仅涉及日期、对象=只看「我」）
- 范围：仅前端 `SwapResultCard.vue` + `SwapApplyView.vue`（传参）；后端零改动
- 关联：换班页 v3、提交后闭环之后的确认页体验补全（评估候选 B）

## 1. 背景与问题

`SwapResultCard.vue`（步骤③确认卡）目前只有：
- 「你交出」「{对方} 交出」两组 chips；
- 一句流水式「换完之后：你上 X、{对方} 上 Y」。

问题：没有按日期呈现换班前后"我的班表"的净变化——哪些班被换出、哪些新换入、哪些保留不动，用户需自行心算；同日双班也只在文字警告里出现，不直观。

## 2. 目标

确认卡新增**按日期的「换前 → 换后」对照表**，让用户一眼看到本次交换对自己班表的净效果，保留班与同日双班自然暴露。

## 3. 已批准的决策

| 决策点 | 结论 |
| --- | --- |
| 对照范围 | **仅本次涉及的日期**（交出 ∪ 接手 的 `duty_date`，含这些天内保留的班） |
| 对照对象 | **只看「我」**（对方由「对方交出」+ 对称关系推断） |

## 4. 详细设计

### 4.1 数据口径

`SwapResultCard` 新增 props：`items: RosterItem[]`（当前月全部 roster）、`myId: number`。现有 `mine/theirs/targetName/warnings` 保留。

- 涉及日期集 `dates` = `mine ∪ theirs` 的 `duty_date`，升序。
- 「我的班」按 `original_person_id === myId` 判定（与步骤①可选逻辑、后端交换逻辑一致）。
- 换前某天 `beforeOn(d)` = `items` 中 `original_person_id===myId && duty_date===d`，按 `start_time` 排序。
- 换出 = `mine` 中该天的班（在换前侧以红色删除线标注）。
- 换后某天 = 保留班 + 新接手班：
  - 保留 = `beforeOn(d)` 中 `id ∉ mineIds` 的班（灰）。
  - 新接手 = `theirs` 中 `duty_date===d` 的班（绿）。
- 换后该天班数 = 保留 + 新接手；`>1` 时标红「N班!」（同日双班可视化）。

### 4.2 呈现

将现有「换完之后」section 替换为「你的班表变化（换前 → 换后）」对照表：

- 每行一个涉及日期：`日期 | 换前 | 换后` 三列（grid，日期列约 52px，窄面板友好）。
- 换前 cell：该天我的班，被换出的用红删除线、保留的用灰。
- 换后 cell：保留（灰）+ 新接手（绿）；为空显示「—」；班数 >1 标红「N班!」。
- 保留上方「你交出 / {对方} 交出」chips 区、`note`、`warnings` 不变。

### 4.3 传参

`SwapApplyView.vue` 步骤③（`step==='confirm'`）处的 `<SwapResultCard>` 增加 `:items="items"`、`:my-id="myId"`。步骤④成功卡为独立 `done-card`，不受影响。

## 5. 涉及文件

- `web/src/components/SwapResultCard.vue`（新增 props、派生计算、对照表模板与样式）
- `web/src/views/SwapApplyView.vue`（仅 confirm 处传 `:items`、`:my-id`）

## 6. 验收标准

1. `npm run build`（`vue-tsc --noEmit && vite build`）通过。
2. 浏览器走查：选一个我的班 + 一个对方班进确认页，出现按日期的前后对照表；换出班红删除线、新接手绿、保留灰。
3. 构造同日双班（我某天原有 1 班且当天又接手 1 班），换后该天标「2班!」。
4. 范围仅涉及日期，未涉及日期不出现；只显示「我」的变化。
5. 后端 `pytest tests/test_swap.py` 保持 4 passed（回归护栏，本次不改后端）。
