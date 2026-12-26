#!/usr/bin/env python3
"""Record demo walkthrough videos for the 1807 H5 prebuild (Playwright + ffmpeg).

Assumes mock on :8000 and frontend on :5173 are already running
(e.g. `docker compose up -d --build`). Writes WebM (and MP4 when ffmpeg is
available) to tests/recordings/.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = os.environ.get("E2E_BASE_URL", "http://127.0.0.1:5173")
REC = Path(os.environ.get("REC_DIR", str(Path(__file__).resolve().parent / "recordings")))
REC.mkdir(parents=True, exist_ok=True)


def wait_screen(page, text):
    page.get_by_text(text, exact=False).first.wait_for(timeout=8000)


def save_video(page, context, name):
    context.close()
    src = Path(page.video.path())
    dst = REC / f"{name}.webm"
    if dst.exists():
        dst.unlink()
    shutil.move(str(src), str(dst))
    mp4 = dst.with_suffix(".mp4")
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        subprocess.run(
            [ffmpeg, "-y", "-loglevel", "error", "-i", str(dst),
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)],
            check=True,
        )
    print(f"RECORDED {name}: {dst.name} ({dst.stat().st_size} bytes)"
          + (f", {mp4.name} ({mp4.stat().st_size} bytes)" if mp4.exists() else ""))


def record_main(browser):
    ctx = browser.new_context(
        viewport={"width": 390, "height": 844},
        record_video_dir=str(REC / "_tmp_main"),
        record_video_size={"width": 390, "height": 844},
    )
    page = ctx.new_page()
    page.goto(f"{BASE}/?source_channel=poster", wait_until="networkidle")
    page.wait_for_timeout(1400)  # consent screen + AI banner
    page.locator("input[type=checkbox]").check()
    page.wait_for_timeout(700)
    page.get_by_role("button", name="同意并开始报名").click()
    wait_screen(page, "报名对话")
    page.wait_for_timeout(1000)
    values = ["张三", "13800000000", "1998-06", "高新区", "全职", "有", "有"]
    for value in values:
        page.locator("#chat-input").fill(value)
        page.get_by_role("button", name="发送").click()
        page.wait_for_timeout(850)
    wait_screen(page, "信息已收集完成")
    page.wait_for_timeout(900)
    page.locator("#chat-input").fill("报名政策是什么？")
    page.get_by_role("button", name="发送").click()
    wait_screen(page, "政策回答卡")
    page.wait_for_timeout(1600)
    page.get_by_role("button", name="查看站点 / 预约").click()
    wait_screen(page, "选择站点和时段")
    page.wait_for_timeout(1200)
    page.locator('input[name="station"]').first.check()
    page.wait_for_timeout(500)
    page.get_by_role("button", name="09:00").click()
    page.wait_for_timeout(500)
    page.get_by_role("button", name="确认预约").click()
    wait_screen(page, "预约成功")
    page.wait_for_timeout(1600)
    page.get_by_role("button", name="个人信息").click()
    wait_screen(page, "我的信息")
    page.wait_for_timeout(1400)
    page.get_by_role("button", name="联系人工").click()
    wait_screen(page, "已转人工")
    page.wait_for_timeout(1200)
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="撤回授权并删除").click()
    wait_screen(page, "报名前请先阅读告知同意")
    page.wait_for_timeout(1400)
    save_video(page, ctx, "1807-main-flow")
    print("PASS main flow recording: consent -> 7 fields -> policy -> station -> booking -> result -> self-service -> revoke")


def record_offline(browser):
    ctx = browser.new_context(
        viewport={"width": 390, "height": 844},
        record_video_dir=str(REC / "_tmp_offline"),
        record_video_size={"width": 390, "height": 844},
    )
    page = ctx.new_page()
    page.goto(f"{BASE}/?source_channel=poster", wait_until="networkidle")
    page.wait_for_timeout(800)
    page.locator("input[type=checkbox]").check()
    page.get_by_role("button", name="同意并开始报名").click()
    wait_screen(page, "报名对话")
    page.locator("#chat-input").fill("张三")
    page.get_by_role("button", name="发送").click()
    page.wait_for_timeout(1200)
    ctx.set_offline(True)
    page.wait_for_timeout(10000)  # 10-second offline period
    ctx.set_offline(False)
    page.wait_for_timeout(500)
    page.reload(wait_until="networkidle")
    wait_screen(page, "已从本地恢复上次会话与进度")
    page.wait_for_timeout(1200)
    page.locator("#chat-input").fill("13800000000")
    page.get_by_role("button", name="发送").click()
    page.wait_for_timeout(1200)
    assert "报名进度 2/7" in page.locator(".progress-meta").inner_text()
    save_video(page, ctx, "1807-offline-10s")
    print("PASS offline 10s recording: 1/7 restored from local storage and continued to 2/7")


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        record_main(browser)
        record_offline(browser)
        browser.close()
    for tmp in ("_tmp_main", "_tmp_offline"):
        shutil.rmtree(REC / tmp, ignore_errors=True)
    print("RESULT: PASS (demo recordings saved)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
