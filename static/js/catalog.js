/* Catalog: live filters, search, sort and ?job=&uses=&status=&internet=&q= in the URL.
   Without this file the list still filters through :target anchors (see home.j2). */
(function () {
  "use strict";
  var root = document.querySelector("[data-catalog]");
  if (!root) return;
  root.classList.add("is-js");

  var list = root.querySelector("[data-list]");
  var items = Array.prototype.slice.call(list.children);
  var countEl = root.querySelector("[data-list-count]");
  var emptyEl = root.querySelector("[data-empty]");
  var sortWrap = root.querySelector("[data-sort-wrap]");
  var sortSel = root.querySelector("[data-sort]");
  var searchInputs = Array.prototype.slice.call(document.querySelectorAll("[data-search]"));
  var state = { job: "", uses: "", status: "", internet: "", q: "", sort: "size" };

  function readUrl() {
    var p = new URLSearchParams(location.search);
    ["job", "uses", "status", "internet", "q", "sort"].forEach(function (k) {
      if (p.get(k)) state[k] = p.get(k);
    });
    var m = /^#(job|uses|status)-(.+)$/.exec(location.hash);
    if (m) state[m[1]] = m[2];
    if (location.hash === "#no-internet") state.internet = "no";
  }

  function writeUrl() {
    var p = new URLSearchParams();
    ["job", "uses", "status", "internet", "q"].forEach(function (k) { if (state[k]) p.set(k, state[k]); });
    if (state.sort !== "size") p.set("sort", state.sort);
    var qs = p.toString();
    history.replaceState(null, "", location.pathname + (qs ? "?" + qs : "") + "#apps");
  }

  function matches(li) {
    var d = li.dataset;
    if (state.job && d.job !== state.job) return false;
    if (state.uses && (" " + d.uses + " ").indexOf(" " + state.uses + " ") < 0) return false;
    if (state.status && d.status !== state.status) return false;
    if (state.internet === "no" && d.internet !== "no") return false;
    if (state.q) {
      var words = state.q.toLowerCase().split(/\s+/).filter(Boolean);
      for (var i = 0; i < words.length; i++) if (d.search.indexOf(words[i]) < 0) return false;
    }
    return true;
  }

  function sortItems() {
    var key = state.sort;
    var sorted = items.slice().sort(function (a, b) {
      if (key === "name") return a.dataset.name.localeCompare(b.dataset.name);
      if (key === "updated") return (b.dataset.updated || "").localeCompare(a.dataset.updated || "");
      return Number(a.dataset.size) - Number(b.dataset.size);
    });
    sorted.forEach(function (li) { list.appendChild(li); });
  }

  function apply() {
    var n = 0;
    items.forEach(function (li) {
      var show = matches(li);
      li.hidden = !show;
      if (show) n++;
    });
    countEl.textContent = n + (n === 1 ? " app" : " apps");
    emptyEl.hidden = n !== 0;
    var none = !state.job && !state.uses && !state.status && !state.internet;
    root.querySelectorAll("[data-filter]").forEach(function (a) {
      var f = a.getAttribute("data-filter");
      var on = f === "all" ? none : state[f] === a.getAttribute("data-value");
      a.setAttribute("aria-pressed", on ? "true" : "false");
      a.classList.toggle("is-active", on);
    });
  }

  root.addEventListener("click", function (e) {
    var a = e.target.closest("[data-filter]");
    if (!a) return;
    e.preventDefault();
    var f = a.getAttribute("data-filter");
    if (f === "all") {
      state.job = state.uses = state.status = state.internet = "";
    } else {
      var v = a.getAttribute("data-value");
      state[f] = state[f] === v ? "" : v;
    }
    apply();
    writeUrl();
  });

  if (sortWrap && sortSel) {
    sortWrap.hidden = false;
    sortSel.addEventListener("change", function () {
      state.sort = sortSel.value;
      sortItems();
      writeUrl();
    });
  }

  searchInputs.forEach(function (input) {
    input.addEventListener("input", function () {
      state.q = input.value.trim();
      apply();
      writeUrl();
    });
    if (input.form) {
      input.form.addEventListener("submit", function (e) {
        e.preventDefault();
        state.q = input.value.trim();
        apply();
        writeUrl();
        var menu = input.closest("details");
        if (menu) menu.open = false;
        document.getElementById("apps").scrollIntoView();
      });
    }
  });

  readUrl();
  if (sortSel) sortSel.value = state.sort;
  searchInputs.forEach(function (input) { input.value = state.q; });
  sortItems();
  apply();
  if (/^#(job|uses|status)-|^#no-internet$/.test(location.hash)) writeUrl();
})();
