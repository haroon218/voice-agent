// The browser page with a simulated microphone: node tests/page.js mic.wav company [screenshot folder]
const { chromium } = require('playwright'), [, , wav, who, dir] = process.argv;
(async () => {
  const b = await chromium.launch({ args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', `--use-file-for-fake-audio-capture=${wav}%noloop`, '--autoplay-policy=no-user-gesture-required'] });
  const p = await b.newPage({ viewport: { width: 420, height: 800 } }); p.on('pageerror', e => console.log('PAGE ERROR', e.message)); p.on('console', m => m.type() === 'error' && console.log('CONSOLE', m.text()));
  await p.goto('http://localhost:8080/'); await p.waitForFunction(() => !document.getElementById('b').disabled); await p.selectOption('#who', who); await p.click('#b');
  await p.waitForFunction(() => document.getElementById('b').textContent === 'End call'); if (dir) { await p.waitForTimeout(24000); await p.screenshot({ path: dir + '/page.png' }); }
  await p.waitForFunction(() => document.getElementById('state').textContent.includes('ended') || document.getElementById('state').textContent.includes('passed'), null, { timeout: 90000 }).catch(() => console.log('did not end by itself'));
  console.log(await p.$$eval('.m', L => L.map(d => (d.classList.contains('me') ? 'CALLER ' : 'AGENT  ') + d.innerText.replace(/\n/g, ' | ')).join('\n'))); console.log('STATE', await p.textContent('#state')); await b.close();
})();
