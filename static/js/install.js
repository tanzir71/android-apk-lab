/* Install guide: turns the long page of steps into a stepper.
   Without JS every step shows in order and every button is a plain link. */
(function () {
  "use strict";
  var root = document.querySelector("[data-install]");
  if (!root) return;
  root.classList.add("js-stepper");

  var steps = Array.prototype.slice.call(root.querySelectorAll("[data-step]"));
  var bars = root.querySelector("[data-bars]");
  var counter = root.querySelector("[data-counter]");
  var back = root.querySelector("[data-back]");
  var cta = root.querySelector("[data-route-cta]");
  var name = root.getAttribute("data-name");
  var minSdk = Number(root.getAttribute("data-min-sdk"));
  var device = {};
  var route = (root.querySelector("input[name=route]:checked") || {}).value || "direct";
  var current = 0;

  function visible() {
    return steps.filter(function (s) {
      var when = s.getAttribute("data-when");
      return when !== "samsung" || device.brand === "samsung";
    });
  }

  function render() {
    var vis = visible();
    if (current >= vis.length) current = vis.length - 1;
    var numbered = vis.filter(function (s) { return s.hasAttribute("data-numbered"); });
    steps.forEach(function (s) { s.hidden = s !== vis[current]; });
    var step = vis[current];
    var pos = 0;
    for (var i = 0; i <= current; i++) if (vis[i].hasAttribute("data-numbered")) pos++;
    counter.textContent = step.hasAttribute("data-numbered") ? pos + "/" + numbered.length : "If shown";
    bars.textContent = "";
    numbered.forEach(function (s, i) {
      var b = document.createElement("span");
      if (i < pos) b.className = "is-done";
      bars.appendChild(b);
    });
    bars.classList.toggle("is-complete", current === vis.length - 1);
    root.querySelectorAll("[data-brand-only]").forEach(function (el) {
      el.hidden = el.getAttribute("data-brand-only") !== device.brand;
    });
    root.querySelectorAll("[data-route-only]").forEach(function (el) {
      el.hidden = el.getAttribute("data-route-only").split(" ").indexOf(route) < 0;
    });
    history.replaceState(null, "", "#step-" + step.getAttribute("data-step"));
  }

  function go(delta) {
    current = Math.max(0, Math.min(visible().length - 1, current + delta));
    render();
    window.scrollTo(0, 0);
    var h = visible()[current].querySelector("h1, h2");
    if (h) { h.setAttribute("tabindex", "-1"); h.focus({ preventScroll: true }); }
  }

  back.addEventListener("click", function (e) {
    if (current > 0) { e.preventDefault(); go(-1); }
  });

  root.addEventListener("click", function (e) {
    var next = e.target.closest("[data-next]");
    if (!next) return;
    if (next.getAttribute("href").charAt(0) === "#") e.preventDefault();
    else setTimeout(function () { go(1); }, 400);
    if (next.getAttribute("href").charAt(0) === "#") go(1);
  });

  // Route choice drives the CTA.
  root.querySelectorAll("input[name=route]").forEach(function (r) {
    r.addEventListener("change", function () {
      route = r.value;
      cta.textContent = "Continue with " + r.getAttribute("data-route-name");
      cta.href = r.getAttribute("data-href");
    });
  });
  if (cta) {
    cta.addEventListener("click", function () {
      if (route !== "usb") setTimeout(function () { go(1); }, 400);
    });
  }

  // Phone card.
  var card = root.querySelector("[data-device]");
  var summary = card.querySelector("[data-device-summary]");
  var note = card.querySelector("[data-device-note]");
  var form = card.querySelector("[data-device-form]");
  var change = card.querySelector("[data-device-change]");
  var selects = {};
  form.querySelectorAll("[data-dv]").forEach(function (s) { selects[s.getAttribute("data-dv")] = s; });

  function showDevice(fromBrowser) {
    var text = window.ApkDevice.describe(device);
    summary.textContent = text || "Tell us about your phone";
    var needs = name + " needs Android " + window.ApkDevice.names[minSdk] + " or newer.";
    if (device.sdk && device.sdk < minSdk) {
      note.textContent = "This phone runs an older Android than " + name + " supports. " + needs;
    } else {
      note.textContent = (fromBrowser ? "Read from your browser. " : "") + needs;
    }
    var known = !!(device.sdk || device.abi || device.brand);
    form.hidden = known;
    change.hidden = !known;
    Object.keys(selects).forEach(function (k) { selects[k].value = device[k] || ""; });
  }
  change.addEventListener("click", function () { form.hidden = false; change.hidden = true; });
  Object.keys(selects).forEach(function (k) {
    selects[k].addEventListener("change", function () {
      device[k] = k === "sdk" ? Number(selects[k].value) || "" : selects[k].value;
      window.ApkDevice.save({ sdk: device.sdk, abi: device.abi, brand: device.brand });
      summary.textContent = window.ApkDevice.describe(device) || "Tell us about your phone";
      render();
    });
  });

  // Signer check: compare what AppVerifier shows with the listing.
  var sigForm = root.querySelector("[data-sig-form]");
  if (sigForm) {
    sigForm.addEventListener("submit", function (e) {
      e.preventDefault();
      var got = sigForm.querySelector("input").value.replace(/[\s:]/g, "").toLowerCase();
      var ok = got === sigForm.getAttribute("data-expect");
      var holder = root.querySelector("[data-sig-chip]");
      holder.textContent = "";
      var chip = document.createElement("span");
      chip.className = "chip " + (ok ? "chip--ok" : "chip--risk");
      var dot = document.createElement("span");
      dot.className = "chip__dot";
      chip.appendChild(dot);
      chip.appendChild(document.createTextNode(ok ? "Matches the listing" : "Doesn't match. Uninstall it"));
      holder.appendChild(chip);
    });
  }

  function stepFromHash() {
    var h = /^#step-(.+)$/.exec(location.hash);
    if (!h) return false;
    var found = false;
    visible().forEach(function (s, i) { if (s.getAttribute("data-step") === h[1]) { current = i; found = true; } });
    return found;
  }
  window.addEventListener("hashchange", function () { if (stepFromHash()) render(); });


  window.ApkDevice.get().then(function (d) {
    device = d || {};
    showDevice(device.source && device.source.indexOf("ua") === 0);
    stepFromHash();
    render();
  });
  stepFromHash();
  render();
  // The browser jumps to #step-x on load; the stepper shows one step, so start at the top.
  window.addEventListener("load", function () { setTimeout(function () { window.scrollTo(0, 0); }, 0); });
})();
