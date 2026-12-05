/* APK Lab: copy buttons, "/" search shortcut, mobile menu, active tab. No dependencies. */
(function () {
  "use strict";

  function copyText(text, btn) {
    var done = function () {
      var old = btn.textContent;
      btn.textContent = "Copied";
      setTimeout(function () { btn.textContent = old; }, 1400);
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done, function () { fallback(text); done(); });
    } else {
      fallback(text);
      done();
    }
  }
  function fallback(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch (e) { /* nothing else to try */ }
    document.body.removeChild(ta);
  }
  document.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-copy]");
    if (!btn) return;
    var el = document.querySelector(btn.getAttribute("data-copy"));
    if (el) copyText(el.textContent.trim(), btn);
  });

  // "/" focuses the search field, unless the visitor is typing somewhere.
  document.addEventListener("keydown", function (e) {
    if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey) return;
    var t = e.target;
    if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
    var input = document.getElementById("site-search");
    if (input && input.offsetParent !== null) {
      e.preventDefault();
      input.focus();
    }
  });

  // Mobile menu: focus the search field when it opens from "Search".
  var menu = document.querySelector(".nav__mobile");
  if (menu) {
    var wantSearch = false;
    menu.addEventListener("click", function (e) {
      wantSearch = !!e.target.closest("[data-open-search]");
    });
    menu.addEventListener("toggle", function () {
      if (menu.open && wantSearch) {
        var input = menu.querySelector("input");
        if (input) input.focus();
      }
    });
    document.addEventListener("click", function (e) {
      if (menu.open && !menu.contains(e.target)) menu.open = false;
    });
  }

  // App page tabs: mark the section in view.
  var tabs = document.querySelector("[data-tabs]");
  if (tabs && "IntersectionObserver" in window) {
    var links = Array.prototype.slice.call(tabs.querySelectorAll("a"));
    var byId = {};
    links.forEach(function (a) { byId[a.getAttribute("href").slice(1)] = a; });
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting && byId[en.target.id]) {
          links.forEach(function (a) { a.classList.toggle("is-active", a === byId[en.target.id]); });
        }
      });
    }, { rootMargin: "-20% 0px -70% 0px" });
    Object.keys(byId).forEach(function (id) {
      var sec = document.getElementById(id);
      if (sec) io.observe(sec);
    });
  }
})();
