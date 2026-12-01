# 广播电视台站值班管理系统 · 服务器部署与运维手册

| 项目 | 内容 |
| --- | --- |
| 适用版本 | v0.1.0（后端 21 任务 + Web 12 任务 + 小程序 5 任务 + 部署 4 任务） |
| 部署形态 | 单机 Docker Compose，三容器（nginx / backend / postgres） |
| 访问方式 | Web：`http://<公网IP>/`；小程序：微信 → CloudBase AnyService → 源站 `http://<公网IP>:80` |
| 时区 | 全链路 `Asia/Shanghai` |
| 文档维护 | 部署结构变更时必须同步更新本手册第 3、6、9 章 |

---

## 1. 架构与目录

```
                        ┌──────────────────────────────┐
   浏览器 ──80──▶       │ nginx:1.27-alpine            │
                        │  /        → Vue 静态产物      │
                        │  /api/*   → backend:8000     │
                        └──────────────┬───────────────┘
                                       │ 内部网络 duty
                        ┌──────────────▼───────────────┐
   微信小程序 ──callContainer──▶ CloudBase AnyService ──▶ 同上（源站 IP:80）
                        │ backend: FastAPI + uvicorn   │
                        │  --workers 1（APScheduler）  │
                        └──────────────┬───────────────┘
                                       │
                        ┌──────────────▼───────────────┐
                        │ postgres:16（不对外暴露）     │
                        │ 数据卷 pgdata                │
                        └──────────────────────────────┘
```

仓库关键目录：

```
backend/            # FastAPI 后端（Dockerfile 内含 alembic upgrade head）
web/                # Vue3 Web 前端（构建产物 dist/）
miniapp/            # uni-app 微信小程序（构建产物 dist/build/mp-weixin）
deploy/             # 部署编排：compose / nginx / .env.example / backup.sh / restore.sh
docs/               # 规格、计划、本手册（不纳入 git 跟踪）
```

> 重要约束：**backend 必须单 worker**。排班续展由 APScheduler 进程内定时任务驱动（每日 01:00），多 worker 会重复展开排班。

---

## 2. 部署前准备

### 2.1 服务器

| 项 | 要求 |
| --- | --- |
| 规格 | 2 核 4G 起，系统盘 ≥ 40G |
| 系统 | Ubuntu 22.04 / Debian 12 / TencentOS 均可 |
| 软件 | Docker 24+、Docker Compose v2（`docker compose` 子命令形式） |
| 安全组/防火墙 | 放行 `22`（运维）、`80`（Web 与 AnyService 源站）；**不要**放行 5432、8000 |
| 端口占用 | 80 端口必须空闲（本机若已有其它容器占用 80，先停掉） |

### 2.2 凭证清单（提前准备）

| 凭证 | 用途 | 填写位置 |
| --- | --- | --- |
| `POSTGRES_PASSWORD` | 数据库密码 | `deploy/.env` |
| `JWT_SECRET` | 签发令牌，建议 ≥ 32 字节 | `deploy/.env` |
| 微信小程序 AppID | 小程序构建 | `miniapp/src/manifest.json` 的 `mp-weixin.appid` |
| CloudBase 环境 ID | 小程序访问云托管 | `miniapp/.env.production` 的 `VITE_CLOUDBASE_ENV` |
| 微信 AppSecret | 后端调用微信服务端 API（当前版本可选，留空不影响一期功能） | `deploy/.env` |

---

## 3. 首次部署（约 15 分钟）

