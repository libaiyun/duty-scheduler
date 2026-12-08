# 排班日历 · 专业测试用例

> 按 **§1 冒烟 · §2 数据 · §3 展示 · §4 交互 · §5 角色 · §6 流程 · §7 边界 · §8 接口 · §9 行业常规** 九个维度组织  
> 每条包含：用例 ID、标题、前置条件、操作步骤、预期结果、风险等级、来源（设计规格章节 / 值班系统常规经验）

---

## §1 冒烟（部署后必跑，5 分钟完成）

| ID | 标题 | 前置 | 步骤 | 预期 | 风险 |
|---|---|---|---|---|---|
| SM-01 | 页面加载无白屏 | 已登录任意排班相关角色 | 进入 `/admin/roster` | 月历渲染，无 loading 卡住、无空白、无控制台红色报错 | 🔴 高 |
| SM-02 | 月历至少显示一个班次 chip | 当月有排班数据 | 查看任意有排班的日期 | 该日期格子内有至少 1 个色块 | 🔴 高 |
| SM-03 | chip 内能看到姓名 | 有排班日期 | 看 chip 文字 | 格式"班次名 姓名 · 姓名"，不只是"班次名" | 🔴 高 |
| SM-04 | 点 chip 弹出 popover |  | 点任意 chip | popover 在附近出现，有班次详情和动作菜单 | 🔴 高 |
| SM-05 | 换班横幅关闭 chip 消失修复生效 |  | 点空白处 / 按 ESC | popover 消失 | 🔴 高 |

---

## §2 数据准确性

### 2.1 后端返回完整性

| ID | 标题 | 步骤 | 预期 | 来源 |
|---|---|---|---|---|
| DA-01 | **person_name 字段每条都有值** | DevTools → Network → `/roster` 响应 | JSON 数组每条 item 都有 `person_name: string`，无 undefined/null/空串 | §9.1 |
| DA-02 | **original_person_name 在代班场景填充** | 过滤 `mark='substitute'` 的 item | `original_person_name` 非 null，值是被代的那个人；非 substitute item 为 null | §3.3 |
| DA-03 | **original_person_name 在顶班场景** | 过滤 `mark='cover'` 的 item | 同上，非空 | 常规经验 |
| DA-04 | **person_name 和 person.full_name 一致** | 手动对照 Person 表 | 无串号、无空值、无拼写差异 | 常规经验 |

### 2.2 聚合正确性

| ID | 标题 | 步骤 | 预期 | 来源 |
|---|---|---|---|---|
| DA-05 | **每班每天只一个 chip** | 任意一天 | 每个 shift_def_id 只渲染一个 chip，不重复 | §3.1 |
| DA-06 | **chip 内人数 = required_count** | /admin/shifts 查班次配置 | chip 内 `·` 分隔的姓名数 == 班次 required_count | §3.1 |
| DA-07 | **同天不同班次不聚合** | 任意一天 | 早班、中班、晚班各自独立 chip，不会合并 | §3.1 |
| DA-08 | **slot_index 顺序** | chip 内姓名排列 | 保持 slot_index 顺序（§15 说保持不变），无 alphabet 重排 | §15 |
| DA-09 | **API row count = chip 内总人数** | Network `/roster` 返回长度 × 每个 chip 的人数 | 前端渲染总数 == 后端返回 DutyShift 总数 | §9.2 |

### 2.3 日期范围

| ID | 标题 | 步骤 | 预期 | 来源 |
|---|---|---|---|---|
| DA-10 | **6 周日历起始正确** | 任意月份 | 起始日 = month.startOf('week') = 该月第一天所在周的周一 | §2.3 |
| DA-11 | **6 周日历终止正确** | 任意月份 | 终止日 = month.endOf('month').endOf('week') = 该月末所在周的周日 | §2.3 |
| DA-12 | **跨月首末格子半透明** | 12 月日历 | 11-30（周一）和 01-01~01-05 半透明，无 chip | §2.3 |
| DA-13 | **API 请求范围 = 网格范围** | Network tab 看 `/roster` 请求参数 | `date_from` = 网格第一天、`date_to` = 网格最后一天 | §2.3 |

