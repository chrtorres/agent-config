// node tests/faults.test.mjs   (prints PASS when every planted fault makes rubble.test.mjs fail)
// Copies app/ and tests/ into a temporary folder, plants one fault at a time in rubble.js, and runs the physics test on it.
import {mkdtempSync, cpSync, readFileSync, writeFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
const here = dirname(dirname(fileURLToPath(import.meta.url)));
const FAULTS = {
  'breaks from the feet': ['key(s, i) > s.cut) { free(s, i);', 'key(s, i) < s.top + s.low - s.cut) { free(s, i);'],
  'rebuilds all at once': ['(st === FREE || st === FLY) && s.since >= s.start[i]', '(st === FREE || st === FLY)'],
  'no gravity': ['g = RUB.gravity, H = s.head;', 'g = 0, H = s.head;'],
};
const missed = [];
for (const [name, [from, to]] of Object.entries(FAULTS)) {
  const dir = mkdtempSync(join(tmpdir(), 'rubble-fault-')); cpSync(join(here, 'app'), join(dir, 'app'), {recursive: true}); cpSync(join(here, 'tests'), join(dir, 'tests'), {recursive: true});
  const f = join(dir, 'app', 'rubble.js'), src = readFileSync(f, 'utf8'); if (src.split(from).length !== 2) { missed.push(`${name}: anchor text not found once`); rmSync(dir, {recursive: true}); continue; }
  writeFileSync(f, src.replace(from, to)); const r = spawnSync(process.execPath, [join(dir, 'tests', 'rubble.test.mjs')], {encoding: 'utf8', timeout: 120000}); rmSync(dir, {recursive: true});
  const caught = !/^PASS$/m.test(r.stdout); console.log(`${caught ? 'caught' : 'MISSED'}: ${name}`); if (!caught) missed.push(name);
}
if (missed.length) { console.log('FAIL', missed.join('; ')); process.exitCode = 1; } else console.log('PASS');
