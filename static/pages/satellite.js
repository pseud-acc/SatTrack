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
        if (button.classList.contains("dt-iconbtn")) {   // an icon: the words go in its label, and the field shows the address
          var was = button.getAttribute("aria-label");
          button.setAttribute("aria-label", ok ? "Copied" : "Copy failed");
          button.title = ok ? "Copied: " + text : "Copy failed";
          button.setAttribute("data-done", ok ? "ok" : "fail");
          var field = button.parentNode.querySelector("input.dt-url");
          if (field) { field.focus(); field.select(); }
          setTimeout(function () { button.setAttribute("aria-label", was); button.title = was; button.removeAttribute("data-done"); }, 1500);
          return;
        }
        button.textContent = ok ? "Copied" : "Copy failed";
        setTimeout(function () { button.textContent = label; }, 1500);
      });
    });
  });

  // ---- the download controls (app/core/data_controls.py): the CSV | JSON switch moves the Download button, the
  // "Your link" field, its copy button and the code line to the chosen file; the field shows its whole address when
  // focused (selected) and in its title
  document.querySelectorAll("[data-seg]").forEach(function (seg) {
    var box = seg.closest(".dt-get");
    var radios = Array.prototype.slice.call(seg.querySelectorAll("[role=radio]"));
    seg.hidden = false;
    function pick(radio, focus) {
      var fmt = radio.getAttribute("data-fmt");
      radios.forEach(function (r) {
        r.setAttribute("aria-checked", r === radio ? "true" : "false");
        r.tabIndex = r === radio ? 0 : -1;
      });
      if (focus) radio.focus();
      box.querySelectorAll("[data-csv][data-json]").forEach(function (el) {
        var v = el.getAttribute("data-" + fmt);
        if (el.tagName === "A") el.href = v;
        else if (el.tagName === "INPUT") { el.value = v; el.title = v; }
        else if (el.tagName === "BUTTON") el.setAttribute("data-copy", v);
        else el.textContent = v;
      });
    }
    radios.forEach(function (r, i) {
      r.tabIndex = r.getAttribute("aria-checked") === "true" ? 0 : -1;
      r.addEventListener("click", function () { pick(r, false); });
      r.addEventListener("keydown", function (e) {
        var step = {ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1}[e.key];
        if (step) { e.preventDefault(); pick(radios[(i + step + radios.length) % radios.length], true); }
      });
    });
  });
  // "Get this satellite's data": the button opens and closes the box under the row (with no script it is a link to
  // the box, which CSS shows while it is the address's target)
  var open = document.getElementById("sat-getdata-open"), box = document.getElementById("sat-getdata");
  if (open && box) {
    function setOpen(on) {
      box.classList.toggle("is-open", on);
      open.setAttribute("aria-expanded", on ? "true" : "false");
      if (!on && location.hash === "#sat-getdata") history.replaceState(null, "", location.pathname + location.search);
    }
    if (location.hash === "#sat-getdata") setOpen(true);
    open.addEventListener("click", function (e) {
      e.preventDefault();
      setOpen(!box.classList.contains("is-open"));
    });
    open.addEventListener("keydown", function (e) {   // a link drawn as a button answers Space as a button does
      if (e.key === " ") { e.preventDefault(); open.click(); }
    });
  }
  document.querySelectorAll("input.dt-url").forEach(function (field) {
    field.addEventListener("focus", function () { field.select(); });
  });
})();