---

## §3 展示层

### 3.1 格子内部

| ID | 标题 | 预期 | 来源 |
|---|---|---|---|
| UI-01 | **背景色跟随班次配置** | chip 背景色 = shift.color + 13% 透明度；左边框 3px solid shift.color；文字颜色 = shift.color | §3.2 |
| UI-02 | **班次名 + 姓名同行** | 同一个 chip 里，不换行 | §3.2 |
| UI-03 | **班次名加粗着色** | `<span class="shift-name">` bold，color = shift.color | §3.2 |
| UI-04 | **当前登录人名字加粗** | `<b v-if="actual_person_id === myId">` | §3.2 |
| UI-05 | **代班格不显示"代 XX"后缀** | chip 只显示 actual_person 姓名，original_person 不出现在 chip 内 | §3.3 |
| UI-06 | **请假状态 chip 红色背景** | `status=leave_pending` → background `#fef0f0`；姓名后缀灰字"(请假)" | §3.4 |
| UI-07 | **冲突状态 chip 红色背景 + ⚠ 角标** | `status=conflict` → 红色背景 + 红色 ⚠ 角标 | §3.4 |
| UI-08 | **换班/顶班角标橙色** | `mark=swap/cover` → 橙色 #e6a23c | §3.4 |
| UI-09 | **代班角标灰色弱化** | `mark=substitute` → 灰色 #909399（弱化处理）| §3.4 |
| UI-10 | **角标位置右上** | 绝对定位 top=0 right=3px | §3.4 |

### 3.2 日历网格

| ID | 标题 | 预期 | 来源 |
|---|---|---|---|
| UI-11 | **今天格子蓝色边框加粗** | `.cell.today { border-color: #409eff }` + "今天"角标 | §2.3 |
| UI-12 | **周末日期红字** | 周六/周日日期数字 + 表头"六""日"都是红色 | §2.3 |
| UI-13 | **非本月格子 45% 透明** | `.cell.outside { opacity: 0.45 }` | §2.3 |
| UI-14 | **PC 格子最小 110px** | `min-height: 110px` | §2.3 |
| UI-15 | **移动端格子 64px** | 媒体查询 768px 时 `min-height: 64px` | §2.3 |
| UI-16 | **无排班格子** | 只有日期数字，无 chip，无角标 | 常规经验 |
| UI-17 | **chip hover 上浮** | `.chip:hover { translateY(-1px); box-shadow }` | 常规经验 |

### 3.3 Popover

| ID | 标题 | 预期 | 来源 |
|---|---|---|---|
| UI-18 | **Popover 宽度 300px** | 不被窗口截断，靠近边缘时自动 left 偏移 | §4.1 |
| UI-19 | **Popover 头部班次颜色条** | border-top = shift.color | §4.1 |
| UI-20 | **Popover 日期格式** | dayjs `YYYY-MM-DD ddd` | §4.1 |
| UI-21 | **Popover 值班人列表** | 每个人一行，显示姓名 + (我)标记 + 状态 tag | §4.1 |
| UI-22 | **Popover 代班场景显示原始值班人** | substitute 状态的人显示 `原：XXX` | §3.3 |
| UI-23 | **Popover 跨天班次时间显示** | `end < start` 时末尾加"次日" | §5.1 |

### 3.4 底部图例 & 横幅

| ID | 标题 | 预期 | 来源 |
|---|---|---|---|
| UI-24 | **底部图例** | 角标图例 + "加粗名=我"说明 | 设计 spec 图例说明 |
| UI-25 | **配对横幅颜色** | el-alert type=warning 黄色，持续可见直到配对完成或取消 | §2.2 |
| UI-26 | **横幅文案实时更新** | mine 收集数 / theirs 收集数 / 进度百分比 | §2.2 |

---

## §4 交互

### 4.1 Popover 开闭

