// SatTrack: the page per object, /satellite/<SATCAT number> (roadmap 5.4, D-062; app/core/satellite_page.py).
// The page is plain HTML from the server and reads in full without this file. It adds two things:
// - the top bar's menu button on phones opens and closes the links;
// - "Copy link" and "Copy citation" (shown only once this has loaded, so a button never does nothing) copy the
//   page's address and its citation, and say so.
(function () {
  "use strict";
  var state = window.sattrackPage = { copied: null };

  var toggler = document.getElementById("navbar-toggler"), menu = document.getElementById("navbar-collapse");
  if (toggler && menu) {
    toggler.addEventListener("click", function () {
      var open = menu.classList.toggle("show");
      toggler.setAttribute("aria-expanded", String(open));
    });
  }

  // The Clipboard API where the page is a secure context, else a hidden textarea (as the tracker's card does)
  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return fallback(text); });
    }
    return Promise.resolve(fallback(text));
  }
  function fallback(text) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    area.remove();
    return ok;
  }

  document.querySelectorAll("button[data-copy], button[data-copy-from]").forEach(function (button) {
    var label = button.textContent;
    button.hidden = false;
    button.addEventListener("click", function () {
      var from = button.getAttribute("data-copy-from");
      var source = from ? document.getElementById(from) : null;
      var text = source ? source.textContent : button.getAttribute("data-copy");
      copyText(text).then(function (ok) {
        state.copied = { id: button.id, text: text, ok: ok };
        button.textContent = ok ? "Copied" : "Copy failed";
        setTimeout(function () { button.textContent = label; }, 1500);
      });
    });
  });
})();
