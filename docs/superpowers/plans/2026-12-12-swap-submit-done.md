# 换班页「提交后闭环」实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 换班申请提交成功后原地进入「已提交」成功态（成功卡 + 明细 + 三出口 + 日历只读），不再立刻跳回排班日历。

**Architecture:** 纯前端改动。`SwapApplyView.vue` 的 `Step` 状态机新增终态 `done`，`onSubmit` 成功与 409 分支都原地切到 `done` 并记录 `submitOutcome`；左面板在 `done` 时渲染成功卡（复用提交时留存的 `mineSorted/theirsSorted/targetName`），右侧 `SwapCalendar` 通过新增 `readonly` prop 置灰禁点。

**Tech Stack:** Vue 3 `<script setup>` + TypeScript + Element Plus + vue-router；构建 `vue-tsc --noEmit && vite build`。

**对应规格：** `docs/superpowers/specs/2026-12-12-swap-submit-done-design.md`

**关于测试：** 本仓库前端没有单测框架（`web/package.json` 仅 `dev/build/preview`，无 vitest/jest）。因此不以"写失败单测"作为步骤，而以 `npm run build`（含 `vue-tsc` 类型检查）+ 浏览器走查作为验证。不新增测试设施（YAGNI、遵循现状）。后端零改动，`pytest tests/test_swap.py` 作为回归护栏。

**提交约定：** 直接提交 `master`；只用 `git add <具体文件>`，**禁止** `git add -A` / `git add .`（工作区有大量无关草稿）。提交信息用中文。

---

## 文件结构

| 文件 | 责任 | 改动 |
| --- | --- | --- |
| `web/src/components/SwapCalendar.vue` | 月历网格，渲染班次 chip | 新增可选 `readonly` prop + 只读样式 |
| `web/src/views/SwapApplyView.vue` | 换班三步流程与提交 | 状态机加 `done`、`onSubmit` 原地化、成功卡模板与样式、三出口、传 `readonly` |

两文件职责单一、边界清晰：`SwapCalendar` 只管展示与只读态，`SwapApplyView` 只管流程与成功卡。无新增文件、无后端改动。

---

### Task 1: SwapCalendar 增加 readonly prop

**Files:**
- Modify: `web/src/components/SwapCalendar.vue`

- [ ] **Step 1: 在 props 中新增 readonly**

把第 7–15 行的 `defineProps` 改为（新增最后一行 `readonly`）：

```ts
const props = defineProps<{
  month: string
  items: RosterItem[]
  myId: number
  mineIds: Set<number>
  theirIds: Set<number>
  /** 只渲染这些班次；null 表示不过滤 */
  scopeIds: Set<number> | null
  /** 只读态：置灰并禁止点选（提交成功后使用） */
  readonly?: boolean
}>()
```

- [ ] **Step 2: 根节点绑定 readonly class**

把模板第 69 行：

```html
  <div class="calendar">
```

改为：

```html
  <div class="calendar" :class="{ readonly: readonly }">
```

（`script setup` 中 prop 可在模板裸用，与现有第 101 行裸用 `myId` 一致。）

- [ ] **Step 3: 追加只读样式**

在 `<style scoped>` 内 `.calendar { ... }` 规则之后（约第 118 行 `}` 之后）新增：

```css
.calendar.readonly { opacity: 0.55; filter: grayscale(0.3); }
.calendar.readonly .chip { pointer-events: none; cursor: default; }
.calendar.readonly .chip:hover { box-shadow: none; }
```

- [ ] **Step 4: 构建验证**

Run: `cd web && npm run build`
Expected: `vue-tsc` 无类型错误，`vite build` 成功（既有的 1.1MB chunk 体积警告属正常，忽略）。

- [ ] **Step 5: Commit**

```bash
git add web/src/components/SwapCalendar.vue
git commit -m "feat: SwapCalendar 支持 readonly 只读态"
```

---

### Task 2: SwapApplyView 状态机 + 成功卡 + 三出口

**Files:**
- Modify: `web/src/views/SwapApplyView.vue`

本任务内聚：script、template、style 一并改完即产出完整可用功能，单独可验收。

- [ ] **Step 1: Step 类型加终态 done**

第 14 行：

```ts
type Step = 'mine' | 'theirs' | 'confirm'
```

改为：

