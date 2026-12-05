# 人员管理重设计 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 人员管理页按"当前机房"作用域工作，登录名默认拼音、初始密码默认 123456、工号自动生成，主任新增人员不再误报"请选择机房"。

**Architecture:** 后端在 `POST /persons` 中补默认值（用户名拼音、密码、工号），并放开 `GET /rooms` 给主任（仅本机房）；前端人员页增加顶部"当前机房"（主任只读、管理员可切），表单去掉机房/工号，留空自动生成。

**Tech Stack:** FastAPI + SQLAlchemy(async) + pypinyin；Vue3 + Element Plus。

**Spec:** `docs/superpowers/specs/2026-12-05-personnel-management-redesign-design.md`

---

## File Structure

- Modify: `backend/pyproject.toml` — 新增 `pypinyin` 依赖
- Create: `backend/app/services/person_username.py` — 拼音登录名生成与查重
- Modify: `backend/app/schemas/person.py` — username/password/employee_no 可选
- Modify: `backend/app/api/v1/persons.py` — 创建默认值与工号自动生成
- Modify: `backend/app/api/v1/org.py` — `GET /rooms` 放开给主任
- Modify: `backend/tests/test_persons.py` — 新增默认值/权限测试
- Modify: `web/src/views/admin/PersonsView.vue` — 当前机房作用域 + 表单精简

---

## Task 1: 新增 pypinyin 依赖

**Files:**
- Modify: `backend/pyproject.toml`

- [ ] **Step 1: 添加依赖**

在 `dependencies` 列表末尾加入：

```toml
  "pypinyin>=0.51",
```

- [ ] **Step 2: 安装并验证可导入**

Run: `python -m pip install "pypinyin>=0.51" && python -c "from pypinyin import lazy_pinyin; print(lazy_pinyin('张三'))"`
Expected: `['zhang', 'san']`

- [ ] **Step 3: Commit**

```bash
git add backend/pyproject.toml
git commit -m "chore(backend): add pypinyin dependency"
```

---

## Task 2: 拼音登录名生成服务

**Files:**
- Create: `backend/app/services/person_username.py`
- Test: `backend/tests/test_persons.py`（追加）

- [ ] **Step 1: 写失败测试**

在 `backend/tests/test_persons.py` 末尾追加：

```python
from app.services.person_username import generate_unique_username


async def test_generate_username_from_pinyin(client, session):
    assert (await generate_unique_username(session, "张三")) == "zhangsan"


async def test_generate_username_dedup(client, session):
    session.add(Person(name="张三", role=Role.operator, username="zhangsan"))
    await session.commit()
    assert (await generate_unique_username(session, "张三")) == "zhangsan2"
```

- [ ] **Step 2: 运行，确认失败**

Run: `cd backend && python -m pytest tests/test_persons.py -k generate_username -v`
Expected: FAIL（`ModuleNotFoundError: app.services.person_username`）

- [ ] **Step 3: 实现服务**

创建 `backend/app/services/person_username.py`：

```python
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Person

try:  # 本地/CI 未安装时回退，不阻塞启动
    from pypinyin import lazy_pinyin
except Exception:  # pragma: no cover
    lazy_pinyin = None


def slugify_name(name: str) -> str:
    raw = "".join(lazy_pinyin(name)) if lazy_pinyin is not None else name
    slug = re.sub(r"[^a-z0-9]", "", raw.lower())
    return slug[:40]


async def generate_unique_username(db: AsyncSession, name: str) -> str:
    base = slugify_name(name) or "user"
    candidate = base
    i = 2
    while (await db.execute(
        select(Person.id).where(Person.username == candidate)
    )).scalars().first():
        candidate = f"{base}{i}"
        i += 1
    return candidate
```

- [ ] **Step 4: 运行，确认通过**

