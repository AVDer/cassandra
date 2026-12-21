const $ = (sel) => document.querySelector(sel);

const fileInput = $("#file-input");
const rawText = $("#raw-text");
const parseBtn = $("#parse-btn");
const inputStep = $("#input-step");
const form = $("#review-form");
const accountSelect = form.elements.account;
const accountHint = $("#account-hint");
const aiBody = $("#ai-table tbody");
const aiEmpty = $("#ai-empty");
const aiTemplate = $("#ai-row");
const messageBox = $("#message");
const imageBox = $("#image-box");
const imagePreview = $("#image-preview");
const sourceBox = $("#source-box");

let accounts = [];
// Data URL of an uploaded image that has not been recognized yet.
let pendingImage = null;
// Data URL of the last image, kept to show next to the review form.
let sourceImage = null;

// Images are downscaled before upload: smaller request, faster vision model.
const MAX_IMAGE_SIDE = 2000;

// ---------- helpers ----------

function showMessage(text, kind = "error") {
  messageBox.textContent = text;
  messageBox.className = `message ${kind}`;
  messageBox.hidden = false;
}

function clearMessage() {
  messageBox.hidden = true;
}

async function api(path, options = {}) {
  const resp = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const body = await resp.json().catch(() => null);
  if (!resp.ok) {
    let detail = body?.detail ?? resp.statusText;
    if (Array.isArray(detail)) {
      detail = detail.map((d) => `${d.loc?.slice(1).join(".")}: ${d.msg}`).join("; ");
    }
    throw new Error(detail);
  }
  return body;
}

function autogrow(el) {
  el.style.height = "auto";
  el.style.height = `${el.scrollHeight + 2}px`;
}

document.addEventListener("input", (e) => {
  if (e.target.classList.contains("autogrow")) autogrow(e.target);
});

// state: null (idle), "recognizing" or "parsing"
function setBusy(state) {
  parseBtn.disabled = state !== null;
  parseBtn.querySelector(".spinner").hidden = state === null;
  const labels = { recognizing: "Recognizing handwriting…", parsing: "Parsing…" };
  parseBtn.querySelector(".label").textContent =
    labels[state] ?? (pendingImage ? "Recognize & parse" : "Parse");
}

// ---------- accounts ----------

async function loadAccounts() {
  accounts = await api("/api/accounts");
  for (const name of accounts) {
    accountSelect.add(new Option(name, name));
  }
}

function setAccount(name) {
  const known = accounts.includes(name);
  accountSelect.value = known ? name : "";
  accountSelect.classList.toggle("attention", !known);
  accountHint.hidden = known;
  if (!known) {
    accountHint.textContent =
      name && name !== "N/A"
        ? `Parser suggested "${name}", which is not a known account. Please pick one.`
        : "Account could not be detected. Please pick one.";
  }
}

accountSelect.addEventListener("change", () => {
  const ok = accountSelect.value !== "";
  accountSelect.classList.toggle("attention", !ok);
  accountHint.hidden = ok;
});

// ---------- action items ----------

function updateAiEmpty() {
  aiEmpty.hidden = aiBody.children.length > 0;
}

function addActionItem(item = { assignee: "", text: "" }) {
  const row = aiTemplate.content.firstElementChild.cloneNode(true);
  row.querySelector('[name="assignee"]').value = item.assignee;
  const text = row.querySelector('[name="ai_text"]');
  text.value = item.text;
  row.querySelector(".remove").addEventListener("click", () => {
    row.remove();
    updateAiEmpty();
  });
  aiBody.append(row);
  autogrow(text);
  updateAiEmpty();
  return row;
}

$("#add-ai-btn").addEventListener("click", () => {
  addActionItem().querySelector('[name="assignee"]').focus();
});

// ---------- step 1: input ----------

function loadImage(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("the browser cannot decode this image"));
    };
    img.src = url;
  });
}

// Returns a JPEG data URL, downscaled so the longest side is at most MAX_IMAGE_SIDE.
async function imageToDataUrl(file) {
  const img = await loadImage(file);
  const scale = Math.min(1, MAX_IMAGE_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(img.naturalWidth * scale);
  canvas.height = Math.round(img.naturalHeight * scale);
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#fff"; // transparent PNGs would otherwise turn black
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 0.9);
}

async function setImage(file) {
  clearMessage();
  try {
    pendingImage = await imageToDataUrl(file);
  } catch (err) {
    showMessage(`Could not read image: ${err.message}`);
    return;
  }
  sourceImage = pendingImage;
  imagePreview.src = pendingImage;
  imageBox.hidden = false;
  rawText.value = "";
  rawText.placeholder = "The recognized text will appear here";
  setBusy(null);
}

