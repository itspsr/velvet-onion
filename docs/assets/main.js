// Velvet Onion website: no analytics, no cookies, no trackers.
// Small enhancements only: current year in footer + smooth anchor focus.
(function () {
  "use strict";
  document.querySelectorAll('a[href^="#"]').forEach(function (a) {
    a.addEventListener("click", function () {
      var id = a.getAttribute("href").slice(1);
      var el = id && document.getElementById(id);
      if (el) { el.setAttribute("tabindex", "-1"); }
    });
  });
})();
