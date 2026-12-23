-- Execute with Lua 5.4.7 from repository root. All entities/keys are synthetic.
package.path = "gameplay/leonida-garage/?.lua;tests/lua/?.lua;" .. package.path
local json, schema, core, boundary, fixture = require("codec"), require("schema"), require("core"), require("vicehook"), require("fixture")
local count, failed = 0, 0
local function equal(a, b) assert(json.encode(a) == json.encode(b), "values differ") end
local function denied(fn, pattern)
  local ok, err = pcall(fn)
  assert(not ok, "expected rejection")
  if pattern then assert(tostring(err):find(pattern, 1, true), tostring(err)) end
end
local function test(name, fn)
  count = count + 1
  local ok, err = xpcall(fn, debug.traceback)
  if ok then print("ok " .. count .. " - " .. name)
  else failed = failed + 1; print("FAIL " .. name .. "\n" .. tostring(err)) end
end
local function new(g)
  g = g or fixture.new()
  local host = boundary.new(g.vh); host.id = g.id
  local app = core.new(host)
  assert(not app.fault, app.fault)
  app.authorize(true)
  return app, g
end
local function setup()
  local app, g = new()
  local row = app.capture("Synthetic roadster")
  app.edit(row.id, "state", "owned")
  app.bind(row.id); app.capture_preset(row.id, "Original setup")
  local preset = app.record(row.id).presets[1]
  g.parts = {102, 103}
  return app, g, row.id, preset.id
