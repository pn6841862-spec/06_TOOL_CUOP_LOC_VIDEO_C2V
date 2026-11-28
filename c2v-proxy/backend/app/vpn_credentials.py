"""Resolve OpenVPN credentials per proxy (Nord / Surfshark / PIA / Express / custom)."""

from app.config import settings

VPN_PROVIDER_NORD = "nord"
VPN_PROVIDER_SURFSHARK = "surfshark"
VPN_PROVIDER_PIA = "pia"
VPN_PROVIDER_EXPRESS = "express"
VPN_PROVIDER_CUSTOM = "custom"

PROVIDER_LABELS = {
    VPN_PROVIDER_NORD: "NordVPN",
    VPN_PROVIDER_SURFSHARK: "Surfshark",
    VPN_PROVIDER_PIA: "PIA",
    VPN_PROVIDER_EXPRESS: "ExpressVPN",
    VPN_PROVIDER_CUSTOM: "Tùy chỉnh",
}

# Gợi ý số luồng proxy đồng thời / 1 key (kiểm thử thực tế OpenVPN).
PROVIDER_CONCURRENT_NOTES = {
    VPN_PROVIDER_NORD: (
        "Note: NordVPN — khuyến nghị tối đa ~2 proxy chạy cùng lúc với 1 key "
        "(NCC thường cắt phiên thừa)."
    ),
    VPN_PROVIDER_SURFSHARK: (
        "Note: Surfshark — có thể chạy ≥20 proxy đồng thời với 1 key (đã kiểm thử)."
    ),
    VPN_PROVIDER_PIA: (
        "Note: PIA — có thể chạy ≥20 proxy đồng thời với 1 key (đã kiểm thử)."
    ),
    VPN_PROVIDER_EXPRESS: (
        "Note: ExpressVPN — có thể chạy ≥20 proxy đồng thời với 1 key (đã kiểm thử)."
    ),
}

# Trần mềm đã kiểm thử — dùng gợi ý khi check IP lỗi
PROVIDER_SOFT_LIMITS = {
    VPN_PROVIDER_NORD: 2,
    VPN_PROVIDER_SURFSHARK: 20,
    VPN_PROVIDER_PIA: 20,
    VPN_PROVIDER_EXPRESS: 20,
}


def provider_concurrent_note(provider: str | None) -> str:
    return PROVIDER_CONCURRENT_NOTES.get(
        provider or VPN_PROVIDER_NORD,
        "Note: Số luồng đồng thời phụ thuộc gói / chính sách nhà cung cấp.",
    )


def provider_soft_limit(provider: str | None) -> int | None:
    return PROVIDER_SOFT_LIMITS.get(provider or "")


def guess_vpn_provider_from_filename(filename: str) -> str:
    lower = filename.lower()
    if "surfshark" in lower:
        return VPN_PROVIDER_SURFSHARK
    if "expressvpn" in lower or "my_expressvpn" in lower:
        return VPN_PROVIDER_EXPRESS
    if "nordvpn" in lower:
        return VPN_PROVIDER_NORD
    # PIA files are plain country stems — caller should pass provider explicitly
    return VPN_PROVIDER_NORD


def provider_label(provider: str | None) -> str:
    return PROVIDER_LABELS.get(provider or VPN_PROVIDER_NORD, provider or VPN_PROVIDER_NORD)


def resolve_vpn_credentials(proxy) -> tuple[str, str]:
    provider = proxy.vpn_provider or VPN_PROVIDER_NORD

    if provider == VPN_PROVIDER_CUSTOM:
        if not proxy.vpn_username or not proxy.vpn_password:
            raise ValueError(
                f"Proxy port {proxy.port}: chưa có VPN username/password tùy chỉnh"
            )
        return proxy.vpn_username, proxy.vpn_password

    if provider == VPN_PROVIDER_SURFSHARK:
        if not settings.surfshark_vpn_username or not settings.surfshark_vpn_password:
            raise ValueError("Chưa cấu hình Surfshark credentials trong Settings")
        return settings.surfshark_vpn_username, settings.surfshark_vpn_password

    if provider == VPN_PROVIDER_PIA:
        if not settings.pia_vpn_username or not settings.pia_vpn_password:
            raise ValueError("Chưa cấu hình PIA credentials trong Settings")
        return settings.pia_vpn_username, settings.pia_vpn_password

    if provider == VPN_PROVIDER_EXPRESS:
        if not settings.express_vpn_username or not settings.express_vpn_password:
            raise ValueError("Chưa cấu hình ExpressVPN credentials trong Settings")
        return settings.express_vpn_username, settings.express_vpn_password

    if not settings.vpn_username or not settings.vpn_password:
        raise ValueError("Chưa cấu hình NordVPN credentials trong Settings")
    return settings.vpn_username, settings.vpn_password
