from pathlib import Path
import mimetypes
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright
base='https://herodian-test.invalid';site=Path('site')
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True)
    page=browser.new_page();external=[]
    def intercept(route):
        url=urlparse(route.request.url)
        if url.scheme=='https' and url.netloc=='herodian-test.invalid':
            path=site/(url.path.lstrip('/') or 'index.html')
            if not path.is_file():route.fulfill(status=404,body='Not found');return
            route.fulfill(status=200,body=path.read_bytes(),content_type=mimetypes.guess_type(path.name)[0]);return
        external.append(route.request.url);route.abort()
    page.route('**/*',intercept)
    page.goto(base+'/');assert page.locator('tbody tr').count()==544
    first=page.locator('tbody tr').first.locator('a').get_attribute('href')
    page.locator('#q').fill('1.77');assert 0<page.locator('tbody tr:visible').count()<544
    page.locator('#q').fill('');page.locator('tbody tr').first.locator('a').click()
    assert page.locator('.greek').inner_text().strip();assert page.url.endswith(first)
    page.goto(base+'/passages/1.77.html');f=page.locator('iframe.gadget-frame');assert f.count()==1
    assert 'allow-same-origin' not in f.get_attribute('sandbox') and 'allow-top-navigation' not in f.get_attribute('sandbox')
    srcdoc=f.get_attribute('srcdoc');assert 'Content-Security-Policy' in srcdoc and "connect-src 'none'" in srcdoc
    iframe=page.frames[-1];assert iframe.locator('body').inner_text().strip()
    assert not external,external
    print('Browser verified 544 index rows, filter interaction, explicit .html passage navigation, gadget render, sandbox/CSP, no intercepted external requests')
    browser.close()
