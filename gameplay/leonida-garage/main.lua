-- Leonida Garage 0.4.1. Original MIT code, ImPanick.
if type(vh) ~= "table" or type(vh.page) ~= "function" or type(vh.read_file) ~= "function" then
  error("Leonida Garage needs ViceHook 0.16.0 with ViceMenu pages", 0)
end
-- SDK require can fall back to scripts/lib. Refuse an incomplete own-folder install
-- before any require, so a missing module never resolves to an unrelated shared mod.
for _, name in ipairs({"core.lua", "schema.lua", "codec.lua", "vicehook.lua"}) do
  local source = vh.read_file(name)
  if type(source) ~= "string" or #source == 0 then error("Garage install incomplete: " .. name, 0) end
end
local core, boundary = require("core"), require("vicehook")
local app = core.new(boundary.new(vh))
local main = vh.page("Leonida Garage") -- first page is linked under ViceMenu > Lua mods
local records, detail, presets = vh.page("Collection"), vh.page("Vehicle"), vh.page("Loadouts")
local review_page, import_page = vh.page("Part change review"), vh.page("Import review")
local restore_page = vh.page("Vehicle restore points")
local selected, refresh
local function notify(message) if type(vh.notify) == "function" then vh.notify("Garage: " .. message) end end
local function run(fn)
  return function(...)
    local ok, message = pcall(fn, ...)
    if not ok then notify(tostring(message)) elseif type(message) == "string" then notify(message) end
    refresh()
  end
end
local function action(page, label, fn) page:action(label, run(fn)) end
local function ask(label, initial, fn)
  vh.ask_text(label, initial, run(function(text)
    if text ~= "" then return fn(text) end
  end))
end
local function export_definitions()
  local raw = app.export()
  vh.write_file("garage-export.json", raw)
  if vh.read_file("garage-export.json") ~= raw then error("Export readback failed", 0) end
  return "Wrote garage-export.json in this mod folder"
