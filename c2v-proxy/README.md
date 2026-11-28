<p align="center">
  <img src="docs/c2v-proxy.png" alt="C2V Proxy" width="160">
</p>

<h1 align="center">C2V Proxy</h1>

<p align="center">
  VPN → Local SOCKS5 Proxy Pool
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-blue">
  <img alt="Platform" src="https://img.shields.io/badge/Platform-Windows-0078D6">
  <img alt="UI" src="https://img.shields.io/badge/UI-PyQt5-41CD52">
  <img alt="Docker" src="https://img.shields.io/badge/Docker-required-2496ED">
</p>

Ứng dụng desktop (PyQt5): biến kết nối **OpenVPN** (NordVPN / Surfshark / PIA / ExpressVPN) thành nhiều **SOCKS5 proxy local**, mỗi proxy một IP riêng qua Docker.

## Giao diện

<p align="center">
  <img src="docs/app-ui.png" alt="C2V Proxy UI" width="900">
</p>

<p align="center"><em>App đang chạy — góc dưới phải có <strong>Docker: OK</strong></em></p>

## Docker phải sẵn sàng

Proxy chạy trong Docker. Mở **Docker Desktop** và kiểm tra thanh dưới cùng:

### Đúng — Engine running

<p align="center">
  <img src="docs/docker-engine-running.png" alt="Docker Engine running" width="900">
</p>

<p align="center"><em>Phải thấy <strong>Engine running</strong> (chấm xanh) mới Start proxy được.</em></p>

### Sai — chưa bật ảo hóa / engine dừng

<p align="center">
  <img src="docs/docker-virtualization-error.png" alt="Docker virtualization error" width="900">
</p>

<p align="center"><em>Nếu thấy <strong>Virtualization support not detected</strong> / Engine stopped: bật VT-x/AMD-V trong BIOS và WSL2 / Virtual Machine Platform, rồi mở lại Docker.</em></p>

## Yêu cầu

- Windows 10/11 (khuyến nghị)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (cần bật ảo hóa / WSL2)
- Python 3.10+ (khi chạy từ source)
- Tài khoản VPN có **OpenVPN service credentials** + file `.ovpn` (UDP)

## Chạy nhanh (Windows)

1. Cài Docker Desktop, đợi engine sẵn sàng (biểu tượng Docker ổn định).
2. Mở PowerShell / CMD tại thư mục project:

```bat
cd backend
pip install -r requirements.txt
cd ..
run_desktop.bat
```

Hoặc:

```bat
python desktop\main.py
```

3. Lần đầu app hiện bảng **Chuẩn bị môi trường**:
   - Cài / khởi động Docker nếu thiếu
   - Nạp hoặc build image `vpn-proxy-pool:latest` (xem mục Docker image bên dưới)
4. Trong app: chọn nhà cung cấp → nhập credentials → chọn quốc gia / nhà máy → tạo & Start proxy.

## Credentials VPN

Không dùng email/password đăng nhập app VPN. Dùng **manual / service credentials** (username/password OpenVPN riêng).