| ID | 标题 | 步骤 | 预期 |
|---|---|---|---|
| IN-01 | 点 chip → popover 出现 |  | popover 在鼠标附近，不重叠 chip |
| IN-02 | 点空白关闭 | popover 开 → 点页面空白 | popover 消失 |
| IN-03 | 点另一 chip 替换 | popover 开 → 点另一个 chip | 老 popover 消失，新 popover 出现 |
| IN-04 | ESC 关闭 | popover 开 → 按 ESC | popover 消失；若在配对模式同时 resetPairMode |
| IN-05 | 点击 popover 内部不消失 | 点 popover 里的空白或按钮 | popover 保持 |
| IN-06 | Popover 不会重叠 chip | chip 位置在 popover 下方或旁边 | 无遮挡 |
| IN-07 | Popover 贴近窗口右边界 | 点最右列的 chip | popover 左移不超出窗口 |
| IN-08 | Popover 贴近窗口下边界 | 点最后一行的 chip | popover 上移不超出窗口 |

### 4.2 Popover 权限矩阵

| ID | 标题 | 角色 | chip 归属 | 预期动作菜单 | 来源 |
|---|---|---|---|---|---|
| IN-09 | 自己的班 — 5 动作全 | operator | 有我 | 换班、批量换班、代班、请假、日志 | §4.2 |
| IN-10 | 别人的班 — 3 动作 | operator | 无我 | 换班、批量换班、日志（**无代班、无请假**）| §4.2 |
| IN-11 | director 有排班 — 5 动作 | director | 有我 | 5 动作全（director 是人）| §4.2 |
| IN-12 | director 无排班 — 所有 chip 都是 3 动作 | director 无排班 | 全无我 | 所有 popover 只有 3 动作 | §4.2 |
| IN-13 | 已请假 chip 的动作 | operator | 我的请假中 chip | 换班可点；请假动作逻辑上有意义吗？—— 应拦截 | §12 校验 |
| IN-14 | 已换班 chip 的动作 | operator | mark=swap | 换班动作仍可点吗？—— 后端校验会拦截 | §12 校验 |

### 4.3 单对单换班

| ID | 标题 | 步骤 | 预期 | 来源 |
|---|---|---|---|---|
| IN-15 | 进入配对模式 | popover → 🔄 发起换班 | A chip 橙色 outline + 脉冲横幅出现，月份按钮禁用 | §5.1 |
| IN-16 | 选 B 完成配对 | 横幅状态下点另一个 chip | SwapConfirmDialog 弹出，显示 A ↔ B | §5.1 |
| IN-17 | A==B 拦截 | 横幅状态下点同一个 chip | `ElMessage.warning('不能选同一个班次')`；配对保持 | §5.1 |
| IN-18 | ESC 取消配对 | 横幅状态按 ESC | 横幅消失、高亮消失、月份恢复 | §5.1 |
| IN-19 | 点横幅取消按钮 | 横幅 → 取消 | 同上 | §2.2 |
| IN-20 | 确认提交 | SwapConfirmDialog → 确认 | toast 成功 → dialog 关 → load() 刷新 → 对应 chip 出现 ↔ 角标 | §5.1 |
| IN-21 | Dialog 取消 | SwapConfirmDialog → 取消 | dialog 关，**配对状态保留**，还能继续选 | 常规经验 |
| IN-22 | 配对中途换 popover | 横幅状态下点 chip 触发 popover | popover 正常出现，但 popover 的 chip 同时也是 B 候选；两者不冲突 | §5.1 |

### 4.4 N:N 批量换班