Run: `cd backend && python -m pytest tests/test_persons.py -k generate_username -v`
Expected: PASS（2 passed）

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/person_username.py backend/tests/test_persons.py
git commit -m "feat(persons): pinyin username generation with dedup"
```

---

## Task 3: 创建人员默认值（用户名/密码/工号）

**Files:**
- Modify: `backend/app/schemas/person.py:6-13`
- Modify: `backend/app/api/v1/persons.py:31-50`
- Test: `backend/tests/test_persons.py`（追加）

- [ ] **Step 1: 写失败测试**

在 `backend/tests/test_persons.py` 末尾追加：

```python
async def test_create_person_defaults(client, session):
    r = await _room(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    session.add(d)
    await session.commit()
    resp = await client.post(
        "/api/v1/persons",
        json={"name": "张三", "role": "operator"},
        headers=_auth(d.id, Role.director, r.id),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["username"] == "zhangsan"
    assert body["room_id"] == r.id
    assert body["employee_no"].startswith("EMP")


async def test_create_person_default_password_works(client, session):
    r = await _room(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    session.add(d)
    await session.commit()
    await client.post(
        "/api/v1/persons",
        json={"name": "李四", "role": "operator"},
        headers=_auth(d.id, Role.director, r.id),
    )
    login = await client.post("/api/v1/auth/login", json={"username": "lisi", "password": "123456"})
    assert login.status_code == 200
```

- [ ] **Step 2: 运行，确认失败**

Run: `cd backend && python -m pytest tests/test_persons.py -k "defaults or default_password" -v`
Expected: FAIL（username 为空或 422）

- [ ] **Step 3: 放宽 schema**

将 `backend/app/schemas/person.py` 的 `PersonCreateIn` 改为：

```python
class PersonCreateIn(BaseModel):
    room_id: int | None = None
    name: str = Field(min_length=1, max_length=50)
    employee_no: str | None = None
    role: Role = Role.operator
    phone: str | None = None
    username: str | None = None
    password: str | None = Field(default=None, min_length=6)
```

- [ ] **Step 4: 实现创建默认值**

在 `backend/app/api/v1/persons.py` 顶部导入：

```python
from app.services.person_username import generate_unique_username
```

将 `create_person` 的校验/构造部分改为：

```python
    if body.role == Role.admin:
        raise forbidden("不能创建系统管理员账号")
    if body.room_id is None and body.role != Role.admin:
        raise AppError("room_required", "非管理员必须指定机房", 400)

    username = (body.username or "").strip()
    if username:
        if (await db.execute(select(Person).where(Person.username == username))).scalar_one_or_none():
            raise AppError("duplicate_username", "登录名已存在", 409)
    else:
        username = await generate_unique_username(db, body.name)

    p = Person(
        room_id=body.room_id, name=body.name, employee_no=body.employee_no, role=body.role,
        phone=body.phone, username=username,
        password_hash=hash_password(body.password or "123456"),
    )
    db.add(p)
    await db.flush()
    if not p.employee_no:
        p.employee_no = f"EMP{p.id:04d}"
    await db.commit()
    await db.refresh(p)
    return p
```

（保留其上的 director 强制机房与"不能创建 admin"分支。）

- [ ] **Step 5: 运行，确认通过**

Run: `cd backend && python -m pytest tests/test_persons.py -v`
Expected: PASS（全部）

- [ ] **Step 6: Commit**

```bash
git add backend/app/schemas/person.py backend/app/api/v1/persons.py backend/tests/test_persons.py
git commit -m "feat(persons): default pinyin username, password and employee_no"
```

---

## Task 4: `GET /rooms` 放开给主任（仅本机房）

**Files:**
- Modify: `backend/app/api/v1/org.py:34-37`
- Test: `backend/tests/test_persons.py`（追加）

- [ ] **Step 1: 写失败测试**

在 `backend/tests/test_persons.py` 末尾追加：

```python
async def test_director_list_rooms_only_own(client, session):
    r = await _room(session, "A机房")
    await _room(session, "B机房")
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    session.add(d)
    await session.commit()
    resp = await client.get("/api/v1/rooms", headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1 and rows[0]["id"] == r.id
```

- [ ] **Step 2: 运行，确认失败**

Run: `cd backend && python -m pytest tests/test_persons.py -k list_rooms -v`
Expected: FAIL（403）

- [ ] **Step 3: 调整权限与过滤**

在 `backend/app/api/v1/org.py` 增加：

```python
room_viewer = require_roles(Role.director, Role.admin)
```

将 `list_rooms` 改为：

```python
@router.get("/rooms", response_model=list[RoomOut])
async def list_rooms(db: AsyncSession = Depends(get_session), actor: Person = Depends(room_viewer)):
    stmt = select(Room).order_by(Room.id)
    if actor.role == Role.director:
        stmt = stmt.where(Room.id == actor.room_id)
    return (await db.execute(stmt)).scalars().all()
```

- [ ] **Step 4: 运行，确认通过**

Run: `cd backend && python -m pytest tests/test_persons.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/v1/org.py backend/tests/test_persons.py
git commit -m "feat(org): allow director to list own rooms"
```

---

## Task 5: 前端人员页改造（当前机房 + 表单精简）

**Files:**
- Modify: `web/src/views/admin/PersonsView.vue`

- [ ] **Step 1: 重写 script 的加载与表单逻辑**

替换 `web/src/views/admin/PersonsView.vue` 的 `<script setup>` 为：

```ts
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { PersonOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

interface Room { id: number; station_id: number; name: string; status: string }

const auth = useAuthStore()
const persons = ref<PersonOut[]>([])
const rooms = ref<Room[]>([])
const currentRoomId = ref<number | null>(null)
const dialog = ref(false)
const editing = ref<PersonOut | null>(null)
const saving = ref(false)

const form = ref({
  name: '', phone: '', role: 'operator', username: '', password: '',
})

const isAdmin = computed(() => auth.isAdmin)
const roleLabels: Record<string, string> = {
  admin: '系统管理员', director: '机房主任', operator: '值机员', maintenance: '检修班',
}
const roleOptions = computed(() => {
  const opts = [
    { value: 'operator', label: '值机员' },
    { value: 'maintenance', label: '检修班' },
    { value: 'director', label: '机房主任' },
  ]
  if (editing.value?.role === 'admin') opts.push({ value: 'admin', label: '系统管理员' })
  return opts
})
const isEditingAdmin = computed(() => editing.value?.role === 'admin')

async function loadRooms(): Promise<void> {
  rooms.value = (await api.rooms()).filter((r) => r.status === 'active')
  if (isAdmin.value) {
    if (currentRoomId.value === null || !rooms.value.some((r) => r.id === currentRoomId.value)) {
      currentRoomId.value = rooms.value[0]?.id ?? null
    }
  } else {
    currentRoomId.value = rooms.value[0]?.id ?? auth.user?.roomId ?? null
  }
}

async function load(): Promise<void> {
  await loadRooms()
  persons.value = await api.persons(isAdmin.value ? currentRoomId.value ?? undefined : undefined)
}

function openCreate(): void {
  editing.value = null
  form.value = { name: '', phone: '', role: 'operator', username: '', password: '123456' }
  dialog.value = true
}

function openEdit(p: PersonOut): void {
  editing.value = p
  form.value = { name: p.name, phone: p.phone ?? '', role: p.role, username: p.username ?? '', password: '' }
  dialog.value = true
}

async function submit(): Promise<void> {
  if (saving.value) return
  if (!form.value.name.trim()) { ElMessage.warning('请输入姓名'); return }
  if (form.value.password && form.value.password.length < 6) {
    ElMessage.warning('密码至少 6 位'); return
  }
  saving.value = true
  try {
    if (editing.value) {
      const payload: Record<string, unknown> = {
        name: form.value.name.trim(), phone: form.value.phone || null, role: form.value.role,
      }
      if (form.value.password) payload.password = form.value.password
      await api.updatePerson(editing.value.id, payload)
      ElMessage.success('已保存')
    } else {
      const payload: Record<string, unknown> = {
        name: form.value.name.trim(), phone: form.value.phone || null, role: form.value.role,
        username: form.value.username.trim() || null,
        password: form.value.password || null,
      }
      if (isAdmin.value && currentRoomId.value) payload.room_id = currentRoomId.value
      const created = await api.createPerson(payload)
      ElMessage.success(`已创建，登录名 ${created.username}，初始密码 ${form.value.password || '123456'}`)
    }
    dialog.value = false
    await load()
  } finally {
    saving.value = false
  }
}

async function toggle(p: PersonOut): Promise<void> {
  if (p.status === 'active') { await api.disablePerson(p.id); ElMessage.success('已停用') }
  else { await api.enablePerson(p.id); ElMessage.success('已启用') }
  await load()
}

onMounted(load)
```

- [ ] **Step 2: 重写 template 的页头、表格与弹窗**

替换 `<template>` 为：

```html
<template>
  <div class="page">
    <div class="page-title">
      <h3>人员管理</h3>
      <div class="room-picker">
        <span class="dim">当前机房：</span>
        <el-select v-if="isAdmin" v-model="currentRoomId" size="small" style="width: 160px" @change="load">
          <el-option v-for="r in rooms" :key="r.id" :value="r.id" :label="r.name" />
        </el-select>
        <span v-else>{{ rooms[0]?.name ?? '本机房' }}</span>
        <el-button type="primary" :disabled="!currentRoomId" @click="openCreate">新增人员</el-button>
      </div>
    </div>

    <el-table :data="persons" size="small">
      <el-table-column prop="name" label="姓名" width="100" />
      <el-table-column prop="username" label="登录名" width="130" />
      <el-table-column label="角色" width="110">
        <template #default="{ row }">{{ roleLabels[row.role] ?? row.role }}</template>
      </el-table-column>
      <el-table-column prop="phone" label="电话" width="130" />
      <el-table-column label="状态" width="80">
        <template #default="{ row }">
          <el-tag :type="row.status === 'active' ? 'success' : 'info'" size="small">
            {{ row.status === 'active' ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="150" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
          <el-button v-if="row.role !== 'admin'" link :type="row.status === 'active' ? 'danger' : 'success'" size="small" @click="toggle(row)">
            {{ row.status === 'active' ? '停用' : '启用' }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" :title="editing ? '编辑人员' : '新增人员'" width="520px">
      <el-form label-width="96px">
        <el-form-item label="姓名">
          <el-input v-model="form.name" placeholder="请输入姓名" />
        </el-form-item>
        <el-form-item label="角色">
          <el-select v-model="form.role" style="width: 100%" :disabled="isEditingAdmin">
            <el-option v-for="o in roleOptions" :key="o.value" :value="o.value" :label="o.label" />
          </el-select>
        </el-form-item>
        <el-form-item label="电话">
          <el-input v-model="form.phone" placeholder="选填" />
        </el-form-item>
        <el-form-item v-if="!editing" label="登录名">
          <el-input v-model="form.username" placeholder="留空将自动用姓名拼音" />
        </el-form-item>
        <el-form-item :label="editing ? '重置密码' : '初始密码'">
          <el-input v-model="form.password" type="password" show-password
                    :placeholder="editing ? '留空则不修改' : '默认 123456'" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">
          {{ editing ? '保存' : '创建' }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>
```

- [ ] **Step 3: 追加页头样式**

在 `<style scoped>` 中加入：

```css
.page-title { display: flex; align-items: center; justify-content: space-between; }
.room-picker { display: flex; align-items: center; gap: 8px; }
.dim { color: #909399; font-size: 13px; }
```

- [ ] **Step 4: 构建校验**

Run: `cd web && npm run build`
Expected: `✓ built`，无 TS 报错

- [ ] **Step 5: Commit**

```bash
git add web/src/views/admin/PersonsView.vue
git commit -m "feat(web): personnel page scoped to current room with simplified form"
```

---

## Task 6: 部署与冒烟验证

**Files:** 无代码改动

- [ ] **Step 1: 后端重新构建（安装 pypinyin）并重启**

```bash
cp <changed backend files> /opt/duty-scheduler/backend/...
cd /opt/duty-scheduler/deploy && docker compose build backend && docker compose up -d backend
```

- [ ] **Step 2: 前端发布 webdist**

```bash
tar -czf dist.tar.gz -C web dist
# scp 后解压到 /tmp/webdist_new 并替换 deploy_webdist 卷内容
```

- [ ] **Step 3: E2E 冒烟**

- director 登录 → 新增 `张三`（不填登录名/密码）→ 成功，提示登录名 `zhangsan`、初始密码 `123456`。
- 用 `zhangsan / 123456` 登录成功。
- admin 登录 → 人员页切换"当前机房"→ 新增人员 → 落到所选机房。
- 主任页面不再出现"请选择机房"。

- [ ] **Step 4: 清理测试数据**

```sql
-- 删除冒烟创建的测试人员（按用户名）
DELETE FROM persons WHERE username IN ('zhangsan','lisi');
```

---

## Self-Review

- Spec 4.1 当前机房 → Task 5；4.2 默认值 → Task 3；4.3 拼音 → Task 2；4.4 rooms 权限 → Task 4；4.5 前端 → Task 5；测试 → Task 2/3/4/6。覆盖完整。
- 无 TBD/占位符；函数名 `generate_unique_username` 在各任务中一致。
- 数据模型无变更，无需迁移（与 spec 一致）。
