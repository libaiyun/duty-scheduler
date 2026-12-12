# 换班申请页交互重构 v3：去掉配对概念，改为等量双选

| 项目 | 内容 |
| --- | --- |
| 状态 | 已确认（待写实现计划） |
| 涉及页面 | `/swaps/apply`（发起换班） |
| 涉及文件 | `web/src/views/SwapApplyView.vue`、`web/src/components/SwapCalendar.vue`、`backend/app/services/swap.py` |
| 文档日期 | 2026-12-12 |

---

## 1. 背景与核心结论

当前换班页（v2）用「我的班次 ⇄ 对方班次」的**配对行**组织用户输入，并提供自动挂靠与改配下拉。经核查后端确认逻辑，**配对是纯实现细节，对最终结果没有任何影响**，因此不应暴露给用户。

### 1.1 后端证据

`backend/app/services/swap.py:94-100`（对方确认时逐对写回）：

```python
for it in items:
    a = await db.get(DutyShift, it.initiator_shift_id)
    b = await db.get(DutyShift, it.target_shift_id)
    a.actual_person_id, b.actual_person_id = sw.target_id, sw.initiator_id
    a.mark = b.mark = DutyMark.swap
```

整体看：发起方的每条班次都出现在某个 pair 的 `a` 位并统一写为对方；对方的每条班次都出现在某个 pair 的 `b` 位并统一写为我。**只要两边集合确定且各自不重复，任意一一对应写库后的最终状态完全相同**——哪条配哪条只影响 `swap_items` 中间表。

### 1.2 由此得出的两个结论

1. **配对概念对用户无意义**：用户的语言是「我把这两天给他，他把那两天给我」，不存在"配对"这一层。让用户指定映射 = 让用户做无效决策。
2. **"同一天优先"没有业务价值**：它只影响配对行的并排观感。映射不影响结果，该规则随之删除。

真正有业务意义、需要保留的是**结果层面的等量约束与同日冲突检查**（见 4.4、4.5）。

### 1.3 附带发现的后端校验缺口

`backend/app/services/swap.py:38` 只校验了发起方班次不重复：

```python
if not pairs or len({p.initiator_shift_id for p in pairs}) != len(pairs):
```

未校验 `target_shift_id` 唯一，也未断言两侧数量相等。直接构造请求可实现「我给他 2 个班、他只给我 1 个班」（同一条 `b` 被复用两次，写回恰好幂等）。本次一并补上校验（见第 5 节）。

---

## 2. 目标与非目标

### 目标

- 页面不再出现"配对"概念与其交互（配对行、改配下拉、自动挂靠、对方人锁定）。
- 用户只需完成两件事：**选我的 N 个班**、**选他的 N 个班**，且两边数量必须相等。
- 确认步骤以「换班后你上哪几天、他上哪几天」的结果化语言呈现，并对同日双班风险给出提示。
- 提交具备幂等体验：成功后按钮置「已提交」禁用并强制跳转；重复提交（409 `duplicate_swap`）按已提交处理。
- 后端补齐两侧等量与 target 唯一性校验。

### 非目标

- 不改动换班的后端业务语义（仍是双方确认后逐条互换 `actual_person_id`）。
- 不改动审批/变更中心/通知流程。
- 不引入前端测试框架（项目当前无）。
- 不改动从排班页 popover 进入时携带预选的入口契约（`?month=&shift=`）。

---

## 3. 页面结构

```
┌──────────────────────────────────────────────────────────────┐
│ ← 返回排班   发起换班      ① 选我的班次 ② 选对方班次 ③ 确认提交 │  ← 步骤条
│                                    ‹上月  [2026-12]  下月› 本月 │
├──────────────────────┬───────────────────────────────────────┤
│ 左侧操作面板          │ 右侧日历（按步骤过滤渲染）              │
│ （随步骤变化）        │                                       │
└──────────────────────┴───────────────────────────────────────┘
```

左侧面板三种形态：