| ID | 标题 | 步骤 | 预期 | 来源 |
|---|---|---|---|---|
| IN-23 | step1 进入 mine 模式 | popover → 🔄 批量换班 | 横幅"批量换班（步骤1/2）"；mine chip 橙色高亮 | §5.2 |
| IN-24 | step1 选多个 mine | 依次点多个有我 chip | 每个 chip 高亮；横幅"已收集 N 个"实时更新 | §5.2 |
| IN-25 | step1 误选别人 chip | 点无我 chip | `ElMessage.warning('步骤1请选择有你参与的班次')`；chip 不高亮 | §5.2 |
| IN-26 | step1 重复点同一个 chip | 反复点同一个 mine chip | Set 去重，计数不变 | §5.2 |
| IN-27 | step1 空时"完成"禁用 | 收集 0 个 mine | 横幅"完成步骤1"按钮 disabled | §5.2 |
| IN-28 | step1→step2 切换 | 横幅 → "完成步骤1 →" | batchStep 变 theirs；mine chip 保持高亮 | §5.2 |
| IN-29 | step2 误选 mine chip | 点自己 chip | 逻辑：should allow? 规格没说，建议 warning 或允许（允许的话 mine chip 也进 theirs 数组）| 边界 |
| IN-30 | step2 数量齐自动触发 | theirs == mine count | 自动 SwapConfirmDialog，按顺序配对 | §5.2 |
| IN-31 | step2 提前超额 | theirs > mine | 数量 == 时已触发，不会多加 | §5.2 |
| IN-32 | step2 手动提交（如果有按钮）| 还没实现 step2 的"提交"按钮 | 当前代码是自动触发，这个按钮可能不存在 | 边界 |
| IN-33 | step1 选 0 个就取消 | 空 mine → 取消 | 无副作用，干净退出 | §5.2 |
| IN-34 | step2 取消重走 step1 | batchStep=theirs → 想重来 | 当前实现：只能全局取消重来，无 "back to step1" | 边界 |
| IN-35 | 配对顺序影响 | 点 mine 顺序 A,B,C 和 theirs 顺序 X,Y,Z | 第 k 个 mine ↔ 第 k 个 theirs，不能重排 | §5.2 |

### 4.5 代班

| ID | 标题 | 步骤 | 预期 | 来源 |
|---|---|---|---|---|
| IN-36 | 进入代班对话框 | popover → ↗ 找人代班 | SubstituteDialog 弹出，顶部列出待代班次 | §5.3 |
| IN-37 | 代班人列表正确 |  | 同机房 active 人员；**不含请假中、不含已在该班次** | §6 + §12 |
| IN-38 | 代班人过滤请假中 | 有人请假中 | 不在代班列表里 | §12 |
| IN-39 | 代班人过滤已在该班次 | 某班次有 A、B 两人，我选 B 代 A | 列表里不能有 A（已在 slot_index 0）| §12 |
| IN-40 | 代班人不能是自己 |  | 前端过滤，后端 400 兜底 | §12 |
| IN-41 | 批量代班 chips 管理 | 多人班次（required_count ≥ 2） | chips 列出所有 slot，可 ✕ 删除 | §6 |
| IN-42 | 空选代班人提交 | 不选任何代班人 | 提交按钮 disabled | §6 |
| IN-43 | 代班确认后 chip 变化 | 提交成功 | 对应 chip → 代班人 actual_person；角标 → ；popover 里显示原值班人 | §3.3 |

### 4.6 请假

