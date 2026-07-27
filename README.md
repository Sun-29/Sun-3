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

## 快速启动（Docker Compose）

```bash
docker compose up -d
```

启动后：
- 后端 API: http://localhost:8000
- 健康检查: http://localhost:8000/api/v1/health
- 网页前端: http://localhost:5173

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

## 当前已实现

- [x] 项目目录结构
- [x] FastAPI 后端基础框架（健康检查、日志、配置管理）
- [x] SQLAlchemy 2 + PostgreSQL 配置
- [x] Alembic 迁移环境
- [x] Vue 3 网页前端基础框架（路由、布局、占位页面）
- [x] 微信小程序基础框架（占位页面、API 封装）
- [x] Docker Compose 开发环境
- [x] 统一错误处理约定
- [x] 基础测试

## 当前未实现

- [ ] 用户认证系统（仅预留结构）
- [ ] 客户资料管理
- [ ] 开发款管理
- [ ] 指令单管理
- [ ] 材料需求计算
- [ ] 部门任务管理
- [ ] 异常管理
- [ ] 管理摘要
- [ ] 正式业务数据库表
- [ ] Redis / MinIO / 消息队列

## 安全注意事项

- `.env` 文件已在 `.gitignore` 中，切勿提交
- `SECRET_KEY` 使用随机生成的值
- 微信 AppSecret 仅存放在后端，不在小程序中
- 数据库密码通过环境变量注入
- 生产环境必须更换所有默认密码
