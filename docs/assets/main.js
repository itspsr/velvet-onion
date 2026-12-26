// Velvet Onion website — no analytics, no cookies, no trackers.
// Enhancements only: theme toggle (localStorage), mobile nav,
// reveal-on-scroll, copy buttons, feature status filter, footer year.
(function () {
  "use strict";
  var root = document.documentElement;

  /* theme toggle */
  var toggle = document.querySelector("[data-theme-toggle]");
  function syncToggle() {
    if (!toggle) return;
    var light = root.getAttribute("data-theme") === "light";
    toggle.setAttribute("aria-label", light ? "Switch to dark theme" : "Switch to light theme");
    toggle.setAttribute("aria-pressed", light ? "true" : "false");
    var sun = toggle.querySelector(".icon-sun");
    var moon = toggle.querySelector(".icon-moon");
    if (sun && moon) { sun.style.display = light ? "none" : ""; moon.style.display = light ? "" : "none"; }
  }
  if (toggle) {
    toggle.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("velvet-theme", next); } catch (e) { /* private mode */ }
      syncToggle();
    });
    syncToggle();
  }

  /* mobile nav */
  var burger = document.querySelector("[data-nav-toggle]");
  var nav = document.getElementById("main-nav");
  if (burger && nav) {
    burger.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      burger.setAttribute("aria-expanded", open ? "true" : "false");
    });
    nav.addEventListener("click", function (e) {
      if (e.target.closest("a")) {
        nav.classList.remove("open");
        burger.setAttribute("aria-expanded", "false");
      }
    });
  }

  /* reveal on scroll */
  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var revealEls = document.querySelectorAll(".reveal");
  if (reduced || !("IntersectionObserver" in window)) {
    revealEls.forEach(function (el) { el.classList.add("in"); });
  } else {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("in");
          io.unobserve(entry.target);
        }
      });
    }, { threshold: 0.05, rootMargin: "0px 0px -20px 0px" });
    revealEls.forEach(function (el) { io.observe(el); });
    /* safety: never leave content hidden */
    setTimeout(function () { revealEls.forEach(function (el) { el.classList.add("in"); }); }, 2600);
  }

  /* copy buttons */
  document.querySelectorAll("[data-copy-target]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var target = document.getElementById(btn.getAttribute("data-copy-target"));
      if (!target) return;
      var text = target.innerText.trim();
      function done() {
        var label = btn.querySelector("[data-copy-label]") || btn;
        var old = label.textContent;
        label.textContent = "Copied";
        setTimeout(function () { label.textContent = old; }, 1800);
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () { fallback(); });
      } else { fallback(); }
      function fallback() {
        var ta = document.createElement("textarea");
        ta.value = text;
        ta.style.position = "fixed"; ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        try { document.execCommand("copy"); done(); } catch (e) { /* leave text selectable */ }
        document.body.removeChild(ta);
      }
    });
  });

  /* feature status filter */
  var filterBtns = document.querySelectorAll("[data-filter]");
  if (filterBtns.length) {
    var cards = document.querySelectorAll("[data-status]");
    var groups = document.querySelectorAll("[data-group]");
    filterBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var f = btn.getAttribute("data-filter");
        filterBtns.forEach(function (b) { b.setAttribute("aria-pressed", b === btn ? "true" : "false"); });
        cards.forEach(function (card) {
          card.hidden = !(f === "all" || card.getAttribute("data-status") === f);
        });
        groups.forEach(function (g) {
          var anyVisible = g.querySelector("[data-status]:not([hidden])");
          g.hidden = !anyVisible;
        });
      });
    });
  }

  /* footer year */
  document.querySelectorAll("[data-year]").forEach(function (el) {
    el.textContent = String(new Date().getFullYear());
  });
})();
