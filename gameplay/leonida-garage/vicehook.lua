-- Boundary for the documented ViceHook 0.16.0 API. No raw addresses or native hashes.
local schema = require("schema")
local M = {}
local function require_true(ok, message) if not ok then error(message, 0) end end
function M.new(vh, authority)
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
  -- Internal host boundary. main.lua supplies no authority: the reviewed public
  -- SDK has no pre-native offline-story authorization signal. No setting, JSON
  -- declaration or user confirmation can enable this. Authored tests inject a
  -- separate mock host, never a fabricated vh.* API or a claim about game support.
  function host.runtime_status()
    return {supported = type(authority) == "function", reason = authority == nil and "Documented host offline-story authorization is unavailable; current-car calls are gated" or "Internal host authority must be rechecked for each operation"}
  end
  local function authorize(expected)
    require_true(type(authority) == "function", host.runtime_status().reason)
    local p = authority()
    require_true(type(p) == "table" and p.authorized == true and p.mode == "offline_story" and p.online == false and p.transitioning == false,
      "Host has not authorized offline single-player story mode")
    require_true(type(p.authority) == "string" and #p.authority > 0 and math.type(p.session) == "integer" and p.session >= 0 and math.type(p.generation) == "integer" and p.generation >= 0,
      "Host authorization identity/capability is unknown")
    if expected then
      require_true(p.authority == expected.authority and p.session == expected.session and p.generation == expected.generation,
        "Host authorization/session changed")
    end
    return {authority = p.authority, session = p.session, generation = p.generation}
  end
  function host.context()
    host.ready()
    local permission = authorize()
    local function call(name, ...)
      authorize(permission)
      return vh[name](...)
    end
    local function native(name, ...) return call("native", name, ...) end
    local session = call("session")
    require_true(session == permission.session, "Host/SDK session identity differs")
    -- This inferred native is a secondary refusal check, never authorization.
    require_true(native("PLAYER::IS_PLAYER_ONLINE") == false, "Offline context is not established")
    local flow = call("flow_state")
    require_true(type(flow) == "table" and flow.running == true and flow.ticking == true and flow.busy == false, "Free-roam flow unavailable or busy")
    require_true(call("autosave_running") == false, "Autosave state unavailable or active")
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
    local model = call("model_key", car)
    require_true(math.type(model) == "integer" and model ~= 0, "Unknown model key")
    local parts, full = call("vehicle_parts", car)
    require_true(full == true, "A complete part list is required on this game build")
    schema.list(parts, schema.PARTS)
    local normalized = {}
    for _, part in ipairs(parts) do
      require_true(math.type(part) == "integer" and part > 0 and part <= 0xFFFFFFFF, "Invalid uint32 game part key")
      normalized[#normalized + 1] = string.format("0x%08X", part)
    end
    table.sort(normalized); schema.parts(normalized)
    require_true(call("session") == session, "Session changed while inspecting current car")
    authorize(permission)
    return {entity = car, ped = ped, session = session, model = string.format("0x%016X", model), parts = normalized,
      authorization_authority = permission.authority, authorization_generation = permission.generation}
  end
  function host.mutate(kind, car, part, context)
    require_true(type(context) == "table", "Reviewed host authorization context is required")
    authorize({authority = context.authorization_authority, session = context.session, generation = context.authorization_generation})
    require_true(car ~= nil and car == context.entity, "Mutation must use the reviewed current entity")
    schema.part(part)
    local id = tonumber(part:sub(3), 16)
    if kind == "remove" then return vh.remove_part(car, id) end
    if kind == "add" then return vh.add_part(car, id) end
    error("Unknown part action", 0)
  end
  return host
end
return M
