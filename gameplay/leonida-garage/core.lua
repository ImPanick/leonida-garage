-- Original collector state machine. Native changes require a fresh, journaled review.
local json, schema = require("codec"), require("schema")
local M = {}
local PRIMARY, BACKUP, QUARANTINE = "garage-ledger.json", "garage-backup.json", "garage-quarantine-"
local function need(ok, message) if not ok then error(message, 0) end end
local function equal(a, b) return json.encode(a) == json.encode(b) end
local function same_context(a, b)
  return a.entity == b.entity and a.ped == b.ped and a.session == b.session and a.model == b.model
    and a.authorization_authority == b.authorization_authority and a.authorization_generation == b.authorization_generation
end
local function diff(before, after)
  local left, right, remove, add = {}, {}, {}, {}
  for _, p in ipairs(before) do left[p] = true end
  for _, p in ipairs(after) do right[p] = true end
  for _, p in ipairs(before) do if not right[p] then remove[#remove + 1] = p end end
  for _, p in ipairs(after) do if not left[p] then add[#add + 1] = p end end
  return remove, add
end
function M.new(host)
  local app = {host = host, authorized = false, binding = false, review = false, undo = false, recovery = false, import_review = false, backup_review = false}
  local function fresh_id(excluded)
    local used = {}
    if excluded then used[excluded] = true end
    if app.ledger then
      used[app.ledger.profile_id] = true
      for _, row in ipairs(app.ledger.records) do
        used[row.id] = true
        for _, preset in ipairs(row.presets) do used[preset.id] = true end
      end
      for _, r in ipairs(app.ledger.receipts) do used[r.operation.id] = true end
      if app.ledger.pending ~= false then used[app.ledger.pending.id] = true end
      for _, p in ipairs(app.ledger.profiles or {}) do
        for _, point in ipairs(p.checkpoints) do used[point.id] = true end
        if p.last_operation ~= false then used[p.last_operation.id] = true end
      end
    end
    for _ = 1, 16 do local id = schema.uuid(host.id()); if not used[id] then return id end end
    error("Could not allocate a distinct local UUID", 0)
  end
  local function write_verified(name, raw)
    host.write(name, raw)
    need(host.read(name) == raw, "Storage readback failed; no success is assumed")
  end
  local ok, initial = pcall(function()
    host.ready()
    local raw = host.read(PRIMARY)
    if raw == nil then
      need(host.read(BACKUP) == nil, "Ledger missing but backup exists; review recovery first")
      local ledger = {format = "leonida-garage-sidecar", version = 2, profile_id = schema.uuid(host.id()), generation = 0, records = {}, pending = false, receipts = {}, profiles = {}}
      schema.ledger(ledger); raw = json.encode(ledger); write_verified(PRIMARY, raw)
      return ledger
    end
    return schema.ledger(json.decode(raw))
  end)
  if ok then app.ledger = initial
  else app.fault = tostring(initial) end
  function app.invalidate()
    app.binding, app.review, app.undo, app.recovery = false, false, false, false
    app.backup_review = false
    app.adopt_review, app.upgrade_review = false, false
  end
  -- User consent only; host.context/mutate independently require host authority.
  function app.authorize(on)
    app.authorized = on == true
    app.invalidate()
  end
  local function available(allow_pending, allow_legacy)
    need(not app.fault and app.ledger, "Ledger is locked: " .. tostring(app.fault or "unavailable"))
    need(allow_legacy or app.ledger.version == 2, "Review and upgrade the v1 sidecar before making changes")
    need(allow_pending or app.ledger.pending == false, "Pending outcome requires explicit recovery review")
  end
  local function context()
    need(app.authorized, "Enable authorized offline use for this session first")
    local ok_context, current = pcall(host.context)
    if not ok_context then app.invalidate(); error(current, 0) end
    return current
  end
  local function store(next)
    schema.ledger(next)
    local before = app.ledger and json.encode(app.ledger)
    local ok_write, err = pcall(function()
      if before then
        need(host.read(PRIMARY) == before, "Ledger changed externally; reload and inspect it")
        write_verified(BACKUP, before)
      end
      write_verified(PRIMARY, json.encode(next))
    end)
    if not ok_write then
      app.fault = tostring(err); app.invalidate()
      error("Storage is locked: " .. tostring(err), 0)
    end
    app.ledger = next
    app.review, app.import_review, app.recovery, app.backup_review, app.adopt_review, app.upgrade_review = false, false, false, false, false, false
  end
  local function changed()
    available()
    local next = json.copy(app.ledger)
    next.generation = schema.integer(next.generation + 1, 1, 2147483646)
    return next
  end
  local function find(id, ledger)
    for _, row in ipairs((ledger or app.ledger).records) do if row.id == id then return row end end
    error("Record no longer exists", 0)
  end
  local function profile(id, ledger)
    for _, p in ipairs((ledger or app.ledger).profiles) do if p.record_id == id then return p end end
    error("Vehicle restore profile is missing", 0)
  end
  local function point(parts, name, kind, excluded)
    return {id = fresh_id(excluded), name = name, created_at = host.now(), parts = json.copy(parts), kind = kind}
  end
  local function add_point(p, value)
    p.checkpoints[#p.checkpoints + 1] = value
    -- Keep the first captured/imported baseline pinned, plus seven recent states.
    while #p.checkpoints > schema.CHECKPOINTS do table.remove(p.checkpoints, 2) end
  end
  local function make_profile(row, kind)
    local value = {record_id = row.id, model = row.model, expected_parts = json.copy(row.parts),
      checkpoints = {point(row.parts, kind == "import" and "Imported definition" or kind == "legacy" and "Original v1 definition" or "Original captured setup", kind, row.id)},
      last_operation = false, preferred_preset_id = false}
    if kind == "import" or kind == "legacy" then value.expected_parts = false end
    return value
  end
  local function update(id, fn)
    local next = changed(); local row = find(id, next)
    fn(row)
    row.revision = row.revision + 1; row.updated_at = host.now()
    store(next); return json.copy(row)
  end
  function app.capture(name)
    available(); schema.text(name, 40)
    need(#app.ledger.records < schema.RECORDS, "Record capacity reached")
    local current, next = context(), changed()
    local row = {id = fresh_id(), origin_profile_id = next.profile_id, revision = 1, name = name, notes = "", model = current.model,
      state = "observed", favorite = false, captured_at = host.now(), updated_at = host.now(), parts = current.parts, presets = {}}
    next.records[#next.records + 1] = row
    next.profiles[#next.profiles + 1] = make_profile(row, "captured")
    store(next); app.invalidate()
    return json.copy(row)
  end
  function app.record(id) available(true, true); return json.copy(find(id)) end
  function app.profile(id) available(true); return json.copy(profile(id)) end
  function app.edit(id, field, value)
    need(field == "name" or field == "notes" or field == "state" or field == "favorite", "Unsupported record edit")
    return update(id, function(row) row[field] = value end)
  end
  function app.bind(id)
    available(); local row, current = find(id), context()
    need(row.model == current.model, "Selected record and current car have different models")
    app.invalidate()
    app.binding = {record_id = id, context = current}
    return current.model
  end
  local function bound(id)
    available()
    need(app.binding and app.binding.record_id == id, "Explicitly bind this record to the current car first")
    local current = context()
    need(same_context(current, app.binding.context), "Vehicle/player/session changed; bind again")
    need(find(id).model == current.model, "Model changed")
    return current
  end
  local function expected(id, current)
    local p = profile(id)
    need(p.expected_parts ~= false, "Definition has no verified current state; save a reviewed current-car restore point before applying")
    need(equal(p.expected_parts, current.parts), "Current car differs from Garage's last verified state; review current changes and save a restore point first")
  end
  function app.assess(id)
    local current, p = bound(id), profile(id)
    local remove, add = diff(p.expected_parts == false and {} or p.expected_parts, current.parts)
    return {status = p.expected_parts == false and "unverified" or equal(p.expected_parts, current.parts) and "matched" or "conflict",
      missing = remove, extra = add, current_parts = current.parts}
  end
  function app.prefer(id, preset_id)
    available(); local row = find(id)
    local found = preset_id == false
    for _, preset in ipairs(row.presets) do if preset.id == preset_id then found = true end end
    need(found, "Preferred loadout no longer exists")
    local next = changed(); profile(id, next).preferred_preset_id = preset_id; store(next)
  end
  function app.preview_adopt(id, name)
    app.review, app.adopt_review = false, false
    schema.text(name, 40)
    local current = bound(id)
    app.adopt_review = {record_id = id, name = name, context = current, generation = app.ledger.generation, tick = host.tick()}
    return app.assess(id)
  end
  function app.capture_preset(id, name)
    schema.text(name, 40)
    local current = bound(id)
    return update(id, function(row)
      need(#row.presets < schema.PRESETS, "Preset capacity reached")
      for _, preset in ipairs(row.presets) do need(preset.name:lower() ~= name:lower(), "Preset name already exists") end
      row.presets[#row.presets + 1] = {id = fresh_id(), name = name, notes = "", captured_at = host.now(), parts = current.parts}
    end)
  end
  local function review(id, preset_id, desired, kind)
    app.review, app.adopt_review = false, false
    need(find(id).state == "owned", "Set the manual collection state to owned before applying parts")
    local current = bound(id)
    expected(id, current)
    local remove, add = diff(current.parts, desired)
    need(#remove + #add > 0, "The current parts already match")
    need(#remove + #add <= schema.CHANGES, "Review exceeds 64 part actions; use a closer setup or change fewer parts")
    app.review = {id = fresh_id(), record_id = id, preset_id = preset_id, desired = json.copy(desired), original = current.parts,
      context = current, generation = app.ledger.generation, tick = host.tick(), kind = kind, remove = remove, add = add}
    return {remove = json.copy(remove), add = json.copy(add), expires_ms = 15000}
  end
  function app.preview(id, preset_id)
    available(); local row = find(id)
    for _, preset in ipairs(row.presets) do if preset.id == preset_id then return review(id, preset_id, preset.parts, "apply") end end
    error("Preset no longer exists", 0)
  end
  function app.preview_undo()
    available(); need(app.binding, "Bind the intended current car before reviewing undo")
    local last = profile(app.binding.record_id).last_operation
    need(last ~= false, "No verified persisted change is available to undo")
    local current = bound(last.record_id)
    need(equal(current.parts, last.desired), "Car changed after apply; undo is blocked")
    return review(last.record_id, last.preset_id, last.original, "undo")
  end
  function app.preview_restore(id, point_id)
    available()
    for _, saved in ipairs(profile(id).checkpoints) do
      if saved.id == point_id then return review(id, point_id, saved.parts, "restore") end
    end
    error("Restore point no longer exists", 0)
  end
  local function recent(r)
    local tick = host.tick()
    need(tick >= r.tick and tick - r.tick <= 15000, "Review expired; preview again")
    need(r.generation == app.ledger.generation, "Ledger changed; preview again")
  end
  function app.confirm_adopt()
    available(); local r = app.adopt_review
    need(r, "Review a current-car restore point first"); app.adopt_review = false
    recent(r); local current = bound(r.record_id)
    need(same_context(current, r.context) and equal(current.parts, r.context.parts), "Car changed during restore-point review")
    local next = changed(); local p = profile(r.record_id, next)
    add_point(p, point(current.parts, r.name, "adopted"))
    p.expected_parts, p.last_operation = json.copy(current.parts), false
    store(next); app.undo = false
    return "Saved current restore point; car parts unchanged"
  end
  local function with_receipt(ledger, op, status)
    local next = json.copy(ledger)
    next.generation = next.generation + 1; next.pending = false
    next.receipts[#next.receipts + 1] = {operation = op, status = status, at = host.now()}
    while #next.receipts > schema.RECEIPTS do table.remove(next.receipts, 1) end
    local p = profile(op.record_id, next)
    p.expected_parts = json.copy((status == "applied" or status == "reconciled_target") and op.desired or op.original)
    if status == "applied" then
      if op.kind == "undo" then p.last_operation = false else p.last_operation = json.copy(op) end
      if op.kind == "apply" then p.preferred_preset_id = op.preset_id end
    elseif status ~= "rolled_back" then p.last_operation = false end
    return schema.ledger(next)
  end
  local function finish(op, status)
    store(with_receipt(app.ledger, op, status))
  end
  -- A failed step can roll back only when the exact pre-step set still exists.
  -- Any unknown context or unexpected replacement keeps the durable pending lock.
  local function execute(anchor, start, target)
    local expected, remove, add = json.copy(start), diff(start, target)
    local function check()
      local current = context()
      need(same_context(current, anchor), "Context changed during operation")
      need(equal(current.parts, expected), "Parts changed unexpectedly; outcome is uncertain")
      return current
    end
    local steps = {}
    for _, part in ipairs(remove) do steps[#steps + 1] = {"remove", part} end
    for _, part in ipairs(add) do steps[#steps + 1] = {"add", part} end
    for _, step in ipairs(steps) do
      local before_ok, current = pcall(check)
      if not before_ok then return false, false, expected, tostring(current) end
      local did_call, result = pcall(host.mutate, step[1], current.entity, step[2], current)
      local observed_ok, observed = pcall(context)
      if not observed_ok or not same_context(observed, anchor) then return false, false, expected, "Context became unknown after part action" end
      if not did_call or result ~= true then
        local unchanged = equal(observed.parts, expected)
        return false, unchanged, expected, "Part action failed; " .. (unchanged and "no side effect observed" or "unexpected side effect")
      end
      local desired = json.copy(expected)
      if step[1] == "remove" then
        for i, part in ipairs(desired) do if part == step[2] then table.remove(desired, i); break end end
      else desired[#desired + 1] = step[2]; table.sort(desired) end
      if not equal(observed.parts, desired) then return false, false, expected, "Unexpected part replacement; outcome is uncertain" end
      expected = desired
    end
    local verified, err = pcall(check)
    return verified and equal(expected, target), false, expected, verified and "verified" or tostring(err)
  end
  function app.confirm()
    available(); local r = app.review
    need(r, "Preview a change first"); app.review = false
    recent(r)
    local current = bound(r.record_id)
    expected(r.record_id, current)
    need(same_context(current, r.context) and equal(current.parts, r.original), "Car changed since preview")
    local op = {id = r.id, record_id = r.record_id, preset_id = r.preset_id, model = current.model,
      original = r.original, desired = r.desired, created_at = host.now(), kind = r.kind}
    local next = changed(); next.pending = op
    add_point(profile(op.record_id, next), point(op.original, "Before " .. op.kind, "before_" .. op.kind, op.id))
    -- Final outcomes differ in expected parts and retained undo evidence. Every
    -- possible receipt/profile must fit before the first native action.
    for _, status in ipairs({"applied", "rolled_back", "reconciled_original", "reconciled_target"}) do with_receipt(next, op, status) end
    app.undo = false
    store(next) -- exact durable journal readback precedes every native mutation
    local success, predictable, reached, reason = execute(current, op.original, op.desired)
    if success then
      finish(op, "applied")
      return "applied"
    end
    if predictable then
      local rolled_back = execute(current, reached, op.original)
      if rolled_back then finish(op, "rolled_back"); return "rolled_back" end
    end
    app.invalidate()
    error("Operation is pending recovery: " .. tostring(reason), 0)
  end
  function app.preview_recovery()
    available(true); need(app.ledger.pending ~= false, "No pending operation")
    local op, current = app.ledger.pending, context()
    need(current.model == op.model, "Recovery car model differs")
    local status
    if equal(current.parts, op.original) then status = "reconciled_original"
    elseif equal(current.parts, op.desired) then status = "reconciled_target" end
    need(status, "Current parts match neither recorded outcome; keep the journal and inspect manually")
    app.recovery = {status = status, context = current, generation = app.ledger.generation, tick = host.tick()}
    return status
  end
  function app.confirm_recovery()
    available(true); local r = app.recovery
    need(r and app.ledger.pending ~= false, "Review the pending outcome first")
    app.recovery = false; recent(r)
    local current = context()
    need(same_context(current, r.context) and equal(current.parts, r.context.parts), "Car changed during recovery review")
    finish(app.ledger.pending, r.status); app.invalidate()
    return r.status
  end
  function app.preview_backup()
    local backup = host.read(BACKUP)
    need(backup ~= nil, "No backup found")
    local ledger = schema.ledger(json.decode(backup))
    app.backup_review = {backup = backup, primary = host.read(PRIMARY)}
    return {generation = ledger.generation, records = #ledger.records, pending = ledger.pending ~= false}
  end
  function app.preview_upgrade()
    available(true, true); need(app.ledger.version == 1, "Sidecar is already current")
    local raw = host.read(PRIMARY)
    local old = schema.ledger(json.decode(raw))
    need(old.version == 1 and equal(old, app.ledger), "Sidecar changed; reload before upgrading")
    local next = json.copy(old)
    next.version, next.generation, next.profiles = 2, next.generation + 1, {}
    for _, row in ipairs(next.records) do next.profiles[#next.profiles + 1] = make_profile(row, "legacy") end
    for _, receipt in ipairs(next.receipts) do
      local op = receipt.operation
      local p
      for _, candidate in ipairs(next.profiles) do if candidate.record_id == op.record_id and candidate.model == op.model then p = candidate end end
      if p then
        p.expected_parts = json.copy((receipt.status == "applied" or receipt.status == "reconciled_target") and op.desired or op.original)
        if receipt.status == "applied" then
          add_point(p, point(op.original, "Before legacy " .. op.kind, "before_" .. op.kind, op.id))
          if op.kind == "undo" then p.last_operation = false else p.last_operation = json.copy(op) end
        elseif receipt.status ~= "rolled_back" then p.last_operation = false end
        if p.last_operation ~= false and not equal(p.last_operation.desired, p.expected_parts) then p.last_operation = false end
      end
    end
    if next.pending ~= false then
      local p = profile(next.pending.record_id, next)
      need(p.model == next.pending.model, "Pending operation model mismatch")
      p.expected_parts = json.copy(next.pending.original)
      if p.last_operation ~= false and not equal(p.last_operation.desired, p.expected_parts) then p.last_operation = false end
    end
    schema.ledger(next)
    app.upgrade_review = {raw = raw, next = next}
    return {records = #next.records, pending = next.pending ~= false, version = 2}
  end
  function app.confirm_upgrade()
    available(true, true); local r = app.upgrade_review; app.upgrade_review = false
    need(r and app.ledger.version == 1, "Preview the v1 upgrade first")
    need(host.read(PRIMARY) == r.raw, "Sidecar changed since upgrade preview")
    schema.ledger(r.next)
    local retained = "garage-preupgrade-" .. fresh_id() .. ".json"
    app.authorized = false; app.invalidate()
    local saved, err = pcall(function()
      need(host.read(retained) == nil, "Pre-upgrade copy already exists")
      write_verified(retained, r.raw)
      write_verified(BACKUP, r.raw)
      write_verified(PRIMARY, json.encode(r.next))
    end)
    if not saved then app.fault = tostring(err); error("Upgrade storage locked: " .. tostring(err), 0) end
    app.ledger = r.next
    return "Upgraded sidecar; original retained in " .. retained
  end
  function app.restore_backup()
    -- This is an explicit file recovery only. It never calls a game function.
    local r = app.backup_review; app.backup_review = false
    need(r, "Preview the backup first")
    local backup = host.read(BACKUP)
    need(backup == r.backup and host.read(PRIMARY) == r.primary, "Backup or ledger changed; review recovery again")
    local ledger = schema.ledger(json.decode(backup))
    local damaged = host.read(PRIMARY)
    local quarantine = QUARANTINE .. fresh_id() .. ".json"
    app.authorized = false; app.invalidate()
    local wrote, err = pcall(function()
      if damaged then
        need(host.read(quarantine) == nil, "Quarantine filename collision; original file retained")
        write_verified(quarantine, damaged)
      end
      write_verified(PRIMARY, backup)
    end)
    if not wrote then app.fault = tostring(err); error("Recovery storage locked: " .. tostring(err), 0) end
    app.ledger, app.fault = ledger, nil
    app.authorized = false; app.invalidate(); app.import_review = false
    return damaged and "Backup restored; prior ledger retained in " .. quarantine or "Backup restored into the missing ledger path"
  end
  function app.export()
    available(true, true)
    return json.encode(schema.exchange({format = "leonida-garage-gameplay", version = 1, profile_id = app.ledger.profile_id,
      exported_at = host.now(), records = json.copy(app.ledger.records)}))
  end
  function app.import_preview(raw)
    available()
    local incoming = schema.exchange(json.decode(raw))
    local items, decisions, local_ids = {}, {}, {}
    for _, row in ipairs(app.ledger.records) do local_ids[row.id] = row end
    for _, row in ipairs(incoming.records) do
      local existing, status, changes = local_ids[row.id], "new", {}
      if existing then
        status = equal(existing, row) and "identical" or "conflict"
        for key, value in pairs(row) do if not equal(value, existing[key]) then changes[#changes + 1] = key end end
        table.sort(changes)
      else
        for _, old in ipairs(app.ledger.records) do
          if old.model == row.model and old.name:lower() == row.name:lower() and equal(old.parts, row.parts) then status = "possible_duplicate" end
        end
      end
      items[#items + 1] = {id = row.id, name = row.name, status = status, changed_fields = changes}
      decisions[row.id] = status == "new" and "add" or "keep"
    end
    app.import_review = {raw = raw, incoming = incoming, generation = app.ledger.generation, items = items, decisions = decisions}
    return {items = json.copy(items), decisions = json.copy(decisions)}
  end
  function app.import_decision(id, choice)
    local r = app.import_review; need(r, "Preview import first")
    for _, item in ipairs(r.items) do
      if item.id == id then
        local allowed = item.status == "conflict" and "replace" or "add"
        need(choice == "keep" or (item.status ~= "identical" and choice == allowed), "Unsupported import decision")
        r.decisions[id] = choice; return
      end
    end
    error("Unknown import row", 0)
  end
  function app.import_confirm(raw)
    available(); local r = app.import_review
    need(r and r.raw == raw and r.generation == app.ledger.generation, "Import file or ledger changed; preview again")
    app.import_review = false
    local next, local_ids, count = changed(), {}, 0
    for i, row in ipairs(next.records) do local_ids[row.id] = i end
    for _, row in ipairs(r.incoming.records) do
      local decision = r.decisions[row.id]
      if decision ~= "keep" then
        local imported = json.copy(row); local i = local_ids[row.id]
        if i then
          need(decision == "replace", "Conflict requires explicit replacement")
          need(imported.model == next.records[i].model, "A different model needs a distinct vehicle UUID")
          imported.revision = math.max(next.records[i].revision, imported.revision) + 1
          imported.updated_at = host.now(); next.records[i] = imported
          local p = profile(row.id, next)
          p.expected_parts, p.last_operation, p.preferred_preset_id = false, false, false
        else
          need(decision == "add", "New record requires add"); next.records[#next.records + 1] = imported
          next.profiles[#next.profiles + 1] = make_profile(imported, "import")
        end
        count = count + 1
      end
    end
    if count > 0 then store(next); app.invalidate() end
    return count
  end
  M.diff = diff
  return app
end
M.PRIMARY, M.BACKUP, M.QUARANTINE = PRIMARY, BACKUP, QUARANTINE
return M
