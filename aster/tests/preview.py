"""Offline preview and ZIP checks. Run with the Playwright setup in regression.py."""
import os
from playwright.sync_api import sync_playwright
from pathlib import Path
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
    c = b.new_context(viewport={'width': 375, 'height': 812})
    c.set_default_timeout(4000)
    root = 'https://aster.example.org/aster/'
    target = 'https://demo.example.org/'
    seen = []
    errors = []
    c.add_cookies([dict(name='session', value='normal', url=target, secure=True, sameSite='None')])

    def intercept(r):
        url = r.request.url
        if url.startswith(root):
            return r.fulfill(content_type='text/html', body=(Path(__file__).resolve().parents[1] / (url.split('/')[-1] or 'index.html')).read_bytes())
        h = r.request.all_headers()
        seen.append((url, h.get('cookie'), h.get('referer')))
        hdr = {'Access-Control-Allow-Origin': '*', 'Set-Cookie': 'session=other; Secure; SameSite=None; Path=/'}
        if url.startswith('https://r.jina.ai/'):
            return r.fulfill(content_type='text/plain',headers=hdr,body='Title: news example <img src="/a.png">')
        if 'no-cors' in url:
            return r.abort('failed')
        r.fulfill(content_type='text/html', headers=hdr, body='<p>Publiczny tekst</p><script>document.body.innerText="BAD";window.open("/popup")</script><form><input value="test"></form>')
    c.route('**/*', intercept)
    p = c.new_page()
    p.goto(root)
    p.click('[data-tab=cat]')

    def new():
        with p.expect_popup() as pop:
            p.locator('.isolate').first.click()
        t = pop.value
        t.on('pageerror', lambda e: errors.append(str(e)))
        t.wait_for_load_state()
        assert t.url == root + 'preview.html' and t.input_value('#address').startswith('https:') and t.evaluate('window.opener===null')
        assert t.evaluate('document.documentElement.scrollWidth') <= 375
        return t
    import zipfile, json
    from playwright.sync_api import expect
    t = new()
    t.click('#remoteDetails summary')
    for addr in [target+'?token=abc',target+'#secret',target+'auth/code',target+'%3Fkey', 'https://localhost/', 'https://user:test@demo.example.org/']:
        t.fill('#address',addr)
        assert t.is_disabled('#remote')
    t.fill('#address',target+'article')
    assert not seen
    t.click('#remote')
    expect(t.locator('#source')).to_contain_text('Jina Reader')
    assert seen==[('https://r.jina.ai/'+target+'article', None, None)]
    assert not t.locator('#output img').count()
    with t.expect_download() as dl:
        t.click('#saveJson')
    data=json.loads(dl.value.path().read_bytes())
    assert data['url']==target+'article' and 'Jina Reader' in data['source']
    t.close()
    seen.clear()
    t = new()
    t.click('#localBox details:first-child summary')
    t.fill('#paste','Zażółć <img src="https://example.org/a.png">')
    t.click('#usePaste')
    assert not seen and not t.locator('#output img').count()
    assert 'Zażółć' in t.inner_text('#output') and t.input_value('#address')==''
    t.close()
    t = new()
    t.fill('#address', target + 'no-cors')
    t.click('#text')
    t.get_by_text('Nie udało', exact=False).wait_for()
    assert t.locator('#fallback').evaluate('el=>el.open')
    raw = '<p>Łódź [test] + ŁÓDŹ</p><script>window.open("/abc")</script><img src="https://demo.example.org/other"><iframe src="https://demo.example.org/other"></iframe>'
    t.set_input_files('#localFile', dict(name='lokalny.html', buffer=raw.encode(), mimeType='text/html'))
    t.fill('#find', 'łódź')
    expect(t.locator('#hits')).to_have_text('1 / 2')
    t.click('#forward')
    expect(t.locator('mark')).to_have_text('ŁÓDŹ')
    t.fill('#find', '[test]')
    expect(t.locator('#hits')).to_have_text('1 / 1')
    assert t.evaluate('document.documentElement.scrollWidth') <= 375
    t.click('#send')
    expect(t.locator('#delivery')).to_contain_text('Zapisano')
    t.click('#send')
    expect(t.locator('#delivery')).to_contain_text('Zapisano')
    assert p.inner_text('#badge') == '1'
    assert len(seen) == 1
    t.close()
    t = new()
    t.fill('#address', target)
    t.click('#frame')
    t.click('#send')
    expect(t.locator('#delivery')).to_contain_text('Zapisano')
    assert len(seen) == 2 and all((not h and (not r) for _, h, r in seen)) and (not errors)
    assert c.cookies(target)[0]['value'] == 'normal'
    p.click('[data-tab=tools]')
    p.set_input_files('#images', dict(name='zrzut.png', mimeType='image/png', buffer=p.screenshot()))
    expect(p.locator('#pack')).to_be_enabled()
    p.click('[data-tab=saved]')
    p.fill('#notes', 'Zażółć')
    for enabled in (False, True):
        p.set_checked('#withShots', enabled)
        with p.expect_download() as dl:
            p.click('#bundle')
        with zipfile.ZipFile(dl.value.path()) as z:
            assert z.testzip() is None
            print(z.namelist())
            assert ('manifest.json' in z.namelist()) == enabled
            data = json.loads(z.read('wybor.json'))
            a, d = data['records']
            assert data['note'] == 'Zażółć' and (not a['url']) and ('lokalny.html' in a['source']) and (d['url'] == target) and ('window' not in a['text'])
    p.on('dialog', lambda d: d.accept())
    p.click('#erase')
    t.click('#send')
    p.wait_for_timeout(300)
    assert p.inner_text('#badge') == '0' and (not errors)
    print('OK')
