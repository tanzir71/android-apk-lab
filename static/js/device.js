/* Device hints for install help: Android version, CPU type and brand.
   Uses User-Agent Client Hints when the browser offers them, else the UA string.
   Never blocks: callers get {} when nothing is known. A visitor's own choice wins. */
(function () {
  "use strict";
  var KEY = "apklab.device";
  var SDK = { "17": 37, "16": 36, "15": 35, "14": 34, "13": 33, "12": 31, "11": 30, "10": 29, "9": 28, "8.1": 27, "8": 26, "7.1": 25, "7": 24 };
  var NAMES = { 37: "17", 36: "16", 35: "15", 34: "14", 33: "13", 32: "12L", 31: "12", 30: "11", 29: "10", 28: "9", 27: "8.1", 26: "8.0", 25: "7.1", 24: "7.0" };
  var ABI = { "arm64-v8a": "arm64", "armeabi-v7a": "armv7", "x86_64": "x86_64" };
  var BRAND = { samsung: "Samsung", google: "Pixel", xiaomi: "Xiaomi", oppo: "Oppo", vivo: "Vivo", motorola: "Motorola" };

  function sdkFor(version) {
    if (!version) return null;
    var parts = String(version).split(".");
    return SDK[parts[0] + "." + parts[1]] || SDK[parts[0]] || null;
  }
  function brandFor(model) {
    if (!model) return "";
    if (/^SM-|^Galaxy|samsung/i.test(model)) return "samsung";
    if (/^Pixel/i.test(model)) return "google";
    if (/^(M2|2[0-9]{3}|Redmi|POCO|Mi )/i.test(model)) return "xiaomi";
    if (/^(CPH|RMX|OnePlus)/i.test(model)) return "oppo";
    if (/^V2[0-9]{3}|vivo/i.test(model)) return "vivo";
    if (/^moto/i.test(model)) return "motorola";
    return "";
  }

  function fromUaString() {
    var ua = navigator.userAgent || "";
    var m = /Android ([0-9.]+);\s*([^;)]*)/.exec(ua);
    if (!m) return {};
    // Reduced Chrome UAs say "Android 10; K"; that version is frozen and means nothing.
    if (m[1] === "10" && m[2].trim() === "K") return { android: true };
    return { android: true, sdk: sdkFor(m[1]), brand: brandFor(m[2].trim()), source: "ua" };
  }

  function detect() {
    var uad = navigator.userAgentData;
    if (uad && uad.getHighEntropyValues) {
      return uad.getHighEntropyValues(["platformVersion", "architecture", "bitness", "model"]).then(function (v) {
        if (uad.platform !== "Android") return { android: false };
        var abi = "";
        if (v.architecture === "arm") abi = v.bitness === "32" ? "armeabi-v7a" : (v.bitness === "64" ? "arm64-v8a" : "");
        if (v.architecture === "x86" && v.bitness === "64") abi = "x86_64";
        return { android: true, sdk: sdkFor(v.platformVersion), abi: abi, brand: brandFor(v.model), source: "ua-ch" };
      }, fromUaString);
    }
    return Promise.resolve(fromUaString());
  }

  function saved() {
    try { return JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) { return null; }
  }

  window.ApkDevice = {
    names: NAMES, abiNames: ABI, brandNames: BRAND,
    get: function () {
      var own = saved();
      return detect().then(function (d) {
        d = d || {};
        if (own) {
          ["sdk", "abi", "brand"].forEach(function (k) { if (own[k] !== undefined && own[k] !== "") d[k] = own[k]; });
          d.source = d.source ? d.source + "+choice" : "choice";
        }
        return d;
      }, function () { return own || {}; });
    },
    save: function (d) {
      try { localStorage.setItem(KEY, JSON.stringify(d)); } catch (e) { /* private mode */ }
    },
    describe: function (d) {
      var parts = [];
      if (d.sdk) parts.push("Android " + (NAMES[d.sdk] || "API " + d.sdk));
      if (d.abi) parts.push(ABI[d.abi] || d.abi);
      if (d.brand) parts.push(BRAND[d.brand] || d.brand);
      return parts.join(" · ");
    }
  };
})();