```ts
type Step = 'mine' | 'theirs' | 'confirm' | 'done'
```

- [ ] **Step 2: 新增 submitOutcome ref**

第 49 行 `const submitted = ref(false)` 之后新增一行：

```ts
const submitted = ref(false)
const submitOutcome = ref<'created' | 'duplicate'>('created')
```

- [ ] **Step 3: activeStep 支持 done**

第 123 行：

```ts
const activeStep = computed(() => (step.value === 'mine' ? 0 : step.value === 'theirs' ? 1 : 2))
```

改为：

```ts
const activeStep = computed(() =>
  step.value === 'mine' ? 0 : step.value === 'theirs' ? 1 : step.value === 'confirm' ? 2 : 3,
)
```

- [ ] **Step 4: onSubmit 两分支原地化**

把第 293–304 行的 try/catch 主体：

```ts
  try {
    await api.createSwap(targetId.value, payload)
    submitted.value = true
    ElMessage.success('换班申请已提交，等待对方确认')
    router.replace({ name: 'roster' })
  } catch (e) {
    const err = e as AxiosError<ApiErrorDetail>
    if (err.response?.status === 409 && err.response.data?.detail?.code === 'duplicate_swap') {
      submitted.value = true
      ElMessage.warning('该换班申请已提交，请到变更中心查看')
      router.replace({ name: 'roster' })
    }
```

改为（移除 `ElMessage` 与 `router.replace`，改为记录 outcome 并切到 `done`）：

```ts
  try {
    await api.createSwap(targetId.value, payload)
    submitOutcome.value = 'created'
    submitted.value = true
    step.value = 'done'
  } catch (e) {
    const err = e as AxiosError<ApiErrorDetail>
    if (err.response?.status === 409 && err.response.data?.detail?.code === 'duplicate_swap') {
      submitOutcome.value = 'duplicate'
      submitted.value = true
      step.value = 'done'
    }
```

说明：`ElMessage` 在 `onCalendarSelect`/`goStep` 仍被使用、`ElMessageBox` 在 `onTargetChange` 仍被使用、`router` 在 `goBack` 及下方新增函数仍被使用，**三个 import 都保留**，无需改 import 块。

- [ ] **Step 5: 新增三出口函数**

在 `clearAll()`（第 248–253 行）之后新增：

```ts
function goChanges() {
  router.push({ name: 'changes' })
}
function goRoster() {
  router.push({ name: 'roster' })
}
function startAgain() {
  clearAll()
  submitted.value = false
  submitOutcome.value = 'created'
}
```

（`clearAll` 已置 `mine=[]; theirs=[]; targetId=null; step='mine'`，这里补 reset `submitted` 与 `submitOutcome`。）

- [ ] **Step 6: 确认面板改为 v-else-if，新增 done 成功卡**

把第 398–406 行：

```html
        <!-- ③ 确认 -->
        <template v-else>
          <SwapResultCard
            :mine="mineSorted"
            :theirs="theirsSorted"
            :target-name="targetName"
            :warnings="sameDayWarnings"
          />
        </template>
```

改为（确认分支改 `v-else-if`，紧随其后新增 `v-else` 成功卡）：

```html
        <!-- ③ 确认 -->
        <template v-else-if="step === 'confirm'">
          <SwapResultCard
            :mine="mineSorted"
            :theirs="theirsSorted"
            :target-name="targetName"
            :warnings="sameDayWarnings"
          />
        </template>

        <!-- ④ 已提交成功态 -->
        <template v-else>
          <div class="done-card">
            <div class="done-head">
              <span class="done-check">✓</span>
              <span class="done-title">{{ submitOutcome === 'created' ? '换班申请已提交' : '该换班申请已存在' }}</span>
            </div>
            <div class="done-sub">
              <template v-if="submitOutcome === 'created'">等待 <b>{{ targetName }}</b> 确认，结果会同步到变更中心。</template>
              <template v-else>相同申请此前已提交，可到变更中心查看进度。</template>
            </div>
            <div class="done-status"><span class="dotp"></span>当前状态：待对方确认</div>
            <div class="done-detail">
              <div class="dt">我交出（{{ mineSorted.length }} 班）</div>
              <div><span v-for="m in mineSorted" :key="m.id" class="pill mine">{{ label(m) }}</span></div>
              <div class="dt">我接手（{{ theirsSorted.length }} 班）</div>
              <div><span v-for="t in theirsSorted" :key="t.id" class="pill theirs">{{ label(t) }}</span></div>
            </div>
            <div class="done-acts">
              <el-button type="primary" @click="goChanges">去变更中心查看 / 跟踪</el-button>
              <el-button @click="goRoster">返回排班</el-button>
              <el-button text @click="startAgain">再发起一个换班</el-button>
            </div>
          </div>
        </template>
```

