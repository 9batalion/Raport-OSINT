"""Offline OSINT center tests. Set ASTER_VIDEO to optionally test a local video."""
import os, json, zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
    p=browser.new_page(viewport={'width':375,'height':812})
    p.set_default_timeout(4500)
    errors,requests=[],[]
    p.on('pageerror',lambda e: errors.append(str(e)))
    p.route('https://**/*',lambda r:(requests.append(r.request.url),r.abort()))
    p.goto((Path(__file__).resolve().parents[1]/'index.html').as_uri())
    assert p.evaluate("""()=>{
     const allowed=document.querySelector('[http-equiv="Content-Security-Policy"]').content.split('connect-src ')[1].split(';')[0].split(' ');
     return initial.length>=60 && initial.every(k=>{
       const u=new URL(providers[k].url('Łódź & A#5'));
       return allowed.includes(u.origin)&&!u.hash&&u.protocol==='https:'
     }) && Object.values(presets).every(keys=>keys.every(k=>providers[k])&&keys.length<=15)
    }""")
    print(p.evaluate("[initial.length,shortcuts.length,shortcuts.filter(t=>t[2].includes('{q}')).length,hubData.length,Object.keys(editions).length,$('publisher').length-1]"))
    p.fill('#phrase','Powódź & Łódź')
    p.click('#openHub')
    assert p.evaluate("document.documentElement.scrollWidth")<=375
    p.fill('#hubFilter','Qwant')
    assert '%26' in p.locator('#hubList a').first.get_attribute('href')
    p.fill('#hubFilter','SAOS')
    p.locator('#hubList button').first.click()
    assert p.evaluate("selected()")==['saos']
    p.get_by_role('button',name='Dolny Śląsk',exact=True).click()
    assert len(p.evaluate("selected()"))==8
    p.get_by_role('button',name='Wiadomości',exact=True).click()
    p.select_option('#publisher','policja.pl')
    assert p.evaluate("new URL(new URL(providers.headlines.url('Łódź & test')).searchParams.get('rss_url')).searchParams.get('q')")=='Łódź & test site:policja.pl'
    p.click('#openHub')
    p.click('#hub summary')
    def send(name,data):
        p.set_input_files('#boardFile',dict(name=name,buffer=data.encode(),mimeType='text/plain'))
    send('test.html','<a href="https://www.saos.org.pl/">SAOS</a><a href="javascript:bad()">X</a><a href="https://www.saos.org.pl/">Y</a><img src="https://demo.example.org/x">')
    expect(p.locator('#hubList article')).to_have_count(1)
    assert 'Pasujące API' in p.inner_text('#hubList')
    send('test.opml','<opml><body><outline text="Wiadomości" xmlUrl="https://example.org/rss"/></body></opml>')
    expect(p.locator('#hubList article')).to_have_count(2)
    assert p.evaluate("document.documentElement.scrollWidth")<=375
    p.set_input_files('#mediaFile',dict(name='test.png',buffer=p.screenshot(),mimeType='image/png'))
    p.click('#addFrame')
    expect(p.locator('#mediaInfo')).to_contain_text('Dodano')
    if os.getenv('ASTER_VIDEO'):
        p.set_input_files('#mediaFile',os.environ['ASTER_VIDEO'])
        p.click('#more')
        p.wait_for_function("document.getElementById('av').currentTime>0 && !document.getElementById('av').seeking")
        p.click('#stamp')
        p.click('#addFrame')
        expect(p.locator('#mediaInfo')).to_contain_text('Dodano')
        assert '0.100 s' in p.input_value('#notes')
    p.click('[data-tab=tools]')
    with p.expect_download() as dl:
        p.click('#pack')
    with zipfile.ZipFile(dl.value.path()) as z:
        records=json.loads(z.read('manifest.json'))['items']
        assert len(records)==1+bool(os.getenv('ASTER_VIDEO'))
        assert all(z.read(r['file']).startswith(b'\x89PNG') for r in records)
        print([r['note'] for r in records])
    p.on('dialog',lambda d:d.accept())
    p.click('#erase')
    assert p.evaluate('customBoard.size===0 && !document.querySelector("#av").getAttribute("src") && !document.querySelector("#still").width')
    assert not errors and not requests,(errors,requests)
    print('OK')
