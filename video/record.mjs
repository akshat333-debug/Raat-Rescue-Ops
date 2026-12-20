// Records the demo video's screens from the live app, headless (system Chrome), 1280x800.
// A team member runs it: it asks for the staff demo password (hidden, never stored) and signs in as
// coordinator-1, van-7 and caretaker-1. Every case it makes is labelled "DEMO staged".
// Writes video/out/<scene>.webm + <scene>.json (the stretches to keep, in seconds) and the two title cards.
// Usage: node video/record.mjs            (all scenes)
//        node video/record.mjs cards      (title cards only, no sign-in)
import fs from 'node:fs'
import { createRequire } from 'node:module'
import { execFileSync } from 'node:child_process'

const require = createRequire(`${process.env.HOME}/.nvm/versions/node/v24.20.0/lib/node_modules/@playwright/cli/`)
const { chromium } = require('playwright')
const HERE = new URL('.', import.meta.url).pathname
const OUT = `${HERE}out`
const APP = 'https://main.dfj1qn8mebo0c.amplifyapp.com/'
const API = fs.readFileSync(`${HERE}../web/.env.local`, 'utf8').match(/VITE_API_URL=(\S+)/)[1].replace(/\/$/, '')
const V = { width: 1280, height: 800 }
fs.mkdirSync(OUT, { recursive: true })

const browser = await chromium.launch({ channel: 'chrome' })
const cardsOnly = process.argv[2] === 'cards'

// ---- title cards (no sign-in) ----
const CARD_CSS = `body{margin:0;width:1280px;height:800px;background:radial-gradient(ellipse at 30% 20%,#1b2a4a,#0a1020 70%);
  color:#e8edf7;font-family:'Mukta','Segoe UI',system-ui,sans-serif;display:flex;flex-direction:column;justify-content:center;padding:0 110px;box-sizing:border-box}
  h1{font-size:64px;margin:0 0 18px;letter-spacing:-1px} .dot{color:#f5a524} p{font-size:26px;color:#aab6cc;margin:8px 0;max-width:980px;line-height:1.35}
  .row{display:flex;gap:28px;margin:34px 0} .n{background:#16223b;border:1px solid #2a3a5c;border-radius:16px;padding:22px 28px;flex:1}
  .n b{display:block;font-size:52px;color:#f5a524} .n.g b{color:#3ddc97} .n span{font-size:20px;color:#aab6cc}
  .src{font-size:16px;color:#6f7d96;margin-top:26px} .cast .n b{font-size:40px} .cast em{display:block;font-style:normal;color:#e8edf7;font-size:21px;font-weight:600;margin:4px 0 8px} .svc{display:flex;flex-wrap:wrap;gap:12px;margin:26px 0}
  .svc span{background:#16223b;border:1px solid #2a3a5c;border-radius:999px;padding:10px 18px;font-size:21px}`
