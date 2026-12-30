/* The page's first words (#st-intro, app/core/page_intro.py, D-132) are what shows while the page loads. They go the
   moment the page itself is in place, in the same frame, so the two are never seen together. If the page never arrives
   they stay. */
(function () {
  const intro = document.getElementById("st-intro");
  if (!intro) { return; }
  const WAITING = ":scope > .st-x-host > .st-x-wait, :scope > .st-passes > .st-passes-wait[role=status]";
  const LONGEST = 6000;   // ms the words may cover a page that says "Loading…"; after that its own message shows
  let late = 0;
  const go = () => { watch.disconnect(); clearTimeout(late); intro.remove(); };
  const watch = new MutationObserver(() => {
    const page = document.getElementById("page-content");
    // the page's own main part is there: these words stop being one, so there are never two
    if (page) { intro.querySelector("main").setAttribute("role", "none"); }
    if (!page || !page.firstElementChild) { return; }
    if (!page.querySelector(WAITING)) { go(); }
    else if (!late) { late = setTimeout(go, LONGEST); }   // a page fetched in a second step: wait for it
  });
  watch.observe(document.getElementById("react-entry-point"), { childList: true, subtree: true });
})();
