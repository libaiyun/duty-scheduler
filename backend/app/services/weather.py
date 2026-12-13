"""天气信息（外部接入，失败静默降级为 None）。

数据源：Open-Meteo（免密钥），默认坐标重庆，可通过环境变量覆盖：
  WEATHER_LAT / WEATHER_LON / WEATHER_CITY，WEATHER_DISABLED=1 关闭。
"""
import asyncio
import json
import os
import time
from urllib.parse import urlencode
from urllib.request import urlopen

_TTL_OK = 1800
_TTL_FAIL = 120
_cache: tuple[float, dict | None] = (0.0, None)

_TEXT = (
    (0, "晴"), (1, "多云"), (2, "多云"), (3, "阴"),
    (45, "雾"), (48, "雾"),
    (51, "小雨"), (53, "小雨"), (55, "小雨"),
    (56, "冻雨"), (57, "冻雨"),
    (61, "小雨"), (63, "中雨"), (65, "大雨"),
    (66, "冻雨"), (67, "冻雨"),
    (71, "小雪"), (73, "中雪"), (75, "大雪"), (77, "雪"),
    (80, "阵雨"), (81, "阵雨"), (82, "强阵雨"),
    (85, "阵雪"), (86, "阵雪"),
    (95, "雷阵雨"), (96, "雷阵雨"), (99, "雷阵雨"),
)


def _text_of(code: int) -> str:
    for value, label in _TEXT:
        if value == code:
            return label
    return "未知"


def _fetch(lat: str, lon: str) -> dict:
    query = urlencode({
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,weather_code",
        "timezone": "Asia/Shanghai",
    })
    url = "https://api.open-meteo.com/v1/forecast?" + query
    with urlopen(url, timeout=4) as resp:  # noqa: S310 固定 https 域名
        return json.load(resp)


async def current_weather() -> dict | None:
    global _cache
    if os.getenv("WEATHER_DISABLED", "").lower() in ("1", "true", "yes"):
        return None
    ts, cached = _cache
    ttl = _TTL_OK if cached is not None else _TTL_FAIL
    if ts and time.time() - ts < ttl:
        return cached
    lat = os.getenv("WEATHER_LAT", "29.5630")
    lon = os.getenv("WEATHER_LON", "106.5516")
    city = os.getenv("WEATHER_CITY", "重庆")
    try:
        data = await asyncio.wait_for(asyncio.to_thread(_fetch, lat, lon), timeout=10)
        current = data.get("current") or {}
        code = int(current.get("weather_code", -1))
        temp = current.get("temperature_2m")
        value = None if temp is None else {
            "city": city, "temp": round(float(temp), 1),
            "text": _text_of(code), "code": code,
        }
    except Exception:
        value = None
    _cache = (time.time(), value)
    return value
