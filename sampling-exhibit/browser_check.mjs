// Check the page in headless Chrome and rewrite the captures (Node 22+, no packages).
//   node sampling-exhibit/browser_check.mjs [path-to-chrome]
import { spawn } from "node:child_process";
import { readFileSync, writeFileSync, mkdtempSync, existsSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));
const chrome = process.argv[2] ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
const profile = mkdtempSync(join(tmpdir(), "exhibit-"));
const proc = spawn(chrome, ["--headless=new", "--remote-debugging-port=0", "--hide-scrollbars",
  `--user-data-dir=${profile}`, "--no-first-run", "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));

try {
  const portFile = join(profile, "DevToolsActivePort");
  for (let i = 0; i < 100 && !existsSync(portFile); i++) await sleep(100);
  await sleep(300);
  const port = readFileSync(portFile, "utf8").split("\n")[0];
  const targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
  const ws = new WebSocket(targets.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise(r => (ws.onopen = r));
  let id = 0;
  const pending = new Map(), requests = [], errors = [];
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id) pending.get(m.id)(m);
    if (m.method === "Network.requestWillBeSent") requests.push(m.params.request.url);
    if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.text);
    if (m.method === "Log.entryAdded" && m.params.entry.level === "error") errors.push(m.params.entry.text);
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    pending.set(++id, m => (m.error ? reject(new Error(m.error.message)) : resolve(m.result)));
    ws.send(JSON.stringify({ id, method, params }));
  });
  const js = async expression =>
    (await send("Runtime.evaluate", { expression, returnByValue: true })).result.value;
  for (const d of ["Page", "Network", "Runtime", "Log"]) await send(`${d}.enable`);

  const views = [["preview.png", 1440, 900, false], ["desktop.png", 1440, 900, true], ["mobile.png", 390, 844, true]];
  for (const [name, width, height, full] of views) {
    await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
    await send("Page.navigate", { url: pathToFileURL(join(here, "index.html")).href });
    await sleep(700);
    assert.ok(await js("document.documentElement.scrollWidth") <= width, `overflow at ${width}px`);
    // anything whose text is wider than its box would be clipped or collide
    assert.deepEqual(await js(`[...document.querySelectorAll('h1,h2,h3,p,li>span,.cell,dd')]
      .filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline')
      .map(e => e.textContent.slice(0, 40))`), [], `clipped text at ${width}px`);
    assert.equal(await js("document.querySelectorAll('.stages li').length"), 5);
    assert.equal(await js("document.querySelectorAll('.cell.hit.a').length"), 2);
    assert.equal(await js("document.querySelectorAll('.cell.hit.b').length"), 12);
    assert.equal(await js("document.querySelectorAll('.plot b').length"), 400);
    const { data } = await send("Page.captureScreenshot", { captureBeyondViewport: full, format: "png" });
    writeFileSync(join(here, name), Buffer.from(data, "base64"));
  }
  assert.deepEqual(errors, []);
  assert.ok(requests.every(u => /^(file|data|about):/.test(u)), `network request: ${requests}`);
  console.log(`PASS: 1440px and 390px, no overflow or clipped text, 0 console errors, ${requests.length} requests all local`);
  await send("Browser.close");
} finally {
  proc.kill();
  await sleep(500);
  try { rmSync(profile, { recursive: true, force: true }); } catch {}
}
