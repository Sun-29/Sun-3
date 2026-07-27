# AGENTS.md — Project Collaboration Rules

## Shoe ODM Development Collaboration System

This project is maintained by multiple AIs and human developers. All contributors must follow these rules.

---

## 1. Before Making Changes

1. **Read existing code** before modifying it. Understand what a file does before editing.
2. **Check Git status** (`git status`) at the start of every session.
3. **Check for uncommitted changes** that may belong to another contributor.
4. **Do NOT overwrite** changes from other AIs that have not been confirmed.
5. **Do NOT execute `git reset --hard`** under any circumstances.

---

## 2. Technology Stack (Fixed)

The stack is LOCKED. Do NOT introduce or suggest alternatives unless explicitly requested.

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Pydantic 2, PostgreSQL, Alembic, Pytest |
| Web Frontend | Vue 3, TypeScript, Vite, Element Plus, Pinia, Vue Router, Vitest |
| WeChat MiniProgram | Native WeChat, TypeScript, WXML, WXSS (NO uni-app, NO Taro) |
| Deployment | Docker Compose, modular monolith (NO microservices, NO Kubernetes in phase 1) |

**Phase 1**: No Redis, No MinIO, No message queues, No Nginx, No Celery.

---

## 3. Department Names (Mandatory)

Use ONLY these department names:

- 业务
- 材料
- 裁断
- 面部
- 底部
- 管理
- 系统管理员

**FORBIDDEN names**:
- 中裁断
- 设计师
- 工程师

These must NEVER appear in code, comments, UI, or documentation.

---

## 4. Code Changes

1. Do NOT modify files outside the task scope.
2. Do NOT delete code you do not understand.
3. All database schema changes MUST include an Alembic migration.
4. API changes MUST keep TypeScript types and documentation in sync.
5. Core business rules MUST have tests.
6. Do NOT commit secrets, real AppIDs, AppSecrets, passwords, or customer data.
7. Do NOT claim tests passed if you did not actually run them.

---

## 5. Business Rules

1. **Internal instruction sheet (指令单)** is the single source of truth.
2. AI may only generate **business drafts** — it must NEVER auto-confirm formal data.
3. Instruction sheet history versions must NEVER be overwritten.
4. Materials MUST support partial arrival by color and batch in the future.

---

## 6. Safety

1. All keys and DB config read from environment variables only.
2. Error messages should aid debugging but NEVER leak secrets.
3. WeChat AppSecret must NEVER be placed in the miniprogram.
4. Miniprogram must NOT store database passwords or AI keys.

---

## 7. Timezone

All times use timezone-aware datetime. Business display timezone is `Asia/Shanghai`.

---

## 8. API Convention

- Prefix: `/api/v1`
- Unified success/error response format
- 401 handling on both web and miniprogram
- Token-based auth (placeholder in phase 1)