**步骤①**
- 提示：「点日历上你自己的班次，可多选（再点一次取消）」
- 已选列表：`12-13 中班`（每条带 × 移除）
- 底部：`已选 3 个` ＋「清空」＋「下一步 →」（未选禁用）

**步骤②**
- 对方人选择：下拉 170px，选项按「本月有可换班次的人」优先排序，其余置后
- 数量对照：`他的 2 / 你的 3`，不相等时该行标红并给说明「需与对方互换相同数量的班次」
- 两个列表：
  - `我的（3）`：`12-13 中班` ×
  - `黄宇（2）`：`12-15 晚班` ×
- 底部：「上一步」＋「下一步 →」（数量不等或为空时禁用）

**步骤③**
- 结果卡片（三段）：
  - `你交出`：`12-13 中班`、`12-20 中班`
  - `黄宇交出`：`12-15 晚班`、`12-22 晚班`
  - `换完之后`：`你上 12-15 晚班、12-22 晚班`；`黄宇上 12-13 中班、12-20 中班`
- 会话说明：「提交后需 黄宇 在变更中心确认，确认后生效」
- 风险提示（条件渲染，见 4.5）
- 底部：「上一步」＋「提交换班」

---

## 4. 交互规则

### 4.1 步骤①：选我的班次

- 日历**只渲染**「我的、可换」班次；其他一切不渲染。
- 点击切换选中；再点取消。
- 「全选本月」按当前月份的可换班次一次性选中。
- 空状态：本月无可换班次时，日历区显示「本月你没有可换的班次，试试切换月份或查看下月」。

### 4.2 步骤②：选对方班次

- 初始（未选人）：日历渲染「其他人的可换班次」，点击某人的班次即把该人设为对方并选中该班次（保留 discoverability）。
- 已选人：日历只渲染「该人可换班次」＋「我的已选班次」（后者仅作参照、点击不改变状态）。
- 切换对方人：若已选他的班次，弹二次确认「切换对方人将清空已选的他方班次」，确认后清空。
- 数量约束：`theirs.length === mine.length` 才能进入步骤③；不足时「下一步」禁用并显示「还需再选 N 个」；超出时提示「已超过你的 3 个，请取消多余的」。

### 4.3 日历渲染过滤

`SwapCalendar` 新增 `scopeIds: Set<number> | null`，`null` 表示不过滤。渲染时按 `itemsOf(day)` 结果再取交集；被过滤掉的班次**不渲染占位**（不保留 dim 态）。

| 步骤 | scopeIds |
| --- | --- |
| `mine` | 我的可换班次 id 集合 |
| `theirs`（未选人） | 除我以外所有人的可换班次 id 集合 |
| `theirs`（已选人） | 对方可换班次 id 集合 ∪ 我的已选班次 id 集合 |
| `confirm` | 我的已选 ∪ 他的已选 |

### 4.4 可换判定（沿用现有 `isAvailable`）

`status === 'scheduled'` 且无 `leave_request_id`、无 `coverage_id`、`mark === 'none'`、且班次结束时间未到。与后端 `_valid_shift`（`swap.py:26-31`）保持一致。

### 4.5 同日双班风险提示

仅在步骤③计算，范围限于**已加载月份**的班次（跨月已选班次不做提示，作为已知限制记录）：

- 对我：`{我可以接手的日期} ∩ {我未交出的班次日期}` 非空 → 「你在 M-D 当天将有两个班次」
- 对他：`{他将接手的日期} ∩ {他未交出的班次日期}` 非空 → 「黄宇在 M-D 当天将有两个班次」

提示为红色文字，不阻断提交（后端无此校验，且实际业务可能允许兼班）。

### 4.6 提交

