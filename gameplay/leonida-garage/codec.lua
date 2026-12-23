-- Original strict, bounded JSON for portable collector files. MIT, ImPanick.
local M = { MAX_BYTES = 768 * 1024 }
local kinds = setmetatable({}, {__mode = "k"})
function M.kind(value) return type(value) == "table" and kinds[value] or nil end
local function bad(message) error("Garage JSON: " .. message, 0) end
local function valid_text(s)
  if type(s) ~= "string" or not utf8.len(s) then bad("invalid UTF-8") end
  return s
end
function M.encode(value)
  local active, bytes = {}, 0
  local function emit(s)
    bytes = bytes + #s
    if bytes > M.MAX_BYTES then bad("size limit") end
    return s
  end
  local function quote(s)
    valid_text(s)
    return '"' .. s:gsub('[%z\1-\31\\"]', function(c)
      if c == '"' or c == '\\' then return '\\' .. c end
      return string.format('\\u%04x', c:byte())
    end) .. '"'
  end
  local function encode(v, depth)
    if depth > 20 then bad("depth limit") end
    if type(v) == "string" then return emit(quote(v)) end
    if type(v) == "boolean" then return emit(v and "true" or "false") end
    if type(v) == "number" then
      if math.type(v) ~= "integer" or v < -9007199254740991 or v > 9007199254740991 then bad("safe integers only") end
      return emit(tostring(v))
    end
    if type(v) ~= "table" or active[v] then bad("unsupported value or cycle") end
    active[v] = true
    local count, array, keys = 0, true, {}
    for k in pairs(v) do
      count = count + 1
      if type(k) ~= "number" or math.type(k) ~= "integer" or k < 1 then array = false end
      keys[#keys + 1] = k
    end
    local out = {}
    if array and kinds[v] ~= "object" then
      for i = 1, count do
        if v[i] == nil then bad("sparse list") end
        out[i] = encode(v[i], depth + 1)
      end
      active[v] = nil
      return emit("[") .. table.concat(out, emit(",")) .. emit("]")
    end
    for _, k in ipairs(keys) do if type(k) ~= "string" then bad("object keys must be strings") end end
    table.sort(keys)
    for i, k in ipairs(keys) do out[i] = emit(quote(k) .. ":") .. encode(v[k], depth + 1) end
    active[v] = nil
    return emit("{") .. table.concat(out, emit(",")) .. emit("}")
  end
  local text = encode(value, 0)
  if #text > M.MAX_BYTES then bad("size limit") end
  return text
end
function M.decode(text)
  valid_text(text)
  if #text > M.MAX_BYTES then bad("size limit") end
  local i, n = 1, #text
  local function skip() local _, e = text:find("^[ \r\n\t]*", i); i = (e or i - 1) + 1 end
  local function str()
    if text:sub(i, i) ~= '"' then bad("string expected") end
    i = i + 1
    local out = {}
    while i <= n do
      local c = text:sub(i, i); i = i + 1
      if c == '"' then return valid_text(table.concat(out)) end
      if c == "\\" then
        local e = text:sub(i, i); i = i + 1
        local escapes = {['"']='"', ['\\']='\\', ['/']='/', b='\b', f='\f', n='\n', r='\r', t='\t'}
        if escapes[e] then out[#out + 1] = escapes[e]
        elseif e == "u" then
          local h = text:sub(i, i + 3)
          if #h ~= 4 or h:find("[^%x]") then bad("invalid unicode escape") end
          local cp = tonumber(h, 16); i = i + 4
          if cp >= 0xD800 and cp <= 0xDBFF then
            if text:sub(i, i + 1) ~= "\\u" then bad("unpaired surrogate") end
            local low = text:sub(i + 2, i + 5)
            if #low ~= 4 or low:find("[^%x]") then bad("invalid surrogate") end
            low = tonumber(low, 16)
            if low < 0xDC00 or low > 0xDFFF then bad("unpaired surrogate") end
            cp = 0x10000 + (cp - 0xD800) * 1024 + low - 0xDC00; i = i + 6
          elseif cp >= 0xDC00 and cp <= 0xDFFF then bad("unpaired surrogate") end
          out[#out + 1] = utf8.char(cp)
        else bad("invalid escape") end
      elseif c:byte() < 32 then bad("control character in string")
      else out[#out + 1] = c end
    end
    bad("unterminated string")
  end
  local parse
  parse = function(depth)
    if depth > 20 then bad("depth limit") end
    skip()
    local c = text:sub(i, i)
    if c == '"' then return str() end
    if c == "[" or c == "{" then
      local array, out, seen = c == "[", {}, {}
      kinds[out] = array and "array" or "object"
      local close = array and "]" or "}"
      i = i + 1; skip()
      if text:sub(i, i) == close then i = i + 1; return out end
      while true do
        local k
        if array then k = #out + 1
        else
          skip(); k = str(); skip()
          if seen[k] then bad("duplicate object key") end
          seen[k] = true
          if text:sub(i, i) ~= ":" then bad("colon expected") end
          i = i + 1
        end
        out[k] = parse(depth + 1); skip()
        c = text:sub(i, i); i = i + 1
        if c == close then return out end
        if c ~= "," then bad("comma expected") end
      end
    end
    for literal, value in pairs({["true"]=true, ["false"]=false}) do
      if text:sub(i, i + #literal - 1) == literal then i = i + #literal; return value end
    end
    local number = text:match("^-?%d+", i)
    if number then
      if number:match("^-?0%d") then bad("leading zero") end
      i = i + #number
      local value = tonumber(number)
      if not value or math.type(value) ~= "integer" or value < -9007199254740991 or value > 9007199254740991 then bad("safe integers only") end
      return value
    end
    bad("unsupported token (null and fractional numbers are not used by this format)")
  end
  local result = parse(0); skip()
  if i <= n then bad("trailing content") end
  return result
end
function M.copy(value) return M.decode(M.encode(value)) end
return M
