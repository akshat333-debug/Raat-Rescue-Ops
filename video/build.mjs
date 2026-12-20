// Joins each scene's screen recording (or title card) with its voice lines, burns in a caption per line and
// the line's note (an on-screen label), then joins all scenes into one MP4.
// A scene's kept stretches are joined, then slowed (to 0.8x) or sped up (to 1.5x) to match its voice, then held.
// Needs ffmpeg and system Chrome (renders the caption overlays). Usage: node video/build.mjs
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(`${process.env.HOME}/.nvm/versions/node/v24.20.0/lib/node_modules/@playwright/cli/`)
const { chromium } = require('playwright')
const OUT = new URL('out/', import.meta.url).pathname
const scenes = JSON.parse(fs.readFileSync(new URL('scenes.json', import.meta.url)))
const dur = (f) => Number(execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f]).toString())
const ff = (args) => execFileSync('ffmpeg', ['-v', 'error', '-y', ...args], { stdio: 'inherit' })
const ENC = ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-r', '30', '-preset', 'medium', '-crf', '20', '-c:a', 'aac', '-ar', '48000', '-ac', '2', '-b:a', '160k']
const LEAD = 0.2, GAP = 0.12, TAIL = 0.3 // silence before, between and after voice lines

// one transparent 1280x800 overlay per line: caption at the bottom, note (if any) top left
const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;')
const CSS = `html,body{margin:0;width:1280px;height:800px;background:transparent;font-family:'Mukta','Segoe UI',system-ui,sans-serif}
  .cap{position:absolute;left:50%;bottom:44px;transform:translateX(-50%);width:max-content;max-width:1040px;background:rgba(6,10,20,.82);
    color:#fff;font-size:27px;line-height:1.3;padding:10px 22px;border-radius:12px;text-align:center}
  .note{position:absolute;left:26px;top:132px;max-width:400px;background:rgba(14,22,40,.94);color:#ffe2a8;border-left:5px solid #f5a524;
    font-size:23px;font-weight:600;line-height:1.3;padding:12px 18px;border-radius:10px;box-shadow:0 6px 24px rgba(0,0,0,.45)}`
const browser = await chromium.launch({ channel: 'chrome' })
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } })
async function overlay(file, { say, note }) {
  await page.setContent(`<style>${CSS}</style>${note ? `<div class="note">${esc(note)}</div>` : ''}<div class="cap">${esc(say)}</div>`)
  await page.screenshot({ path: file, omitBackground: true })
}

const list = []
for (const { id, lines } of scenes) {
  const mp4 = `${OUT}${id}.mp4`
  // voice: lines back to back with short gaps; remember when each starts and ends
  let t = LEAD
  const spans = lines.map((_, i) => { const d = dur(`${OUT}${id}-${i}.wav`); const span = [t, t + d]; t += d + GAP; return span })
  const T = t - GAP + TAIL
  for (const [i, l] of lines.entries()) await overlay(`${OUT}${id}-${i}.png`, l)
  const voice = lines.flatMap((_, i) => ['-i', `${OUT}${id}-${i}.wav`])
  const overs = lines.flatMap((_, i) => ['-i', `${OUT}${id}-${i}.png`])
  const first = lines.length + 1 // input index of the first overlay
  const audio = lines.map((_, i) => `[${i + 1}:a]adelay=${Math.round(spans[i][0] * 1000)}:all=1[l${i}]`).join(';') +
    `;${lines.map((_, i) => `[l${i}]`).join('')}amix=inputs=${lines.length}:normalize=0,apad,atrim=0:${T.toFixed(3)}[a]`
  const caps = lines.map((_, i) => `[c${i}];[c${i}][${first + i}:v]overlay=0:0:enable='between(t,${spans[i][0].toFixed(2)},${(spans[i][1] + GAP).toFixed(2)})'`).join('')
  let base, video, info = ''
  if (!fs.existsSync(`${OUT}${id}.webm`)) { // a title card
    base = ['-loop', '1', '-t', T.toFixed(3), '-i', `${OUT}${id}.png`]
    video = `[0:v]scale=1280:800,fps=30,fade=in:0:9,trim=0:${T.toFixed(3)},setpts=PTS-STARTPTS`
  } else {
    base = ['-i', `${OUT}${id}.webm`]
    const parts = JSON.parse(fs.readFileSync(`${OUT}${id}.json`))
    const V = parts.reduce((n, [a, b]) => n + b - a, 0)
    const speed = Math.min(Math.max(V / T, 0.8), 1.5)
    video = parts.map(([a, b], i) => `[0:v]trim=${a.toFixed(3)}:${b.toFixed(3)},setpts=PTS-STARTPTS[p${i}]`).join(';') +
      `;${parts.map((_, i) => `[p${i}]`).join('')}concat=n=${parts.length}:v=1:a=0,setpts=PTS/${speed.toFixed(4)},` +
      `fps=30,tpad=stop_mode=clone:stop_duration=${T.toFixed(3)},trim=0:${T.toFixed(3)},setpts=PTS-STARTPTS`
    info = `screen ${V.toFixed(1)}s at ${speed.toFixed(2)}x${V / speed > T + 0.5 ? ', end cut' : ''}`
  }
  ff([...base, ...voice, ...overs, '-filter_complex', `${video}${caps}[v];${audio}`,
    '-map', '[v]', '-map', '[a]', ...ENC, '-t', T.toFixed(3), mp4])
  console.log(id, `voice ${T.toFixed(1)}s`, info)
  list.push(`file '${mp4}'`)
}
await browser.close()
fs.writeFileSync(`${OUT}list.txt`, list.join('\n'))
const final = `${OUT}raat-rescue-ops-demo.mp4`
ff(['-f', 'concat', '-safe', '0', '-i', `${OUT}list.txt`, '-c', 'copy', '-movflags', '+faststart', final])
console.log(`${final}: ${dur(final).toFixed(1)} s`)
