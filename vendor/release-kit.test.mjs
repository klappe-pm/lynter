// The copied release kit (vendor/release-kit/SOURCE.json) is unchanged, and its version check
// reads the four version places in release-kit.json the way the release workflow needs.
// Needs Python 3.11 or later as python3, or the interpreter named in PYTHON.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {cpSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const folder = path.join(root, 'vendor', 'release-kit');
const record = JSON.parse(readFileSync(path.join(folder, 'SOURCE.json'), 'utf8'));
const python = process.env.PYTHON || 'python3';
const places = ['plugin/manifest.json', 'manifest.json', 'packaging/npm/package.json', 'crates/lynter-cli/Cargo.toml'];

function check(projectRoot, ...args) {
  const script = path.join(folder, 'version_check.py');
  const run = spawnSync(python, ['-I', script, '--root', projectRoot, ...args], {encoding: 'utf8'});
  if (run.error) throw run.error;
  if (/needs Python 3\.11 or later/.test(run.stderr)) {
    throw new Error(`${python} is older than Python 3.11. Set PYTHON to a Python 3.11 or later, such as PYTHON=python3.12.`);
  }
  return {code: run.status, out: run.stdout, err: run.stderr};
}

/** A copy of the four version places and the config in a new folder. */
function copyProject() {
  const dir = mkdtempSync(path.join(tmpdir(), 'lynter-version-'));
  for (const file of [...places, 'release-kit.json']) {
    mkdirSync(path.dirname(path.join(dir, file)), {recursive: true});
    cpSync(path.join(root, file), path.join(dir, file));
  }
  return dir;
}

test('every copied file is unchanged and recorded', () => {
  for (const {to, sha256} of record.files) {
    const sum = createHash('sha256').update(readFileSync(path.join(root, to))).digest('hex');
    assert.equal(sum, sha256, to);
  }
  const present = readdirSync(folder).filter((name) => name !== 'SOURCE.json').map((name) => `vendor/release-kit/${name}`);
  assert.deepEqual(present.sort(), record.files.map((file) => file.to).sort());
});

test('the version places of this repository agree, and with a tag of that version', () => {
  const version = JSON.parse(readFileSync(path.join(root, 'plugin/manifest.json'), 'utf8')).version;
  const plain = check(root);
  assert.equal(plain.code, 0, plain.err);
  const tagged = check(root, `--tag=${version}`);
  assert.equal(tagged.code, 0, tagged.err);
  assert.match(tagged.out, new RegExp(`ok: tag is "${version.replace(/\./g, '\\.')}"`));
});

test('a tag that is not the version fails and names both values', () => {
  const run = check(root, '--tag=99.0.0');
  assert.equal(run.code, 1);
  assert.match(run.err, /mismatch: tag: found "99\.0\.0", expected "/);
});

test('the crate version is read from [package], not from any line that looks like one', () => {
  const version = JSON.parse(readFileSync(path.join(root, 'plugin/manifest.json'), 'utf8')).version;
  const dir = copyProject();
  try {
    const cargo = path.join(dir, 'crates/lynter-cli/Cargo.toml');
    const text = readFileSync(cargo, 'utf8');
    writeFileSync(cargo, `${text.replace(/^version = "[^"]*"$/m, 'version = "9.9.9"')}\n[dependencies.example]\nversion = "${version}"\n`);
    const run = check(dir);
    assert.equal(run.code, 1);
    assert.match(run.err, /mismatch: crates\/lynter-cli\/Cargo\.toml .*found "9\.9\.9"/);
  } finally {
    rmSync(dir, {recursive: true, force: true});
  }
});
