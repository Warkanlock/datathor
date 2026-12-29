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
  window.addEventListener("scroll", markSection, {passive: true});
  window.addEventListener("resize", markSection);
  markSection();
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
    byId("detail").textContent = failed ? "Retry after 0s" : "+" + event.rows + " tasks";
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
    byId("status").textContent = "Page " + page + ", HTTP " + event.status + ". " + message[event.status] + ". " + byId("count").textContent + ".";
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

function bindClipboard(copy, current) {
  const feedback = copy.querySelector("span");
  const icon = copy.querySelector("use");
  let timer;
  function reset() {
    clearTimeout(timer);
    feedback.textContent = "Copy";
    icon.setAttribute("href", "./icons.svg#copy");
  }
  copy.closest(".case").addEventListener("change", reset);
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

function connectConsoles() {
  const main = byId("main");
  const consoles = document.querySelectorAll(".console");
  const [shell, replay] = consoles;
  const jack = byId("output-jack");
  main.classList.add("wired");
  function route() {
    const bounds = main.getBoundingClientRect();
    const gap = bounds.right - shell.getBoundingClientRect().right;
    const edge = bounds.width - gap + Math.min(gap / 2, 64);
    function cable(id, output, input) {
      const start = output.getBoundingClientRect();
      const end = input.getBoundingClientRect();
      const x = start.right - bounds.left - 8;
      const y = start.top + start.height / 2 - bounds.top;
      const plug = end.left + end.width / 2 - bounds.left;
      const bottom = end.top - bounds.top + 6;
      const side = Math.min(bounds.width - 9, Math.max(x + 12, edge));
      const bend = Math.min((side - plug) / 2, gap > 32 ? 80 : 40);
      const path = byId(id);
      path.setAttribute("d", `M${x} ${y} C${side} ${y} ${side} ${y + 30} ${side} ${y + 82}
        V${bottom - bend * 2} C${side} ${bottom - bend} ${plug} ${bottom - bend * 1.5} ${plug} ${bottom}`);
    }
    cable("to-shell", jack, shell.querySelector(".in"));
    cable("to-replay", shell.querySelector(".out"), replay.querySelector(".in"));
  }
  const observer = new ResizeObserver(route);
  for (const element of [main, document.querySelector(".hero"), ...consoles, byId("playground")]) observer.observe(element);
  route();
}

function revealSections() {
  if (reduced.matches) return;
  const intro = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add("enter");
      intro.unobserve(entry.target);
    }
  });
  document.querySelectorAll(".block:not(:has(.console)), .closing").forEach(section => intro.observe(section));
}

bindNavigation();
const terminal = document.querySelector(".terminal");
bindClipboard(byId("copy"), () => {
  const control = terminal.querySelector("input:checked");
  return byId(control.getAttribute("aria-controls")).querySelector("pre code");
});
bindWalkthrough();
if (!document.querySelector(".tester").dataset.scenarios.startsWith("{{")) bindTester();
connectConsoles();
revealSections();
