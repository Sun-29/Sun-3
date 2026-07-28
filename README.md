# Shoe ODM Development Collaboration System

轻量级鞋类ODM开发协同系统，服务于约50人的开发中心，主要开发欧美和北美高端女鞋。

## 目标

- 减少客户资料重复整理
- 以内部指令单作为核心信息来源
- 自动产生材料需求、部门任务和开发进度
- 让现场提前看到即将进入的开发款
- 利用AI整理资料、发现风险和总结进度
- 尽量减少员工输入

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端 | Python 3.12, FastAPI, SQLAlchemy 2, Pydantic 2, PostgreSQL, Alembic, Pytest |
| 网页前端 | Vue 3, TypeScript, Vite, Element Plus, Pinia, Vue Router, Vitest |
| 微信小程序 | 微信原生, TypeScript, WXML, WXSS |
| 部署 | Docker Compose, 模块化单体架构 |

## 目录结构

```
├── backend/          # FastAPI 后端
│   ├── app/          # 应用代码
│   ├── alembic/      # 数据库迁移
│   ├── scripts/      # 管理脚本
│   └── tests/        # 后端测试
├── web/              # Vue 3 网页前端
├── miniprogram/      # 微信原生小程序
├── docs/             # 项目文档
├── storage/          # 本地文件存储
├── docker-compose.yml
├── .env.example
├── AGENTS.md
└── README.md
```

## 环境要求

- Python 3.12+
- Node.js 20+
- PostgreSQL 16+
- Docker & Docker Compose
- 微信开发者工具（小程序）

## .env 配置

```bash
cp .env.example .env
# 编辑 .env，填入真实配置值
```

### 生成安全 SECRET_KEY

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

将输出结果设置为 `.env` 中的 `SECRET_KEY`。
生产环境必须使用强随机密钥，不得使用默认值。

## 快速启动（Docker Compose）

```bash
docker compose up -d
```

启动后：
- 后端 API: http://localhost:8000
- 健康检查: http://localhost:8000/api/v1/health
- API 文档: http://localhost:8000/docs
- 网页前端: http://localhost:5173

## 创建第一个管理员

### 本地

```bash
cd backend
python -m scripts.create_admin
```

### Docker

```bash
docker compose exec backend python -m scripts.create_admin
```

交互式输入用户名、显示名称和密码，密码输入时不回显。

## 后端本地开发

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## 网页前端本地开发

```bash
cd web
npm install
npm run dev
```

## 微信开发者工具

1. 打开微信开发者工具
2. 导入项目，选择 `miniprogram/` 目录
3. 填入测试 AppID（如 `wx0000000000000000`）
4. 开发环境 API 地址在 `miniprogram/utils/config.ts` 中配置
5. 当前小程序使用用户名和密码登录，真实微信登录尚未实现

## 认证架构

详细说明见 `docs/authentication.md`。

- **访问令牌**: JWT, 30分钟有效
- **刷新令牌**: 密码学安全随机字符串, 30天有效, 存储在数据库中仅保存哈希
- **密码**: bcrypt 哈希, 最少8个字符
- **令牌刷新**: 每次刷新轮换，旧令牌立即撤销

## 角色权限

详细说明见 `docs/permissions.md`。

固定角色：ADMIN（系统管理员）、MANAGEMENT（管理）、BUSINESS（业务）、
MATERIAL（材料）、CUTTING（裁断）、UPPER（面部）、BOTTOM（底部）

## Alembic 迁移

```bash
cd backend
# 创建迁移
alembic revision --autogenerate -m "描述"

# 执行迁移
alembic upgrade head

# 回滚
alembic downgrade -1
```

## 测试

### 后端测试

```bash
cd backend
pytest
```

### 网页测试

```bash
cd web
npx vitest run
```

## 用户管理

- 用户不可物理删除，只能停用或软删除
- 停用用户时自动撤销所有刷新令牌
- 修改密码时自动撤销所有刷新令牌
- 不能停用系统中最后一个启用的系统管理员
- 管理员不能停用自己

## 当前已实现

- [x] 项目目录结构
- [x] FastAPI 后端基础框架（健康检查、日志、配置管理）
- [x] SQLAlchemy 2 + PostgreSQL 配置
- [x] Alembic 迁移环境
- [x] 用户认证系统（JWT + 刷新令牌）
- [x] 角色权限系统
- [x] 用户管理 API
- [x] 审计日志
- [x] Vue 3 网页前端（登录、用户管理、审计日志）
- [x] 微信小程序（登录、角色入口）
- [x] Docker Compose 开发环境

## 当前未实现

- [ ] 真实微信登录（已预留字段）
- [ ] 客户资料管理
- [ ] 开发款管理
- [ ] 指令单管理
- [ ] 材料需求计算
- [ ] 部门任务管理
- [ ] 异常管理
- [ ] 管理摘要
- [ ] Redis / MinIO / 消息队列

## 安全注意事项

- `.env` 文件已在 `.gitignore` 中，切勿提交
- `SECRET_KEY` 使用随机生成的值，生产环境不得使用默认值
- 生产环境必须使用 HTTPS
- 微信 AppSecret 仅存放在后端，不在小程序中
- 数据库密码通过环境变量注入
- 生产环境必须更换所有默认密码
- 刷新令牌仅保存哈希，不保存明文
- 密码使用 bcrypt 哈希，永不在日志或API中出现
- 用户停用和修改密码时自动撤销所有令牌
