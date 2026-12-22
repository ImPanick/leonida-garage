"use strict";
const collectorState = {garage: null, catalog: null, garageDirty: false, catalogDirty: false, change: null, observations: null, observationSource: null};
function hasCollectorChanges() { return collectorState.garageDirty || collectorState.catalogDirty; }
function selectOptions(select, rows, blank, selectedValue = select.value) {
  select.replaceChildren();
  if (blank !== null) { const option = element("option", blank); option.value = ""; select.append(option); }
  for (const row of rows) { const option = element("option", row.label); option.value = row.id; select.append(option); }
  if ([...select.options].some(o => o.value === selectedValue)) select.value = selectedValue;
}
function modelOptions() { return catalog.map(r => ({id: r.id, label: [r.data.manufacturer, r.data.name, r.data.archived ? "(archived)" : ""].filter(Boolean).join(" · ")})); }
function garageOptions() { return garages.map(r => ({id: r.id, label: r.data.name + (r.data.archived ? " (archived)" : "")})); }
function fillVariants(value = $("vehicleVariant").value) {
  const model = catalog.find(r => r.id === $("vehicleCatalog").value);
  selectOptions($("vehicleVariant"), (model?.data.variants || []).map(v => ({id: v.id, label: v.name + (v.archived ? " (archived)" : "")})), "No variant", value);
}
function fillVehicleLinks(data) {
  selectOptions($("vehicleCatalog"), modelOptions(), "No catalog link", data.catalog_id || ""); fillVariants(data.variant_id || "");
  selectOptions($("vehicleGarage"), garageOptions(), "Unallocated", data.garage_id || ""); $("vehicleSlot").value = data.garage_slot ?? "";
}
function renderDiff(container, changes, left = "Before", right = "After") {
  container.replaceChildren();
  if (!changes.length) { container.append(element("p", "No differences.", "muted")); return; }
  const wrapper = element("div", undefined, "diff-table"); wrapper.tabIndex = 0; wrapper.setAttribute("aria-label", "Configuration differences; scroll if needed");
  const table = element("table"), head = element("thead"), headings = element("tr"), body = element("tbody");
  ["Field", left, right].forEach(text => { const th = element("th", text); th.scope = "col"; headings.append(th); }); head.append(headings);
  for (const change of changes) { const row = element("tr"); [change.path, JSON.stringify(change.before), JSON.stringify(change.after)].forEach(text => row.append(element("td", text))); body.append(row); }
  table.append(head, body); wrapper.append(table); container.append(wrapper);
}
function downloadJSON(value, filename) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value)], {type: "application/json"}));
  const link = element("a"); link.href = url; link.download = filename; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function closeChangeReview() { collectorState.change = null; $("changeReview").hidden = true; }