- `pairs` 由前端生成：先按 `duty_date + start_time` 分别排序 `mine` 与 `theirs`，再按下标 `zip` 成 `{initiator_shift_id, target_shift_id}[]`。配对顺序不影响结果，排序只为结果可复现。
- 成功后：`submitted = true`，按钮变「已提交」并禁用，`ElMessage.success('换班申请已提交，等待对方确认')`，`router.replace({ name: 'roster' })`。
- 409 且 `code === 'duplicate_swap'`：视为已提交，`ElMessage.warning('该换班申请已提交，请到变更中心查看')` 并同样跳转。
- 其他错误：保持现状，由 axios 拦截器提示，保留已选内容，按钮恢复可点。

---

## 5. 后端校验补充

`backend/app/services/swap.py` 的 `create_swap`，在计算 `initiator_ids`/`target_ids` 后补充：

```python
if len(target_ids) != len(pairs) or len(initiator_ids) != len(target_ids):
    raise AppError("bad_pairs", "换班班次数量需一致且不可重复", 400)
```

位置：紧随 `target_ids = {...}`（当前第 41 行）之后、`initiator_ids & target_ids` 判重之前。

配套：在 `backend/tests` 中新增一个用例，覆盖「同一 target 班次出现在两条 pair」与「两侧数量不等」两种请求，断言返回 400 且 `code == "bad_pairs"`，并断言数据库中未产生 `swap_requests` 记录。

---

## 6. 需要删除的既有实现

| 位置 | 内容 |
| --- | --- |
| `SwapApplyView.vue` | `interface Pair`、`pairs` 状态、`pairOfMine`、`unmatchedMine`、`matchedMineIds`、`reassign`、`onReassignMine`、`removePair`、`allPaired`、产品层面的 `targetName` 复用逻辑 |
| `SwapApplyView.vue` 模板 | 配对行（`⇄` 结构）、行内 `el-select` 改配、`pending` 占位、`已配对 x / y` 文案 |
| `SwapApplyView.vue` 逻辑 | `onCalendarSelect` 中"挂到第一个未配对班次"的分支、`onTargetChange` 的"切换清空 pairs"确认（改为清空 `theirs`） |
| `SwapCalendar.vue` | `isExpected`（虚线 expected 态）与对应样式；`theirIds` 语义改为"他的已选" |

---

## 7. 状态与派生数据（重构后）

```ts
const step = ref<'mine' | 'theirs' | 'confirm'>('mine')
const mine = ref<RosterItem[]>([])        // 我的已选
const theirs = ref<RosterItem[]>([])      // 他的已选
const targetId = ref<number | null>(null)
const submitted = ref(false)

const availableIds   // 本月可换班次 id
const myAvailIds     // 我的可换
const scopeIds       // 见 4.3
const countMatched   // mine.length > 0 && theirs.length === mine.length
const remainingNeed  // mine.length - theirs.length
```

---

## 8. 验收标准

1. 页面上不出现「⇄」「待配对」「已配对 x / y」「改配下拉」等元素与文案。
2. 步骤①只显示我的可换班次；本月无班次时显示空状态引导。
3. 步骤②未选人时能看到他人可换班次，点击任一条即锁定该人为对方；数量不等时「下一步」禁用且给出差几个的说明。
4. 步骤③展示三段结果（你交出 / 他交出 / 换完之后）与会话说明；构造同日双班时应出现红色提示。
5. 提交成功后按钮显示「已提交」且不可再点，并跳回排班页；重复提交返回 409 时按已提交处理并跳转。
6. 后端对「target 重复」与「两侧数量不等」均返回 400 `bad_pairs`，且不落库。
7. `npm run build`（`vue-tsc --noEmit && vite build`）通过；后端 `pytest` 通过。
8. 1366×700 与 390×760 两个断点下均无横向滚动（沿用 v2 的尺寸修复）。

---

## 9. 风险与已知限制

- **跨月已选班次**的同日冲突检查不覆盖（只检查已加载月份），属已知限制。
- 后端仍不校验"换班后是否同日双班"，前端提示为最佳努力。
- 移除了"对方人锁定"的强约束后，用户可能在步骤②中途切换人；以二次确认 + 清空他方已选来兜底。
