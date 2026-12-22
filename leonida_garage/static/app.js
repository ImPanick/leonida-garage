"use strict";
const $ = (id) => document.getElementById(id);
const form = $("vehicleForm");
let vehicles = [], garages = [], catalog = [], collectionDashboard = null, selected = null, dirty = false, importDocument = null, importPlan = null;
let collectionLoaded = false, listPage = 1, listRequest = 0, historyCursor = null;
const fragmentToken = new URLSearchParams(location.hash.slice(1)).get("token");
if (fragmentToken) { sessionStorage.setItem("garageToken", fragmentToken); history.replaceState(null, "", "/"); }
const token = fragmentToken || sessionStorage.getItem("garageToken") || "";

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function message(text, error = false) { const node = $("message"); node.textContent = text; node.className = error ? "error" : ""; node.setAttribute("role", error ? "alert" : "status"); if (error) node.focus(); }
function markDirty(value = true) { if (value) closeChangeReview(); dirty = value; $("dirty").textContent = dirty ? "Unsaved changes" : ""; }
function canDiscard() { return !dirty || window.confirm("Discard unsaved form changes?"); }
async function api(path, body, raw = false) {
  const response = await fetch(path, {method: body === undefined ? "GET" : "POST", headers: {
    "Authorization": "Bearer " + token, ...(body === undefined ? {} : {"Content-Type": "application/json"})
  }, ...(body === undefined ? {} : {body: raw ? body : JSON.stringify(body)})});
  const value = await response.json();
  if (!response.ok) { const error = new Error(value.message || value.error); Object.assign(error, value); throw error; }
  return value;
}
function report(error) {
  message(error.message + (error.details ? "\n" + JSON.stringify(error.details, null, 2) : "") +
    (error.error === "unauthorized" ? "\nOpen the startup URL printed in the terminal for this session." : ""), true);
}
function run(button, action) {
  button.addEventListener("click", async () => { button.disabled = true; try { await action(); } catch (error) { report(error); } finally { button.disabled = button.dataset.keepDisabled === "true"; } });
}
function blankData() { return {name: "", model: "", state: "desired", plate: "", favorite: false, archived: false,
  tags: [], notes: "", customization: {}, loadouts: [], active_loadout_id: null, external_refs: [], catalog_id: null, variant_id: null, garage_id: null, garage_slot: null}; }
