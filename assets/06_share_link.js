// Forwards an old share link to the tracker. Until 29 Nov 2026 the details card's Link and Cite copied
// https://www.sattrackapp.com/#v=1&sat=<number>: the home page, which shows no globe. Links already sent or printed
// in citations keep working: on the home page, a hash in exactly the share-link form (D-024) moves to the tracker.
// Anything else is left alone.
(function () {
  "use strict";
  if (location.pathname === "/" && /^#v=1&sat=[1-9][0-9]{0,8}$/.test(location.hash)) {
    location.replace("/sat_visualisation" + location.hash);
  }
})();
