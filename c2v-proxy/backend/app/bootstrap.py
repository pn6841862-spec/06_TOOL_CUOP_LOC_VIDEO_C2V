"""Bootstrap runtime for customer installs: Docker Desktop + VPN image."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from app.paths import get_bundle_dir, get_project_root


DOCKER_DESKTOP_EXE = Path(r"C:\Program Files\Docker\Docker\Docker Desktop.exe")
DOCKER_CLI_DIR = Path(r"C:\Program Files\Docker\Docker\resources\bin")
DOCKER_INSTALLER_URL = (
    "https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe"
)
DOCKER_DESKTOP_REG = r"SOFTWARE\Docker Inc.\Docker Desktop"


@dataclass
class BootstrapStatus:
    docker_installed: bool = False
    docker_running: bool = False
    image_ready: bool = False
    wsl_ready: bool = False
    message: str = ""
    detail: str = ""


def _creationflags_no_window() -> int:
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def _decode_wsl_text(data) -> str:
    """WSL trên Windows thường in UTF-16 — làm sạch để tìm chuỗi."""
    if data is None:
        return ""
    if isinstance(data, bytes):
        for enc in ("utf-16-le", "utf-8", "cp65001", "cp1252"):
            try:
                text = data.decode(enc)
                break
            except Exception:
                continue
        else:
            text = data.decode("utf-8", errors="replace")
    else:
        text = str(data)
    return text.replace("\x00", "")


def is_wsl_ready() -> bool:
    """WSL đã sẵn sàng cho Docker Desktop (Windows)."""
    if os.name != "nt":
        return True
    try:
        r = subprocess.run(
            ["wsl", "--status"],
            capture_output=True,
            timeout=8,
            creationflags=_creationflags_no_window(),
        )
        out = (_decode_wsl_text(r.stdout) + _decode_wsl_text(r.stderr)).lower()
        if "not installed" in out or "không được cài" in out:
            return False
        if r.returncode == 0:
            return True
    except FileNotFoundError:
        return False
    except Exception:
        pass
    try:
        r = subprocess.run(
            ["wsl", "-l", "-v"],
            capture_output=True,
            timeout=8,
            creationflags=_creationflags_no_window(),
        )
        out = (_decode_wsl_text(r.stdout) + _decode_wsl_text(r.stderr)).lower()
        if "not installed" in out or "không được cài" in out:
            return False
        # Có list distro / VERSION header = WSL feature OK
        if r.returncode == 0 or "version" in out or "docker-desktop" in out:
            return True
        if "windows subsystem" in out and "not installed" not in out:
            return True
    except FileNotFoundError:
        return False
    except Exception:
        return False
    return False


def windows_reboot_pending() -> bool:
    """
    Windows đang chờ restart sau khi bật feature.
    Không dùng PackagesPending — key này hay dính sau Update, khiến khách restart rồi vẫn bị chặn.
    """
    if os.name != "nt":
        return False
    try:
        import winreg

        keys = (
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending",
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired",
        )
        for path in keys:
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path):
                    return True
            except OSError:
                continue
    except Exception:
        pass
    return False


def docker_windows_features_ready() -> bool:
    """Đủ điều kiện để cài/chạy Docker (WSL + ảo hóa)."""
    return is_wsl_ready() and is_vm_platform_ready()


def _windows_feature_state(feature_name: str) -> str:
    """Trả về Enabled/Disabled/… hoặc '' nếu không đọc được."""
    if os.name != "nt":
        return "Enabled"
    try:
        r = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                f"(Get-WindowsOptionalFeature -Online -FeatureName {feature_name}).State",
            ],
            capture_output=True,
            text=True,
            timeout=60,
            creationflags=_creationflags_no_window(),
        )
        return (r.stdout or "").strip()
    except Exception:
        return ""


def is_vm_platform_ready() -> bool:
    """Docker cần VirtualMachinePlatform — thiếu thì quiet install kẹt EnableFeatures."""
    if os.name != "nt":
        return True
    state = _windows_feature_state("VirtualMachinePlatform").lower()
    if state == "enabled":
        return True
    # Get-WindowsOptionalFeature thường cần Admin → fallback: WSL2 chạy được = VMP OK
    if state == "disabled":
        return False
    try:
        r = subprocess.run(
            ["wsl", "--status"],
            capture_output=True,
            timeout=8,
            creationflags=_creationflags_no_window(),
        )
        out = (_decode_wsl_text(r.stdout) + _decode_wsl_text(r.stderr)).lower()
        if "virtualization is not enabled" in out or "unable to start" in out:
            return False
        if r.returncode == 0 and "not installed" not in out:
            return True
    except Exception:
        pass
    return False


def _clear_docker_install_state() -> None:
    """Xóa update-state (crash recovery) — tránh installer kẹt Phase Components mãi."""
    try:
        state = Path(r"C:\ProgramData\DockerDesktop\update-state.json")
        if state.is_file():
            state.unlink()
    except OSError:
        pass


def _enable_windows_feature(feature_name: str) -> tuple[bool, str]:
    """Bật optional feature qua DISM (UAC). /norestart — nếu cần reboot sẽ có RebootPending."""
    try:
        ps = (
            f"$p = Start-Process -FilePath 'dism.exe' "
            f"-ArgumentList '/online','/enable-feature','/featurename:{feature_name}','/all','/norestart' "
            f"-Verb RunAs -Wait -PassThru -WindowStyle Minimized; "
            f"if ($null -eq $p) {{ exit 1 }}; exit $p.ExitCode"
        )
        r = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-Command",
                ps,
            ],
            capture_output=True,
            text=True,
            timeout=900,
            creationflags=_creationflags_no_window(),
        )
        state = _windows_feature_state(feature_name).lower()
        if state == "enabled":
            return True, "ok"
        if windows_reboot_pending():
            return True, "reboot"
        if r.returncode == 0:
            return True, "reboot"  # DISM thường exit 3010 = reboot required
        err = (r.stderr or r.stdout or f"exit {r.returncode}").strip()
        return False, err[:300]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as e:
        return False, str(e)


def install_wsl() -> tuple[bool, str]:
    """
    Đơn giản: đã có WSL → OK. Chưa có → chạy wsl --install --no-distribution (như Docker hướng dẫn).
    Không DISM / không ép Restart ở đây — Docker installer tự xử lý feature còn thiếu.
    """
    if os.name != "nt":
        return True, "Không cần bước này trên hệ ngoài Windows"

    if is_wsl_ready():
        return True, "WSL đã sẵn sàng"

    def _run_wsl_install(*args: str) -> int:
        quoted = ",".join(f"'{a}'" for a in args)
        ps = (
            f"$p = Start-Process -FilePath 'wsl.exe' "
            f"-ArgumentList {quoted} "
            f"-Verb RunAs -Wait -PassThru -WindowStyle Minimized; "
            f"if ($null -eq $p) {{ exit 1 }}; exit $p.ExitCode"
        )
        r = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-Command",
                ps,
            ],
            capture_output=True,
            text=True,
            timeout=900,
            creationflags=_creationflags_no_window(),
        )
        return int(r.returncode)

    try:
        _run_wsl_install("--install", "--no-distribution")
        time.sleep(2)
        if is_wsl_ready():
            return True, "Đã cài WSL"

        # Fallback máy cũ / thiếu gói online
        _run_wsl_install("--install", "--no-distribution", "--web-download")
        time.sleep(2)
        if is_wsl_ready():
            return True, "Đã cài WSL"

        return False, (
            "Chưa cài được WSL.\n"
            "Đồng ý khi Windows hỏi quyền, rồi bấm «Cài Docker» lại.\n"
            "Hoặc mở PowerShell (Admin) chạy: wsl --install --no-distribution"
        )
    except subprocess.TimeoutExpired:
        return False, "Cài WSL quá lâu — bấm «Cài Docker» lại."
    except Exception as e:
        return False, str(e)


def _which_docker() -> str | None:
    found = shutil.which("docker")
    if found:
        return found
    cli = DOCKER_CLI_DIR / "docker.exe"
    if cli.is_file():
        return str(cli)
    return None


def _docker_registry_ok() -> bool:
    """Registry AppPath — Docker Desktop cần để mở backend."""
    if os.name != "nt":
        return True
    try:
        import winreg

        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(root, DOCKER_DESKTOP_REG):
                    return True
            except OSError:
                continue
    except Exception:
        pass
    return False


def _docker_product_registered() -> bool:
    """Installer đã ghi Uninstall (cài xong product) — Docker 4.x đôi khi quên key Docker Inc."""
    if os.name != "nt":
        return True
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Docker Desktop",
        ):
            return True
    except OSError:
        return False


def _ensure_docker_app_registry() -> bool:
    """
    Bổ sung HKLM\\SOFTWARE\\Docker Inc.\\Docker Desktop\\AppPath nếu installer quên ghi.
    Cần UAC.
    """
    if _docker_registry_ok():
        return True
    if not DOCKER_DESKTOP_EXE.is_file() or os.name != "nt":
        return False
    app = str(DOCKER_DESKTOP_EXE.parent).replace("'", "''")
    ps = (
        f"New-Item -Path 'HKLM:\\SOFTWARE\\Docker Inc.\\Docker Desktop' -Force | Out-Null; "
        f"New-ItemProperty -Path 'HKLM:\\SOFTWARE\\Docker Inc.\\Docker Desktop' "
        f"-Name 'AppPath' -Value '{app}' -PropertyType String -Force | Out-Null; "
        f"New-ItemProperty -Path 'HKLM:\\SOFTWARE\\Docker Inc.\\Docker Desktop' "
        f"-Name 'InstallPath' -Value '{app}' -PropertyType String -Force | Out-Null"
    )
    try:
        cli = Path(r"C:\Program Files\Docker\Docker\InstallerCli.exe")
        if cli.is_file():
            subprocess.run(
                [str(cli), "-i"],
                capture_output=True,
                timeout=120,
                creationflags=_creationflags_no_window(),
            )
        if _docker_registry_ok():
            return True
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                (
                    "Start-Process -FilePath powershell -Verb RunAs -Wait -WindowStyle Hidden "
                    "-ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-Command',"
                    f"'{ps.replace(chr(39), chr(39) + chr(39))}')"
                ),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            creationflags=_creationflags_no_window(),
        )
    except Exception:
        pass
    return _docker_registry_ok()


def is_docker_desktop_installed() -> bool:
    if not DOCKER_DESKTOP_EXE.is_file():
        return False
    if _docker_registry_ok():
        return True
    # Bản 4.89+: Uninstall có nhưng thiếu Docker Inc key → bổ sung rồi coi như đã cài
    if _docker_product_registered():
        return _ensure_docker_app_registry()
    return False


def is_docker_engine_ready(timeout_sec: float = 2.0) -> bool:
    docker = _which_docker()
    if not docker:
        return False
    try:
        r = subprocess.run(
            [docker, "info"],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        return r.returncode == 0
    except Exception:
        return False


def start_docker_desktop() -> bool:
    if not is_docker_desktop_installed():
        return False
    try:
        subprocess.Popen(
            [str(DOCKER_DESKTOP_EXE)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            if os.name == "nt"
            else 0,
        )
        return True
    except Exception:
        return False


def wait_for_docker(timeout_sec: int = 180, poll_sec: float = 2.0) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        if is_docker_engine_ready(timeout_sec=3.0):
            return True
        time.sleep(poll_sec)
    return False


def bundled_image_tar() -> Path | None:
    """Prefer packaged tar next to app / in bundle/."""
    candidates = [
        get_bundle_dir() / "vpn-proxy-pool-v3.tar",
        get_project_root() / "bundle" / "vpn-proxy-pool-v3.tar",
        get_project_root() / "vpn-proxy-pool-v3.tar",  # cạnh exe / cạnh project
        get_project_root() / "packaging" / "dist" / "vpn-proxy-pool-v3.tar",
    ]
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.insert(0, exe_dir / "vpn-proxy-pool-v3.tar")
        candidates.insert(1, exe_dir / "bundle" / "vpn-proxy-pool-v3.tar")
    for p in candidates:
        if p.is_file() and p.stat().st_size > 1_000_000:
            return p
    return None


def image_exists(image: str) -> bool:
    docker = _which_docker()
    if not docker:
        return False
    try:
        r = subprocess.run(
            [docker, "image", "inspect", image],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        return r.returncode == 0
    except Exception:
        return False


def load_bundled_image(image: str = "vpn-proxy-pool:v3") -> tuple[bool, str]:
    if image_exists(image):
        return True, f"Image đã có: {image}"

    tar = bundled_image_tar()
    docker = _which_docker()
    if not docker:
        return False, "Không tìm thấy docker CLI"
    if not tar:
        return False, (
            "Chưa có file image vpn-proxy-pool-v3.tar trong bộ cài.\n"
            "Hãy chạy packaging/build_windows.ps1 trước khi gửi khách."
        )

    try:
        r = subprocess.run(
            [docker, "load", "-i", str(tar)],
            capture_output=True,
            text=True,
            timeout=600,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        if r.returncode != 0:
            return False, (r.stderr or r.stdout or "docker load thất bại").strip()
        # Tag nếu tar chỉ có ID / tên khác
        if not image_exists(image):
            # cố gắng tag latest → v3
            subprocess.run(
                [docker, "tag", "vpn-proxy-pool:latest", image],
                capture_output=True,
                timeout=30,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        if image_exists(image):
            return True, f"Đã nạp image từ {tar.name}"
        return False, f"Đã load tar nhưng chưa thấy tag {image}"
    except Exception as e:
        return False, str(e)


def download_docker_installer(dest: Path, progress_cb=None) -> tuple[bool, str]:
    """
    Tải Docker Desktop Installer.
    progress_cb(downloaded_bytes, total_bytes, speed_bps) — total_bytes=0 nếu không biết.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        import urllib.request

        req = urllib.request.Request(
            DOCKER_INSTALLER_URL,
            headers={"User-Agent": "C2VProxy/1.0"},
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            total = 0
            try:
                total = int(resp.headers.get("Content-Length") or 0)
            except Exception:
                total = 0
            downloaded = 0
            started = time.time()
            chunk_size = 256 * 1024
            with open(dest, "wb") as out:
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    out.write(chunk)
                    downloaded += len(chunk)
                    elapsed = max(0.05, time.time() - started)
                    speed = downloaded / elapsed
                    if callable(progress_cb):
                        try:
                            progress_cb(downloaded, total, speed)
                        except Exception:
                            pass
        if downloaded < 1_000_000:
            return False, f"File tải về quá nhỏ ({downloaded} bytes) — có thể lỗi mạng"
        return True, str(dest)
    except Exception as e:
        return False, str(e)


def _clean_partial_docker() -> None:
    """Gỡ bản Docker dở (có folder/exe nhưng chưa có registry). Cần UAC."""
    if os.name != "nt":
        return
    ps = (
        "Get-Process | Where-Object { $_.ProcessName -match 'Docker' } | "
        "Stop-Process -Force -ErrorAction SilentlyContinue; "
        "Start-Sleep -Seconds 1; "
        "$u = 'C:\\Program Files\\Docker\\Docker\\Docker Desktop Installer.exe'; "
        "if (Test-Path $u) { Start-Process -FilePath $u -ArgumentList 'uninstall','--quiet' -Wait -WindowStyle Hidden -ErrorAction SilentlyContinue }; "
        "Remove-Item -LiteralPath 'C:\\Program Files\\Docker' -Recurse -Force -ErrorAction SilentlyContinue"
    )
    try:
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                (
                    "Start-Process -FilePath powershell -Verb RunAs -Wait -WindowStyle Hidden "
                    "-ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-Command',"
                    f"'{ps.replace(chr(39), chr(39) + chr(39))}')"
                ),
            ],
            capture_output=True,
            text=True,
            timeout=300,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except Exception:
        pass