function labeled(label, input) { const node = element("label", label); node.append(input); return node; }
function input(value = "", maximum = 120, multiline = false) {
  const node = element(multiline ? "textarea" : "input"); node.value = value; node.maxLength = maximum; return node;
}
function removeButton(parent) {
  const button = element("button", "Remove", "secondary small"); button.type = "button";
  button.addEventListener("click", () => { parent.remove(); markDirty(); }); return button;
}
function settingRow(container, key = "", value = "") {
  const row = element("div", undefined, "setting-row");
  const name = input(key, 80), val = input(value, 1000, true); name.dataset.role = "key"; val.dataset.role = "value";
  row.append(labeled("Setting", name), labeled("Value", val), removeButton(row)); container.append(row);
}
function settingsInto(container, settings) { container.replaceChildren(); Object.entries(settings).forEach(([k, v]) => settingRow(container, k, v)); }
function settingsFrom(container) {
  const result = Object.create(null), keys = new Set();
  for (const row of container.querySelectorAll(":scope > .setting-row")) {
    const key = row.querySelector('[data-role="key"]').value.trim();
    const value = row.querySelector('[data-role="value"]').value;
    if (!key && !value) continue;
    if (!key || keys.has(key)) throw new Error("Every setting needs a unique nonempty label.");
    keys.add(key); result[key] = value;
  }
  return result;
}
function addLoadout(preset = {id: crypto.randomUUID(), name: "", notes: "", settings: {}}, active = false) {
  const card = element("div", undefined, "loadout"); card.dataset.id = preset.id;
  const name = input(preset.name, 80), notes = input(preset.notes, 2000, true); name.dataset.role = "name"; notes.dataset.role = "notes";
  const radio = input(); radio.type = "radio"; radio.name = "activePreset"; radio.value = preset.id; radio.checked = active;
  const settings = element("div"); settings.className = "preset-settings"; settingsInto(settings, preset.settings);
  const add = element("button", "+ Setting", "secondary small"); add.type = "button";
  add.addEventListener("click", () => { settingRow(settings); markDirty(); });
  card.append(labeled("Loadout name", name), labeled("Notes", notes), labeled("Use as active definition", radio), settings, add, removeButton(card));
  card.querySelector('input[type="radio"]').parentElement.className = "check"; $("loadouts").append(card);
}
function addReference(ref = {namespace: "", profile: "", save_slot: "", key: ""}) {
  const row = element("div", undefined, "reference");
  for (const key of ["namespace", "profile", "save_slot", "key"]) { const field = input(ref[key], key === "key" ? 200 : 120); field.dataset.role = key; row.append(labeled(key.replace("_", " "), field)); }
  row.append(removeButton(row)); $("references").append(row);
}
function formData() {
  const result = blankData();
  for (const key of ["name", "model", "state", "plate", "notes"]) result[key] = form.elements[key].value;
  for (const key of ["favorite", "archived"]) result[key] = form.elements[key].checked;
  result.tags = form.elements.tags.value.split(",").map(x => x.trim()).filter(Boolean);
  result.customization = settingsFrom($("customization"));
  result.loadouts = [...$("loadouts").children].map(card => ({id: card.dataset.id,
    name: card.querySelector('[data-role="name"]').value, notes: card.querySelector('[data-role="notes"]').value,
    settings: settingsFrom(card.querySelector(".preset-settings"))}));
  result.active_loadout_id = form.querySelector('input[name="activePreset"]:checked')?.value || null;
  result.external_refs = [...$("references").children].map(row => Object.fromEntries(
    ["namespace", "profile", "save_slot", "key"].map(key => [key, row.querySelector('[data-role="' + key + '"]').value])));
  result.catalog_id = $("vehicleCatalog").value || null; result.variant_id = $("vehicleVariant").value || null;
  result.garage_id = $("vehicleGarage").value || null; result.garage_slot = $("vehicleSlot").value === "" ? null : Number($("vehicleSlot").value);
  return result;
}
async function openEditor(record = null, override = null) {
  selected = record; closeChangeReview();
  const value = override || record?.data || blankData();
  form.reset();
  for (const key of ["name", "model", "state", "plate", "notes"]) form.elements[key].value = value[key];
  for (const key of ["favorite", "archived"]) form.elements[key].checked = value[key];
  fillVehicleLinks(value); $("reviewChanges").hidden = !record;
  form.elements.tags.value = value.tags.join(", "); settingsInto($("customization"), value.customization);
  $("loadouts").replaceChildren(); value.loadouts.forEach(p => addLoadout(p, p.id === value.active_loadout_id));
  $("references").replaceChildren(); value.external_refs.forEach(ref => addReference(ref));
  $("editorHeading").textContent = record ? "Edit vehicle" : "New vehicle";
  $("identity").textContent = record ? "Local ID " + record.id + " · revision " + record.revision + " · origin claim " + record.origin.kind : "A permanent local UUID is assigned when you save.";
  $("confirmDuplicate").hidden = true; $("historySection").hidden = !record; $("history").replaceChildren();
  markDirty(Boolean(override)); if (collectionLoaded) await renderList();
  historyCursor = null; $("olderHistory").hidden = !record; $("olderHistory").dataset.keepDisabled = "false"; $("olderHistory").disabled = false;
  if (record) await loadHistoryPage(record);
}
async function loadHistoryPage(record) {
  const historyItems = await api("/api/history/" + record.id + (historyCursor === null ? "" : "?before=" + historyCursor));
  if (selected?.id !== record.id) return;
  if (historyItems.length) historyCursor = historyItems.at(-1).sequence;
  if (!historyItems.length) { $("olderHistory").hidden = true; return; }
  for (const event of historyItems) {
    const item = element("details"); item.append(element("summary", event.action + " · revision " + event.after.revision + " · " + event.at));
    item.append(element("pre", JSON.stringify({context: event.context, data: event.after.data}, null, 2)));
    const restore = element("button", "Load this version into the form", "secondary small"); restore.type = "button";
    restore.addEventListener("click", () => { if (canDiscard()) openEditor(selected, event.after.data).catch(report); }); item.append(restore);
    const undo = element("button", "Review restoring this version", "secondary small"); undo.type = "button"; run(undo, () => startUndoReview(event.sequence)); item.append(undo); $("history").append(item);
  }
}

