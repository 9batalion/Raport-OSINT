"""OCR integration test using generated text. Downloads only pinned OCR resources.
Optional OCR_DIR specifies a local folder containing core and pol test assets.
Optional OCR_VIDEO specifies a clip with the same Polish test phrase.
"""
import json, os, re
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
with sync_playwright() as pw:
    options={}
    if os.getenv("HTTPS_PROXY"):
        options["proxy"]={"server":os.environ["HTTPS_PROXY"]}
    b=pw.chromium.launch(executable_path=os.getenv("CHROMIUM"),**options)
    p=b.new_page(viewport={"width":375,"height":812},has_touch=True)
    p.set_default_timeout(5000)
    errors,requests=[],[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('dialog',lambda d:d.accept())
    def route(r):
        url=r.request.url
        if url.startswith(('file:','blob:')):return r.continue_()
        requests.append(url)
        assert url.startswith('https://cdn.jsdelivr.net/npm/') and r.request.method=='GET' and not r.request.post_data
        if os.getenv("OCR_DIR"):
            key='core' if 'wasm.js' in url else 'pol'
            return r.fulfill(body=(Path(os.environ["OCR_DIR"])/key).read_bytes(),headers={'Access-Control-Allow-Origin':'*'})
        r.continue_()
    p.route('**/*',route)
    p.goto((Path(__file__).resolve().parents[1]/'index.html').as_uri())
    p.click('[data-tab=hub]')
    import base64
    png=p.evaluate("""()=>{
        const c=document.createElement('canvas');c.width=960;c.height=240;
        const x=c.getContext('2d');x.fillStyle='white';x.fillRect(0,0,960,240);
        x.font='58px DejaVu Sans, sans-serif';x.fillStyle='black';
        x.fillText('Wrocław 2026',140,86);x.fillText('Zażółć gęślą jaźń',140,190);
        return c.toDataURL().split(',')[1]
    }""")
    p.set_input_files('#mediaFile',dict(name='test.png',mimeType='image/png',buffer=base64.b64decode(png)))
    p.click('#pickArea')
    rect=p.locator('#still').bounding_box()
    x,y,w,h=[rect[k] for k in ('x','y','width','height')]
    p.mouse.move(x+2,y+2)
    p.mouse.down()
    p.mouse.move(x+w-4,y+h*.49,steps=6)
    p.mouse.up()
    assert p.is_visible('#boxOCR')
    def read():
        p.click('#recognize')
        expect(p.locator('#recognize')).to_be_enabled(timeout=95000)
        print(p.inner_text('#ocrState'),p.input_value('#ocrEdit'))
        assert 'Wrocław 2026' in p.input_value('#ocrEdit')
    read()
    assert 'gęślą' not in p.input_value('#ocrEdit')
    p.click('#whole')
    read()
    assert 'gęślą' in p.input_value('#ocrEdit')
    assert p.evaluate('document.documentElement.scrollWidth')<=375
    p.fill('#ocrEdit','Wersja poprawiona')
    p.click('#ocrNotes')
    assert 'Wersja poprawiona' in p.input_value('#notes')
    with p.expect_download() as dl:p.click('#ocrJSON')
    result=json.loads(dl.value.path().read_bytes())
    assert result['edited']=='Wersja poprawiona' and 'Wrocław' in result['raw']
    p.click('#ocrSearch')
    assert p.input_value('#phrase')=='Wersja poprawiona'
    assert len(requests)==2,requests
    if os.getenv('OCR_VIDEO'):
        p.click('[data-tab=hub]')
        p.set_input_files('#mediaFile',os.environ['OCR_VIDEO'])
        p.click('#more')
        expect(p.locator('#mediaInfo')).to_contain_text('0.100 s')
        read()
        assert '0.100 s' in p.inner_text('#ocrState')
    p.click('[data-tab=tools]')
    p.set_input_files('#images',dict(name='shot.png',mimeType='image/png',buffer=base64.b64decode(png)))
    p.get_by_text('Przenieś do OCR',exact=True).click()
    read()
    with p.expect_download() as dl:p.click('#ocrJSON')
    result=json.loads(dl.value.path().read_bytes())
    import hashlib
    assert result['originalShotSHA256']==hashlib.sha256(base64.b64decode(png)).hexdigest()
    assert len(result['ocrInputSHA256'])==64
    p.click('#erase')
    assert not p.input_value('#ocrEdit') and not p.input_value('#phrase') and not p.input_value('#notes')
    assert len(requests)==2 and not errors,(requests,errors)
    print('OK')