end
local function show_preview(result)
  review_page:clear()
  review_page:info("Confirm within 15 seconds while the car is unchanged.")
  review_page:info("Remove " .. #result.remove .. "; add " .. #result.add)
  for _, part in ipairs(result.remove) do review_page:info("Remove " .. part) end
  for _, part in ipairs(result.add) do review_page:info("Add " .. part) end
  action(review_page, "Confirm part change", function() return app.confirm() end)
  review_page:open()
end
refresh = function()
  main:clear(); records:clear(); detail:clear(); presets:clear(); restore_page:clear()
  main:info("Experimental 0.4.1 | ViceHook 0.16.0 + ViceMenu")
  main:info(app.host.runtime_status().reason)
  main:info("The request toggle is consent only. Notebook/import/export and sidecar rollback stay available.")
  main:toggle("Authorized offline use this session", app.authorized, run(function(on) app.authorize(on) end))
  if app.fault then main:info("Storage/API locked: " .. app.fault)
  elseif app.ledger.version == 1 then
    main:info("Version 1 sidecar requires a reviewed upgrade; original will be retained.")
    action(main, "Export collection file", export_definitions)
    action(main, "Review sidecar upgrade", function()
      local result = app.preview_upgrade()
      review_page:clear(); review_page:info("Upgrade " .. result.records .. " vehicles to per-vehicle restore profiles. Pending: " .. tostring(result.pending))
      review_page:info("Retain a distinct original copy. This changes sidecar data only.")
      action(review_page, "Confirm sidecar upgrade", function() return app.confirm_upgrade() end)
      review_page:open()
    end)
  else
    main:info(#app.ledger.records .. "/128 records | sidecar only")
    if app.ledger.pending ~= false then main:info("Pending operation: inspect recovery before more changes") end
    action(main, "Capture current car", function()
      ask("Record name", "My car", function(name) selected = app.capture(name).id; detail:open(); return "Captured; state is observed" end)
    end)
    main:link("Collection", records)
    action(main, "Export collection file", export_definitions)
    action(main, "Preview import file", function()
      local raw = vh.read_file("garage-import.json")
      if raw == nil then error("Place garage-import.json in this mod folder first", 0) end
      local preview = app.import_preview(raw)
      import_page:clear(); import_page:info("Definitions only. Absent rows stay unchanged.")
      for _, item in ipairs(preview.items) do
        local row = item
        import_page:info(row.name .. " | " .. row.status)
        if #row.changed_fields > 0 then import_page:info("Changed: " .. table.concat(row.changed_fields, ", ")) end
        if row.status ~= "identical" then
          local choices = row.status == "conflict" and {"Keep local", "Replace with incoming"} or {"Skip", "Add distinct record"}
          local index = preview.decisions[row.id] == "add" and 2 or 1
          import_page:choice("Decision: " .. row.name, choices, index, run(function(i)
            app.import_decision(row.id, i == 1 and "keep" or (row.status == "conflict" and "replace" or "add"))
          end))
        end
      end
      action(import_page, "Confirm reviewed import", function()
        local count = app.import_confirm(vh.read_file("garage-import.json"))
        return "Imported " .. count .. " definitions; current car unchanged"
      end)
      import_page:open()
    end)
    action(main, "Review pending outcome", function()
      local status = app.preview_recovery()
      review_page:clear()
      review_page:info("This car matches " .. status .. ". Identity is your manual selection.")
      review_page:info("Acknowledgement records the comparison; no car parts are changed.")
      action(review_page, "Acknowledge reviewed outcome", function() return app.confirm_recovery() end)
      review_page:open()
    end)
    for _, row in ipairs(app.ledger.records) do
      local id = row.id
      action(records, (row.favorite and "* " or "") .. row.name .. " [" .. row.state .. "] " .. row.id:sub(-8), function()
        selected = id; detail:open()
      end)
    end
    if selected then
      local record_id = selected
      local row = app.record(selected)
      local profile = app.profile(record_id)
      detail:title(row.name); detail:info("Model " .. row.model)
      detail:info("Local record " .. row.id .. " | choose the intended physical car yourself")
      detail:info("Manual " .. row.state .. " | " .. #row.parts .. " captured parts")
      detail:info(row.notes ~= "" and row.notes or "No note")
      detail:info(app.binding and app.binding.record_id == selected and "Bound to this session car" or "No current-car binding")
      action(detail, "Bind to current car", function() app.bind(record_id); return "Bound by your selection; ownership is a manual claim" end)
      action(detail, "Rename record", function() ask("Record name", row.name, function(name) app.edit(record_id, "name", name) end) end)
      action(detail, "Set short note", function() ask("Note", "", function(note) app.edit(record_id, "notes", note) end) end)
      action(detail, "Clear note", function() app.edit(record_id, "notes", "") end)
      detail:toggle("Favorite", row.favorite, run(function(on) app.edit(record_id, "favorite", on) end))
      local states, index = {"observed", "owned", "desired"}, 1
      for i, state in ipairs(states) do if row.state == state then index = i end end
      detail:choice("Manual collection state", states, index, run(function(i) app.edit(record_id, "state", states[i]) end))
      action(detail, "Capture named loadout", function() ask("Loadout name", "My setup", function(name) app.capture_preset(record_id, name); return "Saved current full part set" end) end)
      detail:link("Loadouts", presets)
      detail:link("Restore points", restore_page)
      action(detail, "Review current-car changes", function()
        local result = app.assess(record_id)
        review_page:clear(); review_page:info("State: " .. result.status .. ". These observations do not change the car.")
        for _, part in ipairs(result.missing) do review_page:info("Missing from expected: " .. part) end
        for _, part in ipairs(result.extra) do review_page:info("Current addition: " .. part) end
        review_page:open()
      end)
      action(detail, "Save current restore point", function()
        ask("Restore point name", "Current setup", function(name)
          local result = app.preview_adopt(record_id, name)
          review_page:clear(); review_page:info("Current state: " .. result.status .. "; " .. #result.current_parts .. " parts.")
          review_page:info("Keep a new restore point and accept this car's current state. No parts are changed. Original baseline stays pinned.")
          action(review_page, "Confirm current restore point", function() return app.confirm_adopt() end)
          review_page:open()
        end)
      end)
      action(detail, "Preview undo last change", function() show_preview(app.preview_undo()) end)
      local choices, preferred_index, preferred_ids = {"None"}, 1, {false}
      for i, preset in ipairs(row.presets) do
        choices[#choices + 1], preferred_ids[#preferred_ids + 1] = preset.name, preset.id
        if preset.id == profile.preferred_preset_id then preferred_index = i + 1 end
      end
      detail:choice("Preferred loadout", choices, preferred_index, run(function(i) app.prefer(record_id, preferred_ids[i]) end))
      if profile.preferred_preset_id ~= false then
        action(detail, "Preview preferred loadout", function() show_preview(app.preview(record_id, profile.preferred_preset_id)) end)
      end
      restore_page:info("First baseline is pinned; up to seven later points retained. Every restore needs a fresh unchanged-car review.")
      for i, saved in ipairs(profile.checkpoints) do
        local point_id = saved.id
        action(restore_page, (i == 1 and "Baseline: " or "Restore: ") .. saved.name .. " " .. saved.id:sub(-6), function()
          show_preview(app.preview_restore(record_id, point_id))
        end)
      end
      for _, preset in ipairs(row.presets) do
        local id = preset.id
        action(presets, "Preview " .. preset.name, function() show_preview(app.preview(record_id, id)) end)
      end
    end
  end
  action(main, "Restore previous sidecar snapshot", function()
    local snapshot = app.preview_backup()
    review_page:clear()
    review_page:info("Backup generation " .. snapshot.generation .. "; " .. snapshot.records .. " records; pending: " .. tostring(snapshot.pending))
    review_page:info("Replace the sidecar with garage-backup.json? Current file is retained in a uniquely named quarantine file.")
    action(review_page, "Confirm sidecar recovery", function() selected = nil; return app.restore_backup() end)
    review_page:open()
  end)
end
refresh()
if type(vh.on) == "function" then
  for _, event in ipairs({"player_died", "player_spawned", "entered_vehicle", "left_vehicle", "mission_started", "mission_ended", "save_started"}) do
    vh.on(event, function() app.invalidate(); refresh() end)
  end
end
if type(vh.on_unload) == "function" then vh.on_unload(function() app.authorize(false) end) end
-- Live handles/bindings/authorization are never persisted. Restore evidence stays local, outside interchange.
return app