（三个按钮均为 Element Plus 的 `el-button`，闭合标签一致。）

- [ ] **Step 7: 成功态隐藏底部操作条**

第 408 行：

```html
        <div class="panel-foot">
```

改为：

```html
        <div class="panel-foot" v-if="step !== 'done'">
```

（成功卡的三个出口按钮已内含在 `.done-acts`，无需底部操作条。）

- [ ] **Step 8: 面板加 is-done 底色 + 日历传 readonly**

第 346 行：

```html
      <div class="panel">
```

改为：

```html
      <div class="panel" :class="{ 'is-done': step === 'done' }">
```

第 442–451 行的 `<SwapCalendar ...>` 增加一个 prop（其余不变）：

```html
        <SwapCalendar
          v-else
          :month="month"
          :items="items"
          :my-id="myId"
          :mine-ids="mineIds"
          :their-ids="theirIds"
          :scope-ids="scopeIds"
          :readonly="step === 'done'"
          @select="onCalendarSelect"
        />
```

（`scopeIds` 的 `done` 落入现有 `else` 分支 = `mineIds ∪ theirIds`，仍高亮本次涉及班次，无需新增分支。）

- [ ] **Step 9: 追加成功卡与面板只读样式**

在 `<style scoped>` 末尾 `@media (max-width: 1024px)` 块之前（约第 561 行 `.theirs-dot {...}` 之后）新增：

```css
.panel.is-done { background: #f0f9eb; border-color: #e1f3d8; }
.done-card { display: flex; flex-direction: column; gap: 10px; height: 100%; }
.done-head { display: flex; align-items: center; gap: 8px; }
.done-check { width: 24px; height: 24px; border-radius: 50%; background: #67c23a; color: #fff; display: flex; align-items: center; justify-content: center; font-size: 15px; flex: none; }
.done-title { font-size: 15px; font-weight: 700; color: #529b2e; }
.done-sub { font-size: 12px; color: #606266; line-height: 1.6; }
.done-sub b { color: #303133; }
.done-status { font-size: 12px; color: #e6a23c; display: flex; align-items: center; gap: 6px; }
.done-status .dotp { width: 7px; height: 7px; border-radius: 50%; background: #e6a23c; }
.done-detail { background: #fff; border: 1px solid #ebeef5; border-radius: 6px; padding: 10px; font-size: 12px; overflow-y: auto; flex: 1; min-height: 0; }
.done-detail .dt { color: #909399; font-size: 11px; margin: 8px 0 4px; }
.done-detail .dt:first-child { margin-top: 0; }
.pill { display: inline-block; border-radius: 3px; padding: 1px 6px; margin: 0 4px 4px 0; font-size: 12px; line-height: 18px; border: 1px solid; }
.pill.mine { background: #dbeafe; border-color: #93c5fd; color: #1e40af; }
.pill.theirs { background: #dcfce7; border-color: #86efac; color: #166534; }
.done-acts { display: flex; flex-direction: column; gap: 8px; flex: none; }
.done-acts .el-button { margin: 0; width: 100%; }
```

- [ ] **Step 10: 构建验证**

Run: `cd web && npm run build`
Expected: `vue-tsc` 无类型错误，`vite build` 成功。若报 `submitOutcome`/`goChanges` 等未定义，回查 Step 2/5 是否漏加。

- [ ] **Step 11: Commit**

```bash
git add web/src/views/SwapApplyView.vue
git commit -m "feat: 换班提交后原地进入已提交成功态（成功卡+三出口+日历只读）"
```

---

### Task 3: 推送、部署与线上走查

**Files:** 无新增代码（构建产物 + 线上部署 + 验收）。

- [ ] **Step 1: 推送 master**

Run: `git push`
Expected: `master -> master`，推到 `origin`（`git@github.com:libaiyun/duty-scheduler.git`）。

