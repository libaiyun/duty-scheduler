# 变更中心换班待确认：展示换班明细

| 项目 | 内容 |
| --- | --- |
| 状态 | 已确认（待写实现计划） |
| 涉及页面 | `/changes`（变更中心 → 待我确认） |
| 涉及文件 | `backend/app/schemas/swap.py`、`backend/app/services/swap.py`、`backend/app/api/v1/swap.py`、`backend/tests/test_swap.py`、`web/src/api/types.ts`、`web/src/views/ChangesView.vue` |
| 文档日期 | 2026-12-12 |
| 前置规格 | `docs/superpowers/specs/2026-12-12-swap-apply-v3-design.md` |

---

## 1. 问题

发起端的换班页已经改到 v3（等量双选 + 结果预览），但决策端是断的。

`web/src/views/ChangesView.vue:153-161` 的待确认换班卡片只有一行：

```html
<span>换班 #{{ s.id }}（发起人 #{{ s.initiator_id }}）</span>
```

对方看到「换班 #12（发起人 #5）」和两个按钮，**不知道要接哪两天、要交出哪两天**，只能盲点确认。这是整条换班链路里唯一一处"用户必须做决定，但拿不到决策依据"的地方。

### 1.1 为什么前端补不出来

`backend/app/schemas/swap.py:14-20` 的 `SwapOut` 只有四个字段：

```python
class SwapOut(BaseModel):
    id: int
    initiator_id: int
    target_id: int
    status: str
```

`SwapRequest`（`entities.py:172-179`）没有到 `SwapItem` 的 relationship，`GET /swaps`（`api/v1/swap.py:25-30`）直接返回 ORM 标量列表。前端拿不到任何班次 id，用 `allShifts`（roster 近 60 天）也无从映射。**必须动后端。**

### 1.2 现有 `shiftLabel` 不能复用

`ChangesView.vue:28-31` 的 `shiftLabel(id)` 依赖 `allShifts`（`api.roster(from, to)`，窗口是今天起 60 天）。换班允许换取未来任意未结束班次，超过 60 天的会退化成 `班次 #123`。因此明细必须由后端直接给出日期与班次名，不能靠前端查表。

---

## 2. 目标与非目标

### 目标

- 待确认的换班卡片直接显示：谁发起、你接手哪几个班次、你交出哪几个班次。
- 明细数据由后端随 `GET /swaps` 一并返回，不增加额外请求。
- 措辞统一用第二人称「你」，因为确认页是给对方做的决策页。
- 所有返回 `SwapOut` 的接口（create / confirm / reject / cancel / director-reject）都带一致的明细，避免前端拿响应直接刷新时列表闪空。

### 非目标

- 不改换班的业务语义与写库逻辑。
- 不做抽屉/弹层（已比较过，待确认事项通常 1-3 条，内联两行足够）。
- 不在本次处理同日双班风险提示（发起端步骤③已有）。
- 不修「我的申请」tab 里的 `换班 #12 · pending`（英文状态值外露）。同属黑话问题，但不是本次断点，另开。
- 不改代班/顶班的待确认卡片。

---

## 3. 后端设计

### 3.1 新增班次摘要 schema

`backend/app/schemas/swap.py` 顶部补 datetime 导入，并新增：

```python
from datetime import date, time

class SwapShiftBrief(BaseModel):
    id: int
    duty_date: date
    shift_name: str
    start_time: time
    end_time: time
    person_id: int | None = None
    person_name: str = ""
```

`person_id` 允许为空是为兼容空缺班次（`DutyShift.original_person_id` 可空）；正常换班场景下必有值。

### 3.2 扩展 SwapOut

```python
class SwapOut(BaseModel):
    id: int
    initiator_id: int
    target_id: int
    status: str
    initiator_shifts: list[SwapShiftBrief] = []
    target_shifts: list[SwapShiftBrief] = []

    model_config = {"from_attributes": True}
```

给默认值 `[]` 是必需的：create / confirm / reject / cancel / director-reject 返回的是裸 ORM 对象，没有这两个属性。没有默认值会导致 `from_attributes` 校验直接 500。

### 3.3 批量加载明细

`backend/app/services/swap.py` 新增：

```python
async def load_briefs(db: AsyncSession, swaps: Sequence[SwapRequest]) -> dict[int, tuple[list[SwapShiftBrief], list[SwapShiftBrief]]]
```

行为：

1. `swaps` 为空直接返回 `{}`。
2. 一次 `IN` 查 `SwapItem.swap_request_id`，得到全部 pair。
3. 收集所有 `initiator_shift_id` / `target_shift_id`，一次 `IN` 查 `DutyShift`。
4. 收集 `original_person_id`，一次 `IN` 查 `Person` 取姓名。
5. 按 `swap_request_id` 组装成 `(initiator_shifts, target_shifts)`，各自按 `(duty_date, start_time)` 升序。
6. 某个 shift 查不到时跳过该条（历史脏数据不阻断整个列表）。