function displayChangeReview(plan) {
  collectorState.change = plan; $("changeReview").hidden = false;
  $("reviewHeading").textContent = plan.action === "undo" ? "Review history recovery · new revision" : "Review local change";
  renderDiff($("changeDiff"), plan.diff, "Committed", "Proposed"); $("applyChange").disabled = !plan.diff.length;
  $("changeReview").scrollIntoView({block: "nearest"});
}
async function startUndoReview(sequence) {
  if (!selected || !canDiscard()) return;
  const record = selected; await openEditor(record);
  displayChangeReview(await api("/api/undo-preview", {id: record.id, source_sequence: sequence}));
}
function comparisonPresets(side) {
  const record = vehicles.find(r => r.id === $("compare" + side).value);
  selectOptions($("compare" + side + "Preset"), (record?.data.loadouts || []).map(p => ({id: p.id, label: p.name})), "Base customization");
}
function renderCollector() {
  const dashboard = collectionDashboard;
  $("dashboard").replaceChildren();
  for (const [label, value] of [["Vehicles", dashboard.total], ["Owned · manual", dashboard.states.owned], ["Observed", dashboard.states.observed], ["Wishlist", dashboard.states.desired], ["Favorites", dashboard.favorites], ["Owned, unallocated", dashboard.unallocated_owned]]) {
    const card = element("div", undefined, "stat"); card.append(element("strong", String(value)), element("span", label)); $("dashboard").append(card);
  }
  selectOptions($("garageFilter"), [{id: "unallocated", label: "Unallocated"}, ...garageOptions()], "All garages");
  selectOptions($("catalogFilter"), modelOptions(), "All catalog models");
  $("tagChoices").replaceChildren(); for (const tag of dashboard.tags) { const option = element("option"); option.value = tag.name; $("tagChoices").append(option); }
  for (const side of ["Left", "Right"]) {
    const previous = $("compare" + side).value;
    selectOptions($("compare" + side), vehicles.map(r => ({id: r.id, label: r.data.name})), null);
    if (!previous && side === "Right" && vehicles.length > 1) $("compareRight").value = vehicles[1].id;
    comparisonPresets(side);
  }
  selectOptions($("vehicleCatalog"), modelOptions(), "No catalog link"); fillVariants();
  selectOptions($("vehicleGarage"), garageOptions(), "Unallocated");
  renderResourceCards("garage"); renderResourceCards("catalog");
}
function renderResourceCards(kind) {
  const rows = kind === "garage" ? garages : catalog, term = $(kind + "Search").value.toLocaleLowerCase();
  const filtered = rows.filter(r => [r.data.name, r.data.manufacturer || "", r.data.location || "", ...(r.data.tags || []), ...(r.data.variants || []).map(v => v.name)].join(" ").toLocaleLowerCase().includes(term)).sort((a,b) => a.data.name.localeCompare(b.data.name));
  const container = $(kind + "Cards"); container.replaceChildren();
  container.append(element("p", filtered.length ? "Showing " + Math.min(20, filtered.length) + " of " + filtered.length + " · refine search for more" : "No records yet. Create one alongside.", "muted"));
  for (const record of filtered.slice(0,20)) {
    const card = element("article", undefined, "resource-card"); card.append(element("h3", record.data.name + (record.data.archived ? " · archived" : "")));
    if (kind === "garage") {
      const inventory = collectionDashboard.garages.find(g => g.id === record.id);
      const meter = element("meter"); meter.min = 0; meter.max = inventory.capacity; meter.value = inventory.reserved; meter.setAttribute("aria-label", record.data.name + " reserved capacity");
      card.append(element("p", inventory.reserved + " / " + inventory.capacity + " reserved · " + inventory.available + " free", "muted"), meter);
      if (record.data.location) card.append(element("p", record.data.location, "muted"));
      const list = element("ul", undefined, "allocation-list");
      for (const allocation of inventory.allocations) list.append(element("li", "Slot " + allocation.slot + ": " + allocation.name + (allocation.archived ? " (archived)" : ""))); card.append(list);
    } else {
      const linked = vehicles.filter(v => v.data.catalog_id === record.id);
      card.append(element("p", [record.data.manufacturer, record.data.variants.length + " variants", linked.length + " linked vehicles"].filter(Boolean).join(" · "), "muted"));
      card.append(element("p", ["owned", "observed", "desired"].map(state => linked.filter(v => v.data.state === state).length + " " + state).join(" · "), "muted"));
      card.append(element("p", record.data.variants.map(v => v.name + (v.archived ? " (archived)" : "")).join(" · "), "muted"));
    }
    const edit = element("button", "Edit " + record.data.name, "secondary small"); edit.type = "button";
    run(edit, async () => { if (confirmResourceDiscard(kind)) await editResource(kind, record); }); card.append(edit); container.append(card);
  }
}
function confirmResourceDiscard(kind) { return !collectorState[kind + "Dirty"] || window.confirm("Discard unsaved " + kind + " form changes?"); }
function variantRow(variant = {id: crypto.randomUUID(), name: "", description: "", archived: false}) {
  const row = element("div", undefined, "loadout"); row.dataset.id = variant.id;
  const name = input(variant.name, 120), description = input(variant.description, 2000, true), archived = input();
  name.dataset.role = "name"; description.dataset.role = "description"; archived.dataset.role = "archived"; archived.type = "checkbox"; archived.checked = variant.archived;
  const archivedLabel = labeled("Archive variant", archived); archivedLabel.className = "check";
  const remove = element("button", "Remove variant", "secondary small"); remove.type = "button";
  remove.addEventListener("click", () => { row.remove(); collectorState.catalogDirty = true; });
  row.append(labeled("Variant name", name), labeled("Variant description", description), archivedLabel, remove); $("variantRows").append(row);
}
async function editResource(kind, record = null, override = null) {
  collectorState[kind] = record; collectorState[kind + "Dirty"] = Boolean(override);
  const data = override || record?.data;
  if (kind === "garage") {
    const form = $("garageForm"); form.reset();
    form.elements.garageName.value = data?.name || ""; form.elements.capacity.value = data?.capacity || 1;
    form.elements.location.value = data?.location || ""; form.elements.garageNotes.value = data?.notes || ""; form.elements.garageArchived.checked = Boolean(data?.archived);
  } else {
    const form = $("catalogForm"); form.reset();
    form.elements.catalogName.value = data?.name || ""; form.elements.manufacturer.value = data?.manufacturer || "";
    form.elements.catalogTags.value = data?.tags.join(", ") || ""; form.elements.catalogNotes.value = data?.notes || ""; form.elements.catalogArchived.checked = Boolean(data?.archived);
    $("variantRows").replaceChildren(); (data?.variants || []).forEach(v => variantRow(v));
  }
  $(kind + "FormTitle").textContent = record ? "Edit " + kind + " · revision " + record.revision : "New " + kind;
  $(kind + "History").replaceChildren();
  if (record) {
    const details = element("details"); details.append(element("summary", "Source and revision history"));
    const older = element("button", "Load older " + kind + " revisions", "secondary small"); older.type = "button";
    let cursor = null;
    async function load() {
      const events = await api("/api/history/" + record.id + "?kind=" + kind + (cursor === null ? "" : "&before=" + cursor));
      if (collectorState[kind]?.id !== record.id) return;
      if (!events.length) { older.hidden = true; return; }
      cursor = events.at(-1).sequence;
      for (const event of events) {
        const item = element("details"); item.append(element("summary", event.action + " · revision " + event.after.revision), element("pre", JSON.stringify({context: event.context, data: event.after.data}, null, 2)));
        const loadVersion = element("button", "Load this version into " + kind + " form", "secondary small"); loadVersion.type = "button";
        run(loadVersion, async () => { if (confirmResourceDiscard(kind)) await editResource(kind, collectorState[kind], event.after.data); }); item.append(loadVersion); details.insertBefore(item, older);
      }
    }
    run(older, load); details.append(older); $(kind + "History").append(details); await load();

  }
}
async function saveResource(kind) {
  let data;
  if (kind === "garage") {
    const f = $("garageForm").elements; data = {name: f.garageName.value, capacity: Number(f.capacity.value), location: f.location.value, notes: f.garageNotes.value, archived: f.garageArchived.checked};
  } else {
    const f = $("catalogForm").elements; data = {name: f.catalogName.value, manufacturer: f.manufacturer.value, notes: f.catalogNotes.value, archived: f.catalogArchived.checked,
      tags: f.catalogTags.value.split(",").map(t=>t.trim()).filter(Boolean), variants: [...$("variantRows").children].map(row => ({id: row.dataset.id, name: row.querySelector('[data-role="name"]').value,
        description: row.querySelector('[data-role="description"]').value, archived: row.querySelector('[data-role="archived"]').checked}))};
  }
  const previous = collectorState[kind];
  const record = await api("/api/resources", {kind, data, ...(previous ? {id: previous.id, expected_revision: previous.revision} : {})});
  collectorState[kind + "Dirty"] = false; await reload(); await editResource(kind, record); message("Saved " + kind + " locally · revision " + record.revision);
}
function initCollector() {
  for (const kind of ["garage", "catalog"]) {
    const form = $(kind + "Form");
    form.addEventListener("input", () => { collectorState[kind + "Dirty"] = true; });
    form.addEventListener("submit", async event => { event.preventDefault(); const button = form.querySelector('[type="submit"]'); button.disabled = true; try { await saveResource(kind); } catch (error) { report(error); } finally { button.disabled = false; } });
    run($(kind === "garage" ? "newGarage" : "newCatalog"), async () => { if (confirmResourceDiscard(kind)) await editResource(kind); });
    $(kind + "Search").addEventListener("input", () => renderResourceCards(kind));
  }
  run($("addVariant"), () => { variantRow(); collectorState.catalogDirty = true; });
  $("vehicleCatalog").addEventListener("change", () => fillVariants(""));
  $("vehicleGarage").addEventListener("change", () => { $("vehicleSlot").value = ""; });
  run($("useModelLabel"), () => { const model = catalog.find(r => r.id === $("vehicleCatalog").value); if (!model) throw new Error("Choose a catalog model first."); form.elements.model.value = model.data.name; markDirty(); });
  run($("clearAllocation"), () => { $("vehicleGarage").value = ""; $("vehicleSlot").value = ""; markDirty(); });
  run($("nextFreeSlot"), () => { const garage = collectionDashboard?.garages.find(g => g.id === $("vehicleGarage").value); if (!garage) throw new Error("Choose a garage first."); if (garage.archived) throw new Error("This garage is archived; new allocations are disabled."); if (garage.next_free_slot === null) throw new Error("This garage is full."); $("vehicleSlot").value = garage.next_free_slot; markDirty(); });
  run($("reviewChanges"), async () => { if (!selected) throw new Error("Save a new vehicle before reviewing later changes."); displayChangeReview(await api("/api/change-preview", {id: selected.id, data: formData(), expected_revision: selected.revision})); });
  run($("applyChange"), async () => {
    const plan = collectorState.change; if (!plan) throw new Error("Review a change first.");
    const body = Object.fromEntries(["id", "data", "expected_revision", "action", "source_sequence", "token"].map(key => [key, plan[key]]));
    const result = await api("/api/change-apply", body); markDirty(false); await reload(); await openEditor(result.vehicle);
    message("Reviewed change saved · revision " + result.vehicle.revision + (result.backup_path ? "\nRecovery backup: " + result.backup_path : ""));
  });
  run($("cancelChange"), () => closeChangeReview());
  for (const side of ["Left", "Right"]) $("compare" + side).addEventListener("change", () => comparisonPresets(side));
  run($("compare"), async () => {
    const selection = side => ({vehicle_id: $("compare" + side).value, loadout_id: $("compare" + side + "Preset").value || null});
    const result = await api("/api/compare", {left: selection("Left"), right: selection("Right")});
    renderDiff($("comparison"), result.diff, result.left.name + " · " + result.left.configuration, result.right.name + " · " + result.right.configuration);
  });
  run($("checkImport"), async () => { if (!importPlan) throw new Error("Preview an import first."); const result = await api("/api/import-check", {document: importDocument, token: importPlan.token, decisions: importPlan.decisions}); message("Choices are valid: " + result.changes + " changes, " + result.skipped + " skipped. Apply to commit."); });
  $("adapterInput").addEventListener("input", () => { collectorState.observations = null; $("adapterReview").hidden = true; $("adapterDecisions").replaceChildren(); });
  run($("adapterPreview"), async () => {
    const source = $("adapterInput").value, plan = await api("/api/adapter-preview", source, true);
    collectorState.observationSource = JSON.parse(source); collectorState.observations = plan;
    $("adapterOutput").textContent = JSON.stringify(plan, null, 2); $("adapterDecisions").replaceChildren();
    for (const row of plan.rows) { const select = element("select"); for (const choice of row.allowed) { const option = element("option", choice.replaceAll("_", " ")); option.value = choice; select.append(option); }
      select.value = plan.decisions[row.decision_key]; select.addEventListener("change", () => { plan.decisions[row.decision_key] = select.value; }); $("adapterDecisions").append(labeled(row.observed.name + " · " + row.review_status, select)); }
    $("adapterReview").hidden = false;
  });
  run($("adapterReview"), async () => { const plan = collectorState.observations; if (!plan) throw new Error("Compare observations first.");
    const result = await api("/api/adapter-review", {snapshot: collectorState.observationSource, token: plan.token, decisions: plan.decisions}); downloadJSON(result, "garage-read-only-review.json"); message("Downloaded read-only review. No ledger or game state was changed."); });
}
