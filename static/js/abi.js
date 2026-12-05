/* App page: the CPU-type control picks which APK the download links point at. */
(function () {
  "use strict";
  var seg = document.querySelector("[data-abi-seg]");
  if (!seg) return;
  var radios = Array.prototype.slice.call(seg.querySelectorAll("input[type=radio]"));

  function select(radio) {
    radio.checked = true;
    document.querySelectorAll("[data-abi-link]").forEach(function (a) { a.href = radio.getAttribute("data-url"); });
    document.querySelectorAll("[data-abi-size]").forEach(function (s) { s.textContent = radio.getAttribute("data-size"); });
  }
  radios.forEach(function (r) {
    r.addEventListener("change", function () {
      select(r);
      if (window.ApkDevice) {
        window.ApkDevice.get().then(function (d) { d.abi = r.value; window.ApkDevice.save({ sdk: d.sdk, abi: r.value, brand: d.brand }); });
      }
    });
  });
  if (window.ApkDevice) {
    window.ApkDevice.get().then(function (d) {
      var match = radios.filter(function (r) { return r.value === d.abi; })[0];
      if (match) select(match);
    });
  }
})();
