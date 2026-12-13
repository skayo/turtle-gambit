local address, token = ...

local POSITION_FILE = "/position"
local LONGEST_SILENCE = 90 -- the control server asks for a status every 30 seconds

local FACINGS = { "north", "east", "south", "west" }
local AHEAD = {
  north = { x = 0, z = -1 },
  east = { x = 1, z = 0 },
  south = { x = 0, z = 1 },
  west = { x = -1, z = 0 },
}

local position -- nil until someone sets it

local function shifted(from, x, y, z)
  return { x = from.x + x, y = from.y + y, z = from.z + z, facing = from.facing }
end

local AFTER_MOVE = {
  forward = function(from) return shifted(from, AHEAD[from.facing].x, 0, AHEAD[from.facing].z) end,
  back = function(from) return shifted(from, -AHEAD[from.facing].x, 0, -AHEAD[from.facing].z) end,
  up = function(from) return shifted(from, 0, 1, 0) end,
  down = function(from) return shifted(from, 0, -1, 0) end,
}

local function turned(from, quarters)
  for i, facing in ipairs(FACINGS) do
    if facing == from.facing then
      return { x = from.x, y = from.y, z = from.z, facing = FACINGS[(i - 1 + quarters) % 4 + 1] }
    end
  end
end

local function write(path, text)
  local file = assert(fs.open(path, "w"))
  file.write(text)
  file.close()
end

local function last_fuel_digits()
  return turtle.getFuelLevel() % 100
end

-- A label holds 32 characters, so "120 63 -40 N f11" is a turtle that set out forward with 911 fuel.
local function save(move)
  local text = ("%d %d %d %s"):format(position.x, position.y, position.z, position.facing:sub(1, 1):upper())
  if move then text = text .. " " .. move:sub(1, 1) .. last_fuel_digits() end

  write(POSITION_FILE, text)
  os.setComputerLabel(text)
end

local function parse(text)
  local x, y, z, letter, rest = text:match("^(%-?%d+) (%-?%d+) (%-?%d+) ([NESW])(.*)$")
  if not x then return nil end

  local saved = { x = tonumber(x), y = tonumber(y), z = tonumber(z) }
  for _, facing in ipairs(FACINGS) do
    if facing:sub(1, 1):upper() == letter then saved.facing = facing end
  end
  if rest == "" then return saved end

  local move, fuel_before = rest:match("^ ([fbud])(%d+)$")
  if not move then return nil end
  local spent = (fuel_before - last_fuel_digits()) % 100
  if spent == 0 then return saved end
  if spent ~= 1 then return nil end
  for name, after in pairs(AFTER_MOVE) do
    if name:sub(1, 1) == move then return after(saved) end
  end
end

-- The mod numbers a turtle's commands from 1 each time it loads the turtle.
-- This one waits in line behind any action the last run left unfinished, so the fuel is final once it is answered.
local function was_just_loaded()
  coroutine.wrap(turtle.detect)()
  local _, number = os.pullEvent("turtle_response")
  return number == 1
end

-- A turtle loaded from the world's save goes by its label, since after a crash the file can be ahead of the world.
-- One that stayed in memory goes by the file, since the label can miss the last thing it was asked to do.
local function recall()
  local text
  if was_just_loaded() then
    text = os.getComputerLabel()
  elseif fs.exists(POSITION_FILE) then
    local file = fs.open(POSITION_FILE, "r")
    text = file.readAll()
    file.close()
  end

  position = text and parse(text)
  if position then
    save()
  else
    fs.delete(POSITION_FILE)
  end
end

-- A move costs 1 fuel, so after a restart the fuel tells whether the move it cut off happened.
local function move(name)
  return function()
    save(name)
    local returned = table.pack(turtle[name]())
    if returned[1] then position = AFTER_MOVE[name](position) end
    save()
    return table.unpack(returned, 1, returned.n)
  end
end

-- A turn costs nothing, so nothing would tell whether it happened. Once the turtle is idle, the new label and the turn
-- land in the same tick, and the world is saved with both or with neither.
local function turn(name, quarters)
  return function()
    turtle.detect()
    position = turned(position, quarters)
    save()
    return turtle[name]()
  end
end

