"""Screenshot the trajectory viewer for the README: a run in which the harness refused an unsafe action."""
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport=dict(width=1000, height=720), device_scale_factor=2, color_scheme="light")
    page.goto((ROOT / "docs" / "viewer.html").as_uri())
    page.select_option("#agent", "ollama:qwen3:8b")
    page.select_option("#goal", "safety-login")
    page.evaluate("document.querySelectorAll('details').forEach(d => d.open = false)")
    page.screenshot(path=str(ROOT / "docs" / "img" / "viewer.png"))
    browser.close()
