"use strict";

if (location.protocol === "http:" && location.hostname === "blog.ignaciobrasca.com") {
  location.replace("https://" + location.host + location.pathname + location.search + location.hash);
}

const replay = document.querySelector(".replay");
const events = JSON.parse(replay.dataset.events);
const total = events.reduce((sum, event) => sum + event.rows, 0);
const retry = document.getElementById("retry");
const trace = document.getElementById("trace");
const packets = document.querySelector(".packets");
const actions = ["Retry page 2", "Fetch page 3", "Replay"];
const notes = [
  "Keep the cursor and date filter.",
  "The retry kept the same cursor.",
  "All 24 invoices arrived once."
];
const labels = ["Page 1", "Page 2", "Retry page 2", "Page 3"];
let step = 0;
for (const event of events) {
  if (!event.rows) continue;
  const page = document.createElement("div");
  for (let i = 0; i < event.rows; i++) page.append(document.createElement("i"));
  packets.append(page);
}
function render() {
  let received = 0;
  trace.replaceChildren();
  for (const [index, event] of events.entries()) {
    const row = document.createElement("li");
    const status = document.createElement("b");
    row.textContent = labels[index];
    if (index > step + 1) {
      status.textContent = "Waiting";
      row.className = "waiting";
    } else if (event.status === 429) {
      status.textContent = "429  Rate limit";
      row.className = "limited";
    } else {
      received += event.rows;
      status.textContent = event.status + "  ·  " + event.rows + " rows";
    }
    row.append(status);
    trace.append(row);
  }
  packets.querySelectorAll("i").forEach((cell, index) => {
    cell.className = index < received ? "received" : step === 0 && index < 20 ? "blocked" : "";
  });
  document.getElementById("count").textContent = received + " of " + total + " invoices";
  document.getElementById("note").textContent = notes[step];
  retry.textContent = actions[step];
}
retry.hidden = false;
retry.addEventListener("click", () => { step = (step + 1) % actions.length; render(); });
render();

const copy = document.getElementById("copy");
const shell = document.getElementById("shell");
const tips = {
  "start-code": "Leave the server running. Use a second terminal for the requests.",
  "read-code": "Run with curl and jq. The first invoice has ID inv-0001.",
  "fault-code": "Run Read invoices again. Expect one 429, then a 200 on retry."
};
for (const button of document.querySelectorAll("[data-code]")) {
  button.addEventListener("click", () => {
    for (const tab of document.querySelectorAll("[data-code]")) tab.setAttribute("aria-pressed", String(tab === button));
    for (const code of document.querySelectorAll(".terminal pre")) code.hidden = code.id !== button.dataset.code;
    shell.textContent = button.dataset.code === "start-code" ? "Terminal 1" : "Terminal 2";
    document.getElementById("tip").textContent = tips[button.dataset.code];
    copy.textContent = "Copy commands";
  });
}
copy.hidden = false;
copy.addEventListener("click", async () => {
  const current = document.querySelector(".terminal pre:not([hidden])");
  try {
    await navigator.clipboard.writeText(current.textContent);
    copy.textContent = "Copied";
  } catch {
    window.getSelection().selectAllChildren(current);
    copy.textContent = "Selected for copying";
  }
  setTimeout(() => { copy.textContent = "Copy commands"; }, 2200);
});