固定三次数据库往返，与换班单数量无关，不产生 N+1。

### 3.4 接口统一填充

`backend/app/api/v1/swap.py` 新增私有辅助：

```python
async def _serialize(db: AsyncSession, sws: list[SwapRequest]) -> list[SwapOut]:
    briefs = await svc.load_briefs(db, sws)
    out: list[SwapOut] = []
    for sw in sws:
        init, tgt = briefs.get(sw.id, ([], []))
        out.append(SwapOut.model_validate(sw).model_copy(
            update={"initiator_shifts": init, "target_shifts": tgt}
        ))
    return out
```

- `list_swaps`：`return await _serialize(db, rows)`
- `create` / `confirm` / `reject` / `cancel` / `director-reject`：`return (await _serialize(db, [sw]))[0]`

单条也走同一函数，不做两套路径。

---

## 4. 前端设计

### 4.1 类型

`web/src/api/types.ts` 新增 `SwapShiftBrief`，并给 `SwapOut` 补两个字段：

```ts
export interface SwapShiftBrief {
  id: number
  duty_date: string
  shift_name: string
  start_time: string
  end_time: string
  person_id: number | null
  person_name: string
}

export interface SwapOut {
  id: number
  initiator_id: number
  target_id: number
  status: string
  initiator_shifts: SwapShiftBrief[]
  target_shifts: SwapShiftBrief[]
}
```

### 4.2 待确认卡片

`ChangesView.vue` 的「换班待确认」卡片改为：

```
朱小平 申请与你互换班次
你将接手  12-14 晚班  12-15 早班
你将交出  12-12 中班  12-13 中班
                              [确认] [拒绝]
```

- 发起人姓名取 `s.initiator_shifts[0]?.person_name`。
- 明细为空（`initiator_shifts` 与 `target_shifts` 都空）时，退回旧文案 `换班 #{{ s.id }}（发起人 #{{ s.initiator_id }}）`，保证脏数据不会渲染成空白卡片。
- 日期标签格式沿用页面已有习惯：`MM-DD 班次名`，与发起端 `SwapResultCard` 一致。
- 「你将接手」用绿色系、「你将交出」用蓝色系，与发起端结果卡片的分色保持一致。

### 4.3 样式

`.row` 现在是 `justify-content: space-between` 单行布局，明细卡片需要改成两栏（信息块 + 按钮组）：

```css
.swap-row { align-items: flex-start; }
.swap-title { font-size: 13px; font-weight: 600; color: #303133; }
.swap-line { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; margin-top: 4px; font-size: 12px; }
.swap-line .k { color: #909399; flex: none; }
.pill { padding: 0 6px; border-radius: 3px; font-size: 11px; line-height: 18px; border: 1px solid #e4e7ed; }
.pill.incoming { background: #dcfce7; border-color: #86efac; color: #166534; }
.pill.outgoing { background: #dbeafe; border-color: #93c5fd; color: #1e40af; }
```

按钮组在窄屏下换行到下一行（`.row` 已有 `flex`，补 `flex-wrap: wrap` 即可）。

---

## 5. 变更清单

| 文件 | 动作 |
| --- | --- |
| `backend/app/schemas/swap.py` | 新增 `SwapShiftBrief`；`SwapOut` 补两字段 |
| `backend/app/services/swap.py` | 新增 `load_briefs` |
| `backend/app/api/v1/swap.py` | 新增 `_serialize`；6 个接口改用它 |
| `backend/tests/test_swap.py` | 新增列表明细用例 |
| `web/src/api/types.ts` | 新增 `SwapShiftBrief`；`SwapOut` 补两字段 |
| `web/src/views/ChangesView.vue` | 待确认换班卡片改版 |

---

## 6. 验收标准

1. 以对方身份打开 `/changes`，「待我确认」里的换班卡片显示三行：谁发起、你将接手、你将交出，不再出现 `#5` 这类人员 ID。
2. 明细日期与班次名正确，顺序按日期升序。
3. `GET /swaps` 一次请求即返回明细，页面不额外发起请求（网络面板可验证）。
4. 后端对 `initiator_shifts` / `target_shifts` 为空的换班单，前端退回旧文案且不报错。
5. `create` / `confirm` 等接口的响应同样带明细（用接口直接验证）。
6. `pytest tests/test_swap.py` 通过，新增用例断言明细字段内容与顺序。
7. `npm run build`（`vue-tsc --noEmit && vite build`）通过。
8. 390px 宽度下卡片不横向溢出，按钮组换行可见。

---

## 7. 风险与已知限制

- `GET /swaps` 会随历史累积变长，明细按批量 IN 查询固定三次往返，暂不需要分页。若后续换班单破千需另做分页，不在本次。
- 明细展示的是**当前**班次状态；若对方在发起后、确认前班次被改动（如请假），卡片仍显示原班次名。确认时后端 `_valid_shift` 会兜底拒绝，前端不额外校验。
- 仍不显示同日双班风险。确认方可能在不知情时接受一个会让自己同日双班的换班。
