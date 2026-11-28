"""Scan local *_ovpn folders → Provider → Country → UDP factories (servers)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.paths import get_project_root
from app.vpn_credentials import (
    VPN_PROVIDER_EXPRESS,
    VPN_PROVIDER_NORD,
    VPN_PROVIDER_PIA,
    VPN_PROVIDER_SURFSHARK,
)

# ISO 3166-1 alpha-2 → display name (common VPN codes)
ISO_COUNTRY: dict[str, str] = {
    "ad": "Andorra",
    "ae": "United Arab Emirates",
    "af": "Afghanistan",
    "al": "Albania",
    "am": "Armenia",
    "ar": "Argentina",
    "at": "Austria",
    "au": "Australia",
    "az": "Azerbaijan",
    "ba": "Bosnia and Herzegovina",
    "bd": "Bangladesh",
    "be": "Belgium",
    "bg": "Bulgaria",
    "bh": "Bahrain",
    "bm": "Bermuda",
    "bn": "Brunei",
    "bo": "Bolivia",
    "br": "Brazil",
    "bs": "Bahamas",
    "bt": "Bhutan",
    "bw": "Botswana",
    "by": "Belarus",
    "bz": "Belize",
    "ca": "Canada",
    "ch": "Switzerland",
    "cl": "Chile",
    "cn": "China",
    "co": "Colombia",
    "cr": "Costa Rica",
    "cy": "Cyprus",
    "cz": "Czech Republic",
    "de": "Germany",
    "dk": "Denmark",
    "do": "Dominican Republic",
    "dz": "Algeria",
    "ec": "Ecuador",
    "ee": "Estonia",
    "eg": "Egypt",
    "es": "Spain",
    "fi": "Finland",
    "fr": "France",
    "gb": "United Kingdom",
    "ge": "Georgia",
    "gh": "Ghana",
    "gr": "Greece",
    "gt": "Guatemala",
    "gu": "Guam",
    "hk": "Hong Kong",
    "hn": "Honduras",
    "hr": "Croatia",
    "hu": "Hungary",
    "id": "Indonesia",
    "ie": "Ireland",
    "il": "Israel",
    "im": "Isle of Man",
    "in": "India",
    "iq": "Iraq",
    "is": "Iceland",
    "it": "Italy",
    "je": "Jersey",
    "jm": "Jamaica",
    "jo": "Jordan",
    "jp": "Japan",
    "ke": "Kenya",
    "kh": "Cambodia",
    "kr": "South Korea",
    "kw": "Kuwait",
    "kz": "Kazakhstan",
    "la": "Laos",
    "lb": "Lebanon",
    "li": "Liechtenstein",
    "lk": "Sri Lanka",
    "lt": "Lithuania",
    "lu": "Luxembourg",
    "lv": "Latvia",
    "ly": "Libya",
    "ma": "Morocco",
    "mc": "Monaco",
    "md": "Moldova",
    "me": "Montenegro",
    "mk": "North Macedonia",
    "mm": "Myanmar",
    "mn": "Mongolia",
    "mo": "Macau",
    "mt": "Malta",
    "mx": "Mexico",
    "my": "Malaysia",
    "ng": "Nigeria",
    "nl": "Netherlands",
    "no": "Norway",
    "np": "Nepal",
    "nz": "New Zealand",
    "pa": "Panama",
    "pe": "Peru",
    "ph": "Philippines",
    "pk": "Pakistan",
    "pl": "Poland",
    "pr": "Puerto Rico",
    "pt": "Portugal",
    "py": "Paraguay",
    "qa": "Qatar",
    "ro": "Romania",
    "rs": "Serbia",
    "ru": "Russia",
    "sa": "Saudi Arabia",
    "se": "Sweden",
    "sg": "Singapore",
    "si": "Slovenia",
    "sk": "Slovakia",
    "th": "Thailand",
    "tr": "Turkey",
    "tt": "Trinidad and Tobago",
    "tw": "Taiwan",
    "ua": "Ukraine",
    "ug": "Uganda",
    "uk": "United Kingdom",
    "us": "United States",
    "uy": "Uruguay",
    "uz": "Uzbekistan",
    "ve": "Venezuela",
    "vn": "Vietnam",
    "za": "South Africa",
}

PROVIDER_FOLDERS = {
    VPN_PROVIDER_NORD: ("nordvpn_ovpn", "ovpn_udp"),
    VPN_PROVIDER_SURFSHARK: ("surfshark_ovpn",),
    VPN_PROVIDER_PIA: ("pia_ovpn", "ovpn_udp"),
    VPN_PROVIDER_EXPRESS: ("expressvpn_ovpn",),
}

PROVIDER_DISPLAY = {
    VPN_PROVIDER_NORD: "NordVPN",
    VPN_PROVIDER_SURFSHARK: "Surfshark",
    VPN_PROVIDER_PIA: "PIA",
    VPN_PROVIDER_EXPRESS: "ExpressVPN",
}


@dataclass(frozen=True)
class CatalogServer:
    provider: str
    country_code: str
    country_name: str
    factory_id: str  # unique server key shown in UI
    display_name: str
    path: str
    filename: str


def _title_words(s: str) -> str:
    s = s.replace("_", " ").replace("-", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return " ".join(w.upper() if w.lower() in ("usa", "uk", "uae") else w.title() for w in s.split())


def _country_name(code: str, fallback: str = "") -> str:
    code = (code or "").lower()
    if code in ISO_COUNTRY:
        return ISO_COUNTRY[code]
    return fallback or code.upper() or "Unknown"


def provider_root(provider: str) -> Path | None:
    parts = PROVIDER_FOLDERS.get(provider)
    if not parts:
        return None
    root = get_project_root().joinpath(*parts)
    return root if root.is_dir() else None


def _parse_nord(path: Path) -> CatalogServer | None:
    name = path.name
    # prefer non-_2.6; caller skips _2.6
    m = re.match(r"^([a-z]{2})(\d+)\.nordvpn\.com\.udp(?:_\d+\.\d+)?\.ovpn$", name, re.I)
    if not m:
        return None
    cc, num = m.group(1).lower(), m.group(2)
    fid = f"{cc}{num}"
    return CatalogServer(
        provider=VPN_PROVIDER_NORD,
        country_code=cc,
        country_name=_country_name(cc),
        factory_id=fid,
        display_name=f"{fid.upper()} · UDP",
        path=str(path),
        filename=name,
    )


def _parse_surfshark(path: Path) -> CatalogServer | None:
    name = path.name
    if not name.lower().endswith("_udp.ovpn"):
        return None
    m = re.match(r"^([a-z]{2})-([a-z0-9]+)\.prod\.surfshark\.com_udp\.ovpn$", name, re.I)
    if not m:
        return None
    cc, city = m.group(1).lower(), m.group(2).lower()
    fid = f"{cc}-{city}"
    return CatalogServer(
        provider=VPN_PROVIDER_SURFSHARK,
        country_code=cc,
        country_name=_country_name(cc),
        factory_id=fid,
        display_name=f"{fid.upper()} · UDP",
        path=str(path),
        filename=name,
    )


def _parse_pia(path: Path) -> CatalogServer | None:
    stem = path.stem.lower()
    # us_california, au_sydney, albania, us_east_streaming_optimized
    if stem.startswith("us_") or stem == "us" or stem.startswith("us"):
        if stem == "us" or stem.startswith("us_"):
            rest = stem[3:] if stem.startswith("us_") else ""
            factory = _title_words(rest) if rest else "Default"
            return CatalogServer(
                provider=VPN_PROVIDER_PIA,
                country_code="us",
                country_name="United States",
                factory_id=stem,
                display_name=f"{factory} · UDP",
                path=str(path),
                filename=path.name,
            )
    for prefix, cc in (
        ("au_", "au"),
        ("ca_", "ca"),
        ("uk_", "uk"),
        ("de_", "de"),
        ("jp_", "jp"),
    ):
        if stem.startswith(prefix):
            rest = stem[len(prefix) :]
            return CatalogServer(
                provider=VPN_PROVIDER_PIA,
                country_code=cc,
                country_name=_country_name(cc),
                factory_id=stem,
                display_name=f"{_title_words(rest)} · UDP",
                path=str(path),
                filename=path.name,
            )

    # country name file: albania, south_korea, ...
    # australia_streaming_optimized → Australia
    base = stem
    for suffix in ("_streaming_optimized", "_pf", "_auto"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break

    # try match known country name
    spaced = base.replace("_", " ")
    for code, cname in ISO_COUNTRY.items():
        if spaced == cname.lower() or base == cname.lower().replace(" ", "_"):
            return CatalogServer(
                provider=VPN_PROVIDER_PIA,
                country_code=code,
                country_name=cname,
                factory_id=stem,
                display_name=f"{_title_words(stem)} · UDP",
                path=str(path),
                filename=path.name,
            )

    # fallback: use title as country
    return CatalogServer(
        provider=VPN_PROVIDER_PIA,
        country_code=base[:2] if len(base) >= 2 else "xx",
        country_name=_title_words(base),
        factory_id=stem,
        display_name=f"{_title_words(stem)} · UDP",
        path=str(path),
        filename=path.name,
    )


def _parse_express(path: Path) -> CatalogServer | None:
    name = path.name
    m = re.match(r"^my_expressvpn_(.+)_udp\.ovpn$", name, re.I)
    if not m:
        return None
    slug = m.group(1).lower()
    # australia_-_adelaide  |  usa_-_los_angeles_-_5  |  kenya
    parts = [p for p in slug.split("_-_") if p]
    if not parts:
        return None
    country_raw = parts[0].replace("_", " ")
    factory_raw = " - ".join(p.replace("_", " ") for p in parts[1:]) if len(parts) > 1 else parts[0].replace("_", " ")

    # map common express names to ISO
    aliases = {
        "usa": "us",
        "united states": "us",
        "uk": "uk",
        "united kingdom": "uk",
        "south korea": "kr",
        "hong kong": "hk",
        "czech republic": "cz",
        "bosnia and herzegovina": "ba",
        "north macedonia": "mk",
        "trinidad and tobago": "tt",
        "dominican republic": "do",
        "cayman islands": "ky",
        "isle of man": "im",
        "macau": "mo",
        "vietnam": "vn",
    }
    cc = aliases.get(country_raw)
    if not cc:
        for code, cname in ISO_COUNTRY.items():
            if cname.lower() == country_raw:
                cc = code
                break
    if not cc:
        cc = "xx"

    country_name = _country_name(cc, _title_words(country_raw)) if cc != "xx" else _title_words(country_raw)
    return CatalogServer(
        provider=VPN_PROVIDER_EXPRESS,
        country_code=cc if cc != "xx" else country_raw[:8],
        country_name=country_name,
        factory_id=slug,
        display_name=f"{_title_words(factory_raw)} · UDP",
        path=str(path),
        filename=name,
    )


_PARSERS = {
    VPN_PROVIDER_NORD: _parse_nord,
    VPN_PROVIDER_SURFSHARK: _parse_surfshark,
    VPN_PROVIDER_PIA: _parse_pia,
    VPN_PROVIDER_EXPRESS: _parse_express,
}


def quick_udp_count(provider: str) -> int:
    root = provider_root(provider)
    if not root:
        return 0
    n = 0
    for path in root.rglob("*.ovpn"):
        name_l = path.name.lower()
        if provider == VPN_PROVIDER_NORD and "_2.6" in name_l:
            continue
        if provider == VPN_PROVIDER_SURFSHARK and not name_l.endswith("_udp.ovpn"):
            continue
        if provider == VPN_PROVIDER_EXPRESS and not name_l.endswith("_udp.ovpn"):
            continue
        n += 1
    return n


def list_providers_available() -> list[tuple[str, str, int]]:
    """[(provider_id, label, server_count), ...] — fast count, no full parse."""
    return [
        (pid, label, quick_udp_count(pid))
        for pid, label in PROVIDER_DISPLAY.items()
    ]


@lru_cache(maxsize=8)
def _scan_cached(provider: str, root_str: str, signature: str) -> tuple[CatalogServer, ...]:
    root = Path(root_str)
    parser = _PARSERS[provider]
    found: list[CatalogServer] = []
    seen_factory: set[str] = set()

    for path in sorted(root.rglob("*.ovpn")):
        name_l = path.name.lower()
        if provider == VPN_PROVIDER_NORD and "_2.6" in name_l:
            continue
        if provider == VPN_PROVIDER_SURFSHARK and not name_l.endswith("_udp.ovpn"):
            continue
        if provider == VPN_PROVIDER_EXPRESS and not name_l.endswith("_udp.ovpn"):
            continue
        item = parser(path)
        if not item:
            continue
        if item.factory_id in seen_factory:
            continue
        seen_factory.add(item.factory_id)
        found.append(item)

    found.sort(key=lambda s: (s.country_name.lower(), s.display_name.lower()))
    return tuple(found)


def list_servers(provider: str) -> list[CatalogServer]:
    root = provider_root(provider)
    if not root or provider not in _PARSERS:
        return []
    # signature invalidates cache when files change
    try:
        sig = f"{root.stat().st_mtime_ns}:{sum(1 for _ in root.rglob('*.ovpn'))}"
    except OSError:
        sig = "0"
    return list(_scan_cached(provider, str(root), sig))


def list_countries(provider: str) -> list[tuple[str, str, int]]:
    """[(country_code, country_name, count), ...] sorted by name."""
    counts: dict[str, tuple[str, int]] = {}
    for s in list_servers(provider):
        key = s.country_code
        name, n = counts.get(key, (s.country_name, 0))
        counts[key] = (s.country_name, n + 1)
    rows = [(code, name, n) for code, (name, n) in counts.items()]
    rows.sort(key=lambda x: x[1].lower())
    return rows


def list_factories(provider: str, country_code: str) -> list[CatalogServer]:
    cc = country_code.lower()
    return [s for s in list_servers(provider) if s.country_code.lower() == cc]


def clear_catalog_cache() -> None:
    _scan_cached.cache_clear()