async function renderList() {
  const sequence = ++listRequest;
  const parameters = new URLSearchParams({q: $("search").value, state: $("stateFilter").value,
    favorite: String($("favoritesFilter").checked), archived: String($("archivedFilter").checked),
    tag: $("tagFilter").value, garage: $("garageFilter").value, catalog: $("catalogFilter").value,
    sort: $("sortFilter").value, page: String(listPage), page_size: "40"});
  const result = await api("/api/query?" + parameters);
  if (sequence !== listRequest) return;
  if (listPage > result.pages) { listPage = result.pages; return renderList(); }
  $("count").textContent = "(" + result.total + "/" + vehicles.length + ")"; $("vehicleList").replaceChildren();
  $("pageStatus").textContent = "Page " + listPage + " of " + result.pages;
  $("previousPage").disabled = listPage <= 1; $("nextPage").disabled = listPage >= result.pages;
  $("previousPage").dataset.keepDisabled = String(listPage <= 1); $("nextPage").dataset.keepDisabled = String(listPage >= result.pages);
  if (!result.vehicles.length) $("vehicleList").append(element("p", vehicles.length ? "No matching vehicles." : "Your collection starts here. Add a vehicle, a sighting or a wishlist entry.", "muted"));
  for (const record of result.vehicles) {
    const d = record.data, button = element("button", undefined, "vehicle" + (selected?.id === record.id ? " selected" : "")); button.type = "button";
    button.setAttribute("aria-pressed", String(selected?.id === record.id));
    const garage = garages.find(g => g.id === d.garage_id);
    button.append(element("span", d.state + (d.archived ? " · archived" : ""), "pill"), element("strong", (d.favorite ? "★ " : "") + d.name),
      element("span", [d.model, d.plate ? "Plate " + d.plate : "", d.loadouts.length + " loadouts", garage ? garage.data.name + " · slot " + d.garage_slot : "Unallocated"].filter(Boolean).join(" · "), "muted"));
    button.addEventListener("click", () => { if (canDiscard()) openEditor(record).catch(report); }); $("vehicleList").append(button);
  }
}
async function reload() {
  const [collection, status, dashboard] = await Promise.all([api("/api/vehicles"), api("/api/status"), api("/api/dashboard")]);
  vehicles = collection.vehicles; garages = collection.garages; catalog = collection.catalog; collectionDashboard = dashboard; collectionLoaded = true;
  $("status").textContent = vehicles.length + " vehicles · integrity " + status.integrity.join(", ") + " · data " + status.path;
  renderCollector(); await renderList();
}
async function save(acknowledge = false) {
  const value = formData();
  try {
    const record = selected ? await api("/api/vehicles/" + selected.id, {data: value, expected_revision: selected.revision}) :
      await api("/api/vehicles", {data: value, acknowledge_duplicates: acknowledge});
    markDirty(false); await reload(); await openEditor(record); message("Saved locally · revision " + record.revision);
  } catch (error) { if (error.error === "duplicate_candidate") $("confirmDuplicate").hidden = false; throw error; }
}
form.addEventListener("input", () => { markDirty(); $("confirmDuplicate").hidden = true; });
form.addEventListener("submit", async event => { event.preventDefault(); $("save").disabled = true; try { await save(); } catch (error) { report(error); } finally { $("save").disabled = false; } });
run($("confirmDuplicate"), () => save(true));
run($("newVehicle"), async () => { if (canDiscard()) { await openEditor(); form.elements.name.focus(); } });
run($("refresh"), async () => { if (canDiscard()) { await reload(); await openEditor(selected ? vehicles.find(v => v.id === selected.id) : null); message("Collection reloaded."); } });
run($("addCustomization"), () => { settingRow($("customization")); markDirty(); });
run($("addLoadout"), () => { addLoadout(); markDirty(); });
run($("addReference"), () => { addReference(); markDirty(); });
let filterTimer = null;
for (const id of ["search", "stateFilter", "favoritesFilter", "archivedFilter", "tagFilter", "garageFilter", "catalogFilter", "sortFilter"]) $(id).addEventListener("input", () => {
  listPage = 1; clearTimeout(filterTimer);
  if (id === "search" || id === "tagFilter") filterTimer = setTimeout(() => renderList().catch(report), 150);
  else renderList().catch(report);
});
run($("previousPage"), async () => { listPage = Math.max(1, listPage - 1); await renderList(); });
run($("nextPage"), async () => { listPage += 1; await renderList(); });
run($("export"), async () => {
  const value = await api("/api/export"); const url = URL.createObjectURL(new Blob([JSON.stringify(value)], {type: "application/json"}));
  const link = element("a"); link.href = url; link.download = "leonida-garage-" + new Date().toISOString().slice(0, 10) + ".json"; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  message("Exported committed records. Unsaved form changes are excluded.");
});
run($("backup"), async () => { const result = await api("/api/backup", {}); $("backupResult").textContent = "Verified backup: " + result.path; message("Backup integrity verified. Copy this file to another disk:\n" + result.path); });
$("importFile").addEventListener("change", () => { importDocument = null; importPlan = null; $("importPlan").replaceChildren(); $("applyImport").hidden = true; $("checkImport").hidden = true; });
run($("previewImport"), async () => {
  const file = $("importFile").files[0]; if (!file) throw new Error("Choose a Garage JSON export first.");
  if (file.size > 4 * 1024 * 1024) throw new Error("Import limit is 4 MiB.");
  const raw = await file.text(); importPlan = await api("/api/import-preview", raw, true); importDocument = JSON.parse(raw);
  $("importPlan").replaceChildren();
  for (const item of importPlan.items) {
    const card = element("div", undefined, "plan-item"); card.append(element("h3", item.kind + " · " + item.name + " · " + item.status.replaceAll("_", " ")));
    card.append(element("p", item.id, "muted"));
    if (item.possible_duplicates.length || item.identity_collisions.length) card.append(element("pre", JSON.stringify({possible_match_examples_up_to_5: item.possible_duplicates, blocked_identity_collisions: item.identity_collisions}, null, 2)));
    const select = element("select");
    for (const action of item.allowed) { const option = element("option", action.replaceAll("_", " ")); option.value = action; select.append(option); }
    select.value = importPlan.decisions[item.decision_key]; select.addEventListener("change", () => { importPlan.decisions[item.decision_key] = select.value; }); card.append(labeled("Decision", select));
    if (item.diff.length) {
      const table = element("table"), head = element("tr"); ["Field", "Local", "Incoming"].forEach(label => head.append(element("th", label))); table.append(head);
      for (const change of item.diff) { const row = element("tr"); [change.path, JSON.stringify(change.before), JSON.stringify(change.after)].forEach(text => row.append(element("td", text))); table.append(row); } card.append(table);
    } else { const details = element("details"); details.append(element("summary", "Incoming record"), element("pre", JSON.stringify(item.incoming.data, null, 2))); card.append(details); }
    $("importPlan").append(card);
  }
  $("applyImport").hidden = false; $("checkImport").hidden = false;
  if (importPlan.validation_errors.length) $("importPlan").prepend(element("pre", JSON.stringify(importPlan.validation_errors, null, 2)));
  message("Preview only. Conflicts keep local values by default; possible duplicates are skipped until you choose add.");
});
run($("applyImport"), async () => {
  if (!importPlan || !importDocument) throw new Error("Preview an import first.");
  if (!canDiscard()) return;
  const result = await api("/api/import-apply", {document: importDocument, token: importPlan.token, decisions: importPlan.decisions});
  markDirty(false); await reload(); await openEditor(); $("applyImport").hidden = true;
  message("Import committed: " + result.added + " added, " + result.updated + " updated, " + result.skipped + " skipped; " + result.resources_added + " garage/catalog records added, " + result.resources_updated + " updated.\n" +
    (result.backup_path ? "Pre-import backup: " + result.backup_path : "Receipt: " + result.receipt));
});
run($("adapterExample"), () => { $("adapterInput").value = JSON.stringify({contract: "leonida-garage-observations", version: 1, source_kind: "synthetic",
  adapter: {id: "example.synthetic", version: "0.1.0", target_build: "synthetic-v1", identity_scheme: "synthetic-stable-v1", capabilities: ["read_vehicles", "stable_vehicle_identity", "profile_identity", "save_slot_identity"], native_support: false},
  context: {mode: "offline", profile: "demo", save_slot: "slot-1", snapshot_id: crypto.randomUUID(), observed_at: new Date().toISOString()},
  vehicles: [{key: "original-example-1", name: "Example Roadster", model: "Original synthetic example", ownership: "observed", settings: {color: "green"}}]}, null, 2); });

window.addEventListener("beforeunload", event => { if (dirty || hasCollectorChanges()) { event.preventDefault(); event.returnValue = ""; } });
run($("olderHistory"), async () => { if (selected) await loadHistoryPage(selected); });
initCollector(); openEditor().then(reload).catch(report);