const cards = {
  '01-problem': `<h1><span class="dot">●</span> Raat Rescue Ops</h1><p>The control room for Delhi's cold-night rescue.</p>
    <div class="row"><div class="n g"><b>~10,000</b><span>empty night-shelter beds on a winter night (sum of DUSIB nightly counts)</span></div>
    <div class="n"><b>204</b><span>unidentified bodies found on Delhi's streets, 1 Dec 2025 to 6 Jan 2026</span></div>
    <div class="n"><b>15</b><span>rescue teams for the whole city, 10 pm to 4 am</span></div></div>
    <p class="src">Sources: DUSIB nightly occupancy reports (our sum, 382 shelters); Delhi Police ZIPNET via The Patriot, 12 Jan 2026; DUSIB Winter Action Plan 2025-26 via PTI.</p>`,
  '01-cast': `<h1>Who uses it</h1><div class="row cast">
    <div class="n"><b>Riya</b><span><em>Reports</em> Anyone who sees someone in the cold: a passer-by or an NGO volunteer. A web page, no app, no login.</span></div>
    <div class="n"><b>Rohan</b><span><em>Control room</em> The night coordinator, DUSIB or partner-NGO staff. A person decides; the AI only suggests.</span></div>
    <div class="n"><b>Suresh</b><span><em>Van crew</em> Takes a case, gets a shelter with real road times, logs pickup or refusal.</span></div>
    <div class="n"><b>Meena</b><span><em>Shelter</em> Sees who is coming, says yes or "full", confirms arrival.</span></div></div>
    <p class="src">Characters are fictional. Every case in this demo is staged by Team FrostByte.</p>`,
  '09-aws': `<h1>Serverless on AWS</h1><div class="svc">${['AWS Lambda', 'Amazon API Gateway', 'Amazon Cognito', 'Amazon S3',
    'Amazon Bedrock', 'Amazon Rekognition', 'Amazon Transcribe', 'Amazon Polly', 'Amazon Location Service', 'Amazon EventBridge Scheduler',
    'AWS SAM', 'AWS Amplify Hosting', 'GitHub Actions (OIDC)'].map((s) => `<span>${s}</span>`).join('')}</div>
    <p>Real: DUSIB shelter data, road times, forecasts, every state change and its log.</p>
    <p>Staged: every person and report in this demo, by Team FrostByte.</p>
    <h1 style="font-size:44px;margin-top:40px"><span class="dot">●</span> No report left behind.</h1>`,
}
{
  const p = await browser.newPage({ viewport: V })
  for (const [id, html] of Object.entries(cards)) {
    await p.setContent(`<style>${CARD_CSS}</style>${html}`)
    await p.screenshot({ path: `${OUT}/${id}.png` })
  }
  await p.close()
}
if (cardsOnly) { await browser.close(); process.exit(0) }

// ---- sign-in (off camera) ----
// the same hidden prompt as backend/demo-logins.sh (bash read -s): Node's readline needs a real TTY output to see Enter
const hidden = (q) => execFileSync('bash', ['-c', `read -rsp "${q}" p </dev/tty; echo >&2; printf %s "$p"`],
  { stdio: ['inherit', 'pipe', 'inherit'] }).toString()
const PW = process.env.DEMO_PW || hidden('Staff demo password (hidden): ')
async function login(user, screen) {
  const ctx = await browser.newContext({ viewport: V })
  const p = await ctx.newPage()
  await p.goto(APP)
  await p.getByRole('button', { name: screen, exact: true }).click()
  await p.fill('#user', user)
  await p.fill('#pw', PW)
  await p.getByRole('button', { name: 'Sign in' }).click()
  await p.getByRole('button', { name: 'Sign out' }).waitFor({ timeout: 20000 })
  const t = await p.evaluate(() => sessionStorage.getItem('idToken'))
  await ctx.close()
  return t
}
const tok = { coord: await login('coordinator-1', 'Control room'), van: await login('van-7', 'Van'), care: await login('caretaker-1', 'Shelter') }
console.log('signed in: coordinator-1, van-7, caretaker-1')

