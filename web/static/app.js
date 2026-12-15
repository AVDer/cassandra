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
});

fileInput.addEventListener("change", () => {
  const file = fileInput.files[0];
  if (!file) return;
  if (file.type.startsWith("image/")) {
    setImage(file);
    return;
  }
  clearImage();
  const reader = new FileReader();
  reader.onload = () => {
    rawText.value = reader.result;
  };
  reader.onerror = () => showMessage(`Could not read file: ${reader.error}`);
  reader.readAsText(file);
});

rawText.addEventListener("paste", (e) => {
  const file = [...(e.clipboardData?.files ?? [])].find((f) => f.type.startsWith("image/"));
  if (!file) return;
  e.preventDefault();
  fileInput.value = "";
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
    inputStep.hidden = true;
    form.hidden = false;
  } catch (err) {
    const hint = step === "Parsing" && sourceImage
      ? " You can correct the recognized text and parse again." : "";
    showMessage(`${step} failed: ${err.message}${hint}`);
  } finally {
    setBusy(null);
  }
});

// ---------- step 2: review ----------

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
  clearImage();
  fillSource("");
  form.hidden = true;
  inputStep.hidden = false;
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
    showMessage(`Saved as note #${id}.`, "success");
  } catch (err) {
    showMessage(`Saving failed: ${err.message}`);
  } finally {
    saveBtn.disabled = false;
  }
});

// ---------- init ----------

loadAccounts().catch((err) => showMessage(`Could not load accounts: ${err.message}`));
