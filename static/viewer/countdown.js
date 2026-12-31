// The countdown to the next launch, once, for the front page (static/viewer/home_stories.js) and Launches' own page
// (static/pages/launches.js). The server writes the same words first (app/core/launches.py left_words), so the page reads
// without this script.

// The time left to lift-off, in the words of left_words in app/core/launches.py; "" once it has passed
export function untilLiftOff(ms, seconds = true) {
  const s = Math.floor(ms / 1000), d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  return s <= 0 ? "" : d ? `${d} day${d > 1 ? "s" : ""} ${h} h` : h ? `${h} h ${m} min` : seconds ? `${m} min ${s % 60} s` : `${Math.max(m, 1)} min`;
}

// Keeps a heading counting: `due` carries data-net (the time), data-lead (the words before the time left) and data-about
// ("1": known only to the hour, so no seconds). The text changes only when the words do, and nothing is announced.
// each(left): called on every count with the time left in words ("" once it has passed), for what else must follow.
// Returns a function that stops it.
export function keepCounting(due, each) {
  let stopped = false;
  function count() {
    const left = untilLiftOff(Date.parse(due.dataset.net) - Date.now(), due.dataset.about !== "1");
    const words = left ? due.dataset.lead + left : "Lift-off time has passed";
    if (due.textContent !== words) due.textContent = words;
    if (each) each(left);
  }
  const seen = () => { if (!document.hidden && !stopped) count(); };
  const clock = setInterval(seen, 1000);
  document.addEventListener("visibilitychange", seen);
  count();
  return () => { stopped = true; clearInterval(clock); document.removeEventListener("visibilitychange", seen); };
}