function clearImage() {
  pendingImage = null;
  sourceImage = null;
  imagePreview.removeAttribute("src");
  imageBox.hidden = true;
  rawText.placeholder = "Paste meeting notes here";
  setBusy(null);
}

$("#remove-image-btn").addEventListener("click", () => {
  clearImage();
  fileInput.value = "";
  setFileName("");
});

function setFileName(name) {
  $("#file-name").textContent = name || "Drop a file here, or click to choose one";
}

function handleFile(file) {
  clearMessage();
  if (file.type.startsWith("image/")) {
    setFileName(file.name);
    setImage(file);
    return;
  }
  // Dropped files bypass the input's "accept" filter.
  if (!file.type.startsWith("text/") && !/\.(txt|md)$/i.test(file.name)) {
    showMessage(`"${file.name}" is not supported. Use a .txt or .md file, or an image.`);
    return;
  }
  clearImage();
  setFileName(file.name);
  const reader = new FileReader();
  reader.onload = () => {
    rawText.value = reader.result;
  };
  reader.onerror = () => showMessage(`Could not read file: ${reader.error}`);
  reader.readAsText(file);
}

fileInput.addEventListener("change", () => {
  if (fileInput.files[0]) handleFile(fileInput.files[0]);
});

// Files can be dropped anywhere on the input card, not just on the dashed box.
const dropzone = $("#dropzone");
inputStep.addEventListener("dragover", (e) => {
  if (!e.dataTransfer.types.includes("Files")) return;
  e.preventDefault();
  dropzone.classList.add("dragging");
});
inputStep.addEventListener("dragleave", (e) => {
  if (!inputStep.contains(e.relatedTarget)) dropzone.classList.remove("dragging");
});
inputStep.addEventListener("drop", (e) => {
  if (!e.dataTransfer.types.includes("Files")) return;
  e.preventDefault();
  dropzone.classList.remove("dragging");
  const file = e.dataTransfer.files[0];
  if (!file || parseBtn.disabled) return;
  fileInput.value = "";
  handleFile(file);
});

rawText.addEventListener("paste", (e) => {
  const file = [...(e.clipboardData?.files ?? [])].find((f) => f.type.startsWith("image/"));
  if (!file) return;
  e.preventDefault();
  fileInput.value = "";
  setFileName("");
  setImage(file);
});

parseBtn.addEventListener("click", async () => {
  clearMessage();
  if (!pendingImage && !rawText.value.trim()) {
    showMessage("Upload a file or image, or paste the MoM text first.");
    return;
  }
  let step = "Recognition";
  try {
    if (pendingImage) {
      setBusy("recognizing");
      const { text } = await api("/api/recognize", {
        method: "POST",
        body: JSON.stringify({ image: pendingImage }),
      });
      // From now on the transcript is the source; the user may correct it and parse again.
      rawText.value = text;
      pendingImage = null;
    }
    step = "Parsing";
    setBusy("parsing");
    const text = rawText.value.trim();
    const mom = await api("/api/parse", { method: "POST", body: JSON.stringify({ text }) });
    fillForm(mom, text);
    showStep(2);
  } catch (err) {
    const hint = step === "Parsing" && sourceImage
      ? " You can correct the recognized text and parse again." : "";
    showMessage(`${step} failed: ${err.message}${hint}`);
  } finally {
    setBusy(null);
  }
});

// ---------- step 2: review ----------

function showStep(n) {
  inputStep.hidden = n !== 1;
  form.hidden = n !== 2;
  [...$("#steps").children].forEach((li, i) => {
    if (i + 1 === n) li.setAttribute("aria-current", "step");
    else li.removeAttribute("aria-current");
  });
}

function fillSource(rawMom) {
  sourceBox.hidden = !sourceImage;
  sourceBox.open = false;
  const img = $("#source-image");
  if (sourceImage) img.src = sourceImage;
  else img.removeAttribute("src");
  $("#source-text").textContent = sourceImage ? rawMom : "";
}

function fillForm(mom, rawMom) {
  fillSource(rawMom);
  form.elements.title.value = mom.title ?? "";
  form.elements.meeting_date.value = mom.meeting_date ?? "";
  form.elements.text.value = mom.text ?? "";
  setAccount(mom.account);
  aiBody.replaceChildren();
  for (const item of mom.action_items ?? []) addActionItem(item);
  updateAiEmpty();
  // textareas must be visible to measure their height
  requestAnimationFrame(() => form.querySelectorAll(".autogrow").forEach(autogrow));
}

