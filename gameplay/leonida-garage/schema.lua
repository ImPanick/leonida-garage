-- Original sidecar/exchange validation. All stored keys are strings, never entity handles.
local json = require("codec")
local M = { RECORDS = 128, PRESETS = 12, PARTS = 512, RECEIPTS = 16, CHANGES = 64, CHECKPOINTS = 8 }
local function need(ok, message) if not ok then error("Garage data: " .. message, 0) end end
local function keys(t, allowed)
  need(type(t) == "table" and json.kind(t) ~= "array", "object required")
  local set = {}; for _, key in ipairs(allowed) do set[key] = true; need(t[key] ~= nil, "missing " .. key) end
  for key in pairs(t) do need(set[key], "unknown field") end
end
local function list(t, max)
  need(type(t) == "table" and json.kind(t) ~= "object" and #t <= max, "list required or limit exceeded")
  local count = 0
  for key in pairs(t) do count = count + 1; need(math.type(key) == "integer" and key >= 1 and key <= #t, "sparse or non-list") end
  need(count == #t, "sparse list")
end
local function text(s, max, empty)
  local n = type(s) == "string" and utf8.len(s)
  need(n and n <= max and (empty or (n > 0 and s:find("%S"))) and not s:find("[%z\1-\31\127]"), "invalid text")
end
function M.uuid(s)
  need(type(s) == "string" and #s == 36 and s:match("^%x%x%x%x%x%x%x%x%-%x%x%x%x%-%x%x%x%x%-%x%x%x%x%-%x%x%x%x%x%x%x%x%x%x%x%x$") and s == s:lower(), "canonical UUID required")
  return s
end
function M.integer(v, min, max) need(math.type(v) == "integer" and v >= min and v <= max, "invalid integer"); return v end
function M.hex(s)
  need(type(s) == "string" and #s == 18 and s:match("^0x[0-9A-F]+$"), "full64 uppercase hexadecimal required")
  need(s ~= "0x0000000000000000", "zero key is invalid")
  return s
end
function M.part(s)
  need(type(s) == "string" and #s == 10 and s:match("^0x[0-9A-F]+$") and s ~= "0x00000000", "nonzero uint32 part key required")
  return s
end
function M.parts(t)
  list(t, M.PARTS)
  local previous
  for _, part in ipairs(t) do M.part(part); need(not previous or previous < part, "parts must be unique and sorted"); previous = part end
  return t
end
local function timestamp(t)
  need(type(t) == "string", "UTC timestamp required")
  local y, m, d, h, minute, second = t:match("^(%d%d%d%d)%-(%d%d)%-(%d%d)T(%d%d):(%d%d):(%d%d)Z$")
  need(y, "UTC timestamp required")
  y, m, d, h, minute, second = tonumber(y), tonumber(m), tonumber(d), tonumber(h), tonumber(minute), tonumber(second)
  local days = {31, (y % 4 == 0 and (y % 100 ~= 0 or y % 400 == 0)) and 29 or 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31}
  need(y >= 1 and m >= 1 and m <= 12 and d >= 1 and d <= (days[m] or 0) and h <= 23 and minute <= 59 and second <= 59, "invalid calendar timestamp")
end
function M.record(r)
  keys(r, {"id", "origin_profile_id", "revision", "name", "notes", "model", "state", "favorite", "captured_at", "updated_at", "parts", "presets"})
  M.uuid(r.id); M.uuid(r.origin_profile_id); M.integer(r.revision, 1, 2147483646)
  text(r.name, 40); text(r.notes, 2000, true); M.hex(r.model)
  need(r.state == "owned" or r.state == "observed" or r.state == "desired", "manual state required")
  need(type(r.favorite) == "boolean", "favorite must be boolean")
  timestamp(r.captured_at); timestamp(r.updated_at); M.parts(r.parts); list(r.presets, M.PRESETS)
  local ids, names = {}, {}
  for _, p in ipairs(r.presets) do
    keys(p, {"id", "name", "notes", "captured_at", "parts"})
    M.uuid(p.id); text(p.name, 40); text(p.notes, 2000, true); timestamp(p.captured_at); M.parts(p.parts)
    need(not ids[p.id] and not names[p.name:lower()], "duplicate preset")
    ids[p.id], names[p.name:lower()] = true, true
  end
  return r
end
local function records(rows)
  list(rows, M.RECORDS)
  local ids = {}
  for _, row in ipairs(rows) do M.record(row); need(not ids[row.id], "duplicate record UUID"); ids[row.id] = true end
end
function M.operation(op)
  keys(op, {"id", "record_id", "preset_id", "model", "original", "desired", "created_at", "kind"})
  M.uuid(op.id); M.uuid(op.record_id); M.uuid(op.preset_id); M.hex(op.model)
  M.parts(op.original); M.parts(op.desired); timestamp(op.created_at)
  need(op.kind == "apply" or op.kind == "undo" or op.kind == "restore", "operation kind")
end
function M.profile(p)
  keys(p, {"record_id", "model", "expected_parts", "checkpoints", "last_operation", "preferred_preset_id"})
  M.uuid(p.record_id); M.hex(p.model)
  if p.expected_parts ~= false then M.parts(p.expected_parts) end
  if p.last_operation ~= false then
    M.operation(p.last_operation)
    need(p.last_operation.record_id == p.record_id and p.last_operation.model == p.model, "operation/profile mismatch")
    need(p.last_operation.kind ~= "undo" and p.expected_parts ~= false and json.encode(p.last_operation.desired) == json.encode(p.expected_parts), "undo expectation mismatch")
  end
  if p.preferred_preset_id ~= false then M.uuid(p.preferred_preset_id) end
  list(p.checkpoints, M.CHECKPOINTS); need(#p.checkpoints >= 1, "a baseline checkpoint is required")
  local ids = {}
  for _, point in ipairs(p.checkpoints) do
    keys(point, {"id", "name", "created_at", "parts", "kind"})
    M.uuid(point.id); text(point.name, 40); timestamp(point.created_at); M.parts(point.parts)
    need(not ids[point.id], "duplicate checkpoint"); ids[point.id] = true
    need(point.kind == "captured" or point.kind == "legacy" or point.kind == "import" or point.kind == "adopted" or point.kind == "before_apply" or point.kind == "before_restore" or point.kind == "before_undo", "checkpoint kind")
  end
  return p
end
function M.ledger(v)
  need(type(v) == "table" and (v.version == 1 or v.version == 2), "unsupported ledger version")
  local fields = {"format", "version", "profile_id", "generation", "records", "pending", "receipts"}
  if v.version == 2 then fields[#fields + 1] = "profiles" end
  keys(v, fields)
  need(v.format == "leonida-garage-sidecar", "unsupported ledger format")
  M.uuid(v.profile_id); M.integer(v.generation, 0, 2147483646); records(v.records)
  if v.pending ~= false then M.operation(v.pending) end
  list(v.receipts, M.RECEIPTS)
  local ids = {}
  for _, receipt in ipairs(v.receipts) do
    keys(receipt, {"operation", "status", "at"}); M.operation(receipt.operation); timestamp(receipt.at)
    need(not ids[receipt.operation.id], "duplicate receipt"); ids[receipt.operation.id] = true
    need(receipt.status == "applied" or receipt.status == "rolled_back" or receipt.status == "reconciled_original" or receipt.status == "reconciled_target", "receipt status")
  end
  if v.pending ~= false then need(not ids[v.pending.id], "pending receipt collision") end
  if v.version == 2 then
    list(v.profiles, M.RECORDS)
    local rows, profiles = {}, {}
    for _, row in ipairs(v.records) do rows[row.id] = row end
    for _, p in ipairs(v.profiles) do
      M.profile(p); local row = rows[p.record_id]
      need(row and row.model == p.model and not profiles[p.record_id], "missing/duplicate/mismatched vehicle profile")
      profiles[p.record_id] = p
      if p.preferred_preset_id ~= false then
        local found = false
        for _, preset in ipairs(row.presets) do if preset.id == p.preferred_preset_id then found = true end end
        need(found, "preferred preset no longer exists")
      end
      for _, point in ipairs(p.checkpoints) do
        need(not ids[point.id] and not rows[point.id] and (v.pending == false or point.id ~= v.pending.id) and (p.last_operation == false or point.id ~= p.last_operation.id), "checkpoint identity collision")
        ids[point.id] = true
      end
    end
    for id in pairs(rows) do need(profiles[id], "vehicle profile missing") end
    if v.pending ~= false then
      local p = profiles[v.pending.record_id]
      need(p and p.model == v.pending.model, "pending operation has no matching vehicle profile")
      need(p.expected_parts ~= false and json.encode(p.expected_parts) == json.encode(v.pending.original), "pending operation expectation mismatch")
    end
  end
  json.encode(v)
  return v
end
function M.exchange(v)
  keys(v, {"format", "version", "profile_id", "exported_at", "records"})
  need(v.format == "leonida-garage-gameplay" and v.version == 1, "unsupported exchange version")
  M.uuid(v.profile_id); timestamp(v.exported_at); records(v.records); json.encode(v)
  return v
end
M.keys, M.list, M.text = keys, list, text
return M