| Nhà cung cấp | Lấy key / config |
|--------------|------------------|
| NordVPN | [Manual configuration](https://my.nordaccount.com/dashboard/nordvpn/manual-configuration/) |
| Surfshark | [OpenVPN manual setup](https://my.surfshark.com/vpn/manual-setup/main/openvpn) |
| ExpressVPN | [Manual setup](https://portal.expressvpn.com/setup#manual) |
| PIA | User/pass OpenVPN do PIA cấp trong tài khoản |

Link lấy key cũng hiện trên bảng thiết lập lần đầu trong app. Có thể điền vào `.env` (copy từ `.env.example`) hoặc nhập trên giao diện.

## File OpenVPN (catalog)

App **không kèm sẵn** file `.ovpn`. Bạn tự tải từ dashboard nhà cung cấp, rồi bỏ vào thư mục cạnh app (tạo folder nếu chưa có):

```
nordvpn_ovpn/
surfshark_ovpn/
pia_ovpn/
expressvpn_ovpn/
```

Ưu tiên file **UDP**. App quét folder → chọn Quốc gia / Nhà máy. Cũng có thể **Import** `.ovpn` / `.conf` trong UI.

### NordVPN — tải .ovpn

1. Đăng nhập: [Manual configuration](https://my.nordaccount.com/dashboard/nordvpn/manual-configuration/)
2. Lấy **Service credentials** (Username / Password) — dùng trong app, không dùng email login Nord.
3. Tải config OpenVPN theo server/quốc gia cần (chọn **UDP** nếu có).
4. Copy các file `.ovpn` vào thư mục `nordvpn_ovpn/` (có thể để trong `ovpn_udp/` bên trong).

### Surfshark — tải .ovpn

1. Đăng nhập: [OpenVPN manual setup](https://my.surfshark.com/vpn/manual-setup/main/openvpn)
2. Tạo / xem **credentials** manual OpenVPN.
3. Tải file config theo location — chọn bản **UDP** (tên thường có `_udp`).
4. Bỏ vào `surfshark_ovpn/`.

### ExpressVPN — tải .ovpn

1. Đăng nhập: [Manual setup](https://portal.expressvpn.com/setup#manual)
2. Chọn **OpenVPN**, lấy username/password manual.
3. Tải từng location cần dùng (UDP).
4. Bỏ vào `expressvpn_ovpn/`.

### PIA — tải .ovpn

1. Đăng nhập tài khoản PIA → phần cấu hình **OpenVPN** / download config.
2. Lấy **User / Pass** OpenVPN do PIA cấp (hiện trong tài khoản).
3. Tải file `.ovpn` (UDP) theo region.
4. Bỏ vào `pia_ovpn/` (thường kèm thư mục `ovpn_udp/` cũng được).

Sau khi có file trong đúng folder → mở app → chọn nhà cung cấp → chọn quốc gia / nhà máy → **Tạo proxy**.

## Docker image

Proxy chạy trong container image `vpn-proxy-pool:latest`.

**Cách nhanh (có sẵn trong `bundle/`):**

- `bundle/vpn-proxy-pool-v3.tar` — trong app bấm **Nạp image**
- Docker Desktop: trong app bấm **Cài Docker** (app tự tải) hoặc cài từ [docker.com](https://www.docker.com/products/docker-desktop/)

**Cách build từ source** (nếu không dùng file `.tar`):

```bat
docker build -t vpn-proxy-pool:latest .\docker\vpn-proxy
```

Dockerfile: `docker/vpn-proxy/` (OpenVPN + 3proxy).

## Dùng proxy sau khi Start

Mặc định (đổi trong Settings / `.env`):

```
socks5://proxyuser:proxypass@127.0.0.1:30001
```

LAN (nếu bật Allow LAN), thay bằng IP máy bạn:

```
socks5://proxyuser:proxypass@192.168.x.x:30001
```

Test nhanh:

```bat
curl --proxy socks5://proxyuser:proxypass@127.0.0.1:30001 https://api.ipify.org
```

## Chức năng chính (Desktop)

- Chọn nhà cung cấp: Nord / Surfshark / PIA / Express
- Catalog theo quốc gia + nhà máy UDP
- Tạo nhiều proxy, Start / Stop / Check IP / Copy
- Static hoặc xoay (rotate) config
- Settings credentials + user/pass proxy + Allow LAN
- API local trên máy (xem **Tài liệu API** trong sidebar app)

## Cấu trúc thư mục

```
├── desktop/           # Giao diện PyQt5
├── backend/           # Logic + Docker manager + API local
├── docker/vpn-proxy/  # Image OpenVPN + SOCKS5
├── bundle/            # Image .tar nạp nhanh (tùy chọn)
├── nordvpn_ovpn/      # (tự tạo) file .ovpn Nord — tải từ dashboard
├── surfshark_ovpn/    # (tự tạo) file .ovpn Surfshark
├── pia_ovpn/          # (tự tạo) file .ovpn PIA
├── expressvpn_ovpn/   # (tự tạo) file .ovpn ExpressVPN
├── C2V_Proxy.py       # Entry chạy từ thư mục gốc
├── run_desktop.bat
└── .env.example
```

Bốn thư mục `*_ovpn/` **không có sẵn trong repo** — bạn tạo cạnh app rồi bỏ file `.ovpn` (UDP) vào (xem mục File OpenVPN ở trên).

## API local (tùy chọn)

Khi app chạy, backend mở API local trên máy (port ghi trên status bar).  
Nếu đặt `API_KEY` trong settings / `.env`, gửi header `X-API-Key`.

Docs nhanh: nút **Tài liệu API** trong app, hoặc `http://127.0.0.1:<port>/docs` khi API đã lên.

## Lưu ý

- Cần **ảo hóa** (VT-x / AMD-V) + WSL2 / Virtual Machine Platform để Docker Desktop chạy.
- Đổi `DEFAULT_PROXY_USER` / `DEFAULT_PROXY_PASS` trước khi mở LAN.
- Không commit file `.env` (đã có trong `.gitignore`).

