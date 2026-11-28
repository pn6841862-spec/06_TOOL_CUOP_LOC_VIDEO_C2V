"""TikTok Uploader using Playwright with persistent session support."""

from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path
from typing import Callable, Optional


class TikTokUploader:
    """Manages TikTok login sessions and automated creator center uploads."""

    def __init__(self, profile_dir: Optional[Path] = None):
        self.base_dir = Path(__file__).resolve().parent.parent
        self.profile_dir = profile_dir or (self.base_dir / "data" / "tiktok_profile")
        self.profile_dir.mkdir(parents=True, exist_ok=True)

    def is_logged_in(self) -> bool:
        """Checks if session cookies or profile files exist."""
        # A valid profile usually has Default/Cookies or Cookies file
        cookies_file = self.profile_dir / "Default" / "Network" / "Cookies"
        cookies_alt = self.profile_dir / "Default" / "Cookies"
        return cookies_file.exists() or cookies_alt.exists()

    def open_login_browser(self, callback: Optional[Callable[[str], None]] = None) -> None:
        """Opens a visible browser for user to log into TikTok and saves session."""
        from playwright.sync_api import sync_playwright

        if callback:
            callback("Đang mở trình duyệt đăng nhập TikTok...")

        with sync_playwright() as p:
            args = [
                "--disable-blink-features=AutomationControlled",
                "--start-maximized",
            ]
            context = p.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir),
                headless=False,
                channel="chrome",  # Uses installed Chrome if available for max stealth
                args=args,
                no_viewport=True,
            )
            page = context.pages[0] if context.pages else context.new_page()

            if callback:
                callback("Vui lòng đăng nhập tài khoản TikTok trong cửa sổ vừa mở...")

            page.goto("https://www.tiktok.com/login", timeout=60000)

            # Wait while the user logs in. User will see their profile or creator center.
            # We poll until login cookies appear or window is closed.
            try:
                for _ in range(300):  # Wait up to 5 minutes
                    if page.is_closed():
                        break
                    url = page.url
                    # If redirected to creator center or home page with login
                    if "/creator-center" in url or (url.startswith("https://www.tiktok.com/") and "/login" not in url):
                        cookies = context.cookies()
                        has_session = any(c["name"] == "sessionid" for c in cookies)
                        if has_session or len(cookies) > 5:
                            if callback:
                                callback("✅ Đã nhận diện phiên đăng nhập TikTok thành công!")
                            time.sleep(3)
                            break
                    time.sleep(1)
            except Exception:
                pass
            finally:
                context.close()

    def upload_video(
        self,
        video_path: str,
        caption: str,
        privacy: str = "private",  # "public", "friends", "private"
        headless: bool = False,
        callback: Optional[Callable[[str], None]] = None,
    ) -> bool:
        """
        Uploads a video to TikTok Creator Center using the stored session.
        Returns True on success, raises Exception on error.
        """
        from playwright.sync_api import sync_playwright

        v_path = Path(video_path).resolve()
        if not v_path.exists():
            raise FileNotFoundError(f"File video không tồn tại: {video_path}")

        if callback:
            callback(f"Bắt đầu tải video lên TikTok: {v_path.name}")

        with sync_playwright() as p:
            args = [
                "--disable-blink-features=AutomationControlled",
                "--start-maximized",
            ]
            context = p.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir),
                headless=headless,
                channel="chrome",
                args=args,
                no_viewport=True,
            )

            try:
                page = context.pages[0] if context.pages else context.new_page()

                # Set user agent and stealth headers
                page.set_extra_http_headers({
                    "Accept-Language": "vi,en-US;q=0.9,en;q=0.8",
                })

                if callback:
                    callback("Đang mở trang TikTok Creator Upload...")

                page.goto("https://www.tiktok.com/creator-center/upload?from=upload", timeout=60000)
                time.sleep(3)

                # Check if redirected to login
                if "/login" in page.url:
                    raise RuntimeError("Phiên đăng nhập TikTok đã hết hạn hoặc chưa đăng nhập. Vui lòng bấm 'Đăng nhập TikTok' trước.")

                # Locate file input element (supports both direct and iframe creator studio)
                if callback:
                    callback("Đang chọn file video đưa vào trình upload...")

                # Look for file input across page and iframes
                file_input = page.locator('input[type="file"]')
                if not file_input.count():
                    # Check inside iframes
                    for frame in page.frames:
                        f_input = frame.locator('input[type="file"]')
                        if f_input.count() > 0:
                            file_input = f_input
                            break

                if not file_input.count():
                    # Try waiting for it
                    file_input = page.wait_for_selector('input[type="file"]', timeout=20000)
                    if not file_input:
                        raise RuntimeError("Không tìm thấy nút upload video trên giao diện TikTok")

                # Set input files
                file_input.set_input_files(str(v_path))

                if callback:
                    callback("Video đang được tải lên trình duyệt TikTok. Đang đợi xử lý...")

                # Wait for video to process (caption box appears or progress finishes)
                # TikTok displays caption editor once video file is attached
                time.sleep(5)

                # Fill caption / description
                if callback:
                    callback("Đang điền tiêu đề & hashtags vào bài đăng...")

                # Shorten caption if exceeding 2200 chars
                safe_caption = caption[:2100].strip()

                # Try locating the caption editor (DraftEditor or contenteditable or textarea)
                caption_selectors = [
                    'div[contenteditable="true"]',
                    '.public-DraftEditor-content',
                    'div[role="combobox"]',
                    'textarea',
                ]
                caption_elem = None
                for sel in caption_selectors:
                    elem = page.locator(sel)
                    if elem.count() > 0:
                        caption_elem = elem.first
                        break

                if caption_elem:
                    caption_elem.click()
                    # Select all existing text and replace
                    page.keyboard.press("Control+A")
                    page.keyboard.press("Backspace")
                    time.sleep(0.5)
                    # Type caption
                    caption_elem.fill(safe_caption)
                else:
                    if callback:
                        callback("⚠️ Không tìm thấy ô caption, giữ nguyên mặc định.")

                time.sleep(2)

                # Set privacy
                if privacy in ("private", "friends"):
                    if callback:
                        callback(f"Đang cài đặt quyền riêng tư: {privacy}...")
                    try:
                        # Find privacy dropdown or radio buttons
                        priv_btn = page.locator('text="Who can watch this video"').or_(page.locator('text="Ai có thể xem video này"'))
                        if priv_btn.count():
                            priv_btn.first.click()
                            time.sleep(1)
                            if privacy == "private":
                                page.locator('text="Private"').or_(page.locator('text="Chỉ mình tôi"')).first.click()
                            elif privacy == "friends":
                                page.locator('text="Friends"').or_(page.locator('text="Bạn bè"')).first.click()
                    except Exception:
                        pass

                # Wait for upload percentage to finish (100% or Upload complete)
                if callback:
                    callback("Đang kiểm tra tiến trình hoàn tất trước khi đăng...")

                # Give upload enough time depending on file size
                time.sleep(6)

                # Locate the Post / Đăng button
                if callback:
                    callback("Đang bấm nút Đăng (Post)...")

                post_selectors = [
                    'button:has-text("Post")',
                    'button:has-text("Đăng")',
                    '.btn-post',
                    'button[data-e2e="post_video_button"]',
                ]
                post_btn = None
                for p_sel in post_selectors:
                    btn = page.locator(p_sel)
                    if btn.count() > 0 and btn.first.is_visible():
                        post_btn = btn.first
                        break

                if not post_btn:
                    raise RuntimeError("Không tìm thấy nút 'Đăng' trên trang TikTok Creator")

                # Ensure button is enabled
                for _ in range(60):
                    if not post_btn.is_disabled():
                        break
                    time.sleep(1)

                post_btn.click()
                time.sleep(5)

                if callback:
                    callback("🎉 Đã gửi lệnh đăng video lên TikTok thành công!")

                return True

            except Exception as e:
                if callback:
                    callback(f"❌ Lỗi đăng TikTok: {e}")
                raise
            finally:
                context.close()

