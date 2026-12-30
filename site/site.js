"use strict";

const byId = id => document.getElementById(id);
const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
const motion = { duration: 500, easing: "cubic-bezier(.22,1,.36,1)" };

function refresh(element) {
  const start = reduced.matches ? {opacity: .6} : {opacity: .25, transform: "translateY(8px)"};
  element.animate([start, {opacity: 1, transform: "none"}], motion);
}

function bindNavigation() {
  const menu = document.querySelector(".menu");
  const nav = byId("nav");
  const narrow = window.matchMedia("(max-width: 768px)");
  menu.hidden = false;
  function toggle(open) {
    menu.setAttribute("aria-expanded", String(open));
    menu.setAttribute("aria-label", open ? "Close menu" : "Open menu");
    if (open) nav.querySelector("a").focus();
  }
  menu.addEventListener("click", () => toggle(menu.getAttribute("aria-expanded") !== "true"));
  narrow.addEventListener("change", () => toggle(false));
  document.querySelector(".mast").addEventListener("click", event => {
    if (event.target.closest("a")) toggle(false);
  });
  document.addEventListener("keydown", event => {
    if (menu.getAttribute("aria-expanded") !== "true") return;
    if (event.key === "Escape") {
      toggle(false);
      menu.focus();
    }
    const brand = document.querySelector(".mast .brand");
    if (event.key === "Tab" && event.shiftKey && document.activeElement === brand) {
      event.preventDefault();
      menu.focus();
    } else if (event.key === "Tab" && !event.shiftKey && document.activeElement === menu) {
      event.preventDefault();
      brand.focus();
    }
  });
  const sections = Array.from(nav.querySelectorAll('a[href^="#"]'), link => ({link, section: document.querySelector(link.hash)}));
  let current;
  function markSection() {
    const marker = Math.max(96, window.innerHeight / 3);
    const active = sections.find(({section}) => {
      const {top, bottom} = section.getBoundingClientRect();
      return top <= marker && marker < bottom;
    })?.link;
    if (current === active) return;
    current?.removeAttribute("aria-current");
    active?.setAttribute("aria-current", "location");
    current = active;
  }
  let pending = false;
  function scheduleUpdate() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => {
      pending = false;
      markSection();
    });
  }
  window.addEventListener("scroll", scheduleUpdate, {passive: true});
  window.addEventListener("resize", scheduleUpdate);
  markSection();
}

function revealSections() {
  if (reduced.matches || !("IntersectionObserver" in window)) return;
  const tagline = document.querySelector(".tagline");
  for (const node of Array.from(tagline.childNodes)) {
    if (node.nodeType !== Node.TEXT_NODE) continue;
    const words = node.textContent.split(/(\s+)/).map(text => {
      if (!text.trim()) return text;
      const word = document.createElement("span");
      word.textContent = text;
      return word;
    });
    node.replaceWith(...words);
  }
  const observer = new IntersectionObserver(entries => {
    let delay = 0;
    for (const {target, isIntersecting} of entries) {
      if (!isIntersecting) continue;
      observer.unobserve(target);
      if (reduced.matches) continue;
      if (target.parentElement === tagline) {
        target.animate([{opacity: .3}, {opacity: 1}], {...motion, duration: 300, delay, fill: "backwards"});
        delay += 60;
      } else {
        target.animate([{opacity: 0, transform: "translateY(32px)"}, {opacity: 1, transform: "none"}], {...motion, duration: 700});
      }
    }
  });
  for (const section of document.querySelectorAll(".landing .block:not(#uses), .use-cases, .tagline span")) {
    observer.observe(section);
  }
}

function displayStatus(status) {
  const glyphs = {
    0: [14,17,19,21,25,17,14],
    2: [14,17,1,2,4,8,31],
    3: [30,1,1,14,1,1,30],
    4: [2,6,10,18,31,2,2],
    5: [31,16,16,30,1,1,30],
    9: [14,17,17,15,1,1,14]
  };
  const digits = byId("digits");
  digits.replaceChildren();
  Array.from(String(status)).forEach((digit, index) => {
    glyphs[digit].forEach((line, row) => {
      for (let col = 0; col < 5; col++) {
        const dot = document.createElementNS(digits.namespaceURI, "circle");
        dot.setAttribute("cx", 3.5 + 7 * (col + 6 * index));
        dot.setAttribute("cy", 3.5 + 7 * row);
        dot.setAttribute("r", 3);
        if (!(line & (16 >> col))) dot.classList.add("off");
        digits.append(dot);
      }
    });
  });
}

