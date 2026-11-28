"""Tài liệu API local — khách gọi trên máy mình, không cần server remote."""

from __future__ import annotations

import webbrowser

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from app.local_api import (
    base_url,
    current_port,
    is_running,
    restart_local_api,
    start_local_api,
)
from desktop.theme import APP_NAME

DOCS_HTML = """
<html>
<head>
<style>
  body {{ font-family: 'Segoe UI', sans-serif; color: #0f172a; background: #ffffff; line-height: 1.5; }}
  h2 {{ color: #1d4ed8; margin-top: 18px; font-weight: 800; }}
  h3 {{ color: #0f172a; margin-top: 14px; font-weight: 700; }}
  code, pre {{ background: #f1f5f9; color: #0f172a; border-radius: 6px; font-family: Consolas, monospace; }}
  code {{ padding: 2px 6px; font-weight: 600; }}
  pre {{ padding: 12px; overflow-x: auto; border: 1.5px solid #cbd5e1; font-weight: 600; }}
  .base {{ color: #15803d; font-size: 15px; font-weight: 800; }}
  .muted {{ color: #334155; font-weight: 500; }}
  table {{ border-collapse: collapse; width: 100%; margin: 8px 0 16px; }}
  th, td {{ border: 1.5px solid #cbd5e1; padding: 8px 10px; text-align: left; }}
  th {{ background: #f1f5f9; color: #0f172a; font-weight: 800; }}
  .method {{ font-weight: 800; color: #1d4ed8; }}
</style>
</head>
<body>
  <p class="muted">API chạy trên máy đang mở {app}. Tool / script gọi
  <span class="base">{base}</span>.</p>

  <h2>Base URL</h2>
  <p class="base">{base}</p>
  <p class="muted">Swagger: <a href="{base}/docs" style="color:#2563eb; font-weight:700;">{base}/docs</a>
  · Health: <code>GET {base}/health</code></p>

  <h2>Endpoints chính</h2>
  <table>
    <tr><th>Method</th><th>Path</th><th>Mô tả</th></tr>
    <tr><td class="method">GET</td><td><code>/health</code></td><td>Kiểm tra API + Docker</td></tr>
    <tr><td class="method">GET</td><td><code>/api/proxies</code></td><td>Danh sách proxy</td></tr>
    <tr><td class="method">GET</td><td><code>/api/proxies/{{id}}</code></td><td>Chi tiết 1 proxy</td></tr>
    <tr><td class="method">POST</td><td><code>/api/proxies/{{id}}/start</code></td><td>Mở (start) proxy</td></tr>
    <tr><td class="method">POST</td><td><code>/api/proxies/{{id}}/stop</code></td><td>Đóng (stop) proxy</td></tr>
    <tr><td class="method">POST</td><td><code>/api/proxies/{{id}}/restart</code></td><td>Restart</td></tr>
    <tr><td class="method">POST</td><td><code>/api/proxies/{{id}}/rotate</code></td><td>Xoay server VPN</td></tr>
    <tr><td class="method">POST</td><td><code>/api/proxies/{{id}}/check-ip</code></td><td>Check IP qua proxy</td></tr>
    <tr><td class="method">DELETE</td><td><code>/api/proxies/{{id}}</code></td><td>Xóa proxy</td></tr>
    <tr><td class="method">POST</td><td><code>/api/proxies/start-all</code></td><td>Start tất cả</td></tr>
    <tr><td class="method">POST</td><td><code>/api/proxies/stop-all</code></td><td>Stop tất cả</td></tr>
    <tr><td class="method">POST</td><td><code>/api/proxies/delete-bulk</code></td><td>Xóa nhiều proxy theo ids</td></tr>
    <tr><td class="method">POST</td><td><code>/api/proxies/sync-status</code></td><td>Đồng bộ status với Docker</td></tr>
    <tr><td class="method">GET</td><td><code>/api/settings</code></td><td>Settings (LAN, Docker, key flags…)</td></tr>
    <tr><td class="method">PATCH</td><td><code>/api/settings</code></td><td>Cập nhật key Nord/Surf/PIA/Express</td></tr>
    <tr><td class="method">GET</td><td><code>/api/configs</code></td><td>Danh sách config .ovpn đã import</td></tr>
    <tr><td class="method">GET</td><td><code>/api/catalog/providers</code></td><td>Nhà cung cấp VPN</td></tr>
    <tr><td class="method">GET</td><td><code>/api/catalog/{{provider}}/countries</code></td><td>Quốc gia (vd pia)</td></tr>
    <tr><td class="method">GET</td><td><code>/api/catalog/{{provider}}/factories?country=jp</code></td><td>Nhà máy UDP</td></tr>
    <tr><td class="method">POST</td><td><code>/api/catalog/create</code></td><td>Tạo (+ xoay/auto_start một phát)</td></tr>
  </table>

  <h2>Tạo + xoay country + start</h2>
  <pre>POST {base}/api/catalog/create
{{
  "provider": "nord",
  "factories": [{{"factory_id": "…"}}],
  "mode": "rotate",
  "rotate_strategy": "country",
  "rotate_country": "kr",
  "rotate_interval_seconds": 300,
  "auto_start": true
}}</pre>
  <p class="muted">strategy: random | country | pool · optional header X-API-Key ·
  start/rotate async: <code>?async=true</code> rồi <code>GET /api/jobs/{{id}}</code> ·
  lọc: <code>GET /api/proxies?provider=surfshark&amp;status=running&amp;country=kr</code></p>

  <h2>Ví dụ catalog</h2>
  <pre>GET {base}/api/catalog/providers
GET {base}/api/catalog/pia/countries
GET {base}/api/catalog/pia/factories?country=jp
POST {base}/api/catalog/create
Body: {{"provider":"pia","factories":[{{"factory_id":"tokyo"}}]}}</pre>

  <h2>Ví dụ nhanh</h2>
  <h3>PowerShell</h3>
  <pre>Invoke-RestMethod {base}/health
Invoke-RestMethod {base}/api/proxies
Invoke-RestMethod -Method POST {base}/api/proxies/1/start</pre>

  <h3>curl</h3>
  <pre>curl {base}/health
curl {base}/api/proxies
curl -X POST {base}/api/proxies/1/start</pre>

  <h3>Python</h3>
  <pre>import httpx
r = httpx.get("{base}/api/proxies")
print(r.json())
httpx.post("{base}/api/proxies/1/start")</pre>

  <p class="muted">Phải mở {app} thì API mới chạy. Tắt app = API tắt.
  Có thể đổi port bằng nút <b>Đổi port API</b>.</p>
</body>
</html>
"""


class ApiDocsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} — Tài liệu API")
        self.setMinimumSize(720, 560)
        self.resize(780, 620)

        url = start_local_api() if not is_running() else base_url()

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)

        head = QLabel("Tài liệu API")
        head.setObjectName("pageTitle")
        root.addWidget(head)

        self.lbl_url = QLabel(f"Base URL: {url}")
        self.lbl_url.setStyleSheet("color:#15803d; font-weight:800; font-size:14.5px;")
        self.lbl_url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        root.addWidget(self.lbl_url)

        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        root.addWidget(self.browser, 1)
        self._refresh_docs()

        row = QHBoxLayout()
        btn_swagger = QPushButton("Mở Swagger (/docs)")
        btn_swagger.setObjectName("btnCreate")
        btn_swagger.setCursor(Qt.PointingHandCursor)
        btn_swagger.clicked.connect(lambda: webbrowser.open(f"{base_url()}/docs"))
        row.addWidget(btn_swagger)

        btn_change = QPushButton("Đổi port API")
        btn_change.setCursor(Qt.PointingHandCursor)
        btn_change.setToolTip("Đổi cổng API (mặc định 8765), lưu lại cho lần sau")
        btn_change.clicked.connect(self._change_port)
        row.addWidget(btn_change)

        btn_copy = QPushButton("Copy Base URL")
        btn_copy.clicked.connect(self._copy_url)
        row.addWidget(btn_copy)
        row.addStretch()

        btn_close = QPushButton("Đóng")
        btn_close.clicked.connect(self.accept)
        row.addWidget(btn_close)
        root.addLayout(row)

    def _refresh_docs(self):
        url = base_url()
        self.lbl_url.setText(f"Base URL: {url}")
        self.browser.setHtml(DOCS_HTML.format(app=APP_NAME, base=url))

    def _copy_url(self):
        QApplication.clipboard().setText(base_url())
        self.lbl_url.setText(f"Base URL: {base_url()}  ·  đã copy")

    def _change_port(self):
        port, ok = QInputDialog.getInt(
            self,
            "Đổi port API",
            "Port mới (1024–65535):",
            value=current_port(),
            min=1024,
            max=65535,
        )
        if not ok:
            return
        if port == current_port() and is_running():
            QMessageBox.information(self, APP_NAME, f"API đang chạy sẵn tại port {port}.")
            return
        try:
            url = restart_local_api(port)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Không đổi được port:\n{e}")
            return
        self._refresh_docs()
        parent = self.parent()
        if parent is not None and hasattr(parent, "statusbar"):
            parent.statusbar.showMessage(f"API local: {url}", 8000)
        QMessageBox.information(
            self,
            APP_NAME,
            f"Đã đổi API sang:\n{url}\n\nDùng Base URL mới trong tool/script.",
        )
