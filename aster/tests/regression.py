"""Offline regression checks. Install playwright, run playwright install chromium,
then python aster/tests/regression.py. CHROMIUM may point to a local executable.
"""
import os
import hashlib
import json
import zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    p = browser.new_page(viewport={"width":375,"height":812})
    errors, requests = [], []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("dialog", lambda d: d.accept())
    def respond(route):
        if route.request.url.startswith(("file:", "blob:")):
            return route.continue_()
        requests.append(route.request.url)
        headers = {"Access-Control-Allow-Origin":"*", "Content-Type":"application/json"}
        if len(requests)==1:
            return route.fulfill(status=429,headers=headers,body="{}")
        if len(requests)==2:
            return route.fulfill(headers=headers,body="not json")
        row={"title":"Wrocław","pageid":7,"snippet":"test"}
        route.fulfill(headers=headers,body=json.dumps({"query":{"search":[row,row]}}))
    p.route("**/*", respond)
    p.goto((Path(__file__).resolve().parents[1]/"index.html").as_uri())
    def tab(name):
        p.click(f'[data-tab="{name}"]')
    def import_file(name, data):
        p.set_input_files("#files",dict(name=name,mimeType="text/plain",buffer=data))
        expect(p.locator("#files")).to_be_enabled()

    # Build all portal requests without contacting any publisher.
    assert p.evaluate("""()=>{
      const allowed=document.querySelector('[http-equiv="Content-Security-Policy"]').content.split('connect-src ')[1].split(';')[0].split(' ');
      return cat.length===890 && new Set(cat.map(c=>c.host)).size===890 && cat.every(c=>{
        const url=new URL(extraProvider(c).url('Łódź & A'));
        return url.protocol==='https:' && url.hostname===c.host && allowed.includes(url.origin)
      })
    }""")
    p.fill('#phrase','Powódź & Łódź + 2024')
    p.select_option('#strategy','quote')
    p.click('#fromWeb')
    p.fill('#gMinus','reklama, inny tekst')
    p.fill('#gPlus','Wrocław')
    p.fill('#gAfter','2024-01-01')
    p.fill('#gBefore','2025-01-01')
    print(p.evaluate("""()=>{
    const by=id=>document.getElementById(id),set=(id,v)=>{const a=by(id);a.value=v;for(let t of ['input','change'])a.dispatchEvent(new Event(t,{bubbles:true}))};
    const result={};
    if(by('gCat').length!==31||by('gPresets').length!==201)throw Error('count');
    for(const [name,host] of Object.entries({Google:'www.google.com',Bing:'www.bing.com',DuckDuckGo:'duckduckgo.com','Brave Search':'search.brave.com'})){
    set('gEngine',name);let queries=new Set();
    for(let i=0;i<200;i++){
    set('gPresets',i);const u=new URL(by('gGo').href),q=u.searchParams.get('q');
    if(by('gGo').hidden||u.hostname!==host||q!==by('gQuery').textContent||!q.includes('"Powódź & Łódź + 2024"')||!q.includes('Wrocław')||!q.includes('reklama')||q.includes('after:')!==(name==='Google')||q.includes('before:')!==(name==='Google')) throw Error(name+i+q);
    queries.add(q)
    }
    if(queries.size!==200)throw Error(name+queries.size);result[name]=queries.size
    }
    for(const opt of by('gCat').options){if(!opt.value)continue;set('gCat',opt.value);if(![7,8].includes(by('gPresets').length))throw Error(opt.value)}
    return result
    }"""))
    p.click("#gClear")
    p.fill("#gText","TEST")
    p.select_option("#gPresets",label="Konsultacje publiczne")
    p.select_option("#gCat","Orzecznictwo")
    assert p.inner_text("#gQuery")=='"TEST"'
    assert p.evaluate("document.documentElement.scrollWidth")<=375
    tab("tools")
    png=p.screenshot()
    p.set_input_files("#images",dict(name="shot.png",mimeType="image/png",buffer=png))
    expect(p.locator("#pack")).to_be_enabled()
    tab("saved")
    p.fill("#notes","remove")
    p.click("#wipe")
    assert not p.input_value("#notes") and p.input_value("#gText")=="TEST"
    tab("tools")
    with p.expect_download() as download:
        p.click("#pack")
    with zipfile.ZipFile(download.value.path()) as z:
        rec=json.loads(z.read("manifest.json"))["items"][0]
        assert z.testzip() is None and z.read(rec["file"])==png
        assert rec["sha256"]==hashlib.sha256(png).hexdigest()
    tab("local")
    import_file("a.csv",b'one;two\r\n"line 1\nline ""2""";data')
    expect(p.locator("#list article")).to_have_count(2)
    with p.expect_download() as download:
        p.click("#json")
    exported=download.value.path().read_bytes()
    p.click("#clear")
    import_file("aster.json",exported)
    expect(p.locator("#list article")).to_have_count(2)
    import_file("bad.csv",b'ab;"unfinished')
    assert "Niezamknięty" in p.inner_text("#notice")
    expect(p.locator("#list article")).to_have_count(2)
    p.click("#erase")
    assert not p.input_value("#gText") and p.is_disabled("#pack")
    assert not requests
    # Rate limit, retry, malformed response, deduplication and cache.
    p.fill("#phrase","Wrocław")
    def run(key):
        p.evaluate("key=>preset([key])",key)
        p.click("#start")
        expect(p.locator("#start")).to_be_enabled()
        return p.inner_text("#trace")
    assert "429" in run("pl")
    assert "Limit API" in run("pl") and len(requests)==1
    assert "Niepoprawna" in run("en")
    p.click("#retry")
    expect(p.locator("#list article")).to_have_count(1)
    assert "pamięć" in run("en") and len(requests)==3
    assert p.evaluate("""async()=>{
      try{await boundedText(new Response(new Uint8Array(4000001)));return false}
      catch(e){return e.message.includes('4 MB')}
    }""")
    assert p.evaluate("""()=>{
      const rss=extraProvider(cat.find(t=>t.type==='RSS'));
      const xml='<rss><channel><item><title>test</title><link>http://[</link></item><item><title>test</title><link>https://example.org/</link></item></channel></rss>';
      const c=cat.find(t=>t.type==='SOCRATA'), good={metadata:{domain:c.host},resource:{name:'example'},permalink:'https://'+c.host+'/example'};
      const rows=extraProvider(c).read({results:[{},good]});
      return rss.read(xml,'test').length===1 && rows.filter(r=>r.url).length===1
    }""")
    assert not errors,errors
    print("OK")
