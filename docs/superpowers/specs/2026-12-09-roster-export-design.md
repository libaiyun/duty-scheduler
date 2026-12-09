# 排班日历：值班表导出 · 设计规格

- 日期：2026-12-09
- 状态：已确认
- 上级文档：`2026-11-30-duty-scheduling-system-design.md`、`2026-12-08-roster-calendar-redesign-design.md`
- 范围：后端新增 xlsx 导出接口，前端排班日历工具栏新增导出按钮。不改数据库结构。

## 1. 背景与目标

主任每月需要向上级报送「XX机房值班表」，目前只能在排班日历上人工誊抄。本需求在排班日历提供一键导出，导出样式对齐附件 `2026年11月中波机房值班表.xlsx`。

目标：

1. 排班日历工具栏提供「导出值班表」按钮，导出当前选中月份。
2. 生成单个 xlsx：标题、表头、每日一行、细边框，版式与附件一致。
3. 班次列填当天该班次的**原排班人**（忽略换班/顶班/代班）。
4. 检修班列仅工作日填写「本机房所有主任 + 所有检修班人员」全名单，周末留空。
5. 备注列留空（与附件一致）。

## 2. 非目标

- 不支持任意日期区间导出（仅整月）。
- 不导出请假、换班、冲突等状态标注。
- 不做多机房合并导出、不导出统计汇总。
- 不修改排班数据模型与现有查询接口。

## 3. 方案选择

| 方案 | 说明 | 结论 |
|---|---|---|
| A. 后端 openpyxl 生成 | 新增导出接口，服务端组装 xlsx 流返回 | **采用**：样式还原度高、数据口径统一、便于后续扩展 |
| B. 前端 SheetJS 生成 | 浏览器端拼 xlsx | 不采用：社区版样式能力弱，标题合并/字体/边框难还原，且新增前端大依赖 |
| C. 附件模板填充 | 拷贝附件后填单元格 | 不采用：机房名、月份、天数、班次列均动态，需删改行，反而脆弱 |

## 4. 后端接口

### 4.1 契约

```http
GET /api/v1/roster/export?month=2026-11[&room_id=1]
Authorization: Bearer <access_token>
```

- 注册在现有 `backend/app/api/v1/roster.py`，路径 `/roster/export`。
- 任意已登录用户可调用（`Depends(get_current_person)`）。
- `month` 必填，格式 `YYYY-MM`，非法返回 400 `bad_month`「月份格式应为 YYYY-MM」。
- `room_id` 仅 admin 可指定；其他角色由 `resolve_room` 强制本人机房。
- `resolve_room` 返回 `None` 时（admin 未指定机房）返回 400 `room_required`「需指定机房」。

响应：

- `Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`
- `Content-Disposition: attachment; filename="roster.xlsx"; filename*=UTF-8''<urlencoded 中文文件名>`
- 文件名：`{YYYY}年{M}月{Room.name}值班表.xlsx`，如 `2026年11月中波机房值班表.xlsx`。

### 4.2 数据查询与映射

查询区间为 `month` 首日至月末。

1. **班次列**：取区间内 `DutyShift` 出现的 `shift_def_id` 去重集合，按 `start_time`、`id` 升序。表头文案为 `{shift_name}\n{HH:MM}--{HH:MM}`；结束时间为 `00:00` 时显示 `24:00`（如 `晚班\n16:00--24:00`）。
2. **行**：每天一行。日期列为整数日（1、2…），星期列为 `日/一/二/三/四/五/六`。
3. **班次单元格**：该日该班次全部槽位按 `slot_index` 升序，取原排班人姓名，空格拼接；`original_person_id` 为空时回退 `actual_person_id`；姓名缺失时忽略该槽位。单元格无内容时留空。
4. **检修班列**：`weekday < 5`（周一至周五）时填全名单，否则留空。名单查询 `Person`：`room_id == rid`、`status == active`、`role in (director, maintenance)`；排序为主任在前、其余按 `id` 升序；姓名空格拼接，如 `张建国 陈静`。
5. **备注列**：恒为空。

姓名批量查询：复用 `GET /roster` 的做法，用 `Person.id.in_(...)` 一次取回，避免 N+1。

### 4.3 样式还原

| 元素 | 规格 |
|---|---|
| Sheet 名 | `{M}月`，如 `11月` |
| 标题 | A1:G1 合并，黑体 14 加粗，水平/垂直居中，下边框 thin |
| 表头行 | 第 2 行，等线 12 加粗，居中；班次列表头自动换行；行高 30；四周 thin 边框 |
| 数据行 | 等线 12，居中，四周 thin 边框 |
| 检修班列 | 字号 10（容纳多人姓名），居中 |
| 备注列 | 字号 11，居中 |
| 列宽 | A 5.6、B 6、班次列 14、检修班 22、备注 12.5 |
| 冻结窗格 | 无（与附件一致） |

### 4.4 依赖

- `backend/pyproject.toml` 增加 `openpyxl>=3.1`。
- 部署时重建 backend 镜像（Dockerfile `pip install .` 自动安装），无需数据库迁移。

## 5. 前端

### 5.1 API

`web/src/api/endpoints.ts` 新增：

```ts
exportRoster: (month: string, roomId?: number) =>
  http.get<Blob>('/roster/export', {
    params: { month, room_id: roomId },
    responseType: 'blob',
  })
```

文件名从响应头 `Content-Disposition` 的 `filename*=UTF-8''` 解析；解析失败时回退 `值班表-{month}.xlsx`。

### 5.2 排班页

`web/src/views/RosterView.vue` 工具栏右侧新增按钮：

- 文案「⬇ 导出值班表」，`type="success" plain`，所有登录用户可见。
- 点击后 `exporting = true`，调用导出接口；用 `URL.createObjectURL` 触发下载并释放；`finally` 复位。
- 导出期间按钮 loading，且不受换班配对模式影响。
- 失败不重复弹提示（axios 拦截器已统一提示）。

## 6. 错误处理

| 场景 | 行为 |
|---|---|
| 月份格式非法 | 400，前端拦截器提示 |
| admin 未指定机房 | 400「需指定机房」 |
| 该月无排班数据 | 仍生成表格：表头仅日期/星期/检修班/备注，班次列取该机房 active 班次定义兜底 |
| 下载失败 | 拦截器提示，按钮复位 |

## 7. 测试与验证

- 新增 `backend/tests/test_roster_export.py`：
  1. 正常返回 200、xlsx MIME、文件名含「值班表」；
  2. 标题为「{年}年{M}月{机房名}值班表」；
  3. 表头含「日期/星期/检修班/备注」及班次列；
  4. 每行星期与日期匹配；
  5. 检修班仅工作日有值，周末为空；
  6. 班次单元格取原排班人（构造换班后仍导出原排班人）。
- 本地：`pytest tests/test_roster_export.py`；`cd web && npm run build`。
- 部署后：线上点「导出值班表」，核对文件名、标题、检修班列与附件版式。

## 8. 涉及文件

| 文件 | 变更 |
|---|---|
| `backend/pyproject.toml` | 增加 `openpyxl>=3.1` |
| `backend/app/api/v1/roster.py` | 新增 `GET /roster/export` |
| `backend/app/services/roster_export.py`（新建） | xlsx 组装与样式逻辑 |
| `backend/tests/test_roster_export.py`（新建） | 接口测试 |
| `web/src/api/endpoints.ts` | 新增 `exportRoster` |
| `web/src/views/RosterView.vue` | 工具栏按钮、下载逻辑 |