local INSPECT = { front = "inspect", up = "inspectUp", down = "inspectDown" }
local PERIPHERAL_SIDE = { front = "front", up = "top", down = "bottom" }

-- The game's own tags do not tell which blocks are peripherals, such as a chest, a machine, or another turtle, and no
-- turtle may dig those. Nor does the game tell which turtle it is.
local function inspect(side)
  local found, block = turtle[INSPECT[side]]()
  local name = PERIPHERAL_SIDE[side]
  if found and peripheral.isPresent(name) then
    block.tags["turtle-gambit:peripheral"] = true
    if peripheral.hasType(name, "turtle") then block.state.id = peripheral.call(name, "getID") end
  end
  return found, block
end

local actions = setmetatable({
  forward = move("forward"),
  back = move("back"),
  up = move("up"),
  down = move("down"),
  turnLeft = turn("turnLeft", -1),
  turnRight = turn("turnRight", 1),
  inspect = function() return inspect("front") end,
  inspectUp = function() return inspect("up") end,
  inspectDown = function() return inspect("down") end,
  setPosition = function(x, y, z, facing)
    position = { x = x, y = y, z = z, facing = facing }
    save()
  end,
  status = function() end,
  callPeripheral = function(side, method, ...)
    if not peripheral.isPresent(side) then return false, "No peripheral to call" end
    return peripheral.call(side, method, ...)
  end,
  -- A turtle that boots beside the drive on this side then installs itself. The control server logs what it sends, so
  -- the token is put in here.
  writeInstaller = function(side)
    local disk = peripheral.call(side, "getMountPath")
    if not disk then return false, "No floppy disk to write to" end
    -- The download fails while the control server is down.
    local line = "while true do shell.run(%q, %q, %q, %q) sleep(5) end"
    write(fs.combine(disk, "startup.lua"), line:format("wget", "run", address .. "/install", token))
    return true
  end,
}, { __index = turtle })

local function perform(command)
  local action = actions[command.action] or error("a turtle has no action called " .. command.action, 0)
  return action(table.unpack(command.arguments))
end

local function json_list(values, first)
  local last = values.n
  while last > first and values[last] == nil do last = last - 1 end
  if last < first then return textutils.empty_json_array end

  local list = {}
  for i = first, last do
    list[#list + 1] = values[i] == nil and textutils.json_null or values[i]
  end
  return list
end

local function look(sides)
  local seen = {}
  for _, side in ipairs(sides) do
    local found, block = inspect(side)
    seen[side] = found and block or textutils.json_null
  end
  return seen
end

local function slots()
  local held = {}
  for slot = 1, 16 do
    held[slot] = turtle.getItemDetail(slot) or textutils.json_null
  end
  return held
end

-- A player can change the equipment by hand, so a status tells it too.
local TELLS_EQUIPMENT = { status = true, equipLeft = true, equipRight = true }

local function equipment()
  local left, right = turtle.getEquippedLeft(), turtle.getEquippedRight()
  return { left = left and left.name, right = right and right.name, advanced = term.isColor() }
end

local function answer(command)
  local outcome = table.pack(pcall(perform, command))
  if outcome[2] == "Terminated" then error("Terminated", 0) end

  local result = {
    id = command.id,
    position = position,
    fuel = turtle.getFuelLevel(),
    slots = slots(),
    selected = turtle.getSelectedSlot(),
  }
  if command.look then
    result.seen = look(command.look)
  elseif TELLS_EQUIPMENT[command.action] then
    -- This takes a tick for each side, so a status that looks at a block to dig goes without it.
    result.equipment = equipment()
  end
  if outcome[1] then
    result.returned = json_list(outcome, 2)
  else
    result.error = outcome[2]
  end
  return result
end

recall()

local socket, problem = http.websocket({
  url = address:gsub("^http", "ws") .. "/turtles/" .. os.getComputerID(),
  headers = { Authorization = "Bearer " .. token },
})
if not socket then error("Could not connect: " .. problem, 0) end
print("Connected to " .. address)

while true do
  local message, reason = socket.receive(LONGEST_SILENCE)
  if not message then
    socket.close()
    error("Disconnected: " .. reason, 0)
  end
  socket.send(textutils.serialiseJSON(answer(textutils.unserialiseJSON(message))))
end