| ID | 标题 | 步骤 | 预期 | 来源 |
|---|---|---|---|---|
| IN-44 | 方式 1：Popover 入口 | popover → 💼 请假 | LeaveDialog 弹出，当前 chip 自动在"已选" chips 里 | §7.1 |
| IN-45 | 方式 2：批量模式 | 工具栏「批量请假」按钮 | **注意**：当前实现是否有此按钮？检查 RosterView template | §7.1 |
| IN-46 | 方式 3：日期范围 Tab | 切 📅 日期范围 → 选起止 → 展开 | 区间内所有我的排班自动加入 chips | §7.1 |
| IN-47 | chips ✕ 删除 | 已选多个 chips → 点某个 ✕ | 从已选移除 | §7.2 |
| IN-48 | chips 跨 Tab 持久化 | 选完班次 Tab → 切到日期范围 Tab 再切回来 | 已选 chips 仍然存在 | §7.2 |
| IN-49 | 请假类型默认值 | 打开 dialog | 默认"病假"（应有合理默认）| §7.2 |
| IN-50 | 请假类型全选项 |  | 病假 / 事假 / 年假 / 婚假 / 产假 / 丧假 / 其他（应与后端一致）| §7.2 |
| IN-51 | 请假备注非必填 | 空备注提交 | 允许（后端 reason nullable）| §7.2 |
| IN-52 | 空 chips 提交 | 选 0 个班次 | 提交按钮 disabled，或点后 ElMessage.warning | §7.2 |
| IN-53 | 请假提交后 chip 变化 | 提交成功 | 红色背景 #fef0f0 + "假"角标；状态 `leave_pending` | §7.2 |
| IN-54 | 请假只允许选自己的班 | 请假 dialog 的班次列表 | 只有我的排班出现，别人的班不出现 | §12 |
| IN-55 | 请假 dialog 关闭后状态 | 关闭 → 重新打开 | 已选 chips 清空（不应残留）| §7.2 |

---

## §5 角色权限

| ID | 标题 | 角色 | 步骤 | 预期 | 来源 |
|---|---|---|---|---|---|
| AC-01 | operator 月历正常显示 | operator | 进 /admin/roster | 看到月历，工具栏无续展/冲突 | R 现有 |
| AC-02 | maintenance 同 operator | maintenance | 同上 | 同上 | R 现有 |
| AC-03 | director 工具栏完整 | director | 同上 | 工具栏有 ↻ 续展 90 天 + ⚠ 冲突 N | §2.1 |
| AC-04 | admin 无权限 | admin | 进 /admin/roster | 路由守卫 403 或跳无权限页 | R 现有 |
| AC-05 | 未登录跳转 | — | 直接访问 /admin/roster | 跳 /login | R 现有 |
| AC-06 | 登出后重新登录权限切换 | operator → director | 登出 director 登录 | 权限即时生效，不需刷新 | R 现有 |
| AC-07 | operator 不能续展 | operator | 续展按钮 | **不出现**，或出现但 disabled + toast | §2.1 |
| AC-08 | 多机房隔离 | 有两个机房 A、B | operator A 登录 → 看日历 | 只显示 A 机房的排班；看不到 B | §12 跨机房隔离 |
| AC-09 | director 跨机房续展 | director 管理 A 和 B | 续展 90 天 | 默认续展当前机房，还是同时续展所有机房？（需确认后端逻辑）| 常规经验 |

---

## §6 完整流程（写操作，需用户同意后跑）

### 6.1 单对单换班全流程

| ID | 标题 | 步骤 | 预期 |
|---|---|---|---|
| FL-01 | 发起换班 → 对方确认 → 生效 | operator A 发起 → operator B 在审批页确认 | A 和 B 的 chip 互换 → 双方 chip 出现 ↔ 角标 |
| FL-02 | 换班后再次换班 | 已生效的换班 | mark=swap 的 chip 不能再发起换班？或后端 409 拦截 |
| FL-03 | 已请假 chip 发起换班 | mark=leave_pending 的 chip | 换班拦截（后端校验 scheduled 状态）|
| FL-04 | 换班取消/拒绝 | 发起后撤回 或 对方拒绝 | swap_request 状态变 cancelled/rejected → chip 恢复原样 |

### 6.2 请假完整生命周期

| ID | 标题 | 步骤 | 预期 |
|---|---|---|---|
| FL-05 | 请假 → 等待顶班 → 主任分配顶班人 → 生效 | operator 请假 → director 分配 | 请假 chip 变成顶班 chip（status=covered, mark=cover），chip 显示顶班人 |
| FL-06 | 请假自己取消 | 请假等待中 | leave_request 状态 cancelled → chip 恢复原样 |
| FL-07 | 请假已过期（班次结束后）| 请假对应的班次已结束 | leave_request 状态自动 closed/expired |
| FL-08 | 请假日历跨月 | 请 12-31 和 01-01 两天 | 跨月请假正常提交，月历切换都能看到红色 chip |

