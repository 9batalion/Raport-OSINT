"""Offline browser tests for unified portal selection. No public API calls."""
import html
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

query = "Łódź & transport + 2024"
gdynia = "otwartedane.gdynia.pl"
gdansk = "ckan.multimediagdansk.pl"
rss = "www.rmf24.pl"
wiki = "pl.wikipedia.org"


def mock(route):
    url = urlsplit(route.request.url)
    host = url.hostname
    seen.append((host, parse_qs(url.query)))
    headers = {"Access-Control-Allow-Origin": "*"}
    if host == rss:
        xml = f"""<rss><channel>
        <item><title>{html.escape(query)}</title><link>https://{rss}/match</link></item>
        <item><title>inna fraza</title><link>https://{rss}/other</link></item>
        </channel></rss>"""
        return route.fulfill(headers=headers, content_type="application/xml", body=xml)
    if host == wiki:
        result = {"query": {"search": [{"title": query, "pageid": 7, "snippet": "test"}]}}
    elif host in (gdynia, gdansk):
        if host == gdansk and sum(h == host for h, _ in seen) == 1:
            return route.fulfill(status=503, headers=headers, body="Unavailable")
        result = {"result": {"results": [{"name": "dataset", "title": query}]}}
    else:
        return route.abort()
    route.fulfill(headers=headers, content_type="application/json", body=json.dumps(result))


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    p = browser.new_page(viewport={"width": 390, "height": 844})
    p.set_default_timeout(6000)
    seen, errors = [], []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("dialog", lambda d: d.accept())
    p.route("https://**/*", mock)
    p.goto((Path(__file__).resolve().parents[1] / "index.html").as_uri())

    def tab(name):
        p.click(f"[data-tab={name}]")

    def selection():
        return p.evaluate("selected()")

    assert p.evaluate("""() => {
        const urls = mixed.map(x => providers[x.key].url("Łódź"));
        return mixed.length === 949 && new Set(urls).size === mixed.length
          && cat.every(x => providers[portalKey(x.host)].url("Łódź") === extraProvider(x).url("Łódź"));
    }""")
    p.click("#clearPicks")
    p.fill("#phrase", query)
    p.click("[data-scope=portal]")
    p.select_option("#pCountry", "PL")
    p.select_option("#pGroup", "CKAN")
    p.select_option("#pAudit", "1")
    expect(p.locator("#sourceGrid button")).to_have_count(5)
    p.fill("#pFilter", "gdynia polska")
    p.locator("#sourceGrid button").click()
    tab("cat")
    p.fill("#query", "gdansk")
    p.locator(f'[data-pick="site:{gdansk}"]:visible').click()
    expect(p.locator("#cat")).to_be_visible()
    p.click("#catReturn")
    expect(p.locator("#pFilter")).to_have_value("gdynia polska")
    expect(p.locator("#sourceGrid button")).to_have_attribute("aria-pressed", "true")
    tab("hub")
    expect(p.locator("#hubText")).to_have_value(query)
    p.fill("#hubFilter", "rmf24.pl")
    p.select_option("#hubMode", "Portal")
    p.locator("#hubList .addSource").click()
    p.fill("#hubText", "Łódź")
    p.click("#toTemplates")
    assert "Łódź" in p.inner_text("#gQuery")
    tab("hub")
    p.click("#hubReturn")
    expect(p.locator("#phrase")).to_have_value("Łódź")
    p.fill("#phrase", query)
    p.click("[data-scope=api]")
    p.fill("#pFilter", "wikipedia pl")
    p.locator('[data-source="pl"]').click()
    p.click("[data-scope=picked]")
    p.click("#pAll")
    expect(p.locator("#sourceGrid button")).to_have_count(4)
    assert selection() == ["site:" + gdynia, "site:" + gdansk, "site:" + rss, "pl"]
    assert rss not in p.text_content("#outgoing") and rss in p.text_content("#preview")
    assert not seen
    p.click("#start")
    expect(p.locator("#retry")).to_be_visible()
    expect(p.locator("#list article")).to_have_count(3)
    assert len(seen) == 4 and dict(seen) == {
        gdynia: {"q": [query], "rows": ["5"]}, gdansk: {"q": [query], "rows": ["5"]},
        rss: {}, wiki: dict(seen)[wiki]
    }
    assert dict(seen)[wiki]["srsearch"] == [query]
    p.fill("#phrase", "zmiana formularza")
    p.click("#altSearch button")
    assert gdansk in p.inner_text("#gQuery") and "Łódź" in p.inner_text("#gQuery")
    assert p.input_value("#gText") == query and p.input_value("#gSite") == gdansk
    tab("web")
    p.fill("#phrase", "zmiana")
    expect(p.locator("#retry")).to_be_hidden()
    expect(p.locator("#stale")).to_be_visible()
    p.fill("#phrase", query)
    p.click("#retry")
    expect(p.locator("#list article")).to_have_count(4)
    expect(p.locator("#altSearch")).to_be_hidden()
    assert len(seen) == 5 and seen[-1][0] == gdansk
    gd = p.locator(f'#trace button[data-key="site:{gdynia}"]')
    gd.click()
    expect(p.locator("#list article")).to_have_count(1)
    expect(gd).to_have_attribute("aria-pressed", "true")
    expect(p.locator("#goResults")).to_contain_text("(1)")
    gd.click()
    expect(p.locator("#list article")).to_have_count(4)
    p.click("#editSources")
    p.click("#clearPicks")
    p.click("[data-scope=portal]")
    p.select_option("#pAudit", "live")
    expect(p.locator("#sourceGrid button")).to_have_count(3)
    p.click("#pAll")
    p.click("#addPage")
    assert len(selection()) == 12
    p.click("#pNext")
    for i in range(3):
        p.locator("#sourceGrid button").nth(i).click()
    assert len(selection()) == 15
    expect(p.locator("#sourceGrid button").nth(3)).to_be_disabled()
    p.locator("#chosenSources button").first.click()
    assert len(selection()) == 14
    p.click("#clearPicks")
    p.click("[data-scope=api]")
    p.fill("#pFilter", "opendatasoft")
    p.locator("#sourceGrid button").click()
    p.click("[data-scope=portal]")
    p.fill("#pFilter", "data.opendatasoft.com")
    expect(p.locator('[data-source="ods"]')).to_have_attribute("aria-pressed", "true")
    assert selection() == ["ods"]
    assert len(seen) == 5
    p.click("#erase")
    expect(p.locator("#phrase")).to_have_value("")
    assert p.evaluate("sessionHealth.size===0 && basket.size===10 && !webStarted")
    # Hold a single search open locally and verify all entry points share its lock.
    p.evaluate("""() => {
        window.fetch=(url,options)=>new Promise((resolve,reject)=>{
          options.signal.addEventListener('abort',()=>reject(new Error('abort')))
        });
        preset(['pl'])
    }""")
    p.fill("#phrase", "Warszawa")
    p.click("#start")
    tab("hub")
    expect(p.locator("#hubText")).to_be_disabled()
    expect(p.locator("#hubList .addSource").first).to_be_disabled()
    tab("cat")
    expect(p.locator("#list .addSource").first).to_be_disabled()
    tab("web")
    p.click("#stop")
    expect(p.locator("#start")).to_be_enabled()
    expect(p.locator("#trace")).to_contain_text("Zatrzymano")
    for width in [320, 375, 768, 1060, 1440]:
        p.set_viewport_size({"width": width, "height": 850})
        for name in ["hub", "cat", "web"]:
            tab(name)
            assert p.evaluate("document.documentElement.scrollWidth") <= width, (name, width)
    assert not errors, errors
    print("OK • shared selection, privacy, retries, deduplication, limit, cancellation and mobile layout")
