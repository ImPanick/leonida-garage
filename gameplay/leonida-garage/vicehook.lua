-- Boundary for the documented ViceHook 0.16.0 API. No raw addresses or native hashes.
local schema = require("schema")
local M = {}
local function require_true(ok, message) if not ok then error(message, 0) end end
function M.new(vh)
  local host = {}
  function host.ready()
    require_true(type(vh) == "table" and type(vh.version) == "function" and vh.version() == "0.16.0", "Requires ViceHook 0.16.0")
    require_true(type(vh.api) == "number" and vh.api >= 2, "Requires ViceHook Lua API 2")
    for _, name in ipairs({"native", "model_key", "vehicle_parts", "add_part", "remove_part", "session", "ticks", "flow_state", "autosave_running", "read_file", "write_file", "page", "ask_text", "on", "on_unload", "notify"}) do
      require_true(type(vh[name]) == "function", "Missing SDK function: " .. name)
    end
  end
  function host.now() return os.date("!%Y-%m-%dT%H:%M:%SZ") end
  function host.id()
    return ("xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx"):gsub("[xy]", function(c)
      return string.format("%x", c == "x" and math.random(0, 15) or math.random(8, 11))
    end)
  end
  function host.tick() return schema.integer(vh.ticks(), 0, 9007199254740991) end
  function host.read(name) return vh.read_file(name) end
  function host.write(name, text) vh.write_file(name, text) end
  local function native(name, ...) return vh.native(name, ...) end
  function host.context()
    host.ready()
    -- All guards require positive typed results. Upstream IS_PLAYER_ONLINE is inferred;
    -- this gate is experimental and still requires authorized offline opt-in in core.
    require_true(native("PLAYER::IS_PLAYER_ONLINE") == false, "Offline context is not established")
    local flow = vh.flow_state()
    require_true(type(flow) == "table" and flow.running == true and flow.ticking == true and flow.busy == false, "Free-roam flow unavailable or busy")
    require_true(vh.autosave_running() == false, "Autosave state unavailable or active")
    local ped = native("PLAYER::PLAYER_PED_ID")
    require_true(ped ~= nil and native("ENTITY::DOES_ENTITY_EXIST", ped) == true, "Player unavailable")
    require_true(native("ENTITY::IS_ENTITY_DEAD", ped) == false, "Player is dead or unknown")
    require_true(native("PLAYER::GET_PLAYER_WANTED_LEVEL", ped) == 0, "Wanted level must be zero")
    local car = native("PED::GET_VEHICLE_PED_IS_USING", ped, false)
    require_true(car ~= nil and native("ENTITY::DOES_ENTITY_EXIST", car) == true, "Enter a vehicle first")
    require_true(native("VEHICLE::GET_DRIVER_OF_VEHICLE", car) == ped, "You must be the driver")
    require_true(native("ENTITY::IS_ENTITY_DEAD", car) == false, "Vehicle unavailable or destroyed")
    require_true(native("ENTITY::IS_ENTITY_A_MISSION_ENTITY", car) == false, "Mission/protected vehicle is blocked")
    local speed = native("ENTITY::GET_ENTITY_SPEED", car)
    require_true(type(speed) == "number" and speed == speed and speed >= 0 and speed <= 0.2, "Stop the vehicle first")
    local model = vh.model_key(car)
    require_true(math.type(model) == "integer" and model ~= 0, "Unknown model key")
    local parts, full = vh.vehicle_parts(car)
    require_true(full == true, "A complete part list is required on this game build")
    schema.list(parts, schema.PARTS)
    local normalized = {}
    for _, part in ipairs(parts) do
      require_true(math.type(part) == "integer" and part > 0 and part <= 0xFFFFFFFF, "Invalid uint32 game part key")
      normalized[#normalized + 1] = string.format("0x%08X", part)
    end
    table.sort(normalized); schema.parts(normalized)
    local session = vh.session()
    require_true(math.type(session) == "integer", "Session identity unavailable")
    return {entity = car, ped = ped, session = session, model = string.format("0x%016X", model), parts = normalized}
  end
  function host.mutate(kind, car, part)
    schema.part(part)
    local id = tonumber(part:sub(3), 16)
    if kind == "remove" then return vh.remove_part(car, id) end
    if kind == "add" then return vh.add_part(car, id) end
    error("Unknown part action", 0)
  end
  return host
end
return M
