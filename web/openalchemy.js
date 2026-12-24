import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const GRID = "https://grid.openalchemy.io";
// Named after this plugin's folder in custom_nodes, as ComfyUI names its templates.
const PLUGIN = new URL(import.meta.url).pathname.split("/").at(-2);
const WORKFLOWS = [
  "Kanaoka 2.3 Text to Image",
  "Kanaoka 2.3 Anime with LoRA",
  "Kanaoka 2.1 Edit Image",
  "Kantoku 3 Max Image to Video",
  "Kantoku 3 Max Reference to Video",
];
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

async function openWorkflow(name) {
  try {
    const r = await api.fetchApi(`/workflow_templates/${encodeURIComponent(PLUGIN)}/${encodeURIComponent(name)}.json`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const graph = await r.json();
    dialog.close();
    await app.loadGraphData(graph, true, true, name);
  } catch (e) {
    await open(`Could not open "${name}": ${e.message}`);
  }
}

function workflows() {
  const box = el("div", "", { className: "oa-workflows" });
  box.append(el("p", "Open a workflow"), ...WORKFLOWS.map((name) => el("button", name, { onclick: () => openWorkflow(name) })));
  return box;
}

function render(s) {
  const body = dialog.firstElementChild;
  body.replaceChildren(el("h3", "OpenAlchemy"));
  if (s.signed_in) {
    body.append(
      el("p", `Signed in with key ${s.key_hint}.`),
      workflows(),
      link("Credits and usage", "/billing"),
      el("button", "Sign out", { onclick: async () => render(await call("sign-out", {})) }),
    );
  } else {
    const steps = el("ol");
    steps.append(
      step(link("Create an account", "/signup?callbackUrl=%2Fapi-keys"), " or ", link("log in", "/login?callbackUrl=%2Fapi-keys"), "."),
      step("Create a key on the ", link("API keys page", "/api-keys"), "."),
      step("Paste the key here."),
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
    body.append(el("p", "An OpenAlchemy account is needed to run OpenAlchemy nodes."), steps, form);
  }
  if (s.error) body.append(el("p", s.error, { className: "oa-error" }));
  body.append(el("button", "Close", { onclick: () => dialog.close() }));
}

async function open(error) {
  if (!dialog) {
    dialog = el("dialog", "", { className: "oa-dialog" });
    dialog.append(el("div"));
    const style = el("style", `
      .oa-dialog { background: var(--comfy-menu-bg, #222); color: var(--input-text, #ddd); border: 1px solid var(--border-color, #444); border-radius: 8px; width: 380px; padding: 20px; margin: auto; }
      .oa-dialog::backdrop { background: rgba(0, 0, 0, .5); }
      .oa-dialog > div { display: flex; flex-direction: column; gap: 12px; }
      .oa-dialog h3, .oa-dialog p, .oa-dialog ol { margin: 0; }
      .oa-dialog ol { padding-left: 20px; line-height: 1.8; }
      .oa-dialog form { display: flex; gap: 8px; }
      .oa-dialog input { flex: 1; min-width: 0; padding: 8px; background: var(--comfy-input-bg, #111); color: inherit; border: 1px solid var(--border-color, #444); border-radius: 4px; }
      .oa-dialog button { padding: 8px; cursor: pointer; }
      .oa-workflows { display: flex; flex-direction: column; gap: 6px; }
      .oa-workflows button { text-align: left; background: var(--comfy-input-bg, #111); border: 1px solid var(--border-color, #444); border-radius: 4px; }
      .oa-dialog a { color: inherit; text-decoration: underline; }
      .oa-dialog .oa-error { color: var(--error-text, #ff6b6b); }`);
    document.head.append(style);
    document.body.append(dialog);
  }
  const s = await call("account");
  if (!dialog.open) dialog.showModal();
  render(error ? { ...s, error } : s);
}

app.registerExtension({
  name: "openalchemy.grid",
  commands: [{ id: "OpenAlchemy.Account", label: "OpenAlchemy account", icon: "pi pi-user", function: () => open() }],
  menuCommands: [{ path: ["OpenAlchemy"], commands: ["OpenAlchemy.Account"] }],
  actionBarButtons: [{ icon: "pi pi-user", label: "OpenAlchemy", tooltip: "OpenAlchemy account", onClick: () => open() }],
  setup() {
    api.addEventListener("execution_error", ({ detail }) => {
      const type = detail?.exception_type ?? "";
      if (type.endsWith("SignInRequired") || type.endsWith("AccessRequired")) open(detail.exception_message);
    });
  },
});