def run_docker_installer(installer: Path) -> tuple[bool, str]:
    """
    Cài quiet như Backup2. Thành công = có Docker Desktop.exe + registry.
    Nếu Windows đang RebootPending → EnableFeaturesAction treo 0% CPU mãi.
    """
    if not installer.is_file():
        return False, "Thiếu file Docker Desktop Installer"
    if is_docker_desktop_installed():
        return True, "Cài Docker Desktop xong"

    _clear_docker_install_state()

    # Bản dở: có file nhưng chưa Uninstall + chưa registry → dọn rồi cài lại
    if DOCKER_DESKTOP_EXE.is_file() and not _docker_registry_ok():
        if _docker_product_registered() and _ensure_docker_app_registry():
            return True, "Cài Docker Desktop xong"
        _clean_partial_docker()
        _clear_docker_install_state()
        if DOCKER_DESKTOP_EXE.is_file() and not _docker_registry_ok() and not _docker_product_registered():
            return False, (
                "Docker cài dở trên máy — không gỡ được tự động.\n"
                "Chạy reset_docker_wsl_test.bat rồi «Cài Docker» lại."
            )

    try:
        proc = subprocess.Popen(
            [str(installer), "install", "--quiet", "--accept-license"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.time() + 1800
        while time.time() < deadline:
            if is_docker_desktop_installed():
                return True, "Cài Docker Desktop xong"
            code = proc.poll()
            if code is not None:
                for _ in range(15):
                    if DOCKER_DESKTOP_EXE.is_file() and (
                        _docker_registry_ok()
                        or _docker_product_registered()
                    ):
                        if _ensure_docker_app_registry() or is_docker_desktop_installed():
                            return True, "Cài Docker Desktop xong"
                    if is_docker_desktop_installed():
                        return True, "Cài Docker Desktop xong"
                    time.sleep(2)
                if is_docker_desktop_installed():
                    return True, "Cài Docker Desktop xong"
                if code != 0:
                    return False, f"exit {code}"
                if windows_reboot_pending():
                    return False, (
                        "Docker cần khởi động lại máy để xong bước Windows.\n"
                        "Restart máy, mở app, bấm «Cài Docker» hoặc «Kiểm tra lại»."
                    )
                return False, (
                    "Installer thoát nhưng Docker chưa ghi registry.\n"
                    "Bấm «Cài Docker» lại (đồng ý UAC) hoặc cài tay từ «Mở trang tải Docker»."
                )
            time.sleep(2)
        if is_docker_desktop_installed():
            return True, "Cài Docker Desktop xong"
        return False, "Cài Docker quá lâu — bấm Kiểm tra lại hoặc cài tay từ trang tải."
    except Exception as e:
        if is_docker_desktop_installed():
            return True, "Cài Docker Desktop xong"
        return False, str(e)


def open_docker_download_page() -> None:
    import webbrowser

    webbrowser.open("https://www.docker.com/products/docker-desktop/")


def probe_status(image: str = "vpn-proxy-pool:v3") -> BootstrapStatus:
    st = BootstrapStatus()
    st.wsl_ready = is_wsl_ready() if os.name == "nt" else True
    st.docker_installed = is_docker_desktop_installed()
    st.docker_running = is_docker_engine_ready() if st.docker_installed else False
    st.image_ready = image_exists(image) if st.docker_running else False

    if os.name == "nt" and not st.wsl_ready and not st.docker_installed:
        st.message = "Chưa sẵn sàng"
        st.detail = (
            "Bấm «Cài Docker» — app sẽ cài WSL (nếu chưa có),\n"
            "rồi mới cài Docker."
        )
    elif not st.docker_installed:
        # Phân biệt chưa cài vs bản dở (có exe, thiếu registry)
        if DOCKER_DESKTOP_EXE.is_file() and not _docker_registry_ok():
            st.message = "Docker cài chưa xong"
            st.detail = (
                "Phát hiện Docker dở trên máy.\n"
                "Bấm «Cài Docker» — app sẽ dọn rồi cài lại (cần đồng ý quyền)."
            )
        else:
            st.message = "Chưa cài Docker"
            st.detail = (
                "C2V Proxy cần Docker để chạy VPN proxy.\n"
                "Bấm «Cài Docker» — lần đầu có thể mất vài phút."
            )
    elif not st.docker_running:
        st.message = "Docker chưa chạy"
        if not st.wsl_ready:
            st.detail = (
                "Docker đã cài nhưng thiếu thành phần cần thiết —\n"
                "bấm «Cài Docker» rồi «Khởi động Docker»."
            )
        else:
            st.detail = "Bấm «Khởi động Docker» rồi đợi biểu tượng Docker ổn định."
    elif not st.image_ready:
        st.message = "Thiếu image VPN"
        st.detail = "Bấm «Nạp image» để nạp image từ bộ cài."
    else:
        st.message = "Sẵn sàng"
        st.detail = "Docker OK · Image OK"
    return st
