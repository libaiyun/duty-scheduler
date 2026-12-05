# 人员管理重设计（按机房作用域）

- 日期：2026-12-05
- 状态：待实现
- 关联模块：人员管理（`/admin/persons`）

## 1. 背景与问题

现状（重构前）：

1. **"请选择机房"是前端 bug**：前端 `PersonsView.vue` 对"需要机房"的角色统一校验 `room_id`，但"台站/机房"选择框只在 `isAdmin` 时渲染。主任（director）创建人员时 `room_id` 永远为空 → 必然弹出"请选择机房"；而后端 `create_person` 其实已对主任自动填充 `actor.room_id`，属于前端多此一举。
2. **管理员跨机房逐个选机房**：admin 创建/编辑人员时需逐个选择"台站+机房"，与"人员管理只针对当前机房"的诉求不符。
3. **录入负担重**：登录名、初始密码、工号均需手工填写。

## 2. 目标

- 人员管理页以"当前机房"为作用域，列表与新增都只作用于该机房。
- 登录名默认按姓名拼音生成（可手动覆盖）。
- 初始密码默认 `123456`（可修改）。
- 工号保留字段但在 UI 隐藏，由后端自动生成。
- 主任创建人员不再出现"请选择机房"。

## 3. 非目标

- 不改动角色权限模型（主任不能创建/提升系统管理员）。
- 不改动停用/启用、未来班次校验、变更机房限制等既有业务规则。
- 不做人员批量导入。
- 不修改密码强度策略（仍为 ≥6 位）。

## 4. 设计

### 4.1 页面作用域与顶部机房选择

- 人员管理页顶部新增"当前机房"区域：
  - **主任（director）**：显示本人机房名称，只读，不可切换。
  - **管理员（admin）**：下拉列出所有启用机房，默认第一个启用机房；切换后列表刷新，新增人员落到所选机房。
- 列表列精简为：姓名、登录名、角色、电话、状态、操作。移除"台站""机房"列（当前机房已在页头体现）。
- 无可用机房时（admin 且系统未配置机房），列表为空并提示"请先在台站机房管理中创建机房"。

### 4.2 后端：`POST /persons` 默认值与校验

请求体字段调整（`app/schemas/person.py`）：

- `username: str | None = None`
- `password: str | None = Field(default=None, min_length=6)`
- `employee_no: str | None = None`
- `room_id` 维持可选。

创建逻辑（`app/api/v1/persons.py::create_person`）：

1. 机房归属：
   - director：强制 `room_id = actor.room_id`（沿用现有逻辑）。
   - admin：使用请求中的 `room_id`（前端传"当前机房"）；缺失则报 `400 room_required`。
2. 登录名：
   - 请求提供且非空：去空格后校验全局唯一（唯一约束已存在）。
   - 请求为空：按姓名拼音生成（见 4.3）。
3. 初始密码：请求为空则使用 `"123456"`，否则按传入值；统一 `hash_password`。
4. 工号：请求为空则在 `flush()` 取得 id 后自动设为 `EMP{id:04d}`（如 `EMP0007`）。
5. 返回 `PersonOut`，其中 `username` 为最终生成的登录名。

编辑逻辑（`PATCH /persons/{id}`）不变；登录名不开放修改；密码留空表示不修改。

### 4.3 登录名拼音生成

- 依赖：`pypinyin`（`lazy_pinyin`）加入 `backend/pyproject.toml` 依赖；容器构建时 `pip install .` 自动安装。
- 算法：
  1. `base = ''.join(lazy_pinyin(name)).lower()`
  2. 移除非 `[a-z0-9]` 字符；若为空则 `base = "user"`；截断至 40 字符。
  3. 全局查重：若 `base` 已存在，依次尝试 `base2`、`base3`… 直到可用。
- 兜底：若 `pypinyin` 导入失败（本地环境未装），退化为 `user{n}` 生成，保证不阻塞运行。
- 说明：多音字可能取默认读音，属可接受范围；用户可在表单中手动覆盖。

### 4.4 后端：`GET /rooms` 权限调整

- 当前 `GET /rooms` 仅 admin 可访问，但主任页面需要显示本机房名称。
- 调整：`GET /rooms` 允许 director + admin 访问；director 仅返回本人机房，admin 返回全部。
- `POST /rooms`、`POST /stations`、`GET /stations` 维持仅 admin。

### 4.5 前端：人员管理页改造

- 数据加载：
  - admin：先 `GET /rooms` 取机房列表，选定当前机房（默认第一个），再以 `room_id` 拉取人员。
  - director：调用 `GET /rooms`（仅返回本人机房）取得机房名称用于页头展示；拉取人员时不传 `room_id`（后端强制本机房）。
- 新增/编辑弹窗字段：姓名、角色、电话、登录名、初始密码。
  - 登录名占位提示："留空将自动用姓名拼音"。
  - 初始密码默认值 `123456`（仅新增态）。
  - 工号输入框移除。
  - 移除"台站/机房"选择项，不再逐人选择机房。
- 提交：
  - admin：payload 携带 `room_id = 当前机房`。
  - director：payload 不携带 `room_id`。
  - 创建成功后提示："登录名 {username}，初始密码 123456"。
- 删除 `PersonsView.vue` 中导致误报的 `needRoom && !room_id` 校验。

## 5. 数据模型

- 无表结构变更；`persons.employee_no` 保留（可空），由后端自动填充。
- 无需 Alembic 迁移。

## 6. 错误处理

- 登录名冲突（手动填写）：`409 duplicate_username`"登录名已存在"。
- 机房缺失（admin 未选择）：`400 room_required`。
- 非主任/管理员访问人员接口：沿用 `require_roles` 的 403。
- 拼音生成失败：回退 `user{n}`，不抛错。

## 7. 测试

后端（扩展 `backend/tests/test_persons.py`）：

- 中文姓名 `张三` → 登录名 `zhangsan`。
- 同名再建 → `zhangsan2`。
- 空密码 → 使用 `123456` 可登录。
- 空工号 → 形如 `EMP0007`。
- director 不传 `room_id` 创建成功，且 `room_id` 为本人机房。

前端/E2E（服务器环境）：

- 主任新增人员不再出现"请选择机房"。
- 管理员切换"当前机房"后新增，人员落到所选机房。
- 列表只显示当前机房人员。

## 8. 发布步骤

1. 后端：更新 `persons.py`、`person.py`、`org.py`、`pyproject.toml`（新增 pypinyin）。
2. 重新构建后端镜像（安装新依赖）并重启。
3. 前端：改造 `PersonsView.vue`、`endpoints.ts`、`types.ts`（如需要），构建并发布 `webdist`。
4. 冒烟验证：主任建人、admin 切机房建人、拼音登录名、默认密码登录。

## 9. 影响面

- `backend/app/api/v1/persons.py`
- `backend/app/schemas/person.py`
- `backend/app/api/v1/org.py`
- `backend/pyproject.toml`
- `web/src/views/admin/PersonsView.vue`
- `web/src/api/endpoints.ts`、`web/src/api/types.ts`：现有 `persons(roomId?)`、`rooms()` 已满足，预计无需改动；如实现中发现签名不符再调整。
