# 认证架构

## 概述

鞋类ODM开发协同系统使用 JWT 访问令牌 + 可撤销刷新令牌的双令牌机制。

## 令牌类型

### 访问令牌 (Access Token)

- **格式**: JWT (HS256)
- **有效期**: 30 分钟（可配置 `ACCESS_TOKEN_EXPIRE_MINUTES`）
- **Payload**:
  - `sub`: 用户 UUID
  - `role`: 用户角色
  - `type`: 固定值 `"access"`
  - `iat`: 签发时间
  - `exp`: 过期时间
  - `jti`: 唯一令牌 ID
- **用途**: 访问所有受保护 API
- **传递方式**: `Authorization: Bearer <token>`

### 刷新令牌 (Refresh Token)

- **格式**: 密码学安全随机字符串 (URL-safe Base64, 64 bytes)
- **有效期**: 30 天（可配置 `REFRESH_TOKEN_EXPIRE_DAYS`）
- **存储**: 数据库仅保存 SHA-256 哈希，不保存明文
- **用途**: 获取新的访问令牌
- **特性**: 可撤销、每次刷新轮换

## 认证流程

### 登录

```
POST /api/v1/auth/login
```

1. 用户提供用户名和密码
2. 后端验证凭据（用户名大小写不敏感）
3. 检查用户是否启用/未删除
4. 更新 `last_login_at`
5. 创建访问令牌和刷新令牌
6. 记录审计日志 `LOGIN_SUCCESS`

### 令牌刷新

```
POST /api/v1/auth/refresh
```

1. 客户端发送刷新令牌
2. 后端验证令牌：
   - 哈希匹配
   - 未撤销
   - 未过期
   - 用户仍启用
3. 撤销旧刷新令牌
4. 创建新的访问令牌和刷新令牌
5. 返回新令牌对

### 退出

```
POST /api/v1/auth/logout
```

1. 撤销当前刷新令牌
2. 记录审计日志 `LOGOUT`
3. 幂等操作：重复退出不报错

## 密码安全

- 密码使用 bcrypt 哈希存储
- 密码最少 8 个字符，最多 128 个字符
- 修改密码时撤销所有旧刷新令牌
- 密码永不在日志或 API 响应中出现

## 安全规则

1. 访问令牌不能用于刷新接口
2. 刷新令牌不能用于普通 API 访问
3. 生产环境必须使用强随机 `SECRET_KEY`（至少 32 字符）
4. 生产环境必须使用 HTTPS
5. 令牌不在 URL 参数中传递
6. 令牌不在日志中输出
7. 检测到刷新令牌重复使用时，撤销该用户所有令牌
8. 停用用户时自动撤销所有刷新令牌
9. 修改密码时自动撤销所有刷新令牌

## 开发环境

- 当前使用用户名和密码登录
- `localStorage` 存储令牌（生产环境需 HTTPS）
- 页面刷新后自动恢复会话

## 真实微信登录

尚未实现。用户表已预留 `wechat_openid` 和 `wechat_unionid` 字段。
小程序当前使用用户名和密码登录。

## 生成安全 SECRET_KEY

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```
