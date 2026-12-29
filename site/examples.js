"use strict";

(() => {
  function element(tag, name, text) {
    const node = document.createElement(tag);
    if (name) node.className = name;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function button(label, icon = "") {
    const node = element("button");
    if (icon) {
      node.setAttribute("aria-label", label);
      node.title = label;
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      const use = document.createElementNS(svg.namespaceURI, "use");
      use.setAttribute("href", "../icons.svg#" + icon);
      svg.setAttribute("class", "icon");
      svg.setAttribute("aria-hidden", "true");
      svg.append(use);
      node.append(svg);
    } else node.textContent = label;
    return node;
  }

  function copyButton(figure, source) {
    const copy = button("Copy", "copy");
    const result = element("span", "sr-only");
    result.setAttribute("role", "status");
    figure.append(result);
    let timer;
    copy.addEventListener("click", async () => {
      const use = copy.querySelector("use");
      try {
        await navigator.clipboard.writeText(source());
        use.setAttribute("href", "../icons.svg#check");
        result.textContent = "Copied";
      } catch {
        const editor = figure.querySelector("textarea");
        figure.querySelector(".views button")?.click();
        if (editor) {
          editor.select();
        } else {
          const range = new Range();
          range.selectNodeContents(figure.querySelector("code"));
          document.getSelection().removeAllRanges();
          document.getSelection().addRange(range);
        }
        result.textContent = "Select and copy manually";
      }
      result.className = "feedback";
      clearTimeout(timer);
      timer = setTimeout(() => {
        result.className = "sr-only";
        result.textContent = "";
        use.setAttribute("href", "../icons.svg#copy");
      }, 1800);
    });
    return copy;
  }

  function tree(key, value, depth = 0) {
    const label = element("span", "nt", key);
    if (!value || typeof value !== "object") {
      const row = element("div", "leaf");
      row.append(label, element("span", typeof value === "string" ? "s2" : "mi", JSON.stringify(value)));
      return row;
    }
    const branch = element("details");
    const summary = element("summary");
    const entries = Object.entries(value);
    const count = entries.length;
    summary.append(label, element("small", "", Array.isArray(value) ? "[ " + count + " ]" : "{ " + count + " }"));
    branch.append(summary);
    function expand() {
      if (!branch.open || branch.children.length > 1) return;
      const children = element("div");
      for (const [name, child] of entries) children.append(tree(name, child, depth + 1));
      branch.append(children);
    }
    branch.open = depth < 3 && count < 30;
    expand();
    branch.addEventListener("toggle", expand);
    return branch;
  }

  function routes(spec) {
    const list = element("div", "routes");
    for (const route of spec.endpoints ?? []) {
      const entity = spec.entities.find(item => item.name === route.entity);
      const path = (spec.base_path ?? "").replace(/\/$/, "") + route.path;
      const row = element("div");
      const method = element("b", "", (route.method ?? "GET").toUpperCase());
      const count = route.single ? "single record" : route.from_embed ? "embedded" : (entity.count ?? 10) + " records";
      row.append(method, element("code", "", path), element("span", "", entity.name + " · " + count));
      const fields = element("div", "fields");
      const names = Object.keys(entity.fields);
      for (const field of names.slice(0, 12)) fields.append(element("code", "", field));
      if (names.length > 12) fields.append("+" + (names.length - 12) + " more");
      row.append(fields);
      list.append(row);
    }
    if (!list.children.length) list.textContent = "Add an endpoint to see its route.";
    return list;
  }

  // Render user input as text. Keep offsets and whitespace identical to the textarea.
  function highlight(code, source) {
    const tokens = /"(?:\\.|[^"\\\n])*"|true|false|null|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g;
    const parts = document.createDocumentFragment();
    let start = 0;
    for (const match of source.matchAll(tokens)) {
      parts.append(source.slice(start, match.index));
      start = match.index + match[0].length;
      const key = match[0][0] === '"' && /^\s*:/.test(source.slice(start));
      parts.append(element("span", key ? "nt" : match[0][0] === '"' ? "s2" : "mi", match[0]));
    }
    parts.append(source.slice(start), "\n");
    code.replaceChildren(parts);
  }

  function addViews(figure, source, isSpec) {
    const choices = element("span", "views");
    const panel = element("div", "visual mono");
    const preview = figure.querySelector("pre");
    panel.hidden = true;
    figure.querySelector(".file").after(choices);
    figure.append(panel);
    const json = button(isSpec ? "Edit JSON" : "Source");
    const outline = button("Tree");
    const map = button("Routes");
    choices.append(json, outline);
    if (isSpec) choices.append(map);
    let selected = json;
    if (isSpec) {
      outline.disabled = map.disabled = true;
      addEditor(figure, source, preview, (value, errors) => {
        outline.disabled = value === null;
        map.disabled = errors;
      });
    }
    for (const option of choices.children) {
      option.setAttribute("aria-pressed", String(option === json));
      option.addEventListener("click", () => {
        selected.setAttribute("aria-pressed", "false");
        selected = option;
        selected.setAttribute("aria-pressed", "true");
        panel.hidden = option === json;
        preview.hidden = !panel.hidden;
        if (panel.hidden) return;
        const value = JSON.parse(source());
        panel.replaceChildren(option === map ? routes(value) : tree("root", value));
      });
    }
  }

  // Change only whitespace. Serializing parsed numbers can lose precision.
  function formatJSON(text) {
    const tokens = text.match(/"(?:\\.|[^"\\])*"|[{}\[\],:]|[^\s{}\[\],:"]+/g);
    let depth = 0;
    let output = "";
    for (const [index, token] of tokens.entries()) {
      const open = token === "{" || token === "[";
      const close = token === "}" || token === "]";
      if (close) depth--;
      if (index && (close || ["{", "[", ","].includes(tokens[index - 1]))) {
        if (!close || tokens[index - 1] !== (token === "}" ? "{" : "[")) output += "\n" + "  ".repeat(depth);
      }
      output += token === ":" ? ": " : token;
      if (open) depth++;
    }
    return output;
  }

  function addEditor(figure, source, preview, onCheck) {
    const code = preview.querySelector("code");
    const original = source();
    const filename = figure.querySelector(".file").textContent;
    const editor = element("textarea");
    editor.spellcheck = false;
    editor.autocomplete = "off";
    editor.setAttribute("autocapitalize", "off");
    editor.setAttribute("aria-label", "Edit " + filename);
    editor.wrap = "off";
    editor.value = original;
    editor.rows = Math.min(19, original.split("\n").length);
    const gutter = element("span", "gutter");
    gutter.setAttribute("aria-hidden", "true");
    code.setAttribute("aria-hidden", "true");
    preview.removeAttribute("tabindex");
    preview.classList.add("editor");
    preview.append(editor, gutter);
    function scroll() {
      code.scrollTop = gutter.scrollTop = editor.scrollTop;
      code.scrollLeft = editor.scrollLeft;
    }
    editor.addEventListener("scroll", scroll);
    const bar = element("div", "validation");
    const status = element("span");
    status.setAttribute("role", "status");
    const issues = element("div", "issues");
    const reset = button("Reset");
    const format = button("Format");
    const download = button("Download " + filename, "download-simple");
    figure.querySelector(".actions").prepend(download);
    bar.append(status, format, reset);
    figure.append(bar, issues);

    function reveal(issue) {
      figure.querySelector(".views button").click();
      const lines = editor.value.split("\n");
      const offset = lines.slice(0, issue.line - 1).reduce((n, line) => n + line.length + 1, issue.column - 1);
      editor.focus();
      editor.setSelectionRange(offset, offset + 1);
      editor.scrollTop = (issue.line - 3) * parseFloat(getComputedStyle(editor).lineHeight);
    }

    function update() {
      const text = editor.value;
      const lines = text.split("\n").length;
      const large = text.length > 64000 || lines > 2000;
      const result = large ? {value: null, issues: [{
        level: "error", message: "Use the CLI for files over 64,000 characters or 2,000 lines.", path: "$", line: 1, column: 1,
      }]} : window.lintSpec(text);
      const errors = result.issues.some(issue => issue.level === "error");
      editor.setAttribute("aria-invalid", String(errors));
      if (large) code.textContent = text + "\n";
      else highlight(code, text);
      gutter.textContent = large ? "" : Array.from({length: lines}, (_, i) => i + 1).join("\n") + "\n";
      issues.replaceChildren();
      for (const issue of result.issues.slice(0, 8)) {
        const show = button("");
        const location = element("b", "", "Line " + issue.line + ":" + issue.column + " · " + issue.level);
        const path = issue.path === "$" ? "" : issue.path + " · ";
        show.append(location, element("span", "", path + issue.message));
        show.addEventListener("click", () => reveal(issue));
        issues.append(show);
      }
      const n = result.issues.length;
      status.textContent = n ? n + (n === 1 ? " issue" : " issues") + (n > 8 ? " · first 8 shown" : "") : "No lint issues";
      status.className = errors ? "error" : n ? "warning" : "ok";
      status.title = "The editor checks JSON and common spec errors. Run datathor validate " + filename + " --strict for all checks.";
      format.disabled = errors;
      reset.disabled = text === original;
      onCheck(result.value, errors);
      scroll();
    }
    editor.addEventListener("input", update);
    reset.addEventListener("click", () => {
      figure.querySelector(".views button").click();
      editor.value = original;
      editor.setSelectionRange(0, 0);
      editor.scrollLeft = editor.scrollTop = 0;
      update();
    });
    format.addEventListener("click", () => {
      figure.querySelector(".views button").click();
      editor.value = formatJSON(source());
      editor.setSelectionRange(0, 0);
      editor.scrollLeft = editor.scrollTop = 0;
      update();
    });
    download.addEventListener("click", () => {
      const link = element("a");
      link.href = URL.createObjectURL(new Blob([source() + "\n"], {type: "application/json"}));
      link.download = filename;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 5000);
    });
    update();
  }

  for (const figure of document.querySelectorAll(".snippet")) {
    const original = figure.querySelector("code").textContent;
    const source = () => figure.querySelector("textarea")?.value ?? original;
    figure.querySelector(".actions").append(copyButton(figure, source));
    const kind = figure.dataset.kind;
    if (kind === "spec" || kind === "json") addViews(figure, source, kind === "spec");
  }
})();
