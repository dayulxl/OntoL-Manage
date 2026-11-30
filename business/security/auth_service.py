"""
认证服务层
=========
JWT 签发/验证、用户登录校验、权限加载（Redis 缓存）。

路由层只调本层函数，不直接操作 JWT / DB / Redis。
本层不操作 HTTP 对象（不抛 HTTPException，不读写 Request/Response）。
"""

import hashlib
import json
from typing import Optional

import jwt  # PyJWT

from config.settings import get_settings
from infrastructure.db import user_repo
from infrastructure.cache import redis as _redis_cache
from business.tool.dateUtils import DateUtils

# Token 允许的时钟偏差（秒）
_JWT_LEEWAY = 30

# 权限缓存前缀
_PERM_CACHE_PREFIX = "ontol:perm:"
_PERM_CACHE_TTL = 600  # 10 分钟

# 进程内权限缓存（内存）— 避免 Redis 未启动时每次请求卡连接超时（菜单等高频接口不依赖 Redis）
_MEM_CACHE: dict[str, tuple[int, list[str]]] = {}
_MEM_CACHE_TTL = 60  # 秒


# ═══════════════════════════════════════════════════════════════════════════
# 密码哈希
# ═══════════════════════════════════════════════════════════════════════════

def hash_password(password: str) -> str:
    """SHA-256 加盐哈希 — 生产环境应升级为 bcrypt/argon2。"""
    settings = get_settings()
    salted = password + ":" + settings.jwt_secret
    return hashlib.sha256(salted.encode("utf-8")).hexdigest()


def verify_password(password: str, hashed: str) -> bool:
    """验证明文密码是否匹配哈希值。"""
    return hash_password(password) == hashed


# ═══════════════════════════════════════════════════════════════════════════
# JWT 签发
# ═══════════════════════════════════════════════════════════════════════════

def create_token(user_id: str, username: str, current_project: str = "") -> str:
    """签发 JWT access token。

    payload:
        sub: user_id
        name: username
        current_project: 当前项目 ID
        iat: 签发时间
        exp: 过期时间
    """
    settings = get_settings()
    now = DateUtils.utcNow()
    payload = {
        "sub": user_id,
        "name": username,
        "current_project": current_project,
        "iat": now,
        "exp": DateUtils.futureMinutes(settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


# ═══════════════════════════════════════════════════════════════════════════
# Token 验证
# ═══════════════════════════════════════════════════════════════════════════

def verify_token(token: str) -> Optional[dict]:
    """验证 JWT token，成功返回 payload dict，失败返回 None。

    Returns:
        {"user_id": ..., "username": ...} 或 None
    """
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            leeway=_JWT_LEEWAY,
        )
        return {
            "user_id": payload.get("sub", ""),
            "username": payload.get("name", ""),
            "current_project": payload.get("current_project", ""),
        }
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError) as e:
        return None


# ═══════════════════════════════════════════════════════════════════════════
# 登录校验
# ═══════════════════════════════════════════════════════════════════════════

def authenticate(username: str, password: str) -> Optional[dict]:
    """校验用户名密码，成功返回 {token, user}，失败返回 None。

    user 结构:
        {
            id, username, email, phone, org_id,
            status, is_system, theme, lang,
            roles: ["SUPER_ADMIN", ...],
            permissions: ["user:add", "user:edit", ...],
            create_time
        }
    """
    user = user_repo.find_user_by_username(username)
    if not user:
        return None

    # 检查用户状态
    if user.get("status") == "0":
        return None

    # 校验密码
    if not verify_password(password, user.get("password", "")):
        return None

    # 一并查出角色 codes 和权限 codes
    uid = user["id"]
    roles = user_repo.get_user_role_codes(uid)
    # SUPER_ADMIN 拥有所有权限，不需要查 role_permission 表
    perms = ["*"] if "SUPER_ADMIN" in roles else user_repo.get_user_permission_codes(uid)

    # create_time 转 ISO 格式
    ct = user.get("create_time", "")
    if ct:
        ct = ct.replace(" ", "T") + "Z"

    token = create_token(uid, user["name"], user.get("current_project", ""))
    return {
        "token": token,
        "user": {
            "id": uid,
            "username": user["name"],
            "email": user.get("email") or None,
            "phone": user.get("phone") or None,
            "org_id": user.get("org_id") or None,
            "status": int(user.get("status", "1") or "1"),
            "is_system": user.get("is_system", "0") == "1",
            "theme": user.get("theme") or "01",
            "lang": user.get("lang", "zh_CN"),
            "current_project": user.get("current_project", ""),
            "roles": roles,
            "permissions": perms,
            "create_time": ct,
        },
    }


# ═══════════════════════════════════════════════════════════════════════════
# 权限加载（含 Redis 缓存）
# ═══════════════════════════════════════════════════════════════════════════

async def load_permissions(user_id: str, *, fresh: bool = False) -> list[str]:
    """加载用户权限 code 列表，直接查 DB + 进程内内存缓存（不依赖 Redis）。

    三级降级：内存缓存命中 → 查 DB。Redis 未启动时不再卡连接超时，
    菜单等高频接口直接走内存/DB，毫秒级。

    Returns: ["user:add", "user:edit", ...]
    """
    # ① 进程内内存缓存优先 — 避免每次请求查 DB，也不依赖 Redis 连接
    now = DateUtils.timestamp()
    hit = _MEM_CACHE.get(user_id)
    if not fresh and hit is not None and now - hit[0] < _MEM_CACHE_TTL:
        return hit[1]

    # ② 直接查 DB — SUPER_ADMIN 拥有所有权限，不查 role_permission 表
    roles = user_repo.get_user_role_codes(user_id)
    if "SUPER_ADMIN" in roles:
        _MEM_CACHE[user_id] = (now, ["*"])
        return ["*"]

    perms = user_repo.get_user_permission_codes(user_id)

    # ③ 写内存缓存
    _MEM_CACHE[user_id] = (now, perms)
    return perms


async def invalidate_permission_cache(user_id: str) -> None:
    """清除用户权限缓存（角色变更后调用）。"""
    _MEM_CACHE.pop(user_id, None)


# ═══════════════════════════════════════════════════════════════════════════
# 密码修改
# ═══════════════════════════════════════════════════════════════════════════

def change_password(user_id: str, old_password: str, new_password: str) -> dict:
    """修改用户密码，校验原密码后更新。

    Returns:
        {"success": True} 或抛出 ValueError
    """
    user = user_repo.find_user_by_id(user_id)
    if not user:
        raise ValueError("用户不存在")

    if not verify_password(old_password, user.get("password", "")):
        raise ValueError("原密码错误")

    new_hash = hash_password(new_password)
    user_repo.update_user_password(user_id, new_hash)
    return {"success": True}