- [ ] **Step 2: 本地构建生产包**

Run: `cd web && npm run build`
Expected: 生成 `web/dist/`。

- [ ] **Step 3: 清空远程旧 dist（必须先做，否则 scp -r 合并旧产物、新旧 hash 并存）**

Run: `ssh -p 11022 root@47.109.201.253 'rm -rf /tmp/dist'`
Expected: 无输出、退出码 0。

- [ ] **Step 4: 上传新 dist**

Run: `scp -P 11022 -r web/dist root@47.109.201.253:/tmp`
Expected: `web/dist` 传到远程 `/tmp/dist`。

- [ ] **Step 5: 覆盖 nginx 静态卷**

Run: `ssh -p 11022 root@47.109.201.253 "docker run --rm -v deploy_webdist:/out -v /tmp/dist:/src:ro alpine sh -c 'rm -rf /out/* && cp -r /src/. /out/ && chmod -R a+rX /out'"`
Expected: 退出码 0。线上 `http://47.109.201.253` 静态资源已更新。（后端无改动，**不需要**重建 backend。）

- [ ] **Step 6: 浏览器走查（自建 QA 数据，不触碰真实用户）**

按第二轮做法用 QA 账号（如 `qa_swap_a`/`qa_swap_b`，密码 `qa123456`）造数据后走查，或直接造一张 pending 换班单驱动流程。逐条核对规格第 6 节验收标准：

1. 选我的 N 班 → 选他的 N 班 → 确认 → 提交：**原地**出现成功卡（不跳回排班），明细（交出/接手班次、对方姓名）与实际选择一致，状态行「待对方确认」。
2. 点「去变更中心查看 / 跟踪」→ 跳到 `/changes`。
3. 点「返回排班」→ 跳到排班日历。
4. 返回换班页再提交一次，点「再发起一个换班」→ 重置回步骤①、已选清空。
5. 成功态下日历置灰、点选无效。
6. 对同一申请重复提交（409）→ 成功卡标题为「该换班申请已存在」。

Expected: 全部符合。走查结束运行 QA 清理（删除造出的 persons/swap_requests/swap_items/duty_shifts），不残留测试数据。

- [ ] **Step 7: 后端回归护栏（可选但建议）**

Run: `cd backend && pytest tests/test_swap.py -q`
Expected: `4 passed`（本次未改后端，作为回归确认）。仓库既有的 `test_persons.py`/`test_shifts.py` 共 8 个历史遗留失败与本次无关，**不要修**。

---

## Self-Review

**Spec coverage（规格第 6 节 → 任务映射）：**
- 验收 1（构建通过）→ Task 1 Step 4 + Task 2 Step 10 ✓
- 验收 2（原地成功卡 + 明细 + 状态）→ Task 2 Step 4/6 ✓
- 验收 3（去变更中心 / 返回排班）→ Task 2 Step 5 `goChanges`/`goRoster` + Step 6 按钮 ✓
- 验收 4（再发起一个）→ Task 2 Step 5 `startAgain` + Step 6 按钮 ✓
- 验收 5（日历置灰禁点）→ Task 1（readonly）+ Task 2 Step 8 传参 ✓
- 验收 6（409 文案「已存在」）→ Task 2 Step 4 `submitOutcome='duplicate'` + Step 6 标题分支 ✓
- 验收 7（后端回归）→ Task 3 Step 7 ✓

**Placeholder 扫描：** 无 TBD/TODO；所有代码步骤均含完整代码块；Step 6 三个按钮均为 `el-button` 闭合标签，已核对。✓

**类型一致性：**
- `submitOutcome: 'created' | 'duplicate'`（Task 2 Step 2 定义）与 Step 4 赋值、Step 6 模板比较一致 ✓
- `Step` 新增 `'done'`（Step 1）与 `activeStep`（Step 3）、`panel-foot v-if`（Step 7）、`SwapCalendar :readonly`（Step 8）一致 ✓
- `goChanges`/`goRoster`/`startAgain`（Step 5 定义）与 Step 6 模板 `@click` 一致 ✓
- `readonly?: boolean`（Task 1 Step 1 定义）与 Task 2 Step 8 `:readonly` 传参一致 ✓
- 路由名 `changes`/`roster` 与 `web/src/router/index.ts` 实际定义一致 ✓