function bindTester() {
  const tester = document.querySelector(".tester");
  const scenarios = JSON.parse(tester.dataset.scenarios);
  const modes = tester.querySelectorAll("[data-code-status]");
  const retry = byId("retry");
  const packets = tester.querySelector(".packets");
  const example = JSON.parse(tester.dataset.events);
  const total = example.reduce((sum, event) => sum + event.rows, 0);
  for (let i = 0; i < total; i++) packets.append(document.createElement("i"));
  tester.querySelector(".controls").hidden = false;
  let mode = "429";
  let step = 1;
  function render() {
    const trace = scenarios[mode];
    const event = trace[step];
    const done = step === trace.length - 1;
    const failed = event.status !== 200;
    const received = trace.slice(0, step + 1).reduce((sum, row) => sum + row.rows, 0);
    const page = done ? 3 : 2;
    const label = failed ? "Retry page 2" : done ? "Replay" : "Fetch page 3";
    const message = {429: "Rate limited", 503: "Unavailable", 200: done ? "Sync complete" : "Page received"};
    displayStatus(event.status);
    byId("response").textContent = message[event.status];
    byId("detail").textContent = failed ? "Retry now" : done ? "All rows match" : "+" + event.rows + " tasks";
    byId("page-no").textContent = "PAGE 0" + page;
    byId("request-count").textContent = (step + 1) + " REQUESTS";
    byId("count").textContent = received + " of " + total + " tasks";
    retry.querySelector("span").textContent = label;
    retry.querySelector("use").setAttribute("href", "./icons.svg#" + (done ? "arrow-counter-clockwise" : failed ? "arrow-clockwise" : "arrow-right"));
    for (const button of modes) button.setAttribute("aria-pressed", String(button.dataset.codeStatus === mode));
    Array.from(packets.children).forEach((cell, i) => {
      const active = i < received;
      if (active && !cell.classList.contains("received") && !reduced.matches) {
        cell.animate([{opacity: .3, transform: "scaleY(.4)"}, {opacity: 1, transform: "scaleY(1)"}], {...motion, delay: (i % 10) * 24});
      }
      cell.className = active ? "received" : failed && i < received + trace[step + 1].rows ? "next" : "";
    });
    byId("status").textContent = "Page " + page + ", HTTP " + event.status + ". " + message[event.status] + ". " + byId("count").textContent + ". " + byId("detail").textContent + ".";
    refresh(tester.querySelector(".reading"));
  }
  for (const button of modes) button.addEventListener("click", () => {
    mode = button.dataset.codeStatus;
    step = 1;
    render();
  });
  retry.addEventListener("click", () => {
    step = step === scenarios[mode].length - 1 ? 1 : step + 1;
    render();
  });
  render();
}

function showJSON(preview, source) {
  const tokens = document.createDocumentFragment();
  let offset = 0;
  for (const match of source.matchAll(/"(?:\\.|[^"\\])*"|-?\d+(?:\.\d+)?|true|false|null/g)) {
    const value = match[0];
    const span = document.createElement("span");
    span.className = source[match.index + value.length] === ":" ? "property" : value.startsWith('"') ? "string" : "literal";
    span.textContent = value;
    tokens.append(source.slice(offset, match.index), span);
    offset = match.index + value.length;
  }
  tokens.append(source.slice(offset));
  preview.replaceChildren(tokens);
  preview.scrollTop = 0;
}

function bindClipboard(copy, current) {
  const feedback = copy.querySelector("span");
  const icon = copy.querySelector("use");
  let timer;
  function reset() {
    if (feedback.textContent === "Copy") return;
    clearTimeout(timer);
    feedback.textContent = "Copy";
    icon.setAttribute("href", "./icons.svg#copy");
  }
  copy.closest(".case")?.addEventListener("change", reset);
  copy.closest("#spec-builder")?.addEventListener("input", reset);
  copy.hidden = false;
  copy.addEventListener("click", async () => {
    const code = current();
    reset();
    try {
      await navigator.clipboard.writeText(code.textContent);
      if (current() !== code) return;
      feedback.textContent = "Copied";
      icon.setAttribute("href", "./icons.svg#check");
    } catch {
      if (current() !== code) return;
      window.getSelection().selectAllChildren(code);
      feedback.textContent = "Selected";
    }
    timer = setTimeout(reset, 2200);
  });
}

