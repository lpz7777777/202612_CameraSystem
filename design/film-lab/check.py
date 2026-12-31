"""Offline Chrome checks only. No image editing, card access or network."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import sys
import time
import statistics

HERE=Path(__file__).resolve().parent
sample_file=HERE/'samples.js'
has_samples=sample_file.is_file()
compare=HERE.parent/'Studio-700D/Studio-700D-all/compare'
photo=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else compare/'01-gold-200-3059.jpg'
if not photo.is_file():
    raise SystemExit('Provide a local test photo with at least 2400 pixels on the long edge')
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome',headless=True)
    tab=browser.new_page(viewport={"width":1366,"height":768},offline=True)
    tab.set_default_timeout(12000)
    errors=[]
    tab.on('pageerror',lambda event:errors.append(str(event)[:160]))
    def failed(event):
        if has_samples or event.url!=sample_file.as_uri():
            errors.append(event.url[:120])
    tab.on('requestfailed',failed)
    tab.on('request',lambda req: errors.append(req.url[:120]) if req.url.startswith(("https:","http:")) else None)
    tab.goto((HERE/"index.html").as_uri())
    def ready():
        tab.locator('#save:enabled').wait_for()
        assert tab.locator('#status').inner_text() == ""
    if not has_samples:
        assert tab.locator('#empty').is_visible()
        assert tab.locator('#save').is_disabled() and tab.locator('#cube').is_enabled()
        tab.locator('#file').set_input_files(photo)
    ready()
    timings=[]
    signatures=set()
    for n,roll in enumerate(tab.locator('.roll').all(),1):
        t=time.monotonic()
        roll.click()
        ready()
        timings.append(time.monotonic()-t)
        assert tab.locator("#title").inner_text()==roll.get_attribute("aria-label")
        signatures.add(tab.evaluate("""()=>{const c=document.querySelector('#out');
         let p=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
         let hash=0;for(let i=0;i<p.length;i+=412)hash=(Math.imul(31,hash)+p[i])|0;
         return hash}"""))
    assert len(signatures)==10
    print('PASS 10 presets, median sample switch',round(statistics.median(timings)*1000),'ms')
    if has_samples and (compare/'00-original-3059.jpg').is_file():
        tab.locator('#source').click()
        tab.locator('#before').evaluate('v=>v.decode()')
        assert tab.locator('#beforeLabel').inner_text()=='参考显影'
        tab.locator('#source').click()
    tab.locator('#zoom').click()
    assert tab.locator('#zoom').get_attribute('aria-pressed')=='true'
    tab.keyboard.press("Escape")
    tab.locator('#split').focus()
    tab.keyboard.press("ArrowRight")
    assert tab.locator('#split').get_attribute('aria-valuenow')=='48'
    tab.locator('#reel button').first.click()
    tab.locator('#grain').fill('100')
    ready()
    assert tab.locator('#grain').input_value()=='100'
    graph=tab.locator('#graph')
    bb=graph.bounding_box()
    tab.mouse.move(bb['x']+bb['width']/2,bb['y']+bb['height']/2)
    tab.mouse.down()
    tab.mouse.move(bb['x']+bb['width']/2,bb['y']+bb['height']*.3,steps=12)
    tab.mouse.up()
    ready()
    assert tab.evaluate("current.knots[4] !== recipes[stock].curve[4]")
    graph.dblclick()
    ready()
    assert tab.evaluate("current.knots[4] === recipes[stock].curve[4]")
    for name in ('texture','color','tone'):
        tab.locator(f'.power:has(#{name})').click()
    ready()
    assert tab.evaluate("""()=>{
        const c=document.createElement('canvas'),v=document.querySelector('#out');
        c.width=v.width;c.height=v.height;
        const t=c.getContext('2d',{alpha:false});
        t.drawImage(document.querySelector('#before').hidden ? document.querySelector('#localBefore') : document.querySelector('#before'),0,0,c.width,c.height);
        const a=t.getImageData(0,0,c.width,c.height).data;
        const b=v.getContext('2d').getImageData(0,0,c.width,c.height).data;
        return a.every((pixel,n)=>pixel===b[n])
    }""")
    tab.locator('#reset').click();ready()
    assert tab.locator('#grain').input_value()=='21'
    print('PASS reference, split, zoom, control points, worker queue, exact bypass and reset')
    with tab.expect_download() as event:
        tab.locator('#cube').click()
    cube=event.value.path().read_text('utf-8').splitlines()
    assert len(cube)==33**3+6 and 'LUT_3D_SIZE 33' in cube
    assert all(len(row.split())==3 and all(0<=float(x)<=1 for x in row.split()) for row in cube[6:])
    with tab.expect_download() as event:
        tab.locator('#save').click()
    file=event.value
    assert file.suggested_filename.endswith('.jpg')
    data=file.path().read_bytes()
    assert data.startswith(b'\xff\xd8') and data.endswith(b'\xff\xd9')
    tab.locator('#file').set_input_files(photo)
    ready()
    assert '2400' in tab.locator('#size').inner_text()
    assert tab.locator('#localBefore').is_visible() and not tab.locator('#before').is_visible()
    assert tab.evaluate("document.querySelector('#localBefore').width===document.querySelector('#out').width")
    tab.keyboard.press('ArrowRight')
    ready()
    assert tab.locator('#title').inner_text()=='Kodak Portra 400'
    assert tab.locator('#beforeLabel').inner_text()=='原照片'
    tab.locator('#source').click()
    if has_samples:
        ready()
        assert tab.locator('#before').is_visible() and not tab.locator('#localBefore').is_visible()
        assert tab.locator('#beforeLabel').inner_text()=='基础配方'
    else:
        assert tab.locator('#empty').is_visible()
        assert tab.locator('#save').is_disabled() and tab.locator('#cube').is_enabled()
    print('PASS red-fastest LUT row count and bounds, JPEG download, 2400px local input and return')
    for width in (320,390,664,768,990,1130,1181,1366,1440,1920):
        tab.set_viewport_size({'width':width,'height':768})
        assert tab.evaluate("document.documentElement.scrollWidth <= innerWidth"),width
    assert not errors,errors
    browser.close()
    print("PASS ten viewport sizes, no external traffic")
