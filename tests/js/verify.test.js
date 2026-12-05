// Node built-in test runner, no dependencies:  node --test tests/js/
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

const V = require("../../site/static/js/verify.js");
const ROOT = path.resolve(__dirname, "../..");
const FIX = path.join(ROOT, "tests/fixtures/sigblocks");
const facts = JSON.parse(fs.readFileSync(path.join(ROOT, "tests/fixtures/apk-facts-2026-12-05.json"), "utf8"));
const index = JSON.parse(fs.readFileSync(path.join(FIX, "index.json"), "utf8"));

function reader(buf) {
  return (offset, length) => Promise.resolve(new Uint8Array(buf.buffer, buf.byteOffset + offset, length));
}
function nodeSha(buf) { return crypto.createHash("sha256").update(buf).digest("hex"); }

test("SHA-256 matches node:crypto for edge-case lengths", () => {
  for (const n of [0, 1, 55, 56, 63, 64, 65, 119, 120, 1000, 65537]) {
    const buf = crypto.randomBytes(n);
    assert.equal(V.sha256Hex(new Uint8Array(buf)), nodeSha(buf), `length ${n}`);
  }
  assert.equal(V.sha256Hex(new TextEncoder().encode("abc")),
    "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
});

test("SHA-256 gives the same digest when fed in uneven chunks", () => {
  const buf = crypto.randomBytes(300000);
  const h = new V.Sha256();
  let pos = 0;
  for (const step of [1, 63, 64, 65, 4096, 100000]) {
    h.update(new Uint8Array(buf.subarray(pos, pos + step)));
    pos += step;
  }
  h.update(new Uint8Array(buf.subarray(pos)));
  assert.equal(V.hex(h.digest()), nodeSha(buf));
});

test("normalizeHash accepts colons, spaces and case; rejects the rest", () => {
  const h = "46f3a33898fe91ef1b86972bb961ce0cab671e6e1d9c93e2ae377a867e69e9ad";
  assert.equal(V.normalizeHash(h.toUpperCase().match(/../g).join(":")), h);
  assert.equal(V.normalizeHash(" " + h + "\n"), h);
  assert.equal(V.normalizeHash(h.slice(1)), null);
  assert.equal(V.normalizeHash("z".repeat(64)), null);
});

test("every fixture's signer matches the facts snapshot", async () => {
  assert.ok(index.length >= 10, "run tools/make_sig_fixtures.py to create fixtures");
  for (const { bin, location } of index) {
    const fact = facts.apks.find((a) => a.location === location);
    assert.ok(fact, `no facts entry for ${location}`);
    const buf = fs.readFileSync(path.join(FIX, bin));
    const sig = await V.readSigningBlock(reader(buf), buf.length);
    assert.ok(sig, `${bin}: no signing block found`);
    assert.equal(sig.certSha256, fact.signers[0].sha256, `${bin}: signer`);
    assert.deepEqual(sig.schemes, fact.signature_schemes, `${bin}: schemes`);
    assert.equal(nodeSha(Buffer.from(sig.certificate)), fact.signers[0].sha256);
  }
});

test("a ZIP without a signing block resolves to null (v1-only or unsigned)", async () => {
  const eocd = Buffer.alloc(22);
  eocd.writeUInt32LE(0x06054b50, 0);
  eocd.writeUInt32LE(64, 16);           // central directory at 64, after plain data
  const buf = Buffer.concat([Buffer.alloc(64), eocd]);
  assert.equal(await V.readSigningBlock(reader(buf), buf.length), null);
});

test("a file that isn't a ZIP is rejected", async () => {
  const buf = crypto.randomBytes(5000);
  buf.fill(0, buf.length - 100);       // make sure no stray EOCD signature lands at the end
  await assert.rejects(V.readSigningBlock(reader(buf), buf.length), /Not a ZIP/);
});

test("a truncated signing block is reported, not misread", async () => {
  const good = fs.readFileSync(path.join(FIX, index[0].bin));
  const bad = Buffer.from(good);
  bad.writeUInt32LE(0xffffff, 8);       // first pair claims to be far longer than the block
  await assert.rejects(V.readSigningBlock(reader(bad), bad.length), /Damaged/);
});

const apps = [
  {
    slug: "a", name: "App A", page_url: "https://x/a/",
    version: { version: "2.0.0", artifacts: [{ abi: "arm64-v8a", sha256: "f".repeat(64) }] },
    signers: [{ sha256: "1".repeat(64), subject: "CN=A" }],
    history: [{ version: "1.0.0", artifacts: [{ abi: "universal", sha256: "e".repeat(64) }], signers: ["2".repeat(64)] }],
  },
];

test("lookup: exact match, signer-only match, pasted certificate and no match", () => {
  const idx = V.buildIndex(apps);
  assert.equal(V.lookup(idx, { fileSha: "f".repeat(64), certSha: "1".repeat(64) }).kind, "exact");
  assert.equal(V.lookup(idx, { fileSha: "e".repeat(64), certSha: "2".repeat(64) }).version, "1.0.0");
  assert.equal(V.lookup(idx, { fileSha: "0".repeat(64), certSha: "1".repeat(64) }).kind, "signer");
  assert.equal(V.lookup(idx, { certSha: "2".repeat(64) }).kind, "cert");
  assert.equal(V.lookup(idx, { fileSha: "f".repeat(64), certSha: "9".repeat(64) }).kind, "mismatch");
  assert.equal(V.lookup(idx, { fileSha: "0".repeat(64), certSha: "9".repeat(64) }).kind, "none");
});

test("whole cached APKs hash to the checksums in data/releases (skipped without .cache)", async (t) => {
  const cache = path.join(ROOT, ".cache/apks");
  if (!fs.existsSync(cache)) { t.skip("no .cache/apks; run tools/ingest.py"); return; }
  const rel = JSON.parse(fs.readFileSync(path.join(ROOT, "data/releases/dayline.json"), "utf8"));
  const art = rel.versions[0].artifacts[0];
  const file = path.join(cache, "dayline", rel.versions[0].tag, art.name);
  if (!fs.existsSync(file)) { t.skip("dayline APK not cached"); return; }
  const buf = fs.readFileSync(file);
  const h = new V.Sha256();
  for (let i = 0; i < buf.length; i += 1 << 20) h.update(new Uint8Array(buf.subarray(i, i + (1 << 20))));
  assert.equal(V.hex(h.digest()), art.sha256);
  const sig = await V.readSigningBlock(reader(buf), buf.length);
  assert.equal(sig.certSha256, rel.versions[0].signers[0].sha256);
});