async function api(t, path, body) {
  const r = await fetch(API + path, { method: body ? 'POST' : 'GET', body: body && JSON.stringify(body),
    headers: { Authorization: `Bearer ${t}`, 'Content-Type': 'application/json' } })
  if (!r.ok) throw new Error(`${path}: ${r.status} ${await r.text()}`)
  return r.json()
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
async function until(what, fn, s = 90) {
  for (let i = 0; i < s; i++) { const v = await fn(); if (v) return v; await sleep(1000) }
  throw new Error(`timed out waiting for ${what}`)
}
const openCase = async (id) => (await api(tok.coord, '/cases')).find((c) => c.case_id === id)

// ---- scenes ----
// A ring where the (invisible, headless) pointer clicks, so viewers see what was pressed.
const RING = () => addEventListener('pointerdown', (e) => {
  const d = document.createElement('div')
  d.style.cssText = `position:fixed;left:${e.clientX - 22}px;top:${e.clientY - 22}px;width:44px;height:44px;border-radius:50%;
    border:3px solid #f5a524;pointer-events:none;z-index:99999;transition:all .6s ease-out;opacity:1`
  document.documentElement.appendChild(d)
  requestAnimationFrame(() => { d.style.transform = 'scale(1.8)'; d.style.opacity = '0' })
  setTimeout(() => d.remove(), 700)
}, true)

async function scene(id, { token, state } = {}, fn) {
  const ctx = await browser.newContext({ viewport: V, recordVideo: { dir: OUT, size: V }, storageState: state })
  if (token) await ctx.addInitScript((t) => sessionStorage.setItem('idToken', t), token)
  await ctx.addInitScript(RING)
  const page = await ctx.newPage()
  const t0 = Date.now(), parts = []
  let from = null
  const now = () => (Date.now() - t0) / 1000
  const cam = {
    on: () => { if (from == null) from = now() },
    off: () => { if (from != null) { parts.push([from, now()]); from = null } },
    hold: (s) => page.waitForTimeout(s * 1000),
    card: (cid) => page.locator(`#case-${cid}`),
  }
  try {
    await fn(page, cam)
  } finally {
    cam.off()
    const st = await ctx.storageState()
    await ctx.close()
    await page.video().saveAs(`${OUT}/${id}.webm`)
    await page.video().delete()
    fs.writeFileSync(`${OUT}/${id}.json`, JSON.stringify(parts))
    console.log('recorded', id, parts.map(([a, b]) => (b - a).toFixed(1)).join('+'), 's')
    state = st
  }
  return state
}
const go = async (page, screen) => {
  await page.goto(APP)
  await page.getByRole('button', { name: screen, exact: true }).click()
}

// 02: a spotter reports (no sign-in)
let caseId
const spotter = await scene('02-report', {}, async (page, c) => {
  await page.goto(APP)
  await page.getByText('Someone out in the cold').waitFor()
  await c.hold(1)
  c.on()
  await c.hold(2.5)
  await page.locator('#desc').pressSequentially('DEMO staged: budhi aurat, bukhar hai', { delay: 45 })
  for (const w of ['elderly', 'sick', 'shivering']) { await page.getByRole('button', { name: w, exact: true }).click(); await c.hold(0.5) }
  await page.locator('#landmark').pressSequentially('Nizamuddin station', { delay: 55 })
  await c.hold(0.6)
  await page.getByRole('button', { name: 'Send report' }).click()
  c.off()
  await page.getByText('Which one? Tap it to send').waitFor({ timeout: 20000 })
  c.on()
  await c.hold(1.8)
  await page.getByText('Which one? Tap it to send').locator('..').getByRole('button').first().click()
  c.off()
  await page.getByText('Van teams can see it now').waitFor({ timeout: 30000 })
  c.on()
  await c.hold(5)
  caseId = await page.evaluate(() => localStorage.getItem('rro-track'))
})
console.log('case', caseId.slice(0, 6))
await until('the report to be read and sorted', async () => { const x = await openCase(caseId); return x?.priority && x.state === 'triaged' })

// 03: control room sees it sorted
await scene('03-control', { token: tok.coord }, async (page, c) => {
  await go(page, 'Control room')
  await c.card(caseId).waitFor({ timeout: 30000 })
  await c.hold(1.5)
  c.on()
  await c.hold(3)
  await c.card(caseId).scrollIntoViewIfNeeded()
  await c.hold(4)
  await c.card(caseId).getByRole('button', { name: 'Show on map' }).click()
  await c.hold(7)
})

// 04: van-7 takes it
await scene('04-van', { token: tok.van }, async (page, c) => {
  await go(page, 'Van')
  await c.card(caseId).waitFor({ timeout: 30000 })
  await c.card(caseId).scrollIntoViewIfNeeded()
  await c.hold(1)
  c.on()
  await c.hold(2.5)
  await c.card(caseId).getByRole('button', { name: 'Take this case' }).click()
  c.off()
  await c.card(caseId).getByText('Going to').waitFor({ timeout: 40000 })
  await c.card(caseId).scrollIntoViewIfNeeded()
  c.on()
  await c.hold(5)
  await c.card(caseId).getByRole('button', { name: 'Hear in Hindi' }).click()
  await c.hold(3)
  await c.card(caseId).getByRole('button', { name: 'On the way' }).click()
  await c.hold(2.5)
  await c.card(caseId).getByRole('button', { name: 'Picked up' }).click()
  await c.hold(3)
})
const first = (await openCase(caseId)).destination.shelter_id
await api(tok.coord, '/staff/caretaker-1/shelter', { shelter_id: first })

// 05: the shelter is full, the case moves on, then arrives
await scene('05-shelter', { token: tok.care }, async (page, c) => {
  await go(page, 'Shelter')
  await c.card(caseId).waitFor({ timeout: 30000 })
  await c.card(caseId).scrollIntoViewIfNeeded()
  await c.hold(1)
  c.on()
  await c.hold(3.5)
  await c.card(caseId).getByRole('button', { name: "Can't take" }).click()
  await c.hold(1.5)
  await c.card(caseId).getByRole('radio', { name: 'full' }).click()
  await c.hold(1)
  await c.card(caseId).getByRole('button', { name: 'Save' }).click()
  await c.hold(1.5)
  c.off()
  const next = await until('the re-route', async () => { const x = await openCase(caseId); return x?.state === 'rerouted' && x.destination.shelter_id })
  await api(tok.coord, '/staff/caretaker-1/shelter', { shelter_id: next }) // the next shelter's caretaker, played by the same login
  await go(page, 'Shelter')
  await c.card(caseId).waitFor({ timeout: 30000 })
  await c.card(caseId).scrollIntoViewIfNeeded()
  await c.hold(1)
  c.on()
  await c.hold(4)
  await c.card(caseId).getByRole('button', { name: 'Confirm arrival' }).click()
  await c.hold(3)
})

// 06: the reporter's tracker
await scene('06-tracker', { state: spotter }, async (page, c) => {
  await page.goto(APP)
  await page.getByText('Safe inside').waitFor({ timeout: 30000 })
  await c.hold(1)
  c.on()
  await c.hold(6)
})

// 07: a refusal, on another staged case
const other = (await api(tok.coord, '/cases')).find((x) => ['reported', 'triaged'].includes(x.state) && x.text?.startsWith('DEMO staged'))
if (!other) throw new Error('no staged case waiting for a van: run the demo top-up or report one')
await scene('07-refusal', { token: tok.van }, async (page, c) => {
  const card = c.card(other.case_id)
  await go(page, 'Van')
  await card.waitFor({ timeout: 30000 })
  await card.scrollIntoViewIfNeeded()
  await c.hold(1)
  c.on()
  await c.hold(2)
  await card.getByRole('button', { name: 'Take this case' }).click()
  c.off()
  await card.getByText('Going to').waitFor({ timeout: 40000 })
  await card.scrollIntoViewIfNeeded()
  c.on()
  await c.hold(2)
  await card.getByRole('button', { name: 'Refused to come' }).click()
  await c.hold(1.5)
  await card.getByRole('radio', { name: 'afraid of theft' }).click()
  await card.getByLabel('Blanket given').check()
  await c.hold(1.5)
  await card.getByRole('button', { name: 'Save' }).click()
  c.off()
  await card.getByText(/re-check/i).waitFor({ timeout: 20000 })
  await card.scrollIntoViewIfNeeded()
  c.on()
  await c.hold(6)
})

// 08: assistant and morning report
await scene('08-assistant', { token: tok.coord }, async (page, c) => {
  await go(page, 'Control room')
  await page.getByRole('tab', { name: 'Assistant' }).waitFor()
  await c.hold(1)
  c.on()
  await c.hold(1.5)
  await page.getByRole('tab', { name: 'Assistant' }).click()
  await c.hold(1.5)
  await page.getByRole('button', { name: 'Which cases need attention right now?' }).click()
  await c.hold(1.5)
  c.off()
  await page.locator('.answer').waitFor({ timeout: 90000 })
  c.on()
  await c.hold(8)
  await page.getByRole('tab', { name: 'Morning report' }).click()
  await c.hold(7)
})

// leave the board as found: the refused staged case is closed
const left = await openCase(other.case_id)
if (left && ['refused', 'recheck_scheduled'].includes(left.state))
  await api(tok.coord, `/cases/${other.case_id}/transition`, { to: 'cancelled', reason: 'demo video run' })
await browser.close()
console.log('done: now run node video/build.mjs')
