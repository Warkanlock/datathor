"use strict";

if (location.protocol === "http:" && location.hostname === "blog.ignaciobrasca.com") {
  location.replace("https://" + location.host + location.pathname + location.search + location.hash);
}

const menu = document.querySelector(".manual details");
if (menu) {
  const narrow = window.matchMedia("(max-width: 975px)");
  menu.open = !narrow.matches;
  narrow.addEventListener("change", () => { menu.open = !narrow.matches; });
}

for (const table of document.querySelectorAll(".manual table")) {
  const columns = table.tHead.rows[0].cells;
  for (const row of table.tBodies[0].rows) {
    for (const cell of row.cells) {
      const label = document.createElement("span");
      label.className = "column";
      label.setAttribute("aria-hidden", "true");
      label.textContent = columns[cell.cellIndex].textContent;
      cell.prepend(label);
    }
  }
  table.classList.add("labeled");
}
