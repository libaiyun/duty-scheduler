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
    """按姓名拼音生成登录名，重名自动追加数字后缀。"""
    base = slugify_name(name) or "user"
    candidate = base
    i = 2
    while (await db.execute(
        select(Person.id).where(Person.username == candidate)
    )).scalars().first():
        candidate = f"{base}{i}"
        i += 1
    return candidate
