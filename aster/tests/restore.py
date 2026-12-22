"""Run with the offline Playwright setup in regression.py."""
import io
import json
import os
import zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    p = browser.new_page(viewport={"width":375,"height":812})
    p.set_default_timeout(4500)
    errors,requests = [],[]
    p.on("pageerror",lambda e: errors.append(str(e)))
    p.on("dialog",lambda d:d.accept())
    p.route("https://**/*",lambda r: (requests.append(r.request.url),r.abort()))
    p.goto((Path(__file__).resolve().parents[1]/"index.html").as_uri())

    def tab(name):
        p.click(f'[data-tab="{name}"]')

    def download(selector):
        with p.expect_download() as dl:
            p.click(selector)
        return dl.value.path().read_bytes()

    def restore(raw,ok=True,name="test.zip"):
        p.set_input_files("#restore",dict(name=name,buffer=raw,mimeType="application/octet-stream"))
        expect(p.locator("#restore")).to_be_enabled()
        msg=p.inner_text("#restoreStatus")
        assert msg.startswith("Dodano" if ok else "Nie wczytano"),msg
        print(msg)
        return msg

    tab("cat")
    p.get_by_text("+ Wybierz",exact=True).first.click()
    tab("local")
    p.click("#demo")
    p.get_by_text("+ Wybierz",exact=True).first.click()
    tab("tools")
    png=p.screenshot()
    p.set_input_files("#images",dict(name="Łódź.png",mimeType="image/png",buffer=png))
    expect(p.locator("#pack")).to_be_enabled()
    pictures=download("#pack")
    tab("saved")
    p.fill("#notes","Wrocław")
    p.check("#withShots")
    raw=download("#bundle")
    js=download("#json")
    p.click("#erase")
    tab("saved")
    p.fill("#notes","Notatka 1")
    restore(raw)
    restore(raw)
    restore(pictures)
    restore(js,name="wybor.json")
    assert p.inner_text("#badge")=="2" and p.inner_text("#shotCount")=="1"
    assert p.input_value("#notes")=="Notatka 1\n\n———\n\nWrocław"
    assert p.evaluate("document.documentElement.scrollWidth")<=375
    p.check("#withShots")
    again=download("#bundle")
    with zipfile.ZipFile(io.BytesIO(again)) as z:
        assert z.testzip() is None and z.read("shots/001.png")==png
        assert json.loads(z.read("wybor.json"))["records"]==json.loads(js)["records"]
    corrupt=bytearray(raw)
    corrupt[raw.index(png)+10]^=1
    assert "CRC" in restore(bytes(corrupt),False)
    restore(raw[:-4],False)
    altered=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as z,zipfile.ZipFile(altered,"w") as out:
        for path in z.namelist():
            data=z.read(path)
            if path=="shots/001.png":
                data=p.screenshot()
            if path=="wybor.json":
                obj=json.loads(data)
                obj["note"]="NEVER IMPORT THIS"
                data=json.dumps(obj).encode()
            out.writestr(path,data)
    assert "SHA-256" in restore(altered.getvalue(),False)
    restore(json.dumps({"note":"X","records":[{"url":"javascript:alert(1)"}]}).encode(),False,"bad.json")
    assert p.input_value("#notes")=="Notatka 1\n\n———\n\nWrocław"
    assert p.inner_text("#badge")=="2" and p.inner_text("#shotCount")=="1"
    assert not errors and not requests,(errors,requests)
    print("OK")
