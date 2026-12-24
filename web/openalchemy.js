import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const GRID = "https://grid.openalchemy.io";
// Named after this plugin's folder in custom_nodes, as ComfyUI names its templates.
const PLUGIN = new URL(import.meta.url).pathname.split("/").at(-2);
// Workflow file: [title, line under it]. The first one is shown large.
const WORKFLOWS = {
  "Short Film with Voice and Sound": ["Short film with voice and sound", "Characters, voice, shots, sound effects and final cut in one run"],
  "Kanaoka 2.3 Text to Image": ["Text to image", "Kanaoka 2.3"],
  "Kanaoka 2.3 Anime with LoRA": ["Anime with LoRA", "Kanaoka 2.3 Anime"],
  "Kanaoka 2.1 Edit Image": ["Edit an image", "Kanaoka 2.1"],
  "Kantoku 3 Max Image to Video": ["Image to video", "Kantoku 3 Max"],
  "Kantoku 3 Max Reference to Video": ["Reference to video", "Kantoku 3 Max"],
};
const LOGO = new URL("logo.png", import.meta.url).href;
let dialog;

async function call(path, body) {
  try {
    const r = await api.fetchApi(`/openalchemy/${path}`, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    return await r.json();
  } catch (e) {
    return { signed_in: false, error: String(e) };
  }
}

function el(tag, text, props = {}) {
  const node = Object.assign(document.createElement(tag), props);
  if (text) node.textContent = text;
  return node;
}

const link = (text, path) => el("a", text, { href: GRID + path, target: "_blank", rel: "noopener" });

function step(...parts) {
  const li = el("li");
  li.append(...parts);
  return li;
}

const template = (file) => `/workflow_templates/${encodeURIComponent(PLUGIN)}/${encodeURIComponent(file)}`;

// Until our workflow is first run, its output node shows an example of what it makes.
function showExample(node) {
  const file = node.properties?.openalchemy_example;
  if (!file) return;
  const box = el("div");
  box.style.cssText = "position: relative; width: 100%; height: 100%;";
  const picture = el("img", "", { src: api.apiURL(template(file)), alt: "Example of what this workflow makes" });
  picture.style.cssText = "width: 100%; height: 100%; object-fit: contain;";
  const label = el("span", "Example. Click Run to make your own.");
  label.style.cssText = "position: absolute; left: 8px; top: 8px; padding: 2px 8px; border-radius: 4px; background: rgba(0, 0, 0, .7); color: #fff; font-size: 12px;";
  box.append(picture, label);
  const widget = node.addDOMWidget("openalchemy_example", "openalchemy_example", box,
    { serialize: false, hideOnZoom: false });
  widget.serialize = false;
  // Save Video's format menu shrinks the node while it loads, so make room for the picture again.
  picture.onload = () => {
    const height = node.computeSize()[1] + node.size[0] * picture.naturalHeight / picture.naturalWidth - 50;
    if (node.size[1] < height) node.setSize([node.size[0], height]);
    node.setDirtyCanvas(true, true);
  };
  const executed = node.onExecuted;
  node.onExecuted = function (...args) {
    if (node.properties.openalchemy_example) {
      delete node.properties.openalchemy_example;
      node.removeWidget(widget);
    }
    return executed?.apply(this, args);
  };
}

async function openWorkflow(name) {
  try {
    const r = await api.fetchApi(template(`${name}.json`));
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const graph = await r.json();
    dialog.close();
    await app.loadGraphData(graph, true, true, name);
  } catch (e) {
    await open(`Could not open "${name}": ${e.message}`);
  }
}

function card([name, [title, line]]) {
  const button = el("button", "", { className: "oa-card", onclick: () => openWorkflow(name) });
  const words = el("span", "", { className: "oa-words" });
  words.append(el("strong", title), el("span", line));
  button.append(el("img", "", { src: api.apiURL(template(`${name}.jpg`)), alt: "" }), words);
  return button;
}

function render(s) {
  const close = el("button", "×", { className: "oa-close", onclick: () => dialog.close() });
  close.setAttribute("aria-label", "Close");
  const head = el("header");
  head.append(el("img", "", { src: LOGO, alt: "" }), el("h3", "Grid by OpenAlchemy"));
  const parts = [head];
  if (s.error) parts.push(el("p", s.error, { className: "oa-error" }));
  dialog.classList.toggle("oa-signed-in", !!s.signed_in);
  if (s.signed_in) {
    head.append(
      el("span", `Key ${s.key_hint}`, { className: "oa-key" }),
      link("Credits", "/billing"),
      el("button", "Sign out", { className: "oa-quiet", onclick: async () => render(await call("sign-out", {})) }),
    );
    const cards = el("div", "", { className: "oa-cards" });
    cards.append(...Object.entries(WORKFLOWS).map(card));
    parts.push(cards);
  } else {
    const steps = el("ol");
    steps.append(
      step(link("Create an account", "/signup?callbackUrl=%2Fapi-keys"), " or ", link("log in", "/login?callbackUrl=%2Fapi-keys")),
      step("Create a key on the ", link("API keys page", "/api-keys")),
      step("Paste the key here"),
    );
    const input = el("input", "", { type: "password", placeholder: "oa-sk-…", autocomplete: "off", name: "key" });
    input.setAttribute("aria-label", "OpenAlchemy key");
    const button = el("button", "Sign in", { type: "submit" });
    const form = el("form", "", {
      onsubmit: async (e) => {
        e.preventDefault();
        button.disabled = true;
        render(await call("sign-in", { key: input.value }));
      },
    });
    form.append(input, button);
    const cover = el("img", "", { className: "oa-cover", src: api.apiURL(template(`${Object.keys(WORKFLOWS)[0]}.jpg`)), alt: "" });
    parts.push(cover, el("p", "Make images, videos, voices and sound on the OpenAlchemy Grid. No GPU and no model download."), steps, form);
  }
  head.append(close);
  dialog.firstElementChild.replaceChildren(...parts);
}

async function open(error) {
  if (!dialog) {
    dialog = el("dialog", "", { className: "oa-dialog" });
    dialog.append(el("div"));
    const style = el("style", `
      .oa-dialog { --oa-blue: #1b8cf2; --oa-line: var(--border-color, #444); background: var(--comfy-menu-bg, #1b1b1d); color: var(--input-text, #ddd); border: 1px solid var(--oa-line); border-radius: 14px; width: min(440px, 94vw); max-height: 92vh; padding: 20px; margin: auto; overflow: auto; font-size: 14px; line-height: 1.5; box-shadow: 0 24px 80px rgba(0, 0, 0, .5); }
      .oa-dialog.oa-signed-in { width: min(920px, 94vw); }
      .oa-dialog::backdrop { background: rgba(0, 0, 0, .6); }
      .oa-dialog > div { display: flex; flex-direction: column; gap: 16px; }
      .oa-dialog h3, .oa-dialog p { margin: 0; }
      .oa-dialog button { font: inherit; color: inherit; cursor: pointer; border: 0; background: none; }
      .oa-dialog :is(button, a, input):focus-visible { outline: 2px solid var(--oa-blue); outline-offset: 2px; }
      .oa-dialog a { color: inherit; }
      .oa-dialog header { display: flex; align-items: center; gap: 16px; }
      .oa-dialog header img { width: 32px; height: 32px; margin-right: -6px; }
      .oa-dialog h3 { flex: 1; font-size: 18px; font-weight: 600; }
      .oa-dialog header a, .oa-quiet, .oa-key { opacity: .75; text-decoration: none; white-space: nowrap; }
      .oa-dialog header a:hover, .oa-dialog .oa-quiet:hover { opacity: 1; text-decoration: underline; }
      .oa-dialog .oa-quiet { padding: 0; }
      .oa-dialog .oa-close { width: 32px; height: 32px; padding: 0; border-radius: 8px; font-size: 24px; line-height: 1; }
      .oa-dialog .oa-close:hover { background: var(--comfy-input-bg, #333); }
      .oa-cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
      .oa-dialog .oa-card { position: relative; aspect-ratio: 16 / 9; padding: 0; overflow: hidden; border-radius: 10px; background: #111; text-align: left; }
      .oa-card:first-child { grid-column: span 2; grid-row: span 2; aspect-ratio: auto; }
      .oa-card img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; object-position: 50% 25%; transition: transform .3s; }
      .oa-card:hover img { transform: scale(1.03); }
      .oa-card:hover { box-shadow: 0 0 0 2px var(--oa-blue); }
      .oa-words { position: absolute; inset: auto 0 0; display: flex; flex-direction: column; padding: 36px 12px 10px; color: #fff; background: linear-gradient(transparent, rgba(0, 0, 0, .85)); }
      .oa-words strong { font-weight: 600; }
      .oa-words span { font-size: 12px; opacity: .85; }
      .oa-card:first-child .oa-words { padding: 64px 18px 16px; }
      .oa-card:first-child strong { font-size: 20px; }
      .oa-card:first-child .oa-words span { font-size: 14px; }
      .oa-cover { width: 100%; border-radius: 10px; }
      .oa-dialog ol { margin: 0; padding-left: 20px; list-style: decimal; line-height: 1.9; }
      .oa-dialog ol a { color: #5aaefc; text-decoration: underline; }
      .oa-dialog form { display: flex; gap: 8px; }
      .oa-dialog input { flex: 1; min-width: 0; padding: 10px 12px; font: inherit; background: var(--comfy-input-bg, #111); color: inherit; border: 1px solid var(--oa-line); border-radius: 8px; }
      .oa-dialog form button { padding: 10px 18px; border-radius: 8px; background: #0b6fd0; color: #fff; font-weight: 600; }
      .oa-dialog form button:disabled { opacity: .6; }
      .oa-dialog .oa-error { color: var(--error-text, #ff6b6b); }
      @media (max-width: 700px) { .oa-cards { grid-template-columns: repeat(2, 1fr); } .oa-card:first-child { aspect-ratio: 16 / 9; } .oa-key { display: none; } }
      @media (prefers-reduced-motion: reduce) { .oa-card img { transition: none; } }`);
    document.head.append(style);
    document.body.append(dialog);
  }
  const s = await call("account");
  if (!dialog.open) dialog.showModal();
  render(error ? { ...s, error } : s);
}

app.registerExtension({
  name: "openalchemy.grid",
  commands: [{ id: "OpenAlchemy.Account", label: "Grid by OpenAlchemy", icon: "pi pi-user", function: () => open() }],
  menuCommands: [{ path: ["OpenAlchemy"], commands: ["OpenAlchemy.Account"] }],
  actionBarButtons: [{ icon: "oa-logo", label: "Grid by OpenAlchemy", tooltip: "Workflows and account", onClick: () => open() }],
  loadedGraphNode: showExample,
  setup() {
    document.head.append(el("style", `.oa-logo { display: inline-block; width: 18px; height: 18px; background: url("${LOGO}") center / contain no-repeat; }`));
    api.addEventListener("execution_error", ({ detail }) => {
      const type = detail?.exception_type ?? "";
      if (type.endsWith("SignInRequired") || type.endsWith("AccessRequired")) open(detail.exception_message);
    });
  },
});
