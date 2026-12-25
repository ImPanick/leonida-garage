-- Original synthetic SDK 0.16 boundary fixture. No native game data or game runtime.
local json = require("codec")
local F = {}
function F.new(files)
  local g = {files = files or {}, pages = {}, notifications = {}, actions = {}, game_calls = {}, handlers = {}, count = 0,
    car = {}, ped = {}, parts = {101, 102}, full = true, session = 7, ticks = 1000, speed = 0,
    online = false, dead = false, mission = false, wanted = 0, autosave = false,
    flow = {running = true, ticking = true, busy = false}, model = tonumber("F123456789ABCDEF", 16), version = "0.16.0", api = 2}
  local vh = {api = g.api}
  g.vh = vh
  -- This is authored standalone host state, not a ViceHook API or user setting.
  g.permission = {authorized = true, mode = "offline_story", online = false, transitioning = false, generation = 1}
  function g.authority()
    if g.authority_hook then return g.authority_hook() end
    if not g.permission then return nil end
    return {authorized = g.permission.authorized, mode = g.permission.mode, online = g.permission.online,
      transitioning = g.permission.transitioning, generation = g.permission.generation,
      session = g.session, authority = "authored-standalone-test-host"}
  end
  local function game_call(name) g.game_calls[#g.game_calls + 1] = name end
  vh.version = function() return g.version end
  vh.session = function() game_call("session"); return g.session end
  vh.ticks = function() return g.ticks end
  vh.flow_state = function() game_call("flow_state"); return g.flow end
  vh.autosave_running = function() game_call("autosave_running"); return g.autosave end
  vh.read_file = function(name)
    if name:match("^[a-z]+%.lua$") then
      local file = io.open("gameplay/leonida-garage/" .. name, "rb")
      if file then local raw = file:read("a"); file:close(); return raw end
    end
    return g.files[name]
  end
  vh.write_file = function(name, raw)
    if g.write_hook and g.write_hook(name, raw) == false then return end
    g.files[name] = raw
  end
  vh.model_key = function(car) game_call("model_key"); assert(car == g.car, "wrong fixture entity"); return g.model end
  vh.vehicle_parts = function(car)
    game_call("vehicle_parts")
    assert(car == g.car, "wrong fixture entity")
    local out = {}; for _, id in ipairs(g.parts) do out[#out + 1] = id end
    return out, g.full
  end
  local function mutate(kind, car, id)
    game_call(kind .. "_part")
    assert(car == g.car and math.type(id) == "integer", "wrong fixture part argument")
    local ledger = json.decode(assert(g.files["garage-ledger.json"]))
    assert(ledger.pending ~= false, "native mutation without on-disk pending journal")
    g.actions[#g.actions + 1] = {kind = kind, id = id}
    if g.mutate_hook then
      local override = g.mutate_hook(kind, id)
      if override ~= nil then return override end
    end
    if kind == "remove" then
      for i, part in ipairs(g.parts) do if part == id then table.remove(g.parts, i); break end end
    else
      local found = false
      for _, part in ipairs(g.parts) do if part == id then found = true end end
      if not found then g.parts[#g.parts + 1] = id end
    end
    if g.after_mutate then g.after_mutate(kind, id) end
    return true
  end
  vh.add_part = function(car, id) return mutate("add", car, id) end
  vh.remove_part = function(car, id) return mutate("remove", car, id) end
  local signatures = {
    ["PLAYER::IS_PLAYER_ONLINE"] = 0, ["PLAYER::PLAYER_PED_ID"] = 0,
    ["ENTITY::DOES_ENTITY_EXIST"] = 1, ["ENTITY::IS_ENTITY_DEAD"] = 1,
    ["PLAYER::GET_PLAYER_WANTED_LEVEL"] = 1, ["PED::GET_VEHICLE_PED_IS_USING"] = 2,
    ["VEHICLE::GET_DRIVER_OF_VEHICLE"] = 1, ["ENTITY::IS_ENTITY_A_MISSION_ENTITY"] = 1,
    ["ENTITY::GET_ENTITY_SPEED"] = 1,
  }
  vh.native = function(name, ...)
    game_call(name)
    assert(signatures[name] == select("#", ...), "undocumented fixture signature: " .. name)
    if g.native_hook then
      local override, value = g.native_hook(name, ...)
      if override then return value end
    end
    if name == "PLAYER::IS_PLAYER_ONLINE" then return g.online end
    if name == "PLAYER::PLAYER_PED_ID" then return g.ped end
    if name == "ENTITY::DOES_ENTITY_EXIST" then return not g.absent end
    if name == "ENTITY::IS_ENTITY_DEAD" then return g.dead end
    if name == "PLAYER::GET_PLAYER_WANTED_LEVEL" then assert((...) == g.ped); return g.wanted end
    if name == "PED::GET_VEHICLE_PED_IS_USING" then local ped, flag = ...; assert(ped == g.ped and flag == false); return g.car end
    if name == "VEHICLE::GET_DRIVER_OF_VEHICLE" then return g.passenger and {} or g.ped end
    if name == "ENTITY::IS_ENTITY_A_MISSION_ENTITY" then return g.mission end
    if name == "ENTITY::GET_ENTITY_SPEED" then return g.speed end
    error("unhandled native", 0)
  end
  vh.page = function(title)
    local page = {items = {}, name = title}
    function page:action(label, fn) self.items[label] = {kind = "action", fn = fn}; return self end
    function page:toggle(label, value, fn) self.items[label] = {kind = "toggle", value = value, fn = fn}; return self end
    function page:choice(label, options, value, fn) self.items[label] = {kind = "choice", value = value, options = options, fn = fn}; return self end
    function page:info(text) self.items["info" .. tostring(#self + 1)] = {text = text}; self[#self + 1] = text; return self end
    function page:link(label, target) self.items[label] = {kind = "link", target = target}; return self end
    function page:clear() self.items = {}; for i = #self, 1, -1 do self[i] = nil end; return self end
    function page:title(text) self.name = text; return self end
    function page:open() g.opened = self; return self end
    g.pages[title] = page; return page
  end
  vh.ask_text = function(_, _, callback)
    if g.ask_later then g.ask_callback = callback
    elseif g.text then local text = g.text; g.text = nil; callback(text) end
  end
  vh.notify = function(text) g.notifications[#g.notifications + 1] = text end
  vh.on = function(name, fn) g.handlers[name] = fn end
  vh.on_unload = function(fn) g.unload = fn end
  function g.invoke(page, label, ...)
    local item = assert(assert(g.pages[page], page).items[label], "Missing control: " .. label)
    if item.kind == "link" then return item.target:open() end
    return assert(item.fn, label)(...)
  end
  function g.id()
    g.count = g.count + 1
    return string.format("00000000-0000-4000-8000-%012x", g.count)
  end
  return g
end
function F.host(g)
  local host = require("vicehook").new(g.vh, g.authority)
  host.id = g.id
  return host
end
function F.main(g, path)
  -- Execute the unchanged real entry point with an explicitly synthetic host
  -- authority injected at the adapter seam. The shipped main never does this.
  local original = require("vicehook")
  local env = setmetatable({vh = g.vh, require = function(name)
    if name == "vicehook" then return {new = function(vh) assert(vh == g.vh); return original.new(vh, g.authority) end} end
    return require(name)
  end}, {__index = _G})
  local file = assert(io.open(path or "gameplay/leonida-garage/main.lua", "rb")); local raw = file:read("a"); file:close()
  return assert(load(raw, "@" .. (path or "main.lua"), "t", env))()
end
return F
