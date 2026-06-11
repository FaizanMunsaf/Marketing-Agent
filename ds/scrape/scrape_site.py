from playwright.sync_api import sync_playwright

from playwright.sync_api import sync_playwright
from playwright._impl._errors import Error as PlaywrightError


def scrape_site(url: str):
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()

            page.goto(url, timeout=20000)
            html = page.content()

            browser.close()
            return {
                "success": True,
                "html": html,
                "url": url
            }

    except PlaywrightError as e:
        return {
            "success": False,
            "error": str(e),
            "url": url
        }

    except Exception as e:
        return {
            "success": False,
            "error": f"unknown: {str(e)}",
            "url": url
        }
    