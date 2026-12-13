-- Keeps a turtle running the control server's newest turtle program.
-- `wget run <address>/install <token>` saves this file as /startup.lua, and then it runs at every boot.

local ADDRESS = "{address}"
local TOKEN_FILE = "/token"
local LONGEST_WAIT = 60

local function read(path)
  local file = assert(fs.open(path, "r"))
  local text = file.readAll()
  file.close()
  return text
end

local function write(path, text)
  local file = assert(fs.open(path, "w"))
  file.write(text)
  file.close()
end

local function download(path)
  local response, problem = http.get(ADDRESS .. path)
  if not response then error("Could not download " .. path .. ": " .. problem, 0) end
  local text = response.readAll()
  response.close()
  return text
end

local token = ...
if token then
  write(TOKEN_FILE, token)
  write("/startup.lua", download("/install"))
else
  token = read(TOKEN_FILE)
end

local wait = 1
while true do
  local started = os.clock()
  local _, problem = pcall(function()
    local program = assert(load(download("/turtle.lua"), "=turtle.lua", "t", _ENV))
    program(ADDRESS, token)
  end)
  if problem == "Terminated" then return end
  print(problem)

  if os.clock() - started > LONGEST_WAIT then wait = 1 end
  sleep(wait)
  wait = math.min(wait * 2, LONGEST_WAIT)
end