function bindWalkthrough() {
  const source = byId("client-code");
  const client = source?.querySelector("code");
  if (client) {
    bindClipboard(byId("copy-client"), () => client);
    const toggle = byId("toggle-client");
    const mobile = window.matchMedia("(max-width: 640px)");
    function setExpanded(open) {
      source.hidden = !open;
      toggle.setAttribute("aria-expanded", String(open));
      toggle.textContent = open ? "Hide code" : "Show code";
    }
    toggle.hidden = false;
    toggle.addEventListener("click", () => setExpanded(source.hidden));
    mobile.addEventListener("change", () => setExpanded(!mobile.matches));
    setExpanded(!mobile.matches);
  }

  bindDashboardPreview();
}

function bindDashboardPreview() {
  const detail = byId("dashboard-detail");
  if (!detail?.showModal) return;
  const frame = detail.querySelector(".full-record");
  const full = frame.querySelector("img");
  const zoom = byId("zoom-preview");
  const tasks = detail.querySelector(".preview-tasks");
  const links = [...document.querySelectorAll(".dashboard a")];

  function showTask(link) {
    const image = link.querySelector("img");
    full.alt = image.alt;
    full.src = image.src;
    for (const button of tasks.querySelectorAll("button")) {
      button.setAttribute("aria-pressed", String(button.value === link.id));
    }
  }

  function setZoom(large) {
    frame.classList.toggle("zoomed", large);
    zoom.textContent = large ? "Zoom out" : "Zoom in";
    // Keep the response in view on phones when the screenshot expands.
    frame.scrollTo(large ? full.clientWidth / 3 : 0, 0);
  }
  zoom.addEventListener("click", () => setZoom(!frame.classList.contains("zoomed")));

  function openPreview(trigger, link) {
    trigger.setAttribute("aria-haspopup", "dialog");
    trigger.addEventListener("click", event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      showTask(link);
      detail.showModal();
      setZoom(false);
    });
  }
  for (const link of links) {
    const button = document.createElement("button");
    button.textContent = link.querySelector("code").textContent.split("/").pop();
    button.value = link.id;
    button.addEventListener("click", () => showTask(link));
    tasks.append(button);
    openPreview(link, link);
  }
  openPreview(byId("preview-dashboard"), links[0]);
  detail.addEventListener("click", event => {
    if (event.target === detail) detail.close();
  });
}

function bindComparison(events) {
  const demo = document.querySelector(".comparison");
  const button = demo.querySelector("button");
  const [reference, saved] = demo.querySelector("tbody").rows;
  const total = events.reduce((count, event) => count + event.rows, 0);
  const boundary = events[0].rows;
  const expected = Array.from({length: total}, (_, index) => index + 1);
  const first = boundary - reference.querySelector(".boundary").cellIndex + 1;
  const label = button.querySelector("span");
  const retryLabel = label.textContent;
  let fixed = false;

  function compare() {
    const received = expected.slice();
    if (!fixed) received[boundary] = received[boundary - 1];
    const mismatch = received.findIndex((row, index) => row !== expected[index]);
    const matched = mismatch < 0;
    for (let col = 1; col < reference.cells.length; col++) {
      const index = first + col - 1;
      reference.cells[col].textContent = expected[index];
      saved.cells[col].textContent = received[index];
    }
    demo.classList.toggle("matched", matched);
    demo.querySelector(".sync-total span").textContent = received.length + " rows saved";
    demo.querySelector(".sync-total b").textContent = new Set(received).size + " unique tasks";
    demo.querySelector(".verdict use").setAttribute("href", "./icons.svg#" + (matched ? "check" : "warning"));
    demo.querySelector(".verdict span").textContent = matched
      ? `All ${total} tasks match the mock.`
      : `Task ${received[mismatch]} repeats. Task ${expected[mismatch]} is missing.`;
    label.textContent = matched ? "Replay the bug" : retryLabel;
  }
  button.addEventListener("click", () => {
    fixed = !fixed;
    compare();
    if (!reduced.matches) refresh(saved.querySelector(".boundary"));
  });
  compare();
  button.hidden = false;
}

bindNavigation();
const terminal = document.querySelector(".terminal");
if (terminal) {
  bindClipboard(byId("copy"), () => {
    const control = terminal.querySelector("input:checked");
    return byId(control.getAttribute("aria-controls")).querySelector("pre code");
  });
  bindWalkthrough();
} else {
  bindClipboard(byId("copy"), () => byId("start-code").querySelector("code"));
  if (window.datathorBuilder && window.datathorResponse && window.parseSampleJSON) {
    window.datathorBuilder.bind({showJSON, bindClipboard});
    byId("catalog-fallback").hidden = true;
  }
  revealSections();
  const tester = document.querySelector(".tester");
  if (!tester.dataset.scenarios.startsWith("{{")) {
    bindTester();
    bindComparison(JSON.parse(tester.dataset.events));
  }
}
