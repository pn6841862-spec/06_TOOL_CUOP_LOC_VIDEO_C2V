import httpx

from app.config import settings
from app.models import ProxyPool
from app.schemas import IpCheckResult


def _guess_country_from_config(name: str) -> str | None:
    lower = name.lower()
    codes = {
        "kr": "South Korea",
        "pk": "Pakistan",
        "us": "United States",
        "uk": "United Kingdom",
        "gb": "United Kingdom",
        "jp": "Japan",
        "de": "Germany",
        "fr": "France",
        "sg": "Singapore",
        "vn": "Vietnam",
        "th": "Thailand",
        "id": "Indonesia",
        "in": "India",
        "au": "Australia",
        "ca": "Canada",
        "br": "Brazil",
        "mx": "Mexico",
        "nl": "Netherlands",
        "se": "Sweden",
        "ch": "Switzerland",
        "tw": "Taiwan",
        "hk": "Hong Kong",
        "ph": "Philippines",
        "my": "Malaysia",
    }
    for code, country in codes.items():
        if lower.startswith(code) or f".{code}" in lower or f"{code}1" in lower[:4]:
            if lower.startswith(code):
                return country
    for code, country in codes.items():
        if code in lower.split(".")[0][:3]:
            return country
    return None


async def _fetch_ip(proxy_url: str) -> str:
    async with httpx.AsyncClient(proxy=proxy_url, timeout=30.0, verify=True) as client:
        resp = await client.get(settings.ip_check_url)
        resp.raise_for_status()
        data = resp.json()
        return data.get("ip", data) if isinstance(data, dict) else str(data).strip()


async def _fetch_geo(ip: str) -> tuple[str | None, str | None]:
    apis = [
        (
            f"http://ip-api.com/json/{ip}?fields=status,country,countryCode,city",
            lambda d: (d.get("country"), d.get("city"))
            if d.get("status") == "success"
            else (None, None),
        ),
        (
            f"https://ipwho.is/{ip}",
            lambda d: (d.get("country"), d.get("city"))
            if d.get("success")
            else (None, None),
        ),
        (
            settings.ip_geo_url.format(ip=ip),
            lambda d: (d.get("country_name") or d.get("country"), d.get("city")),
        ),
    ]

    async with httpx.AsyncClient(timeout=8.0) as client:
        for url, parser in apis:
            try:
                resp = await client.get(url)
                if resp.status_code == 200:
                    country, city = parser(resp.json())
                    if country:
                        return country, city
            except Exception:
                continue
    return None, None


def _build_proxy_url(proxy: ProxyPool) -> str:
    return (
        f"socks5://{proxy.proxy_username}:{proxy.proxy_password}"
        f"@127.0.0.1:{proxy.port}"
    )


async def check_ip_via_proxy_async(
    proxy: ProxyPool, config_hint: str | None = None
) -> IpCheckResult:
    proxy_url = _build_proxy_url(proxy)
    ip = await _fetch_ip(proxy_url)
    country, city = await _fetch_geo(ip)
    if not country and config_hint:
        country = _guess_country_from_config(config_hint)
    return IpCheckResult(ip=ip, country=country, city=city)


def check_ip_via_proxy(
    proxy: ProxyPool,
    config_hint: str | None = None,
    *,
    retries: int = 1,
    delay_sec: float = 2.0,
) -> IpCheckResult:
    """Check IP qua SOCKS5. retries>1 dùng sau rotate/start (tunnel chưa kịp lên)."""
    import asyncio
    import time

    last_err: Exception | None = None
    for attempt in range(max(1, retries)):
        if attempt > 0:
            time.sleep(delay_sec)
        try:
            return asyncio.run(check_ip_via_proxy_async(proxy, config_hint))
        except Exception as e:
            last_err = e
            msg = str(e).lower()
            # SOCKS chưa sẵn / VPN đang reconnect
            retryable = any(
                x in msg
                for x in (
                    "malformed reply",
                    "connection refused",
                    "timed out",
                    "timeout",
                    "server disconnected",
                    "network unreachable",
                    "connection reset",
                )
            )
            if not retryable or attempt >= retries - 1:
                break
    assert last_err is not None
    raise last_err


async def update_proxy_ip(db, proxy: ProxyPool, config_hint: str | None = None):
    from datetime import datetime

    result = await check_ip_via_proxy_async(proxy, config_hint)
    proxy.public_ip = result.ip
    proxy.country = result.country
    proxy.last_ip_check = datetime.utcnow()
    db.commit()
    return result
