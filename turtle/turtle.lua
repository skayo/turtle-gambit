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

local EQUIPPED = { left = turtle.getEquippedLeft, right = turtle.getEquippedRight }

-- The side where the turtle wears an upgrade of Advanced Peripherals. Asking what it wears takes a tick, and is needed
-- since a block of the same type beside the turtle would work from its own place.
local function side_wearing(type)
  for side, equipped in pairs(EQUIPPED) do
    if peripheral.hasType(side, type) then
      local worn = equipped()
      if worn and worn.name == "advancedperipherals:" .. type then return side end
    end
  end
end

local POT = "^botanypots:[%w_]+_pot$"
local SOIL_SLOT, SEED_SLOT = 0, 1
local FULLY_GROWN = 15 -- what a comparator beside the pot would give

-- A pot shows a turtle no more than its harvest, and only from below. A Block Reader sees all of it, but only ahead.
local function look_into_pot(state)
  local reader = side_wearing("block_reader")
  local pot = reader and peripheral.call(reader, "getBlockData")
  if not pot or pot.id ~= "botanypots:botany_pot" then return end

  state.soil, state.seed = textutils.json_null, textutils.json_null
  for _, item in ipairs(pot.Items) do
    if item.Slot == SOIL_SLOT then state.soil = item.id end
    if item.Slot == SEED_SLOT then state.seed = item.id end
  end
  state.grown = pot.comparator_level / FULLY_GROWN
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
  if found and side == "front" and block.name:find(POT) then look_into_pot(block.state) end
  return found, block
end

local function equipment()
  local left, right = turtle.getEquippedLeft(), turtle.getEquippedRight()
  return { left = left and left.name, right = right and right.name, advanced = term.isColor() }
end

local SCAN_RADIUS = 8 -- a wider scan costs fuel

local scan -- what the command under way has scanned
local tags_in_scan = {} -- by the name of each block in the last scan

-- Names each kind of block once, and then says how many of which kind follow each other: along x, then z, then y, from
-- the corner where all three are lowest. Kind 0 is air, which the scanner leaves out.
local function packed(blocks)
  local width = 2 * SCAN_RADIUS + 1
  local kinds, number_of, kind_at = {}, {}, {}
  for _, block in ipairs(blocks) do
    local key = block.name .. textutils.serialiseJSON(block.state)
    if not number_of[key] then
      kinds[#kinds + 1] = { name = block.name, state = block.state }
      number_of[key] = #kinds
    end
    local x, y, z = block.x + SCAN_RADIUS, block.y + SCAN_RADIUS, block.z + SCAN_RADIUS
    kind_at[(y * width + z) * width + x] = number_of[key]
  end

  local runs, run = {}, {}
  for i = 0, width ^ 3 - 1 do
    local kind = kind_at[i] or 0
    if kind ~= run[1] then
      run = { kind, 0 }
      runs[#runs + 1] = run
    end
    run[2] = run[2] + 1
  end
  return { radius = SCAN_RADIUS, kinds = kinds, runs = runs }
end

-- A scan spells `c:ores` as `minecraft:block/c:ores`.
local function tags_by_name(blocks)
  local tags = {}
  for _, block in ipairs(blocks) do
    if not tags[block.name] then
      tags[block.name] = {}
      for tag in pairs(block.tags) do tags[block.name][tag:gsub("^minecraft:block/", "")] = true end
    end
  end
  return tags
end

local function scan_around()
  local side = side_wearing("geo_scanner")
  if not side then return false, "No Geo Scanner to scan with" end

  while true do
    local blocks, problem = peripheral.call(side, "scanBlocks", SCAN_RADIUS)
    if blocks then
      scan, tags_in_scan = packed(blocks), tags_by_name(blocks)
      return true
    end
    if problem ~= "scanBlocks is on cooldown" then return false, problem end
    sleep(0.1)
  end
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
  scan = scan_around,
  tagsOf = function(...)
    local tags = {}
    for _, name in ipairs({ ... }) do tags[name] = tags_in_scan[name] end
    return tags
  end,
  callPeripheral = function(side, method, ...)
    if not peripheral.isPresent(side) then return false, "No peripheral to call" end
    return peripheral.call(side, method, ...)
  end,
  -- The bridge of a storage system tells each item with all of its tags. A few hundred of them are too long for one
  -- message, and their names and counts alone are not.
  countItems = function(bridge, filters)
    local counts = {}
    for _, filter in ipairs(filters) do
      for _, item in ipairs(peripheral.call(bridge, "getItems", filter) or {}) do
        counts[item.name] = (counts[item.name] or 0) + item.count
      end
    end
    return counts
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

local function answer(command)
  scan = nil
  local outcome = table.pack(pcall(perform, command))
  if outcome[2] == "Terminated" then error("Terminated", 0) end

  local result = {
    id = command.id,
    position = position,
    fuel = turtle.getFuelLevel(),
    slots = slots(),
    selected = turtle.getSelectedSlot(),
    scan = scan,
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

local LARGEST_MESSAGE = 131072 -- bytes

local function message_with(result)
  -- A mod can return the same table in several places, such as for each list that is empty.
  local encoded, text = pcall(textutils.serialiseJSON, result, { allow_repetitions = true })
  if encoded and #text <= LARGEST_MESSAGE then return text end
  result.returned, result.seen, result.scan = nil, nil, nil
  result.error = encoded and ("The answer is %d bytes long, and a message holds %d"):format(#text, LARGEST_MESSAGE)
    or "The answer cannot be sent: " .. text
  return textutils.serialiseJSON(result)
end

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
  socket.send(message_with(answer(textutils.unserialiseJSON(message))))
end