function readForm() {
  return {
    title: form.elements.title.value.trim(),
    meeting_date: form.elements.meeting_date.value,
    account: accountSelect.value,
    text: form.elements.text.value.trim(),
    action_items: [...aiBody.rows].map((row) => ({
      assignee: row.querySelector('[name="assignee"]').value.trim(),
      text: row.querySelector('[name="ai_text"]').value.trim(),
    })),
  };
}

function resetAll() {
  form.reset();
  aiBody.replaceChildren();
  accountSelect.classList.remove("attention");
  accountHint.hidden = true;
  rawText.value = "";
  fileInput.value = "";
  setFileName("");
  clearImage();
  fillSource("");
  showStep(1);
}

$("#discard-btn").addEventListener("click", () => {
  clearMessage();
  resetAll();
});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearMessage();
  form.classList.add("validated");
  if (!form.checkValidity()) {
    form.querySelector(":invalid")?.focus();
    showMessage("Please fill in all required fields.");
    return;
  }
  const saveBtn = $("#save-btn");
  saveBtn.disabled = true;
  try {
    const { id } = await api("/api/moms", { method: "POST", body: JSON.stringify(readForm()) });
    form.classList.remove("validated");
    resetAll();
    showListView();
    showMessage(`Saved as note #${id}.`, "success");
  } catch (err) {
    showMessage(`Saving failed: ${err.message}`);
  } finally {
    saveBtn.disabled = false;
  }
});

// ---------- list view ----------

const listView = $("#list-view");
const addView = $("#add-view");
const momList = $("#mom-list");
const listStatus = $("#list-status");
const searchInput = $("#search");
const accountFilter = $("#account-filter");
const momTemplate = $("#mom-item");

let moms = [];
// Semantic search results: null, or { query, account, hits: [{id, score, chunk, chunk_count}] }.
let semantic = null;
// Bumped on every semantic search, so a slow, outdated response is ignored.
let searchSeq = 0;

