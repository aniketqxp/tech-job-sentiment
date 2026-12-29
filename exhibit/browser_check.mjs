// Drive the exhibit in headless Chrome with real mouse input (Node 22+, no packages).
//   node exhibit/browser_check.mjs [path-to-chrome]
import { spawn } from "node:child_process";
import { readFileSync, writeFileSync, mkdtempSync, existsSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));
const chrome = process.argv[2] ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
const data = JSON.parse(readFileSync(join(here, "data.json"), "utf8"));
const profile = mkdtempSync(join(tmpdir(), "exhibit-"));
const proc = spawn(chrome, ["--headless=new", "--remote-debugging-port=0",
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
  const point = async selector => {
    await js(`document.querySelector('${selector}').scrollIntoView({block:'center'})`);
    return js(`(()=>{const r=document.querySelector('${selector}').getBoundingClientRect();return{x:r.x+r.width/2,y:r.y+r.height/2}})()`);
  };
  const mouse = (type, p) => send("Input.dispatchMouseEvent", { type, ...p, button: "left", clickCount: 1 });
  const click = async s => { const p = await point(s); await mouse("mouseMoved", p); await mouse("mousePressed", p); await mouse("mouseReleased", p); };
  const size = (width, height) => send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });

  for (const d of ["Page", "Network", "Runtime", "Log"]) await send(`${d}.enable`);
  await size(1100, 900);
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: "light" }] });
  await send("Page.navigate", { url: pathToFileURL(join(here, "index.html")).href });
  await sleep(800);

  const caption = () => js("document.getElementById('timecap').textContent");
  const total = data.items.total.toLocaleString("en-US");
  assert.ok((await caption()).includes(`n=${total}`));
  assert.equal(await js("document.querySelectorAll('#time .col').length"), data.windows.length);

  for (const sub of data.subreddits) {
    await click(`#filter [data-v="${sub}"]`);
    const n = data.sentiment.filter(r => r.subreddit === sub).reduce((a, r) => a + r.n, 0);
    assert.ok((await caption()).includes(`n=${n.toLocaleString("en-US")}`), `filter ${sub}`);
  }
  await click('#filter [data-v="both"]');
  assert.ok((await caption()).includes(`n=${total}`));

  const cell = "#cm-roberta tr:nth-child(2) td";
  const count = data.metrics.roberta.matrix[0][0];
  assert.equal(await js(`document.querySelector('${cell}').textContent`), String(count));
  await click('#units [data-v="share"]');
  assert.match(await js(`document.querySelector('${cell}').textContent`), /%$/);
  await click('#units [data-v="count"]');

  await mouse("mouseMoved", await point("#time .stack div:last-child"));
  assert.equal(await js("document.getElementById('tip').hidden"), false);
  assert.match(await js("document.getElementById('tip').textContent"), /2024Q1 negative: [\d,]+ of/);

  await click("details summary");
  assert.equal(await js("document.querySelector('details').open"), true);
  await click("details summary");

  await size(390, 800);
  await sleep(200);
  assert.ok(await js("document.documentElement.scrollWidth") <= 390, "page overflows at 390px");

  await size(1100, 900);
  await js("document.getElementById('tip').hidden=true; scrollTo(0,0)");
  await sleep(200);
  const shot = async name => {
    const { data: png } = await send("Page.captureScreenshot", { captureBeyondViewport: true, format: "png" });
    writeFileSync(name, Buffer.from(png, "base64"));
  };
  await shot(join(here, "screenshot.png"));
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: "dark" }] });
  await sleep(200);
  await shot(join(tmpdir(), "exhibit-dark.png"));

  assert.deepEqual(errors, []);
  assert.ok(requests.every(u => /^(file|data|about):/.test(u)), `network request: ${requests}`);
  console.log(`PASS: filters, unit toggle, tooltip, details, 390px width; ${requests.length} request(s), all local; 0 console errors`);
  await send("Browser.close");
} finally {
  proc.kill();
  await sleep(500);
  try { rmSync(profile, { recursive: true, force: true }); } catch {}
}
