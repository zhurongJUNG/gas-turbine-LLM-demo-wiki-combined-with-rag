// 提取 demo.html 中的内联 <script> 并用 node --check 校验语法
import { readFileSync, writeFileSync, mkdirSync, rmSync } from 'fs';
import { spawnSync } from 'child_process';

const html = readFileSync('demo.html', 'utf8');
rmSync('demo_build/_chk', { recursive: true, force: true });
mkdirSync('demo_build/_chk', { recursive: true });

const re = /<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g;
let m, i = 0, fail = 0;
while ((m = re.exec(html)) !== null) {
  const code = m[1];
  if (code.trim().length < 10) continue;
  const f = `demo_build/_chk/s${i}.js`;
  writeFileSync(f, code);
  const r = spawnSync('node', ['--check', f], { encoding: 'utf8' });
  const size = code.length;
  if (r.status === 0) {
    console.log(`OK   s${i}  (${size} chars, lines=${code.split('\n').length})`);
  } else {
    fail++;
    console.log(`FAIL s${i}  (${size} chars)\n${r.stderr.slice(0, 1500)}`);
  }
  i++;
}
console.log(fail === 0 ? `\nAll ${i} script blocks passed node --check` : `\n${fail}/${i} blocks FAILED`);
process.exit(fail === 0 ? 0 : 1);
