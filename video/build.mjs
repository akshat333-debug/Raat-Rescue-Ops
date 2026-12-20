// Joins each scene's screen recording (or title card) with its voiceover, then all scenes into one MP4.
// A scene's kept stretches are joined, then slowed (to 0.8x) or sped up (to 1.35x), then held on the last frame to match its voice.
// Needs ffmpeg. Usage: node video/build.mjs  ->  video/out/raat-rescue-ops-demo.mp4
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'

const OUT = new URL('out/', import.meta.url).pathname
const scenes = JSON.parse(fs.readFileSync(new URL('scenes.json', import.meta.url)))
const dur = (f) => Number(execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f]).toString())
const ff = (args) => execFileSync('ffmpeg', ['-v', 'error', '-y', ...args], { stdio: 'inherit' })
const ENC = ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-r', '30', '-preset', 'medium', '-crf', '20', '-c:a', 'aac', '-ar', '48000', '-ac', '2', '-b:a', '160k']
const LEAD = 0.3, TAIL = 0.5 // silence before and after each voice line

const list = []
for (const { id } of scenes) {
  const wav = `${OUT}${id}.wav`, mp4 = `${OUT}${id}.mp4`
  const T = LEAD + dur(wav) + TAIL
  const audio = `[1:a]adelay=${LEAD * 1000}:all=1,apad,atrim=0:${T.toFixed(3)}[a]`
  if (fs.existsSync(`${OUT}${id}.png`)) {
    ff(['-loop', '1', '-i', `${OUT}${id}.png`, '-i', wav, '-filter_complex',
      `[0:v]scale=1280:800,fade=in:0:9,trim=0:${T.toFixed(3)},setpts=PTS-STARTPTS[v];${audio}`, '-map', '[v]', '-map', '[a]', ...ENC, '-t', T.toFixed(3), mp4])
  } else {
    const parts = JSON.parse(fs.readFileSync(`${OUT}${id}.json`))
    const V = parts.reduce((s, [a, b]) => s + b - a, 0)
    const speed = Math.min(Math.max(V / T, 0.8), 1.35) // a little slower beats a long frozen frame
    const cuts = parts.map(([a, b], i) => `[0:v]trim=${a.toFixed(3)}:${b.toFixed(3)},setpts=PTS-STARTPTS[p${i}]`).join(';')
    const video = `${cuts};${parts.map((_, i) => `[p${i}]`).join('')}concat=n=${parts.length}:v=1:a=0,setpts=PTS/${speed.toFixed(4)},` +
      `fps=30,tpad=stop_mode=clone:stop_duration=${T.toFixed(3)},trim=0:${T.toFixed(3)},setpts=PTS-STARTPTS[v]`
    ff(['-i', `${OUT}${id}.webm`, '-i', wav, '-filter_complex', `${video};${audio}`, '-map', '[v]', '-map', '[a]', ...ENC, '-t', T.toFixed(3), mp4])
    console.log(id, `screen ${V.toFixed(1)}s, voice ${T.toFixed(1)}s, speed ${speed.toFixed(2)}x${V / speed > T + 0.5 ? ', end cut' : ''}`)
  }
  list.push(`file '${mp4}'`)
}
fs.writeFileSync(`${OUT}list.txt`, list.join('\n'))
const final = `${OUT}raat-rescue-ops-demo.mp4`
ff(['-f', 'concat', '-safe', '0', '-i', `${OUT}list.txt`, '-c', 'copy', '-movflags', '+faststart', final])
console.log(`${final}: ${dur(final).toFixed(1)} s`)
