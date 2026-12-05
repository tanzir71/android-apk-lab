/* APK Lab verify: SHA-256 of a file and of its signing certificate, looked up in apps.json.
   Runs entirely in the browser. The core is UMD so `node --test` can load it (tests/js/). */
(function (root, factory) {
  "use strict";
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.ApkVerify = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // ------------------------------------------------------------------ SHA-256 (incremental)
  var K = new Uint32Array([
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
  ]);

  function Sha256() {
    this.h = new Uint32Array([0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]);
    this.w = new Uint32Array(64);
    this.buf = new Uint8Array(64);
    this.bufLen = 0;
    this.total = 0;
  }
  Sha256.prototype._block = function (b, off) {
    var w = this.w, h = this.h, i, t1, t2;
    for (i = 0; i < 16; i++) {
      w[i] = (b[off + 4 * i] << 24) | (b[off + 4 * i + 1] << 16) | (b[off + 4 * i + 2] << 8) | b[off + 4 * i + 3];
    }
    for (i = 16; i < 64; i++) {
      var x = w[i - 15], y = w[i - 2];
      var s0 = ((x >>> 7) | (x << 25)) ^ ((x >>> 18) | (x << 14)) ^ (x >>> 3);
      var s1 = ((y >>> 17) | (y << 15)) ^ ((y >>> 19) | (y << 13)) ^ (y >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0;
    }
    var a = h[0], bb = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
    for (i = 0; i < 64; i++) {
      t1 = (hh + (((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7))) + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
      t2 = ((((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10))) + ((a & bb) ^ (a & c) ^ (bb & c))) | 0;
      hh = g; g = f; f = e; e = (d + t1) | 0; d = c; c = bb; bb = a; a = (t1 + t2) | 0;
    }
    h[0] = (h[0] + a) | 0; h[1] = (h[1] + bb) | 0; h[2] = (h[2] + c) | 0; h[3] = (h[3] + d) | 0;
    h[4] = (h[4] + e) | 0; h[5] = (h[5] + f) | 0; h[6] = (h[6] + g) | 0; h[7] = (h[7] + hh) | 0;
  };
  Sha256.prototype.update = function (data) {
    var i = 0, n = data.length;
    this.total += n;
    if (this.bufLen) {
      while (i < n && this.bufLen < 64) this.buf[this.bufLen++] = data[i++];
      if (this.bufLen < 64) return this;
      this._block(this.buf, 0);
      this.bufLen = 0;
    }
    for (; i + 64 <= n; i += 64) this._block(data, i);
    while (i < n) this.buf[this.bufLen++] = data[i++];
    return this;
  };
  Sha256.prototype.digest = function () {
    var bits = this.total * 8;
    var pad = new Uint8Array(((this.bufLen < 56) ? 56 : 120) - this.bufLen + 8);
    pad[0] = 0x80;
    var hi = Math.floor(bits / 0x100000000), lo = bits >>> 0;
    var p = pad.length - 8;
    pad[p] = hi >>> 24; pad[p + 1] = hi >>> 16; pad[p + 2] = hi >>> 8; pad[p + 3] = hi;
    pad[p + 4] = lo >>> 24; pad[p + 5] = lo >>> 16; pad[p + 6] = lo >>> 8; pad[p + 7] = lo;
    this.total -= pad.length; // padding doesn't count toward the message length
    this.update(pad);
    var out = new Uint8Array(32);
    for (var i = 0; i < 8; i++) {
      out[4 * i] = this.h[i] >>> 24; out[4 * i + 1] = this.h[i] >>> 16;
      out[4 * i + 2] = this.h[i] >>> 8; out[4 * i + 3] = this.h[i];
    }
    return out;
  };

  function hex(bytes) {
    var s = "";
    for (var i = 0; i < bytes.length; i++) s += (bytes[i] < 16 ? "0" : "") + bytes[i].toString(16);
    return s;
  }
  function sha256Hex(bytes) { return hex(new Sha256().update(bytes).digest()); }

  /** Accepts hex with or without colons or spaces; returns 64 lowercase hex chars or null. */
  function normalizeHash(s) {
    var h = String(s || "").replace(/[\s:]/g, "").toLowerCase();
    return /^[0-9a-f]{64}$/.test(h) ? h : null;
  }

  // ------------------------------------------------------------------ APK Signing Block
  var BLOCK_IDS = { "1b93ad61": "v3.1", "f05368c0": "v3", "7109871a": "v2" };
  var PREFER = [0x1b93ad61, 0xf05368c0, 0x7109871a];
  var MAGIC = "APK Sig Block 42";

  function u32(b, o) { return (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)) >>> 0; }
  function u64(b, o) { return u32(b, o) + u32(b, o + 4) * 0x100000000; }

  function lenPrefixed(b, o, end) {
    if (o + 4 > end) throw new Error("truncated");
    var n = u32(b, o);
    if (o + 4 + n > end) throw new Error("truncated");
    return { start: o + 4, end: o + 4 + n };
  }

  /** First certificate (DER) of the first signer in a v2/v3/v3.1 block value. */
  function firstCertificate(v) {
    var signers = lenPrefixed(v, 0, v.length);
    var signer = lenPrefixed(v, signers.start, signers.end);
    var signed = lenPrefixed(v, signer.start, signer.end);
    var digests = lenPrefixed(v, signed.start, signed.end);
    var certs = lenPrefixed(v, digests.end, signed.end);
    var cert = lenPrefixed(v, certs.start, certs.end);
    return v.subarray(cert.start, cert.end);
  }

  /**
   * read(offset, length) -> Promise<Uint8Array>; size: total bytes.
   * Resolves {schemes: ["v2", ...], certificate: Uint8Array, certSha256: hex} or null when unsigned (v1 only).
   */
  function readSigningBlock(read, size) {
    var tailLen = Math.min(size, 65535 + 22);
    return read(size - tailLen, tailLen).then(function (tail) {
      var eocd = -1;
      for (var i = tail.length - 22; i >= 0; i--) {
        if (tail[i] === 0x50 && tail[i + 1] === 0x4b && tail[i + 2] === 0x05 && tail[i + 3] === 0x06 &&
            i + 22 + (tail[i + 20] | (tail[i + 21] << 8)) === tail.length) { eocd = i; break; }
      }
      if (eocd < 0) throw new Error("Not a ZIP file, so not an APK.");
      var cdOffset = u32(tail, eocd + 16);
      if (cdOffset < 32 || cdOffset > size) return null;
      return read(cdOffset - 24, 24).then(function (footer) {
        var magic = "";
        for (var j = 8; j < 24; j++) magic += String.fromCharCode(footer[j]);
        if (magic !== MAGIC) return null;
        var blockSize = u64(footer, 0);
        var start = cdOffset - blockSize - 8;
        if (start < 0 || blockSize < 24) throw new Error("Damaged signing block.");
        return read(start, blockSize + 8).then(function (block) {
          if (u64(block, 0) !== blockSize) throw new Error("Damaged signing block.");
          var found = {};
          var o = 8, end = block.length - 24;
          while (o + 12 <= end) {
            var len = u64(block, o);
            if (len < 4 || o + 8 + len > end) throw new Error("Damaged signing block.");
            var id = u32(block, o + 8);
            found[id] = block.subarray(o + 12, o + 8 + len);
            o += 8 + len;
          }
          var schemes = [];
          ["7109871a", "f05368c0", "1b93ad61"].forEach(function (k) {
            if (found[parseInt(k, 16)]) schemes.push(BLOCK_IDS[k]);
          });
          for (var p = 0; p < PREFER.length; p++) {
            if (found[PREFER[p]]) {
              var cert = firstCertificate(found[PREFER[p]]);
              return { schemes: schemes, certificate: cert, certSha256: sha256Hex(cert) };
            }
          }
          return null;
        });
      });
    });
  }

  // ------------------------------------------------------------------ apps.json lookup
  function buildIndex(apps) {
    var files = {}, signers = {};
    apps.forEach(function (a) {
      var add = function (ver, arts, sigs) {
        arts.forEach(function (x) { files[x.sha256] = { app: a, version: ver, abi: x.abi, signers: sigs }; });
        sigs.forEach(function (s) { if (!signers[s]) signers[s] = { app: a, version: ver }; });
      };
      add(a.version.version, a.version.artifacts, a.signers.map(function (s) { return s.sha256; }));
      (a.history || []).forEach(function (h) { add(h.version, h.artifacts, h.signers); });
    });
    return { files: files, signers: signers };
  }

  /** {fileSha, certSha} -> {kind: exact|signer|cert|none|mismatch, ...}. cert = a pasted certificate hash. */
  function lookup(index, q) {
    var f = q.fileSha && index.files[q.fileSha];
    if (f) {
      if (q.certSha && f.signers.indexOf(q.certSha) < 0) return { kind: "mismatch", app: f.app, version: f.version, abi: f.abi };
      return { kind: "exact", app: f.app, version: f.version, abi: f.abi };
    }
    var s = q.certSha && index.signers[q.certSha];
    if (s) return { kind: q.fileSha ? "signer" : "cert", app: s.app, version: s.version };
    return { kind: "none" };
  }

  // ------------------------------------------------------------------ browser UI
  var ABI = { "arm64-v8a": "arm64", "armeabi-v7a": "armv7", "x86_64": "x86_64", "x86": "x86", universal: "Universal" };

  function colon(h) { return h.toUpperCase().match(/.{2}/g).join(":"); }
  function shortFp(h) { var c = colon(h); return c.slice(0, 5) + " … " + c.slice(-5); }

  function fileReader(file) {
    return function (offset, length) {
      return file.slice(offset, offset + length).arrayBuffer().then(function (b) { return new Uint8Array(b); });
    };
  }

  function hashFile(file, onProgress) {
    var subtle = typeof crypto !== "undefined" && crypto.subtle;
    if (subtle && file.size <= 100 * 1024 * 1024) {
      onProgress(0.5);
      return file.arrayBuffer().then(function (b) { return subtle.digest("SHA-256", b); })
        .then(function (d) { onProgress(1); return hex(new Uint8Array(d)); });
    }
    var h = new Sha256(), chunk = 4 * 1024 * 1024, pos = 0;
    return new Promise(function (resolve, reject) {
      (function next() {
        if (pos >= file.size) { onProgress(1); resolve(hex(h.digest())); return; }
        file.slice(pos, pos + chunk).arrayBuffer().then(function (b) {
          h.update(new Uint8Array(b));
          pos += b.byteLength;
          onProgress(pos / file.size);
          setTimeout(next, 0);
        }, reject);
      })();
    });
  }

  function mount(el) {
    var appsUrl = el.getAttribute("data-apps");
    var result = el.querySelector("[data-result]");
    var bar = el.querySelector("[data-progress]");
    var drop = el.querySelector("[data-drop]");
    var input = el.querySelector("[data-file]");
    var paste = el.querySelector("[data-paste]");
    var indexP = null;
    function index() {
      if (!indexP) indexP = fetch(appsUrl).then(function (r) { return r.json(); }).then(buildIndex);
      return indexP;
    }

    function show(tone, chipText, title, lines, href) {
      result.className = "vresult" + (tone ? " vresult--" + tone : "");
      result.textContent = "";
      var chip = document.createElement("span");
      chip.className = "chip" + (tone ? " chip--" + tone : "");
      if (tone) { var dot = document.createElement("span"); dot.className = "chip__dot"; chip.appendChild(dot); }
      chip.appendChild(document.createTextNode(chipText));
      var body = document.createElement("div");
      var t = document.createElement(href ? "a" : "div");
      t.className = "vresult__title";
      t.textContent = title;
      if (href) t.href = href;
      body.appendChild(t);
      lines.forEach(function (l) {
        var m = document.createElement("div");
        m.className = "t-mono-s";
        m.textContent = l;
        body.appendChild(m);
      });
      result.appendChild(chip);
      result.appendChild(body);
    }
    function progress(p) {
      bar.hidden = p >= 1;
      bar.firstElementChild.style.width = Math.round(p * 100) + "%";
    }

    function report(r, q) {
      var a = r.app;
      var signer = a && a.signers[0];
      if (r.kind === "exact") {
        show("ok", "Match", a.name + " " + r.version + " · " + (ABI[r.abi] || r.abi),
          ["Signed by " + signer.subject.split(",")[0] + " · " + shortFp(q.certSha || signer.sha256)], a.page_url);
      } else if (r.kind === "cert") {
        show("ok", "Signer", "Certificate of " + a.name,
          ["Every " + a.name + " release is signed with it. " + shortFp(q.certSha)], a.page_url);
      } else if (r.kind === "signer") {
        show("warn", "Signer only", "Signed by " + a.name + "'s key",
          ["This exact file isn't listed. It may be a newer or older build."], a.page_url);
      } else if (r.kind === "mismatch") {
        show("risk", "No match", "Same hash as " + a.name + ", different signer",
          ["Don't install it."]);
      } else {
        show("risk", "No match", "Not a build listed here. Don't install it.",
          [q.fileSha ? "SHA-256 " + shortFp(q.fileSha) : "SHA-256 " + shortFp(q.certSha)]);
      }
    }

    function checkFile(file) {
      show("", "Checking", file.name, ["Reading " + (file.size / 1e6).toFixed(1) + " MB in your browser"]);
      progress(0);
      var sigP = readSigningBlock(fileReader(file), file.size).catch(function (e) { return { error: e.message }; });
      Promise.all([hashFile(file, progress), sigP, index()]).then(function (res) {
        var fileSha = res[0], sig = res[1], idx = res[2];
        if (sig && sig.error) { show("risk", "Not an APK", file.name, [sig.error]); return; }
        if (!sig) {
          show("risk", "Unsigned", "No v2 or v3 signature found", ["Android 11 and later refuse to install it."]);
          return;
        }
        report(lookup(idx, { fileSha: fileSha, certSha: sig.certSha256 }), { fileSha: fileSha, certSha: sig.certSha256 });
      }, function (e) { progress(1); show("risk", "Error", "Couldn't read the file", [String(e && e.message || e)]); });
    }

    if (input) input.addEventListener("change", function () { if (input.files[0]) checkFile(input.files[0]); });
    if (drop) {
      ["dragenter", "dragover"].forEach(function (ev) {
        drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add("is-over"); });
      });
      ["dragleave", "drop"].forEach(function (ev) {
        drop.addEventListener(ev, function () { drop.classList.remove("is-over"); });
      });
      drop.addEventListener("drop", function (e) {
        e.preventDefault();
        if (e.dataTransfer.files[0]) checkFile(e.dataTransfer.files[0]);
      });
    }
    if (paste) {
      paste.addEventListener("submit", function (e) {
        e.preventDefault();
        var h = normalizeHash(paste.elements.hash.value);
        if (!h) { show("warn", "Format", "That isn't a SHA-256", ["Paste 64 hex characters; colons and spaces are fine."]); return; }
        index().then(function (idx) {
          var asFile = idx.files[h];
          report(asFile ? lookup(idx, { fileSha: h }) : lookup(idx, { certSha: h }), asFile ? { fileSha: h } : { certSha: h });
        });
      });
    }
  }

  if (typeof document !== "undefined") {
    var boot = function () { document.querySelectorAll("[data-verify]").forEach(mount); };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
    else boot();
  }

  return {
    Sha256: Sha256, sha256Hex: sha256Hex, hex: hex, normalizeHash: normalizeHash,
    readSigningBlock: readSigningBlock, firstCertificate: firstCertificate,
    buildIndex: buildIndex, lookup: lookup
  };
});
