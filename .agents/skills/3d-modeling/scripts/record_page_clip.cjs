// Record a quick review clip of a live WebGL page (for example to send to a phone), driving it with real inputs.
//   NODE_PATH=<dir with playwright-core> node record_page_clip.cjs <url> <out-dir> <steps.json> [--chrome <exe>] [--size 1280x720] [--setup "<js>"]
// steps.json is a list run in order:
//   {"wait": ms} {"down": "KeyW"} {"up": "KeyW"} {"press": "Digit2"} {"select": ["#css-selector", "value"]} {"eval": "<js in the page>"}
// Writes out-dir/frames/f00000.jpg ... and out-dir/clip.json {count, seconds, fps}, then prints the encode command.
// Frames come from the Chrome screencast at the page's own frame rate. Their timestamps arrive slightly out of order,
// so per-frame durations can be negative: encode at the measured average rate instead (the printed command does).
const {chromium} = require('playwright-core'), fs = require('node:fs'), path = require('node:path');
const args = process.argv.slice(2), opt = (k, d) => { const i = args.indexOf(k); return i < 0 ? d : args.splice(i, 2)[1]; };
const chrome = opt('--chrome', process.env.CHROME), [W, H] = opt('--size', '1280x720').split('x').map(Number), setup = opt('--setup', ''), [url, out, stepsFile] = args;
if (!url || !out || !stepsFile) { console.error('usage: record_page_clip.cjs <url> <out-dir> <steps.json> [--chrome <exe>] [--size WxH] [--setup "<js>"]'); process.exit(2); }
(async () => {
  const steps = JSON.parse(fs.readFileSync(stepsFile, 'utf8')), dir = path.join(out, 'frames'); fs.mkdirSync(dir, {recursive: true});
  for (const f of fs.readdirSync(dir)) if (/^f\d+\.jpg$/.test(f)) fs.unlinkSync(path.join(dir, f));
  const b = await chromium.launch({executablePath: chrome, args: ['--use-angle=gl', '--ignore-gpu-blocklist']});
  try {
    const p = await b.newPage({viewport: {width: W, height: H}}), errors = []; p.on('pageerror', e => errors.push(e.message));
    await p.goto(url); await p.waitForLoadState('load'); await p.mouse.click(W / 2, H / 2); if (setup) await p.evaluate(setup); await p.waitForTimeout(1500);
    const s = await p.context().newCDPSession(p), stamps = []; let n = 0;
    s.on('Page.screencastFrame', e => { fs.writeFileSync(path.join(dir, `f${String(n++).padStart(5, '0')}.jpg`), Buffer.from(e.data, 'base64')); stamps.push(e.metadata.timestamp); s.send('Page.screencastFrameAck', {sessionId: e.sessionId}).catch(() => {}); });
    await s.send('Page.startScreencast', {format: 'jpeg', quality: 90, everyNthFrame: 1});
    for (const st of steps) {
      if ('wait' in st) await p.waitForTimeout(st.wait); else if (st.down) await p.keyboard.down(st.down); else if (st.up) await p.keyboard.up(st.up); else if (st.press) await p.keyboard.press(st.press);
      else if (st.select) await p.selectOption(st.select[0], st.select[1]); else if (st.eval) await p.evaluate(st.eval); else throw new Error('unknown step ' + JSON.stringify(st));
    }
    await s.send('Page.stopScreencast'); await p.waitForTimeout(300);
    const seconds = Math.max(...stamps) - Math.min(...stamps), meta = {count: n, seconds: +seconds.toFixed(3), fps: +(n / seconds).toFixed(3), size: [W, H], errors};
    fs.writeFileSync(path.join(out, 'clip.json'), JSON.stringify(meta, null, 1));
    if (n < 10 || !(seconds > 0)) throw new Error('too few frames: ' + JSON.stringify(meta));
    console.log(JSON.stringify(meta));
    console.log(`ffmpeg -y -framerate ${n}/${seconds.toFixed(3)} -i ${path.join(dir, 'f%05d.jpg')} -vf "fps=30,format=yuv420p" -c:v libx264 -crf 20 -movflags +faststart ${path.join(out, 'clip.mp4')}`);
    if (errors.length) process.exitCode = 1;
  } finally { await b.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
