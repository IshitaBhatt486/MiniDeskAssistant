"""Usage: python tools/capture_dashboard.py http://127.0.0.1:8080/ media   (needs: pip install websockets)
Capture the dashboard into media/: full page (light, dark, phone) + one PNG per card. Uses Edge headless over CDP."""
import asyncio, base64, json, subprocess, sys, tempfile, time, urllib.request, pathlib
import websockets

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
URL = sys.argv[1]; OUT = pathlib.Path(sys.argv[2]); (OUT / "cards").mkdir(parents=True, exist_ok=True)
PORT = 9333

class CDP:
    def __init__(s, ws): s.ws, s.n = ws, 0
    async def call(s, method, **params):
        s.n += 1; i = s.n
        await s.ws.send(json.dumps({"id": i, "method": method, "params": params}))
        while True:
            m = json.loads(await s.ws.recv())
            if m.get("id") == i:
                if "error" in m: raise RuntimeError(m["error"])
                return m.get("result", {})
    async def js(s, expr):
        r = await s.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")

def save(path, data): path.write_bytes(base64.b64decode(data)); print("wrote", path)

async def setup(c, w, h, scale, mobile, theme):
    await c.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=scale, mobile=mobile)
    await c.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": theme}])
    await c.call("Page.navigate", url=URL); await asyncio.sleep(5)
    await c.js("document.querySelectorAll('.card').forEach(c=>c.style.animation='none');packGrid()")
    await asyncio.sleep(1.5)

async def full(c, name, w, scale, mobile, theme):
    await setup(c, w, 900, scale, mobile, theme)
    h = await c.js("Math.ceil(document.documentElement.scrollHeight)")
    await c.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=scale, mobile=mobile)
    await asyncio.sleep(1.5); await c.js("packGrid()"); await asyncio.sleep(0.5)
    save(OUT / name, (await c.call("Page.captureScreenshot", format="png"))["data"])

async def main():
    prof = tempfile.mkdtemp()
    p = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={prof}",
                          "--hide-scrollbars", "--no-first-run", "about:blank"])
    try:
        for _ in range(40):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json")); break
            except Exception: time.sleep(0.5)
        ws_url = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
        async with websockets.connect(ws_url, max_size=None) as ws:
            c = CDP(ws); await c.call("Page.enable"); await c.call("Runtime.enable")
            await full(c, "dashboard-light.png", 1440, 2, False, "light")
            # per-card shots from this light page
            ids = await c.js("[...document.querySelectorAll('#grid > .card:not(.hide)')].map(c=>c.dataset.card)")
            for cid in ids:
                r = await c.js(f"(()=>{{const r=document.querySelector('[data-card=\"{cid}\"]').getBoundingClientRect();"
                               "return [r.left+scrollX,r.top+scrollY,r.width,r.height]})()")
                x, y, w, h = r
                d = (await c.call("Page.captureScreenshot", format="png", captureBeyondViewport=True,
                                  clip={"x": x - 6, "y": y - 6, "width": w + 12, "height": h + 12, "scale": 1}))["data"]
                save(OUT / "cards" / f"{cid}.png", d)
            await full(c, "dashboard-dark.png", 1440, 2, False, "dark")
            await full(c, "dashboard-phone.png", 390, 3, True, "light")
    finally:
        p.terminate()

asyncio.run(main())
