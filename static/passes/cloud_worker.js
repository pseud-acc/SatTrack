// The cloud forecast's request (D-150). It has a file of its own because a worker follows the content security policy sent
// with its file: Open-Meteo is allowed here (app/core/viewer.py) and nowhere else on the site. The page starts it only once
// the visitor has pressed "Show the cloud forecast". The address it is given holds the place to 0.1 degrees and nothing else.
self.onmessage = async ({ data: url }) => {
  try {
    const answer = await fetch(url, { credentials: "omit", signal: AbortSignal.timeout(12000) });
    self.postMessage(answer.ok ? await answer.json() : null);
  } catch (e) { self.postMessage(null); }
};
