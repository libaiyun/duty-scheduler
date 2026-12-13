"""节假日整年同步（只读数据，来源可选：内置快照 / 远程地址 / 上传内容）。"""
import asyncio
import json
import os
from datetime import date
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import bad_request
from app.models import Holiday, Person
from app.services.audit import write_audit

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_URL = os.getenv(
    "HOLIDAY_SOURCE_URL",
    "https://cdn.jsdelivr.net/gh/NateScarlet/holiday-cn@master/{year}.json",
)


def _parse(payload: dict, year: int) -> list[dict]:
    days = payload.get("days")
    if not isinstance(days, list) or not days:
        raise bad_request("节假日数据为空或格式不正确")
    data_year = payload.get("year")
    if data_year not in (None, year):
        raise bad_request(f"数据年份 {data_year} 与目标年份 {year} 不一致")
    rows: list[dict] = []
    seen: set[date] = set()
    for day in days:
        raw = str(day.get("date") or "")
        try:
            current = date.fromisoformat(raw)
        except ValueError:
            raise bad_request(f"日期格式不正确：{raw}")
        if current.year != year:
            raise bad_request(f"日期 {raw} 不属于 {year} 年")
        if current in seen:
            continue
        seen.add(current)
        name = str(day.get("name") or "").strip()[:50] or "节假日"
        rows.append({
            "holiday_date": current,
            "name": name,
            "type": "holiday" if day.get("isOffDay", True) else "workday",
        })
    return rows


async def _fetch(target: str) -> dict | None:
    def run() -> dict:
        with urlopen(target, timeout=8) as resp:  # noqa: S310 管理员指定地址
            return json.load(resp)
    for attempt in range(2):
        try:
            return await asyncio.wait_for(asyncio.to_thread(run), timeout=10)
        except Exception:
            if attempt == 0:
                await asyncio.sleep(0.5)
    return None


async def _load(source: str, year: int, url: str | None, content: str | None) -> tuple[list[dict], str]:
    if source == "file":
        if not content:
            raise bad_request("请上传或粘贴 JSON 内容")
        try:
            payload = json.loads(content)
        except json.JSONDecodeError:
            raise bad_request("JSON 解析失败")
        return _parse(payload, year), "file"

    if source == "url":
        target = (url or DEFAULT_URL).replace("{year}", str(year))
        if urlparse(target).scheme not in ("http", "https"):
            raise bad_request("仅支持 http/https 地址")
        payload = await _fetch(target)
        if payload is None:
            raise bad_request("远程数据获取失败，请检查地址，或改用上传文件")
        return _parse(payload, year), "url"

    # 官方数据：远程优先，失败回退内置快照
    payload = await _fetch(DEFAULT_URL.replace("{year}", str(year)))
    if payload is not None:
        return _parse(payload, year), "remote"
    path = DATA_DIR / f"holidays_{year}.json"
    if not path.exists():
        raise bad_request(f"官方数据暂不包含 {year} 年（远程与内置均不可用），请改用上传文件")
    return _parse(json.loads(path.read_text(encoding="utf-8")), year), "builtin"


async def sync_year(db: AsyncSession, actor: Person, source: str, year: int,
                    url: str | None = None, content: str | None = None) -> dict:
    rows, used = await _load(source, year, url, content)
    await db.execute(delete(Holiday).where(
        Holiday.holiday_date.between(date(year, 1, 1), date(year, 12, 31))))
    db.add_all([Holiday(**row) for row in rows])
    write_audit(db, actor.id, "holiday.sync", None, "holiday", None,
                {"year": year, "source": used, "total": len(rows)})
    await db.commit()
    return {
        "year": year,
        "source": used,
        "total": len(rows),
        "holiday_days": sum(1 for row in rows if row["type"] == "holiday"),
        "workdays": sum(1 for row in rows if row["type"] == "workday"),
    }
