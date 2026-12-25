-- Synthetic host, real extracted main/modules and own-folder file persistence.
local directory = assert(arg[1], "extracted mod directory required")
package.path = directory .. "/?.lua;tests/lua/?.lua;" .. package.path
local fixture, json = require("fixture"), require("codec")
local g = fixture.new()
g.vh.read_file = function(name)
  assert(not name:find("/", 1, true) and not name:find("..", 1, true))
  local file = io.open(directory .. "/" .. name, "rb")
  if not file then return nil end
  local raw = file:read("a"); file:close(); return raw
end
g.vh.write_file = function(name, raw)
  assert(not name:find("/", 1, true) and not name:find("..", 1, true))
  local path = directory .. "/" .. name
  local file = assert(io.open(path .. ".tmp", "wb")); assert(file:write(raw)); assert(file:close())
  assert(os.rename(path .. ".tmp", path))
  g.files[name] = raw -- fixture checks the on-disk journal content before mutation
end
_G.vh = g.vh
if arg[2] == "--shipped" then
  local app = dofile(directory .. "/main.lua") -- exactly shipped; no mock authority seam
  assert(not app.fault, app.fault)
  assert(g.vh.read_file("LICENSE"):find("ImPanick", 1, true))
  assert(g.vh.read_file("NOTICE.md"):find("CC BY 4.0", 1, true))
  g.invoke("Leonida Garage", "Authorized offline use this session", true)
  g.text = "Must remain gated"; g.invoke("Leonida Garage", "Capture current car")
  g.invoke("Leonida Garage", "Export collection file")
  assert(#app.ledger.records == 0 and #g.game_calls == 0 and #g.actions == 0)
  g.unload()
  print("Extracted shipped entry: installed notices, local export and native denial passed; no authority or game runtime")
  return
end
local app = fixture.main(g, directory .. "/main.lua")
assert(not app.fault, app.fault)
if arg[2] == "--retained" then
  assert(#app.ledger.records == 1 and app.ledger.records[1].name == "Package fixture")
  assert(not app.authorized and not app.binding and not app.undo)
  local row = app.ledger.records[1]
  assert(app.profile(row.id).last_operation ~= false and app.profile(row.id).preferred_preset_id == row.presets[1].id)
  g.invoke("Leonida Garage", "Authorized offline use this session", true)
  g.invoke("Collection", row.name .. " [owned] " .. row.id:sub(-8))
  g.invoke("Vehicle", "Bind to current car")
  g.invoke("Vehicle", "Preview undo last change")
  assert(app.review and app.review.kind == "undo" and #g.actions == 0)
else
  g.invoke("Leonida Garage", "Authorized offline use this session", true)
  g.text = "Package fixture"; g.invoke("Leonida Garage", "Capture current car")
  g.invoke("Vehicle", "Manual collection state", 2)
  g.invoke("Vehicle", "Bind to current car")
  g.text = "Package setup"; g.invoke("Vehicle", "Capture named loadout")
  g.parts = {102, 103}
  g.text = "Changed at shop"; g.invoke("Vehicle", "Save current restore point")
  g.invoke("Part change review", "Confirm current restore point")
  g.invoke("Loadouts", "Preview Package setup")
  g.invoke("Part change review", "Confirm part change")
  assert(#g.actions == 2 and app.ledger.pending == false)
  g.invoke("Leonida Garage", "Export collection file")
  assert(json.decode(assert(g.vh.read_file("garage-export.json"))).records[1].name == "Package fixture")
end
print("Extracted implementation entry: authored host authority and real filesystem passed; no game runtime")