function formatDate(iso) {
  const d = new Date(`${iso}T00:00:00`);
  return isNaN(d) ? iso : d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function renderMom(mom, hit = null) {
  const el = momTemplate.content.firstElementChild.cloneNode(true);
  el.querySelector(".mom-date").textContent = formatDate(mom.meeting_date);
  el.querySelector(".mom-title").textContent = mom.title;
  el.querySelector(".mom-account").textContent = mom.account;
  const n = mom.action_items.length;
  el.querySelector(".mom-ai-count").textContent = n ? `${n} action item${n > 1 ? "s" : ""}` : "";
  el.querySelector(".mom-preview").textContent = mom.text;
  el.querySelector(".mom-text").textContent = mom.text;
  const list = el.querySelector(".mom-ai");
  for (const ai of mom.action_items) {
    const li = document.createElement("li");
    const who = document.createElement("strong");
    who.textContent = ai.assignee;
    const what = document.createElement("span");
    what.textContent = ai.text;
    li.append(who, what);
    list.append(li);
  }
  if (!n) {
    el.querySelector("h3").remove();
    list.remove();
  }
  if (hit) {
    const score = el.querySelector(".mom-score");
    score.textContent = hit.score.toFixed(2);
    score.hidden = false;
    // Only a split MoM has a best-matching part worth pointing out.
    if (hit.chunk_count > 1) {
      const match = el.querySelector(".mom-match");
      match.textContent = hit.chunk;
      match.hidden = false;
    }
  }
  return el;
}

function matches(mom, query, account) {
  if (account && mom.account !== account) return false;
  if (!query) return true;
  const haystack = [mom.title, mom.account, mom.text, ...mom.action_items.flatMap((ai) => [ai.assignee, ai.text])]
    .join("\n")
    .toLowerCase();
  return haystack.includes(query);
}

function renderList() {
  const searchInfo = $("#search-info");
  searchInfo.hidden = !semantic;
  if (semantic) {
    const byId = new Map(moms.map((m) => [m.id, m]));
    // Hits for notes deleted since the last "Add to Qdrant" are skipped.
    const shown = semantic.hits.filter((h) => byId.has(h.id));
    momList.replaceChildren(...shown.map((h) => renderMom(byId.get(h.id), h)));
    const scope = semantic.account ? ` in ${semantic.account}` : "";
    searchInfo.firstElementChild.textContent =
      `Closest in meaning to “${semantic.query}”${scope}, best first:`;
    listStatus.hidden = shown.length > 0;
    listStatus.textContent = "Nothing found. Have the MoMs been added to Qdrant?";
    return;
  }
  const query = searchInput.value.trim().toLowerCase();
  const shown = moms.filter((m) => matches(m, query, accountFilter.value));
  momList.replaceChildren(...shown.map((m) => renderMom(m)));
  listStatus.hidden = shown.length > 0;
  listStatus.textContent = moms.length
    ? "No MoMs match the filter. Press Enter to search by meaning instead."
    : "No MoMs yet. Use “+ Add MoM” to add the first one.";
}

function setSearchBusy(busy) {
  const btn = $("#search-btn");
  btn.disabled = busy;
  btn.querySelector(".spinner").hidden = !busy;
}

async function semanticSearch() {
  const query = searchInput.value.trim();
  if (!query) {
    clearSearch();
    return;
  }
  clearMessage();
  const account = accountFilter.value;
  const seq = ++searchSeq;
  setSearchBusy(true);
  try {
    const params = new URLSearchParams({ q: query });
    if (account) params.set("account", account);
    const hits = await api(`/api/search?${params}`);
    if (seq !== searchSeq) return;
    semantic = { query, account, hits };
    renderList();
  } catch (err) {
    if (seq === searchSeq) showMessage(`Search failed: ${err.message}`);
  } finally {
    if (seq === searchSeq) setSearchBusy(false);
  }
}

function clearSearch() {
  searchSeq++;
  setSearchBusy(false);
  semantic = null;
  renderList();
}

async function loadMoms() {
  listStatus.hidden = false;
  listStatus.textContent = "Loading…";
  try {
    moms = await api("/api/moms");
  } catch (err) {
    moms = [];
    momList.replaceChildren();
    listStatus.textContent = "";
    showMessage(`Could not load MoMs: ${err.message}`);
    return;
  }
  renderList();
}

const qdrantBtn = $("#qdrant-btn");
qdrantBtn.addEventListener("click", async () => {
  clearMessage();
  qdrantBtn.disabled = true;
  qdrantBtn.querySelector(".spinner").hidden = false;
  qdrantBtn.querySelector(".label").textContent = "Adding to Qdrant…";
  try {
    const { moms: n, chunks } = await api("/api/qdrant/sync", { method: "POST" });
    showMessage(`Added ${n} MoM${n === 1 ? "" : "s"} to Qdrant (${chunks} chunk${chunks === 1 ? "" : "s"}).`, "success");
  } catch (err) {
    showMessage(`Adding to Qdrant failed: ${err.message}`);
  } finally {
    qdrantBtn.disabled = false;
    qdrantBtn.querySelector(".spinner").hidden = true;
    qdrantBtn.querySelector(".label").textContent = "Add to Qdrant";
  }
});

$("#search-form").addEventListener("submit", (e) => {
  e.preventDefault();
  semanticSearch();
});

// Editing the query goes back to plain word filtering until the next Enter.
searchInput.addEventListener("input", () => {
  if (semantic) clearSearch();
  else renderList();
});

// A changed account re-runs the semantic search, or re-filters the list.
accountFilter.addEventListener("change", () => {
  if (semantic) semanticSearch();
  else renderList();
});

$("#clear-search-btn").addEventListener("click", () => {
  searchInput.value = "";
  clearSearch();
  searchInput.focus();
});

function showListView() {
  $("#page-title").textContent = "Meeting minutes";
  addView.hidden = true;
  listView.hidden = false;
  $("#add-mom-btn").hidden = false;
  $("#back-btn").hidden = true;
  loadMoms();
}

function showAddView() {
  clearMessage();
  $("#page-title").textContent = "Add meeting minutes";
  listView.hidden = true;
  addView.hidden = false;
  $("#add-mom-btn").hidden = true;
  $("#back-btn").hidden = false;
  rawText.focus();
}

$("#add-mom-btn").addEventListener("click", showAddView);

$("#back-btn").addEventListener("click", () => {
  const dirty = !form.hidden || rawText.value.trim() || pendingImage;
  if (dirty && !confirm("Discard the MoM you are adding?")) return;
  clearMessage();
  resetAll();
  showListView();
});

// ---------- init ----------

loadAccounts()
  .then(() => {
    for (const name of accounts) accountFilter.add(new Option(name, name));
  })
  .catch((err) => showMessage(`Could not load accounts: ${err.message}`));
showListView();
