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

let accounts = [];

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

function setBusy(busy) {
  parseBtn.disabled = busy;
  parseBtn.querySelector(".spinner").hidden = !busy;
  parseBtn.querySelector(".label").textContent = busy ? "Parsing…" : "Parse";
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

fileInput.addEventListener("change", () => {
  const file = fileInput.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    rawText.value = reader.result;
  };
  reader.onerror = () => showMessage(`Could not read file: ${reader.error}`);
  reader.readAsText(file);
});

parseBtn.addEventListener("click", async () => {
  clearMessage();
  const text = rawText.value.trim();
  if (!text) {
    showMessage("Upload a file or paste the MoM text first.");
    return;
  }
  setBusy(true);
  try {
    const mom = await api("/api/parse", { method: "POST", body: JSON.stringify({ text }) });
    fillForm(mom);
    inputStep.hidden = true;
    form.hidden = false;
  } catch (err) {
    showMessage(`Parsing failed: ${err.message}`);
  } finally {
    setBusy(false);
  }
});

// ---------- step 2: review ----------

function fillForm(mom) {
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
