# 换班页「提交后闭环」设计规格

- 日期：2026-12-12
- 状态：已批准（三决策点均按推荐通过）
- 范围：仅前端 `SwapApplyView.vue` + `SwapCalendar.vue`；后端无改动
- 关联：换班页 v3 重构（`2026-12-12-swap-apply-v3-design.md`）之后的体验补全

## 1. 背景与问题

v3 把换班改成「选我的 N 班 + 选他的 N 班 → 确认提交」三步流程。但提交成功后的处理存在断点：

`SwapApplyView.vue` 的 `onSubmit()` 在 `api.createSwap` 成功后执行：

```ts
submitted.value = true
ElMessage.success('换班申请已提交，等待对方确认')
router.replace({ name: 'roster' })   // 立刻跳回排班日历
```

问题：

1. **上下文丢失**：用户被瞬间拽回排班日历，刚提交的「跟谁换、换了哪几班」无从核对。
2. **反馈转瞬即逝**：只有一个约 3 秒消失的 toast，成功状态不可持续查看。
3. **没有下一步出口**：用户不知道去哪跟踪这张单的状态、去哪取消。变更中心（`/changes`）才是承载地，但提交后没有任何引导。
4. 409 重复申请同样 `router.replace` 跳走，问题一致。

## 2. 目标

提交成功后**原地进入「已提交」成功态**，让用户：

- 能立刻核对刚提交的换班明细（我交出哪几班 / 接手哪几班 / 对方是谁）；
- 看得到当前状态（待对方确认）；
- 有明确的下一步出口（去变更中心跟踪 / 返回排班 / 再发起一单）。

## 3. 已批准的设计决策

| 决策点 | 结论 |
| --- | --- |
| 成功态形态 | **原地成功卡**（替换左侧操作面板，不用弹窗） |
| 是否加「再发起一个换班」 | **加**（三出口之一，点击重置回步骤①） |
| 成功态下右侧日历 | **保留只读**（置灰 + 禁止点选，维持空间记忆） |

明确**不在本次范围**：

- 「我的申请」tab / `otherSwaps` 列表把英文状态值（如 `pending`）中文化 —— 属另一处黑话问题，列为后续独立事项。
- 变更中心卡片展示 —— 已在 `2026-12-12-swap-detail-in-changes-design.md` 完成。
- 后端任何改动 —— 本次不需要。

## 4. 详细设计

### 4.1 状态机

`Step` 类型新增终态 `'done'`：

```ts
type Step = 'mine' | 'theirs' | 'confirm' | 'done'
```

新增提交结果标记，用于区分成功卡文案：

```ts
const submitOutcome = ref<'created' | 'duplicate'>('created')
```

- 进入 `'done'` 的唯一途径是 `onSubmit` 成功（含 409 幂等分支）。
- `activeStep`（el-steps 高亮）增加映射：`mine→0 / theirs→1 / confirm→2 / done→3`（done 时三步全部置为完成）。

### 4.2 onSubmit 改造

成功分支与 409 分支都改为**原地进成功态**，移除 `router.replace` 与冗余 toast（反馈统一由成功卡承担）：

```ts
// 成功
submitOutcome.value = 'created'
submitted.value = true
step.value = 'done'

// 409 duplicate_swap
submitOutcome.value = 'duplicate'
submitted.value = true
step.value = 'done'
```

`mine` / `theirs` / `targetId` 保持提交时的值**不清空**（成功卡明细直接复用 `mineSorted` / `theirsSorted` / `targetName`；`loadMonth` 只重置 `items`，不会触碰这三个 ref，故明细稳定）。

### 4.3 成功卡 UI（step === 'done' 时替换左面板）

- 头部：✓ 圆形图标 + 标题
  - `created`：「换班申请已提交」
  - `duplicate`：「该换班申请已存在」
- 副文案：
  - `created`：「等待 **{对方姓名}** 确认，结果会同步到变更中心。」
  - `duplicate`：「相同申请此前已提交，可到变更中心查看进度。」
- 状态行：橙色圆点 + 「当前状态：待对方确认」。
- 明细块：复用现有 `mineSorted` / `theirsSorted` 渲染两组 pill（我交出 N 班 / 我接手 N 班），样式沿用现有 `.mine-tag` / `.theirs-tag` 配色。
- 三个按钮（自上而下）：
  1. **去变更中心查看 / 跟踪**（主按钮）→ `router.push({ name: 'changes' })`
  2. **返回排班**（次按钮）→ `router.push({ name: 'roster' })`
  3. **再发起一个换班**（文字按钮）→ 重置：`mine=[]; theirs=[]; targetId=null; submitted=false; submitOutcome='created'; step='mine'`（复用/扩展 `clearAll`）

### 4.4 日历只读

`SwapCalendar.vue` 新增可选 prop `readonly?: boolean`：

- `true` 时根节点加只读样式类（`opacity` 降低 + 灰度 + `pointer-events: none`），并/或保留现有 `onCalendarSelect` 的 `submitted` 守卫作为双保险。
- `SwapApplyView` 传 `:readonly="step === 'done'"`。
- `scopeIds` 计算：`done` 落入现有 `else` 分支（`mineIds ∪ theirIds`），仍高亮本次涉及的班次，符合预期，无需新增分支。

### 4.5 顶栏与返回

- 顶栏「← 返回排班」、月份切换在成功态保留可用；月份切换不影响成功卡明细（明细来自提交时留存的 `mine`/`theirs` 对象引用）。
- 步骤条在 `done` 显示三步全完成。

## 5. 涉及文件

- `web/src/views/SwapApplyView.vue`（主改：状态机、`onSubmit`、成功卡模板与样式、按钮处理、传 `readonly`）
- `web/src/components/SwapCalendar.vue`（新增 `readonly` prop 及只读样式）

## 6. 验收标准

1. `npm run build`（`vue-tsc --noEmit && vite build`）通过，无类型错误。
2. 浏览器走查：选我的 N 班 → 选他的 N 班 → 确认 → 提交，**原地**出现成功卡，明细（交出/接手班次、对方姓名）与实际选择一致，状态为「待对方确认」。
3. 点「去变更中心查看 / 跟踪」跳到 `/changes`；点「返回排班」跳到排班日历。
4. 点「再发起一个换班」重置回步骤①，已选清空、可重新走流程。
5. 成功态下日历置灰、点选无效。
6. 重复提交同一申请（409）时进成功态，标题为「该换班申请已存在」。
7. 后端测试 `pytest tests/test_swap.py` 保持通过（本次不改后端，作为回归护栏）。
