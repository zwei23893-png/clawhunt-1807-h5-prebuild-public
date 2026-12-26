#!/usr/bin/env python3
"""Playwright E2E for the 1807 H5 prebuild (assumes mock on :8000 and preview on :4173)."""
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = os.environ.get("E2E_BASE_URL", "http://127.0.0.1:5173")
SHOTS = Path(os.environ.get("E2E_SHOTS_DIR", str(Path(__file__).resolve().parent / "screenshots")))
SHOTS.mkdir(parents=True, exist_ok=True)


def banner_ok(page, screen):
    text = page.locator(".ai-banner").inner_text()
    assert "本服务由 AI 提供" in text and "可随时转人工" in text, f"AI banner missing on {screen}"
    print(f"PASS AI identity banner visible on {screen}")


def wait_screen(page, text):
    page.get_by_text(text, exact=False).first.wait_for(timeout=8000)


def main():
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 390, "height": 844})
        page = context.new_page()
        page.goto(f"{BASE}/?source_channel=poster", wait_until="networkidle")

        banner_ok(page, "consent")
        page.evaluate("document.documentElement.style.fontSize='24px'")
        page.wait_for_timeout(200)
        assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth"), "consent overflow at 150%"
        page.screenshot(path=str(SHOTS / "consent-150pct-390.png"), full_page=True)
        page.evaluate("document.documentElement.style.fontSize='16px'")
        assert page.locator("input[type=checkbox]").count() == 1
        assert page.get_by_role("button", name="同意并开始报名").is_disabled(), "start must be disabled before consent"
        print("PASS consent gate: start button disabled before checkbox")
        page.get_by_role("button", name="不同意").click()
        wait_screen(page, "您已拒绝授权")
        print("PASS decline consent exit is available")
        page.locator("input[type=checkbox]").check()
        with page.expect_request(lambda r: r.url.endswith("/api/v1/consent") and r.method == "POST") as req_info:
            page.get_by_role("button", name="同意并开始报名").click()
        wait_screen(page, "报名对话")
        banner_ok(page, "chat")
        consent_payload = req_info.value.post_data_json
        assert consent_payload.get("accepted") is True
        assert consent_payload.get("consent_version") == "v1" and consent_payload.get("consent_at")
        print("PASS consent request carries version and timestamp")
        page.wait_for_timeout(120)
        saved = page.evaluate("JSON.parse(localStorage.getItem('ch1807_prebuild_state_v1')||'{}')")
        assert saved.get("consentAt"), "consent timestamp must be stored and sent"
        print("PASS consent timestamp stored after consent")
        assert page.get_by_role("button", name="查看站点 / 预约").is_disabled(), "booking must wait for 7 fields"
        print("PASS booking button disabled before 7 registration fields")

        values = ["张三", "13800000000", "1998-06", "高新区", "全职", "有", "有"]
        for idx, value in enumerate(values, start=1):
            page.locator("#chat-input").fill(value)
            page.get_by_role("button", name="发送").click()
            page.wait_for_timeout(120)
            if idx == 1:
                assert "手机号" in page.locator(".chat-list").inner_text(), "Chinese field label expected"
        wait_screen(page, "信息已收集完成")
        assert "报名进度 7/7" in page.locator(".progress-meta").inner_text()
        print("PASS 7 registration fields complete (7/7)")
        assert page.get_by_role("button", name="查看站点 / 预约").is_enabled()

        # Policy card after the 7 registration fields (matches acceptance order).
        page.locator("#chat-input").fill("报名政策是什么？")
        page.get_by_role("button", name="发送").click()
        wait_screen(page, "政策回答卡")
        assert "出处：" in page.locator(".policy-card").inner_text()
        assert "报名进度 7/7" in page.locator(".progress-meta").inner_text()
        print("PASS policy answer card with source; progress unchanged for policy question")

        page.get_by_role("button", name="查看站点 / 预约").click()
        wait_screen(page, "选择站点和时段")
        banner_ok(page, "stations")
        page.evaluate("document.documentElement.style.fontSize='24px'")
        page.wait_for_timeout(200)
        assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth"), "stations overflow at 150%"
        page.screenshot(path=str(SHOTS / "stations-150pct-390.png"), full_page=True)
        page.evaluate("document.documentElement.style.fontSize='16px'")
        page.locator('input[name="station"]').first.check()
        page.get_by_role("button", name="09:00").click()
        page.get_by_role("button", name="确认预约").click()
        wait_screen(page, "预约成功")
        banner_ok(page, "result")
        page.evaluate("document.documentElement.style.fontSize='24px'")
        page.wait_for_timeout(200)
        assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth"), "result overflow at 150%"
        page.screenshot(path=str(SHOTS / "result-150pct-390.png"), full_page=True)
        page.evaluate("document.documentElement.style.fontSize='16px'")
        assert "高新站" in page.locator("main").inner_text()
        print("PASS station selection -> booking -> result page")

        page.get_by_role("button", name="个人信息").click()
        wait_screen(page, "我的信息")
        banner_ok(page, "self-service")
        page.evaluate("document.documentElement.style.fontSize='24px'")
        page.wait_for_timeout(200)
        assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth"), "self-service overflow at 150%"
        page.screenshot(path=str(SHOTS / "self-150pct-390.png"), full_page=True)
        page.evaluate("document.documentElement.style.fontSize='16px'")
        print("PASS 150% font: stations, result and self-service have no horizontal overflow")
        page.locator(".form-grid input").first.fill("李四")
        page.get_by_role("button", name="保存更正").click()
        wait_screen(page, "已保存更正")
        print("PASS self-service correction saved")
        with page.expect_download() as dl_info:
            page.get_by_role("button", name="下载信息副本").click()
        download = dl_info.value
        assert download.suggested_filename == "my-information-copy.json"
        print("PASS self-service download information copy")
        page.get_by_role("button", name="联系人工").click()
        wait_screen(page, "已转人工")
        print("PASS contact human/handoff")
        page.once("dialog", lambda dialog: dialog.accept())
        page.get_by_role("button", name="撤回授权并删除").click()
        wait_screen(page, "报名前请先阅读告知同意")
        assert page.evaluate("localStorage.getItem('ch1807_prebuild_state_v1')") is None
        banner_ok(page, "consent after revoke")
        print("PASS revoke clears localStorage/session and returns to consent")
        context.close()

        # Offline 10s recovery
        context2 = browser.new_context(viewport={"width": 390, "height": 844})
        page2 = context2.new_page()
        page2.goto(f"{BASE}/?source_channel=poster", wait_until="networkidle")
        page2.locator("input[type=checkbox]").check()
        page2.get_by_role("button", name="同意并开始报名").click()
        wait_screen(page2, "报名对话")
        page2.locator("#chat-input").fill("张三")
        page2.get_by_role("button", name="发送").click()
        page2.wait_for_timeout(300)
        assert "报名进度 1/7" in page2.locator(".progress-meta").inner_text()
        context2.set_offline(True)
        page2.wait_for_timeout(10000)
        context2.set_offline(False)
        page2.reload(wait_until="networkidle")
        wait_screen(page2, "已从本地恢复上次会话与进度")
        assert "报名进度 1/7" in page2.locator(".progress-meta").inner_text()
        page2.locator("#chat-input").fill("13800000000")
        page2.get_by_role("button", name="发送").click()
        page2.wait_for_timeout(300)
        assert "报名进度 2/7" in page2.locator(".progress-meta").inner_text(), "progress should continue after reconnect"
        print("PASS progress continues after offline reconnect (2/7)")
        banner_ok(page2, "after offline reconnect/reload")
        print("PASS 10s offline reconnect: session/progress restored from local storage")
        context2.close()

        # 375 / 390 / 414 + 150% font screenshots / overflow
        for width in (375, 390, 414):
            c = browser.new_context(viewport={"width": width, "height": 844})
            pg = c.new_page()
            pg.goto(f"{BASE}/?source_channel=poster", wait_until="networkidle")
            overflow = pg.evaluate("document.documentElement.scrollWidth > window.innerWidth")
            assert not overflow, f"horizontal overflow at {width}px"
            pg.screenshot(path=str(SHOTS / f"consent-{width}.png"), full_page=True)
            pg.locator("input[type=checkbox]").check()
            pg.get_by_role("button", name="同意并开始报名").click()
            wait_screen(pg, "报名对话")
            pg.evaluate("document.documentElement.style.fontSize='24px'")
            pg.wait_for_timeout(300)
            overflow150 = pg.evaluate("document.documentElement.scrollWidth > window.innerWidth")
            assert not overflow150, f"horizontal overflow at {width}px with 150% font"
            pg.screenshot(path=str(SHOTS / f"chat-150pct-{width}.png"), full_page=True)
            print(f"PASS width {width}px no overflow; 150% font no overflow")
            c.close()

        browser.close()
    print("RESULT: PASS (all E2E checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