end
test("strict UTF8 JSON canonical round trip and full64 strings", function()
  local value = {text = "a\n\t\\\"😀", parts = {"0xFFFFFFFFFFFFFFFF"}, zero = 0, no = false, empty = {}}
  equal(json.decode(json.encode(value)), value)
  assert(json.encode(json.decode("{}")) == "{}" and json.encode(json.decode("[]")) == "[]")
  denied(function() schema.parts(json.decode("{}")) end)
  assert(json.decode('"\\uD83D\\uDE00"') == "😀")
  for _, raw in ipairs({'{"x":1,"x":2}', '{"a":1,"\\u0061":2}', '[1,]', '01', '-01', '1.1', '1e2', 'null', 'true false', '"\\uD800"', '"\\uDC00"', string.char(255), '"\n"', string.rep("[", 22)..string.rep("]", 22)}) do denied(function() json.decode(raw) end) end
  denied(function() json.encode({[1] = 1, [3] = 3}) end)
  denied(function() json.encode(math.mininteger) end)
  denied(function() json.decode("-9223372036854775808") end)
  denied(function() json.encode(string.rep("a", json.MAX_BYTES + 1)) end)
  denied(function() json.decode(string.rep(" ", json.MAX_BYTES + 1)) end)
end)
test("capture persists independent local identity, full64 models and uint32 parts", function()
  local app, g = new(); g.parts = {0xFFFFFFFF, 101}
  local row = app.capture("Fixture car")
  assert(row.model == "0xF123456789ABCDEF" and row.parts[2] == "0xFFFFFFFF")
  assert(row.state == "observed" and row.origin_profile_id == app.ledger.profile_id)
  app.edit(row.id, "favorite", true); app.edit(row.id, "state", "owned")
  local reloaded = new(g)
  assert(reloaded.record(row.id).favorite and reloaded.record(row.id).state == "owned")
  assert(not reloaded.binding and not reloaded.undo and #g.actions == 0)
end)
test("no automatic authorization across reloads", function()
  local g = fixture.new(); local app = core.new(boundary.new(g.vh))
  denied(function() app.capture("Car") end, "authorized offline")
  assert(#g.actions == 0)
end)
local guards = {
  {"online", true}, {"online", nil}, {"flow", nil}, {"flow", {running = true, ticking = false, busy = false}},
  {"flow", {running = true, ticking = true, busy = true}}, {"autosave", true}, {"autosave", nil},
  {"wanted", 1}, {"wanted", false}, {"speed", 0.21}, {"speed", 0/0}, {"speed", -1},
  {"dead", true}, {"mission", true}, {"mission", nil}, {"passenger", true}, {"absent", true},
  {"full", false}, {"model", 0}, {"session", nil}, {"parts", {1, 1}}, {"parts", {0}}, {"parts", {-1}}, {"parts", {0x100000000}},
}
for i, guard in ipairs(guards) do
  test("context guard " .. i .. " rejects " .. guard[1], function()
    local app, g = new(); g[guard[1]] = guard[2]
    denied(function() app.capture("Blocked") end)
    assert(#g.actions == 0 and #app.ledger.records == 0)
  end)
end
test("missing, changed or erroring SDK capabilities fail closed", function()
  local app, g = new(); g.version = "0.17.0"
  denied(function() app.capture("Blocked") end, "0.16.0")
  g.version = "0.16.0"; g.vh.add_part = nil
  denied(function() app.capture("Blocked") end, "Missing SDK")
  local other, h = new(); h.native_hook = function() error("missing native binding") end
  denied(function() other.capture("Blocked") end, "binding")
  assert(#g.actions == 0 and #h.actions == 0)
end)
test("explicit binding rejects different models and reused session entities", function()
  local app, g, id, preset = setup()
  g.model = 45; denied(function() app.bind(id) end, "different models")
  g.model = tonumber("F123456789ABCDEF", 16); app.bind(id); g.session = 8
  denied(function() app.preview(id, preset) end, "session changed")
  g.session = 7; g.car = {}; denied(function() app.preview(id, preset) end, "session changed")
end)
test("preview apply verifies disk journal then current exact parts and offers undo", function()
  local app, g, id, preset = setup()
  local preview = app.preview(id, preset)
  assert(#preview.remove == 1 and #preview.add == 1 and #g.actions == 0)
  assert(app.confirm() == "applied"); equal(g.parts, {102, 101})
  assert(app.ledger.pending == false and app.ledger.receipts[1].status == "applied")
  denied(function() app.confirm() end, "Preview")
  app.preview_undo(); assert(app.confirm() == "applied")
  equal(g.parts, {102, 103}); assert(not app.undo)
end)
test("unchanged presets do not create operations", function()
  local app, g, id, preset = setup(); g.parts = {101, 102}
  denied(function() app.preview(id, preset) end, "already match")
  assert(app.ledger.pending == false and #g.actions == 0)
end)
test("manual owned claim is required and is distinct from native ownership", function()
  local app, g, id, preset = setup(); app.edit(id, "state", "observed")
  denied(function() app.preview(id, preset) end, "manual collection state")
  app.edit(id, "state", "desired"); denied(function() app.preview(id, preset) end)
  assert(#g.actions == 0)
end)
test("expired, stale and altered-car reviews never mutate", function()
  local app, g, id, preset = setup(); app.preview(id, preset); g.ticks = g.ticks + 15001
  denied(app.confirm, "expired")
  app.preview(id, preset); app.edit(id, "notes", "changed")
  denied(app.confirm, "Preview")
  app.preview(id, preset); g.parts = {101}
  denied(app.confirm, "changed since preview")
  assert(#g.actions == 0)
end)
test("repeated confirmation cannot execute the same operation twice", function()
  local app, g, id, preset = setup(); app.preview(id, preset); app.confirm()
  local n = #g.actions; denied(app.confirm); assert(#g.actions == n)
end)
test("externally changed car blocks undo", function()
  local app, g, id, preset = setup(); app.preview(id, preset); app.confirm(); g.parts = {105}
  denied(app.preview_undo, "Car changed"); assert(#g.actions == 2)
end)
test("journal storage failure prevents every native write", function()
  local app, g, id, preset = setup(); app.preview(id, preset)
  g.write_hook = function(name, raw) return name ~= core.PRIMARY or json.decode(raw).pending == false end
  denied(app.confirm, "Storage is locked")
  assert(app.fault and #g.actions == 0)
end)
test("receipt capacity is preflighted before a game action or pending write", function()
  local app, g, id, preset = setup(); app.preview(id, preset)
  local r = app.review
  local pending = json.copy(app.ledger); pending.generation = pending.generation + 1
  pending.pending = {id = r.id, record_id = id, preset_id = preset, model = r.context.model,
    original = r.original, desired = r.desired, created_at = app.host.now(), kind = "apply"}
  local original_limit = json.MAX_BYTES; local before = g.files[core.PRIMARY]
  local ok, err = pcall(function()
    json.MAX_BYTES = #json.encode(pending) + 10
    schema.ledger(pending) -- the journal itself fits
    denied(app.confirm, "size limit") -- its eventual receipt must fit too
    assert(#g.actions == 0 and app.ledger.pending == false and g.files[core.PRIMARY] == before)
  end)
  json.MAX_BYTES = original_limit; assert(ok, err)
end)
test("external ledger changes are preserved and lock writes", function()
  local app, g, id = setup(); g.files[core.PRIMARY] = '{"external":true}'
  denied(function() app.edit(id, "notes", "x") end, "changed externally")
  assert(g.files[core.PRIMARY] == '{"external":true}' and #g.actions == 0)
end)
test("predictable part failure rolls back tracked changes and verifies restoration", function()
  local app, g, id, preset = setup(); app.preview(id, preset)
  g.mutate_hook = function(kind, part) if kind == "add" and part == 101 then return false end end
  assert(app.confirm() == "rolled_back")
  equal(g.parts, {102, 103}); assert(app.ledger.pending == false and app.ledger.receipts[1].status == "rolled_back")
end)
test("throwing native with no observed side effect can roll back", function()
  local app, g, id, preset = setup(); app.preview(id, preset)
  g.mutate_hook = function(kind, part) if kind == "add" and part == 101 then error("fixture failure") end end
  assert(app.confirm() == "rolled_back"); equal(g.parts, {102, 103})
end)
test("unexpected slot replacement leaves durable pending journal without blind rollback", function()
  local app, g, id, preset = setup(); app.preview(id, preset)
  g.after_mutate = function(kind) if kind == "add" then g.parts = {101, 999} end end
  denied(app.confirm, "pending recovery")
  assert(#g.actions == 2 and app.ledger.pending ~= false and not app.binding)
  denied(function() app.capture("Other") end, "Pending")
end)
test("context loss mid-change stops without another mutation", function()
  local app, g, id, preset = setup(); app.preview(id, preset)
  g.after_mutate = function() g.online = true end
  denied(app.confirm, "pending recovery")
  assert(#g.actions == 1 and app.ledger.pending ~= false)
end)
test("failed rollback keeps unresolved state locked", function()
  local app, g, id, preset = setup(); app.preview(id, preset)
  g.mutate_hook = function(kind) if kind == "add" then return false end end
  denied(app.confirm, "pending recovery"); assert(app.ledger.pending ~= false)
end)
test("final receipt readback failure does not report success", function()
  local app, g, id, preset = setup(); app.preview(id, preset)
  g.write_hook = function(name, raw)
    local v = json.decode(raw)
    return not (name == core.PRIMARY and v.pending == false and #v.receipts > 0)
  end
  denied(app.confirm, "Storage is locked")
  assert(app.fault and json.decode(g.files[core.PRIMARY]).pending ~= false)
end)
test("reload pending never auto-binds or retries and recovery requires exact reviewed outcome", function()
  local app, g, id, preset = setup(); app.preview(id, preset)
  g.after_mutate = function() g.online = true end
  denied(app.confirm); g.after_mutate = nil; g.online = false
  local reloaded = new(g); local n = #g.actions
  denied(reloaded.preview_recovery, "neither")
  g.parts = {101, 102}; assert(reloaded.preview_recovery() == "reconciled_target")
  g.parts = {101}; denied(reloaded.confirm_recovery, "changed")
  g.parts = {102, 103}; reloaded.preview_recovery()
  assert(reloaded.confirm_recovery() == "reconciled_original")
  assert(#g.actions == n and reloaded.ledger.pending == false and not reloaded.binding)
end)
test("corrupt ledger blocks initialization and explicit backup restore retains original", function()
  local app, g, id = setup(); local corrupted = "not json"
  g.files[core.PRIMARY] = corrupted
  local locked = core.new(boundary.new(g.vh)); assert(locked.fault and not locked.ledger)
  local preview = locked.preview_backup(); assert(preview.records == 1)
  local message = locked.restore_backup(); assert(message:find("Backup restored", 1, true))
  assert(not locked.authorized and not locked.fault)
  local retained = false
  for name, raw in pairs(g.files) do if name:find(core.QUARANTINE, 1, true) == 1 and raw == corrupted then retained = true end end
  assert(retained and #g.actions == 0)
  g.files[core.BACKUP] = "broken"
  local before = g.files[core.PRIMARY]; denied(locked.preview_backup); assert(g.files[core.PRIMARY] == before)
end)
test("missing ledger with existing backup requires explicit recovery", function()
  local app, g = setup(); g.files[core.PRIMARY] = nil
  local other = core.new(boundary.new(g.vh)); assert(other.fault and g.files[core.PRIMARY] == nil)
  other.preview_backup(); other.restore_backup(); assert(other.ledger)
end)
test("backup recovery refuses a changed snapshot or current ledger after preview", function()
  local app, g = setup(); app.preview_backup()
  local current = g.files[core.PRIMARY]; g.files[core.BACKUP] = current
  denied(app.restore_backup, "changed"); assert(g.files[core.PRIMARY] == current)
  app.preview_backup(); g.files[core.PRIMARY] = "external edit"
  denied(app.restore_backup, "changed"); assert(g.files[core.PRIMARY] == "external edit")
end)
test("import exposes conflict field diff, defaults keep and requires explicit replacement", function()
  local app, g, id = setup(); local exchange = json.decode(app.export())
  exchange.records[1].notes = "incoming unverified note"
  local raw = json.encode(exchange); local preview = app.import_preview(raw)
  assert(preview.items[1].status == "conflict" and preview.items[1].changed_fields[1] == "notes")
  assert(preview.decisions[id] == "keep" and app.import_confirm(raw) == 0)
  app.import_preview(raw); app.import_decision(id, "replace"); assert(app.import_confirm(raw) == 1)
  assert(app.record(id).notes == "incoming unverified note" and #g.actions == 0)
  denied(function() app.import_confirm(raw) end)
end)
test("import preserves UUID and provenance, skips duplicates, rejects changed file and stale review", function()
  local app, g, id = setup(); local exchange = json.decode(app.export())
  exchange.records[1].id = g.id()
  local raw = json.encode(exchange); local p = app.import_preview(raw)
  assert(p.items[1].status == "possible_duplicate")
  app.import_decision(exchange.records[1].id, "add")
  denied(function() app.import_confirm(raw .. " ") end, "changed")
  app.import_preview(raw); app.edit(id, "favorite", true); denied(function() app.import_confirm(raw) end)
  app.import_preview(raw); app.import_decision(exchange.records[1].id, "add"); app.import_confirm(raw)
  assert(#app.ledger.records == 2 and app.ledger.records[2].id == exchange.records[1].id and app.ledger.records[2].origin_profile_id == exchange.profile_id)
end)
test("schema rejects unknown fields, sparse lists, duplicate UUIDs and excessive presets", function()
  local app = setup(); local exchange = json.decode(app.export())
  exchange.records[1].entity = 123; denied(function() schema.exchange(exchange) end)
  exchange.records[1].entity = nil; exchange.records[2] = json.copy(exchange.records[1]); denied(function() schema.exchange(exchange) end)
  exchange.records[2] = nil
  local row = exchange.records[1]
  for i = 2, 13 do row.presets[i] = json.copy(row.presets[1]) end
  denied(function() schema.exchange(exchange) end)
end)
test("real main entry menus capture, bind, preset, preview, apply, undo and export", function()
  local g = fixture.new(); _G.vh = g.vh
  local app = dofile("gameplay/leonida-garage/main.lua")
  g.invoke("Leonida Garage", "Authorized offline use this session", true)
  g.text = "Fixture roadster"; g.invoke("Leonida Garage", "Capture current car")
  assert(#app.ledger.records == 1)
  g.invoke("Vehicle", "Manual collection state", 2)
  g.invoke("Vehicle", "Bind to current car")
  g.text = "Factory fixture"; g.invoke("Vehicle", "Capture named loadout")
  g.parts = {102, 103}; g.invoke("Loadouts", "Preview Factory fixture")
  assert(#g.actions == 0); g.invoke("Part change review", "Confirm part change"); assert(#g.actions == 2)
  g.invoke("Vehicle", "Preview undo last change"); g.invoke("Part change review", "Confirm part change")
  equal(g.parts, {102, 103})
  g.invoke("Vehicle", "Favorite", true); g.invoke("Vehicle", "Manual collection state", 2)
  g.invoke("Leonida Garage", "Export collection file")
  local exported = schema.exchange(json.decode(g.files["garage-export.json"]))
  assert(exported.records[1].favorite and exported.records[1].state == "owned")
  assert(not g.files["garage-export.json"]:find("entity", 1, true))
  g.handlers.left_vehicle(); assert(not app.binding)
  g.unload(); assert(not app.authorized and not app.binding)
end)
test("real main import review changes definitions without native actions", function()
  local g = fixture.new(); _G.vh = g.vh; local app = dofile("gameplay/leonida-garage/main.lua")
  g.invoke("Leonida Garage", "Authorized offline use this session", true)
  g.text = "Fixture"; g.invoke("Leonida Garage", "Capture current car")
  local incoming = json.decode(app.export()); incoming.records[1].notes = "reviewed"
  g.files["garage-import.json"] = json.encode(incoming)
  g.invoke("Leonida Garage", "Preview import file")
  g.invoke("Import review", "Decision: Fixture", 2)
  g.invoke("Import review", "Confirm reviewed import")
  assert(app.ledger.records[1].notes == "reviewed" and #g.actions == 0)
end)
test("bounded 64-action loadout executes and larger diffs reject before journaling", function()
  local app, g = new(); g.parts = {}
  for i = 1, 32 do g.parts[i] = i end
  local row = app.capture("Bounded synthetic setup"); app.bind(row.id); app.capture_preset(row.id, "Bounded")
  app.edit(row.id, "state", "owned")
  local preset = app.record(row.id).presets[1].id
  for i = 1, 32 do g.parts[i] = i + 32 end
  local start = os.clock(); local preview = app.preview(row.id, preset)
  assert(#preview.add + #preview.remove == 64); app.confirm()
  assert(#g.actions == 64 and os.clock() - start < 1.5, "synthetic callback performance budget exceeded")
  g.parts = {}; for i = 1, 512 do g.parts[i] = i + 512 end
  denied(function() app.preview(row.id, preset) end, "64 part actions")
  assert(app.ledger.pending == false and #g.actions == 64)
end)
test("main and modules run inside the documented restricted Lua globals", function()
  local g, cache = fixture.new(), {}
  local env = {vh = g.vh, assert = assert, error = error, ipairs = ipairs, pairs = pairs, next = next,
    type = type, tostring = tostring, tonumber = tonumber, pcall = pcall, select = select, setmetatable = setmetatable,
    math = math, string = string, table = table, utf8 = utf8, os = {date = os.date, time = os.time, clock = os.clock}}
  env.require = function(name)
    assert(({core=true, codec=true, schema=true, vicehook=true})[name], "unknown sandbox module")
    if cache[name] then return cache[name] end
    local file = assert(io.open("gameplay/leonida-garage/" .. name .. ".lua", "rb"))
    local raw = file:read("a"); file:close()
    cache[name] = assert(load(raw, name, "t", env))(name); return cache[name]
  end
  local file = assert(io.open("gameplay/leonida-garage/main.lua", "rb")); local raw = file:read("a"); file:close()
  local app = assert(load(raw, "main", "t", env))()
  g.invoke("Leonida Garage", "Authorized offline use this session", true)
  g.text = "Sandbox fixture"; g.invoke("Leonida Garage", "Capture current car")
  assert(#app.ledger.records == 1 and not env.io and not env.package and not env.debug)
end)
test("missing local module refuses shared-library fallback before requiring anything", function()
  local g = fixture.new(); local read = g.vh.read_file
  g.vh.read_file = function(name) if name == "core.lua" then return nil end; return read(name) end
  local called = false
  local file = assert(io.open("gameplay/leonida-garage/main.lua", "rb")); local raw = file:read("a"); file:close()
  local env = {vh = g.vh, type = type, ipairs = ipairs, error = error, require = function() called = true; error("untrusted shared module") end}
  denied(function() assert(load(raw, "incomplete-main", "t", env))() end, "install incomplete")
  assert(not called and #g.actions == 0 and g.files[core.PRIMARY] == nil)
end)
if arg[1] == "--emit" then
  local app = setup()
  local file = assert(io.open(assert(arg[2]), "wb")); file:write(app.export()); file:close()
elseif arg[1] == "--validate" then
  local file = assert(io.open(assert(arg[2]), "rb")); schema.exchange(json.decode(file:read("a"))); file:close()
end
print(string.format("Gameplay fixture tests: %d passed, %d failed; no game runtime used", count - failed, failed))
os.exit(failed == 0 and 0 or 1)