### 6.3 主任续展和冲突

| ID | 标题 | 步骤 | 预期 |
|---|---|---|---|
| FL-09 | 续展 90 天生效 | director → 点续展 90 天 | POST /roster/extend → load() 刷新 → 跳到末月能看到新排班 |
| FL-10 | 冲突格子高亮 | 有 status=conflict 的数据 | 格子红色边框 + ⚠ 角标；工具栏冲突数 |
| FL-11 | 冲突处理 — 保留 | 点 ⚠ 角标 → 处理 popover → [保留] | conflict 状态解除，保留当前数据 |
| FL-12 | 冲突处理 — 按模板重排 | 点 ⚠ 角标 → [按模板重排此日] | 模板覆盖 → load() 刷新 → 冲突消失 |

---

## §7 边界 & 异常

| ID | 标题 | 步骤 | 预期 |
|---|---|---|---|
| EG-01 | 刷新页面清空内存状态 | 配对横幅状态下 F5 | 横幅消失、高亮消失（预期）|
| EG-02 | 换班中间改月份 | 配对横幅状态点月份按钮 | 按钮 disabled，prevent 防止误操作 |
| EG-03 | 批量 step1 空时取消 | mine=0 → 取消 | 干净退出，无副作用 |
| EG-04 | 后端 500 | POST /swap 返回 500 | interceptor 显示错误 toast；配对状态保留可重试 |
| EG-05 | 后端 409 | 目标班次已被占用 | toast 显示后端错误信息（如"目标班次不可用"）|
| EG-06 | 后端 403 | 跨机房操作 | toast "无权限"；后端 resolve_room 拦截 |
| EG-07 | 网络断开 | DevTools Offline → 点 chip | chip 仍可渲染本地数据；提交失败 toast |
| EG-08 | Token 过期 | 在日历页面等 30 分钟 → 点 chip | 请求 401 → 跳 /login |
| EG-09 | 快速连点 popover 动作 | 发起换班 → 快速再点 chip | 不重入 pairMode；第二次点击走 pair 模式路径 |
| EG-10 | 月份无排班 | 跳到某月份完全无排班 | 所有格子只有日期，无 chip，无报错 |
| EG-11 | operator 无排班 | 整个机房没有这个 operator 的排班 | 所有 chip 都不是 mine，从不出现加粗 |
| EG-12 | 跨年月份 | 2025-12 → 2026-01 | date_from/to 跨年无 bug |
| EG-13 | 跨年续展 | 2026-12 续展 90 天 | 跨过 2027-03，无 year 边界 bug |
| EG-14 | 0 点边界 | 换班开始时间 = 结束时间（24 小时班）| `end <= start` 正确处理为跨天 |
| EG-15 | 多机房 + 多班次配置 | 两个机房班次配置不同 | 切换机房（如果有的话）后 chip 颜色/数量正确 |
| EG-16 | 极窄窗口（320px）| 浏览器 320px 宽 | 7 列网格仍正常显示，不 horizontal scroll |

---

## §8 后端接口

| ID | 接口 | 场景 | 预期 | 来源 |
|---|---|---|---|---|
| API-01 | `GET /roster` 新增 person_name | 前端消费 | 每条 item 有 person_name，性能 OK（bulk query，非 N+1）| §9.2 |
| API-02 | `GET /roster` 无 token |  | 401 | R 现有 |
| API-03 | `GET /roster` 跨机房隔离 | room_id 参数 | 只返回指定机房数据 | §12 |
| API-04 | `POST /swap` 单对单 |  | 创建 swap_request + swap_items × 2，状态 pending | §9.3 |
| API-05 | `POST /swap` N:N |  | swap_items × N×2 | §9.3 |
| API-06 | `POST /swap` 两个班 status != scheduled |  | 400 + 错误信息 | §12 |
| API-07 | `POST /swap` 跨班次（shift_def_id 不同）|  | 允许（规格说合法）| §12 |
| API-08 | `POST /swap` 已结束班次 |  | 拦截（shiftEnded==false 校验）| §12 |
| API-09 | `POST /substitute` 代班人 = 自己 |  | 400 "代班人不能是自己" | §12 |
| API-10 | `POST /substitute` 代班人已在该班次 |  | 409 | §12 |
| API-11 | `POST /leave` 班次不属于提交人 |  | 403 | §12 |
| API-12 | `POST /leave` 空 items |  | 400 | §12 |
| API-13 | `POST /roster/extend` director |  | 续展成功，返回新的 coverage 日期范围 | §2.1 |
| API-14 | `POST /roster/extend` operator |  | 403 "无权限" | §12 |

