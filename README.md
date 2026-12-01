# 广播电视台站值班管理系统

面向广播电视台站值班场景的一体化排班与值班管理系统：Web 端负责排班、请假、审批顶班、日志与统计；微信小程序负责一线值班人员的查看与快捷操作；后端提供统一的业务与权限服务。

## 组成

| 模块 | 技术栈 | 目录 |
| --- | --- | --- |
| 后端 | Python 3.11 · FastAPI · SQLAlchemy 2.0 async · Alembic · PostgreSQL 16 | `backend/` |
| Web 前端 | Vue 3.5 · TypeScript · Vite 5 · Element Plus · Pinia | `web/` |
| 微信小程序 | uni-app (Vue 3 + TS) · 微信云托管 callContainer | `miniapp/` |
| 部署编排 | Docker Compose · Nginx · PostgreSQL | `deploy/` |

## 核心能力

- 组织与人员：台站 / 机房 / 人员 / 角色（管理员、机房主任、值机员、检修班）
- 排班：班次定义、周期模板、按规则展开排班、冲突检测与重排、每日自动续展
- 请假：按班次或日期范围发起，主任审批，自动识别待顶班
- 顶班 / 换班 / 代班：候选推荐、确认与拒绝全流程留痕
- 值班日志：班次日志、安全播出天数、安播事故标记
- 考勤统计：月度出勤、请假、顶班、代班汇总
- 消息与审计：站内消息、操作审计日志
- 小程序：绑定码登录、今日班次、日志填写、请假、变更确认

## 本地开发

```bash
# 后端
cd backend
python -m venv .venv && . .venv/Scripts/activate   # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
export DATABASE_URL=postgresql+asyncpg://duty:duty@localhost:5432/duty
uvicorn app.main:app --reload

# Web
cd web
npm install
npm run dev        # http://localhost:5173，/api 代理到 8000

# 小程序
cd miniapp
npm install
npm run dev:mp-weixin
```

演示数据（会清空数据库）：

```bash
cd backend
python - <<'PY'
import asyncio
from app.db.session import SessionLocal
from app.seeds.demo import reset_demo

async def main():
    async with SessionLocal() as db:
        print(await reset_demo(db))
        await db.commit()

asyncio.run(main())
PY
```

更推荐直接调用接口 `POST /api/v1/system/reset-demo`（需管理员令牌），或在空库上按 [部署手册](deploy/README.md) 第 3.6 节创建首个管理员。

## 部署

见 [deploy/README.md](deploy/README.md)：三容器（nginx / backend / postgres），单机 Docker Compose，支持无域名公网 IP 访问与小程序 CloudBase AnyService 接入。

## 文档

- `docs/`：设计规格与分阶段实施计划（后端、Web、小程序、部署）
- `deploy/README.md`：服务器部署与运维手册