### 步骤 1：安装 Docker

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-plugin
sudo systemctl enable --now docker
docker compose version   # 应输出 v2.x
```

### 步骤 2：拉取代码

```bash
sudo mkdir -p /opt && cd /opt
git clone <你的仓库地址> duty-scheduler
cd duty-scheduler
```

### 步骤 3：生成并填写环境变量

```bash
cp deploy/.env.example deploy/.env
# 生成强随机串（复制输出填入 .env）
openssl rand -hex 32
```

`deploy/.env` 逐项说明：

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `POSTGRES_USER` | 是 | 默认 `duty`，保持与卷初始化一致，改动需清空数据卷 |
| `POSTGRES_PASSWORD` | 是 | **必须改**，数据库密码 |
| `POSTGRES_DB` | 是 | 默认 `duty` |
| `JWT_SECRET` | 是 | **必须改**，长度 ≥ 32 字节，否则启动日志出现 `InsecureKeyLengthWarning` |
| `JWT_ACCESS_MINUTES` | 否 | 访问令牌有效期，默认 120 分钟 |
| `JWT_REFRESH_DAYS` | 否 | 刷新令牌有效期，默认 14 天 |
| `SCHEDULER_ENABLED` | 否 | 默认 `true`；只允许 `true` 的单实例 |
| `WX_APPID` / `WX_APPSECRET` | 否 | 一期留空即可 |
| `ANYSERVICE_SERVICE_NAME` | 否 | 默认 `duty-scheduler`，须与 CloudBase AnyService 名称一致 |

> `DATABASE_URL` **不要**写进 `.env`，由 compose 自动注入指向 `postgres:5432`。

### 步骤 4：构建 Web 静态产物

```bash
cd deploy
docker compose --profile build run --rm web-build
```

说明：该步骤在容器内 `npm install && npm run build`，把 `web/dist/` 写入命名卷 `webdist`，nginx 直接挂载该卷。**每次前端代码变更后都要重跑这一步**，否则线上仍是旧页面。

> 服务器内存 < 2G 时容器内构建可能 OOM。可改为「本机构建 + 上传」：
>
> ```bash
> # 本地
> cd web && npm run build
> scp -P <SSH端口> -i <私钥> -r dist root@<服务器IP>:/tmp/duty-web
>
> # 服务器
> docker run --rm -v deploy_webdist:/out -v /tmp/duty-web:/src:ro alpine \
>   sh -c 'rm -rf /out/* && cp -r /src/. /out/ && chmod -R a+rX /out'
> ```
>
> 注意 `chmod -R a+rX` 不可省略：上传的文件若保留 `700` 权限，nginx 的 worker 用户无法遍历目录，表现为所有 `/assets/*` 返回 index.html（页面白屏）。

### 步骤 5：启动服务

```bash
cd /opt/duty-scheduler/deploy
docker compose up -d --build
docker compose ps
```

期望：`postgres`、`backend` 显示 `healthy`，`nginx` 显示 `running`（首次启动 backend 会自动执行 `alembic upgrade head` 建表，约需 20–60 秒）。

### 步骤 6：初始化首个管理员（生产必做）

新库是空的，没有任何账号，需在服务器执行一次（把密码改成强密码）：

```bash
cd /opt/duty-scheduler/deploy
docker compose exec -T backend python - <<'PY'
import asyncio
from sqlalchemy import select
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import Person, Room, Station
from app.models.enums import Role

async def main():
    async with SessionLocal() as db:
        exists = (await db.execute(
            select(Person).where(Person.username == "admin")
        )).scalar_one_or_none()
        if exists:
            print("admin 已存在，跳过")
            return
        station = Station(name="XX广播发射台")
        db.add(station); await db.flush()
        room = Room(station_id=station.id, name="主用机房")
        db.add(room); await db.flush()
        db.add(Person(name="系统管理员", role=Role.admin, username="admin",
                      password_hash=hash_password("ChangeMe123!")))
        await db.commit()
        print("已创建 admin 及默认台站/机房")

asyncio.run(main())
PY
```

> 如需演示数据（含 6 个账号、3 个班次、90 天排班），改用计划文档 Task 2 Step 4 的 `reset_demo` 调用。注意 `reset_demo` 会 **TRUNCATE 全库**，生产环境慎用。

### 步骤 7：验证

```bash
# 1. 后端健康
curl -s http://127.0.0.1/api/v1/health
# 期望 {"status":"ok","service":"duty-scheduler"}

# 2. 前端静态页
curl -sI http://127.0.0.1/ | head -n 1
# 期望 HTTP/1.1 200 OK

# 3. 登录（替换密码）
curl -s -X POST http://127.0.0.1/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"ChangeMe123!"}' | head -c 200

# 4. 容器状态
docker compose ps
```

然后用浏览器访问 `http://<公网IP>/`，登录后进入初始化向导完成：台站/机房 → 班次 → 模板与人员 → 生成排班。

---

## 4. 首次部署验收清单

- [ ] `docker compose ps`：postgres healthy、backend healthy、nginx running
- [ ] `curl http://127.0.0.1/api/v1/health` 返回 `{"status":"ok",...}`
- [ ] 浏览器可打开登录页，admin 能登录并进入首页
- [ ] 仅 80 端口对外（`ss -lntp` 确认 5432/8000 未监听公网）
- [ ] 初始化向导四步走通，排班日历出现班次
- [ ] PC 与手机浏览器布局均可用（侧栏在手机端收起）
- [ ] 小程序真机完成绑定码登录（见第 5 章）
- [ ] `deploy/backups/` 手动执行一次备份成功
- [ ] 用备份在测试库演练一次恢复成功

---

## 5. 小程序与 CloudBase AnyService

### 5.1 小程序侧配置

```bash
# 1) 替换真实 AppID
vi miniapp/src/manifest.json     # "appid": "wx0000000000000000" → 真实值

# 2) 填写 CloudBase 环境 ID
vi miniapp/.env.production
#   VITE_CLOUD_MODE=true
#   VITE_CLOUDBASE_ENV=<环境ID>
#   VITE_ANYSERVICE_NAME=duty-scheduler
#   VITE_API_BASE=/api/v1

# 3) 构建并导入微信开发者工具
cd miniapp && npm install && npm run build:mp-weixin
# 导入目录：miniapp/dist/build/mp-weixin
```

### 5.2 CloudBase 控制台

1. 进入小程序所属 CloudBase 环境 → 开通「云托管 / AnyService」；
2. 新建服务，名称 **`duty-scheduler`**（必须与 `VITE_ANYSERVICE_NAME`、`.env` 的 `ANYSERVICE_SERVICE_NAME` 三处一致）；
3. 源站地址：`http://<服务器公网IP>:80`；
4. 开启路径透传（保留 `/api/v1/**` 原样转发）；
5. 保存后在小程序端重新编译，`wx.cloud.callContainer` 会带 `X-WX-SERVICE: tcbanyservice` 与 `X-AnyService-Name: duty-scheduler` 两个头。

### 5.3 联调验收顺序

1. Web 端用值机员账号登录 → 个人中心 → 生成 6 位绑定码；
2. 小程序输入绑定码 → 自动登录进入首页（首页显示今日班次即说明 `X-WX-OPENID` 已透传）；
3. 小程序填一条值班日志 → Web 端值班日志列表可见；
4. 小程序发起请假 → Web 端主任账号审批并指派顶班；
5. 小程序变更中心确认顶班 → Web 端排班行出现「顶」角标。

> 若小程序首页报「未绑定」，先查 `docker compose logs --tail=50 backend`，确认请求是否到达后端、`X-WX-OPENID` 是否为空。

---

## 6. 日常运维

### 6.1 每日巡检（建议做成脚本，5 分钟）

```bash
cd /opt/duty-scheduler/deploy

docker compose ps                              # 三容器状态
curl -s http://127.0.0.1/api/v1/health         # 后端存活
docker compose logs --tail=100 backend | grep -iE "error|traceback" || echo "无异常堆栈"
ls -lh backups/ | tail -n 3                    # 当日备份
df -h /                                        # 磁盘 < 70%
docker stats --no-stream                       # CPU/内存占用
```

### 6.2 备份

```bash
chmod +x deploy/backup.sh deploy/restore.sh
cd /opt/duty-scheduler/deploy && ./backup.sh
# 输出 backups/duty-YYYYmmdd-HHMMSS.dump（-F c 自定义格式），自动保留 30 天
```

定时任务（每日 03:15）：

```bash
crontab -e
15 3 * * * cd /opt/duty-scheduler/deploy && ./backup.sh >> ./backups/backup.log 2>&1
```

建议额外把 `backups/` 同步到对象存储或另一台机器（一期至少每周手工下载一次）。

### 6.3 恢复（演练过再上线）

```bash
cd /opt/duty-scheduler/deploy

# 1) 停写：避免恢复期间有事务写入
docker compose stop backend

# 2) 恢复（--clean --if-exists 会重建对象）
docker compose exec -T postgres pg_dump -U duty -d duty -F c > backups/before-restore-$(date +%Y%m%d-%H%M%S).dump  # 先保底
./restore.sh backups/duty-YYYYmmdd-HHMMSS.dump

# 3) 复启并验证
docker compose start backend
sleep 5 && curl -s http://127.0.0.1/api/v1/health
```

### 6.4 升级发布

```bash
cd /opt/duty-scheduler

git pull

# 前端有变更才需要（约 2–5 分钟）
cd deploy && docker compose --profile build run --rm web-build

# 后端有变更才需要重建（自动执行迁移）
docker compose up -d --build backend nginx

# 验证
docker compose ps
curl -s http://127.0.0.1/api/v1/health
```

> 数据库迁移只增不减；升级前**必须先备份**。若新迁移失败，后端容器会反复重启，此时 `docker compose logs backend` 可看到 alembic 报错。

### 6.5 回滚

```bash
cd /opt/duty-scheduler
git log --oneline | head            # 找到上一个稳定提交
git checkout <commit>
cd deploy
docker compose --profile build run --rm web-build   # 前端也回滚
docker compose up -d --build backend nginx
```

若迁移已执行且不兼容，用 6.3 的备份恢复。

### 6.6 定时任务

| 任务 | 时间 | 行为 | 验证 |
| --- | --- | --- | --- |
| `daily_extend` | 每日 01:00（Asia/Shanghai） | 为所有启用机房把排班展开到「今天 + 120 天」 | `docker compose logs backend \| grep -i daily_extend`，或次日检查排班日历末尾是否有班次 |

只允许单实例：`backend` 的 Dockerfile 固定 `--workers 1`，不要改成多 worker，也**不要**横向扩多个 backend 容器。

### 6.7 常用命令

| 目的 | 命令 |
| --- | --- |
| 看后端实时日志 | `docker compose logs -f --tail=200 backend` |
| 看 nginx 访问日志 | `docker compose logs -f nginx` |
| 进数据库 | `docker compose exec postgres psql -U duty -d duty` |
| 进后端容器 | `docker compose exec backend sh` |
| 重启单个服务 | `docker compose restart backend` |
| 停止全部 | `docker compose down`（保留数据卷） |
| 彻底清空（危险） | `docker compose down -v`（删除 pgdata，等同删库） |
| 查看卷占用 | `docker system df -v` |
| 清理无用镜像 | `docker image prune -a -f`（谨慎，先确认无回滚需求） |

---

## 7. 故障排查

| 现象 | 可能原因 | 排查命令 | 处理 |
| --- | --- | --- | --- |
| 打开 IP 显示 502/504 | backend 未 healthy 或崩溃 | `docker compose ps`；`docker compose logs --tail=100 backend` | 看堆栈；常见为数据库连不上或迁移失败 |
| 页面白屏但 `curl /` 是 200 | webdist 卷为空（未执行 web-build） | `docker compose exec nginx ls /usr/share/nginx/html` | 重跑 `docker compose --profile build run --rm web-build` |
| 页面白屏，`/assets/*.js` 返回的是 index.html 内容 | 静态目录权限过严（如 `700`），nginx worker 无法遍历 | `docker compose exec nginx ls -ld /usr/share/nginx/html/assets` | `docker run --rm -v deploy_webdist:/out alpine chmod -R a+rX /out` |
| 登录 401 `invalid_credentials` | 账号不存在或密码错 | `docker compose exec postgres psql -U duty -d duty -c "select id,username,role from persons;"` | 用第 3 章步骤 6 建账号；确认没在空库上直接登录 |
| 所有接口 401 且刷新无效 | `JWT_SECRET` 被改，旧令牌失效 | — | 清浏览器 localStorage 重新登录即可 |
| 后端起不来，日志有 `InsecureKeyLengthWarning` 之外无报错 | 隐患，非致命 | — | 换 ≥32 字节 `JWT_SECRET` |
| postgres 反复重启 | 数据卷与 `.env` 的 user/db 不一致 | `docker compose logs postgres` | 恢复原 `.env`，或（允许丢数据时）`down -v` 重建 |
| 磁盘满 | 备份/镜像/日志堆积 | `df -h`；`docker system df` | 清理旧镜像；`backups/` 保留 30 天；`docker compose logs` 配置轮转 |
| 8080/8000 公网可访问 | 端口映射写错 | `ss -lntp` | 只保留 `80:80`，其余用 `expose` |
| 小程序请求 404 | AnyService 未开路径透传 | 小程序调试器 Network | 打开透传，确认路径为 `/api/v1/...` |
| 小程序提示未绑定 | `X-WX-OPENID` 未透传 | `docker compose logs backend` 查请求头 | 确认 AnyService 与后端同源直连，重启 backend 后重试 |
| 排班不再自动续展 | 多 worker 或 scheduler 关闭 | `docker compose logs backend \| grep daily_extend`；核对 `SCHEDULER_ENABLED` | 恢复 `--workers 1` 与 `SCHEDULER_ENABLED=true` |
| 时间显示差 8 小时 | 时区配置被覆盖 | `docker compose exec backend date` | 确认 compose 中 `TZ=Asia/Shanghai` |

日志保留：Compose 默认 json-file 无上限，长期运行前建议在 `deploy/docker-compose.yml` 每个服务加：

```yaml
    logging:
      driver: json-file
      options: { max-size: "20m", max-file: "5" }
```

---

## 8. 安全加固（一期必做）

- [ ] 修改所有默认口令：admin、director、operator*、maintainer（演示种子口令仅用于联调）
- [ ] `JWT_SECRET` ≥ 32 字节随机串，且不入 git
- [ ] `.env` 权限 `chmod 600`，`.gitignore` 已忽略；不要提交任何真实密钥
- [ ] SSH 禁用密码登录，改用密钥；限制来源 IP
- [ ] 安全组只放行 22、80；数据库与后端不出公网
- [ ] 每日备份 + 每周异地副本
- [ ] 一期无 HTTPS：浏览器会提示「不安全」，登录口令在公网明文传输。**上线给真实用户前建议加域名 + Caddy/Nginx 证书**（改 nginx 配置监听 443，AnyService 源站同步改 https）
- [ ] 定期 `docker compose pull && docker compose up -d` 更新基础镜像补丁

后续启用 HTTPS 的最小改动：

```nginx
server {
    listen 443 ssl;
    ssl_certificate     /etc/nginx/certs/fullchain.pem;
    ssl_certificate_key /etc/nginx/certs/privkey.pem;
    # 其余 location 与 80 端口配置一致
}
server { listen 80; return 301 https://$host$request_uri; }
```

并把 compose 中 nginx 的端口改为 `80:80` + `443:443`，挂载证书目录，CloudBase 源站改 `https://<IP>`（自签证书需 AnyService 支持忽略校验，否则请用域名 + 受信证书）。

---

## 9. 附录

### 9.1 目录与卷

| 名称 | 类型 | 说明 |
| --- | --- | --- |
| `deploy/pgdata` 卷 | Docker 命名卷 | 数据库数据，删除即丢库 |
| `webdist` 卷 | Docker 命名卷 | Web 静态产物，由 web-build 写入 |
| `deploy/backups/` | 宿主目录 | 数据库备份，已 gitignore |
| `deploy/.env` | 宿主文件 | 生产配置，已 gitignore，权限 600 |

### 9.2 账号与角色

| 角色 | 权限范围 |
| --- | --- |
| `admin` 管理员 | 人员管理、操作日志、系统管理、初始化向导、审批相关只读以外的系统配置 |
| `director` 机房主任 | 本机房班次配置、排班模板、请假审批、顶班指派、续展排班 |
| `operator` 值机员 | 看班、请假、换班、代班、填日志、看本人考勤 |
| `maintenance` 检修班 | 同值机员基础能力（日志、请假、变更） |

### 9.3 命令速查

```bash
# 状态
docker compose ps
docker compose logs -f --tail=200 backend

# 构建/发布
docker compose --profile build run --rm web-build
docker compose up -d --build

# 备份/恢复
cd deploy && ./backup.sh
cd deploy && docker compose stop backend && ./restore.sh backups/<file>.dump && docker compose start backend

# 数据库
docker compose exec postgres psql -U duty -d duty -c "\dt"
docker compose exec postgres psql -U duty -d duty -c "select count(*) from duty_shifts;"

# 资源
df -h; docker system df; docker stats --no-stream
```

### 9.4 上线前最终检查表（打印签字用）

- [ ] 服务器 2C4G、80 端口空闲、安全组仅 22/80
- [ ] `.env` 已改强密码与 32 字节 JWT_SECRET，权限 600
- [ ] 三容器 healthy，health 接口 ok
- [ ] admin 已建、默认演示账号已改密或删除
- [ ] Web 初始化向导走通，排班日历有班次
- [ ] 小程序 AppID、CloudBase 环境 ID 已填，真机绑定码登录成功
- [ ] 每日 03:15 备份 cron 已生效，`backups/` 有文件
- [ ] 已用备份做过一次恢复演练
- [ ] 巡检脚本/日历提醒已设置