---

## §9 值班系统行业常规测试

这些是我作为资深测试的经验总结——值班系统有几个容易被忽略但用户非常在意的点：

| ID | 标题 | 说明 | 预期 |
|---|---|---|---|
| IND-01 | **换班通知** | 发起换班后，对方是否收到站内通知 / 邮件？ | 有通知（如果系统有通知模块）|
| IND-02 | **代班通知** | 找人代班后，代班人是否收到通知？ | 有通知 |
| IND-03 | **请假通知主任** | 请假提交后，主任是否收到通知？ | 有通知 |
| IND-04 | **排班变更历史** | 换班/代班/请假后，原排班记录是否有变更日志？ | `/admin/audit` 或类似页面可查 |
| IND-05 | **并发换班冲突** | 我和同事同时想换同一个班次（DB 锁场景）| 后提交的失败，提示"目标班次已被占用" |
| IND-06 | **换班审批超时** | 发起换班后对方一直不确认 | 超时自动撤回？还是始终 pending？应有业务规则 |
| IND-07 | **代班人请假时被指定** | A 请假中，被指定为 B 的代班人 | 拦截（代班人非请假中）|
| IND-08 | **代班人当天已有班** | 我当天早班已有班，又被指定代中午班 | 允许（一个人一天可以排多个班）|
| IND-09 | **连续请假** | 周一请假 → 主任分配顶班 → 顶班人周二又请假 | 链性请假应能处理，不无限递归 |
| IND-10 | **换班后续展模板** | 换班生效后，模板续展 90 天，新的周期还会有这个换班吗？ | 不会，换班是单次覆盖，模板只管排班模板 |
| IND-11 | **节假日特殊排班** | 法定节假日排班独立于模板 | 月历显示正确 |
| IND-12 | **跨天班次时间显示** | 00:00-08:00 / 16:00-00:00 | 后者 chip 显示"次日 00:00"|
| IND-13 | **值班日志快捷入口** | chip 里有"值班日志"动作 | 跳到 `/duty-logs` 或弹出写日志 dialog，自动预填班次信息 |
| IND-14 | **我的工作台入口** | 除了月历，有没有"我今天要上什么班"的快速入口？| Dashboard 应有 |
| IND-15 | **排班日历作为小程序主视图** | 小程序端是否同步？| 规格说二期，本期不做但应确认不阻塞后端接口 |

---

## 统计

| 章节 | 条数 |
|---|---|
| §1 冒烟 | 5 |
| §2 数据准确性 | 13 |
| §3 展示层 | 26 |
| §4 交互 | 35 |
| §5 角色权限 | 9 |
| §6 完整流程 | 12 |
| §7 边界异常 | 16 |
| §8 后端接口 | 14 |
| §9 行业常规 | 15 |
| **合计** | **145** |

**P0 冒烟（必跑）**：SM-01~05 + DA-01 + DA-05 + UI-01~04 + UI-11 + IN-01 + IN-09~10 = 约 15 条，10 分钟完成  
**P1 日常回归**：§2 + §3 + §4 + §5 完整 = 约 83 条，45 分钟完成  
**P2 专项**：§6 完整流程 + §7 边界 = 约 28 条，25 分钟（含写操作）  
**P3 行业深度**：§8 接口 + §9 行业 = 约 29 条，15 分钟（需后端配合）
