// The work of Process, from the bar of the Segment and Review the breaths pages: start it, then ask how it is going
// every 2 seconds while the recording is Processing (the worker does the work; the page only asks).

/**
 * Ask the server to start the work, with the changes to apply first if any (sent as JSON). Returns {response,
 * answer}: response is null without a connection.
 */
export async function startWork(processUrl, csrfToken, changes = null) {
  const headers = { "X-CSRFToken": csrfToken };
  const request = { method: "POST", headers, credentials: "same-origin" };
  if (changes) {
    headers["Content-Type"] = "application/json";
    request.body = JSON.stringify(changes);
  }
  let response = null;
  try {
    response = await fetch(processUrl, request);
  } catch {
    // no connection: the page says it
  }
  const answer = response ? await response.json().catch(() => ({})) : {};
  return { response, answer };
}

let timer = null;

/**
 * Ask the state of the recording every 2 seconds and give each answer to onAnswer, while it is Processing (and not
 * stale). Three requests in a row without an answer: onLost (a short Wi-Fi blip is not the end of the work). One
 * follower per page: following again replaces the one before.
 */
export function follow(statusUrl, onAnswer, onLost) {
  let misses = 0;
  const ask = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      let answer = null;
      try {
        const response = await fetch(statusUrl);
        if (response.ok && !response.redirected) answer = await response.json();
      } catch {
        // no connection: tried again below
      }
      if (!answer) {
        misses += 1;
        if (misses < 3) ask();
        else onLost();
        return;
      }
      misses = 0;
      onAnswer(answer);
      if (answer.status === "processing" && !answer.stale) ask(); // still working: ask again in 2 seconds
    }, 2000);
  };
  ask();
}
