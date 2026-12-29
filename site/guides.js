"use strict";

(() => {
  const menu = document.querySelector(".library details");
  const outline = document.querySelector(".outline details");
  const links = [...outline.querySelectorAll("a")];
  const headings = links.map(link => document.getElementById(link.hash.slice(1)));
  const narrow = matchMedia("(max-width: 1160px)");
  const toggleOutline = () => { outline.open = !narrow.matches; };
  toggleOutline();
  narrow.addEventListener("change", toggleOutline);
  outline.addEventListener("toggle", () => {
    if (outline.open && matchMedia("(max-width: 975px)").matches) menu.open = false;
  });
  menu.addEventListener("toggle", () => {
    if (menu.open && narrow.matches) outline.open = false;
  });
  outline.addEventListener("click", event => {
    if (event.target.closest("a") && narrow.matches) outline.open = false;
  });

  let active;
  function markSection() {
    const index = headings.findLastIndex(heading => heading.getBoundingClientRect().top < 135);
    const next = links[index];
    if (next === active) return;
    active?.removeAttribute("aria-current");
    active = next;
    active?.setAttribute("aria-current", "location");
  }
  window.addEventListener("scroll", markSection, {passive: true});
  markSection();

  const find = document.querySelector("#find");
  const dialog = document.querySelector("#search");
  const input = dialog.querySelector("input");
  const results = dialog.querySelector("nav");
  const entries = JSON.parse(dialog.dataset.index).flatMap(([file, page, sections]) =>
    sections.map(([hash, title, terms]) => ({
      href: hash ? file + "#" + hash : file,
      page, title, terms, root: !hash, label: (page + " " + title).toLowerCase(),
    }))
  );

  function search() {
    const words = input.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
    const ranked = [];
    for (const entry of entries) {
      if (!words.length && !entry.root) continue;
      const scores = words.map(word => entry.label.includes(word) ? 3 : Number(entry.terms.includes(word)));
      if (scores.includes(0)) continue;
      ranked.push({entry, score: scores.reduce((sum, n) => sum + n, 0)});
    }
    results.replaceChildren();
    for (const {entry} of ranked.sort((a, b) => b.score - a.score).slice(0, 25)) {
      const link = document.createElement("a");
      link.href = entry.href;
      link.textContent = entry.title;
      if (!entry.root) {
        const detail = document.createElement("small");
        detail.textContent = entry.page;
        link.append(detail);
      }
      results.append(link);
    }
    if (!ranked.length) results.textContent = "No matching guides. Try a field name or a command.";
    results.scrollTop = 0;
  }
  find.hidden = false;
  find.addEventListener("click", () => {
    input.value = "";
    search();
    dialog.showModal();
    input.focus();
  });
  document.addEventListener("keydown", event => {
    if (dialog.open || event.target.matches("textarea, input, [contenteditable]")) return;
    if (event.key === "/" || (event.key === "k" && (event.metaKey || event.ctrlKey))) {
      event.preventDefault();
      find.click();
    }
  });
  input.addEventListener("input", search);
  dialog.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      event.preventDefault();
      dialog.close();
      return;
    }
    const first = results.firstElementChild;
    if (event.key === "Enter" && event.target === input) first?.click();
    if (!first || !["ArrowDown", "ArrowUp"].includes(event.key) || event.target.matches("button")) return;
    event.preventDefault();
    const down = event.key === "ArrowDown";
    if (event.target === input) (down ? first : results.lastElementChild).focus();
    else ((down ? event.target.nextElementSibling : event.target.previousElementSibling) ?? input).focus();
  });
  dialog.addEventListener("click", event => {
    if (event.target === dialog || event.target.closest("button, a")) dialog.close();
  });
})();
