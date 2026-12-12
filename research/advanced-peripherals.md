# Advanced Peripherals 1.21.1-0.8.2a: cited inventory for a turtle fleet

Read on 2026-12-12 from the source at git tag `1.21.1-0.8.2a` and from the installed jar.
Nothing in this report was run in the game.

## The findings that change the design

1. A turtle with a player detector upgrade can compute its own absolute position whenever a real player is online in the same dimension, with no GPS hosts.
   `getPlayer(name)` returns the player's absolute `x`, `y`, `z` and the same player's offset from the turtle as `f`, `r`, `u` (section 2.6).
2. The chunky turtle upgrade force loads only the turtle's own chunk by default, has no cap on how many turtles use it, works whether or not a Lua program runs, and survives a restart (section 2.1).
3. The geo scanner method is `scanBlocks(radius)`, not `scan`.
   It is free up to radius 8, costs fuel up to radius 16, and has a 2 second cooldown (section 2.2).
4. The end automata core teleports a turtle to points that the same core saved earlier, at a fuel cost of the square root of the distance.
   A cross dimension warp costs 10,000 to 50,000 fuel and locks the core for 2.8 to 13.9 hours (section 2.4).
5. The end and husbandry automata cores have no crafting recipe.
   A turtle makes them by feeding a weak automata core 10 endermen, or 3 cows, 3 sheep, and 3 chickens (section 4).
6. The ME Bridge and RS Bridge are blocks, not turtle upgrades.
   A turtle parked beside one can pull items from the storage network straight into its own inventory (section 1.6).
7. The peripheral and automata settings are server configs that the pack does not ship, so the mod defaults apply unless the server's admin changed them (section 3).
8. Two hazards came out of the code reading: a turtle that carries the chunky upgrade through a cross dimension teleport hits a thrown exception, and a warp does not check that its destination block is empty (section 6).

## How to read the citations

Path prefixes used below:

- `AP/` is `/private/tmp/claude-501/s/927867156173/scratchpad/ap-src/repo/src/main/java/de/srendi/advancedperipherals/`
- `GEN/` is `/private/tmp/claude-501/s/927867156173/scratchpad/ap-src/repo/src/generated/resources/data/advancedperipherals/`
- `REPO/` is `/private/tmp/claude-501/s/927867156173/scratchpad/ap-src/repo/`
- `CC/` is `/private/tmp/claude-501/s/927867156173/scratchpad/cct-src/repo/projects/common/src/main/java/dan200/computercraft/shared/`
- `CCFORGE/` is `/private/tmp/claude-501/s/927867156173/scratchpad/cct-src/repo/projects/forge/src/main/java/dan200/computercraft/`
- `PACK/` is `~/Documents/curseforge/minecraft/Instances/All the Mods 10 - ATM10/`
- `INSTALL/` is `~/Documents/curseforge/minecraft/Install/`

Three evidence levels appear:

- **Source**: read in the source at the tag, cited as `file:line`.
- **Jar**: confirmed in an installed jar by listing it or disassembling a class with `javap`, without extracting or running it.
- **Derived**: follows from the cited code but was not exercised in the game.

The installed jar matches the tag as far as I checked.
Its manifest says `Implementation-Version: 1.21.1-0.8.2a`, built `2026-10-04T18:16:10`, one minute after the tag commit `e3b0c09`.
All 57 recipe and upgrade JSON files in the jar are byte identical to the source tree.
I disassembled six classes (`GeoScannerPeripheral`, `ChunkyPeripheral`, `CompassPeripheral`, `AutomataWarpingPlugin`, `SingleOperation`, and `PlayerDetectorPeripheral`) and they agree with the source.
The jar's list of peripheral, turtle upgrade, and pocket upgrade classes also matches the source file list.

## 1. What this version registers

### 1.1 Block peripherals

Blocks are registered in `AP/common/setup/APBlocks.java:25-87`.
The Lua type is the string each peripheral class passes to its base class.

| Block id (`advancedperipherals:`) | Lua type | Methods | Source |
|---|---|---|---|
| `peripheral_casing` | none | Crafting ingredient only. | `APBlocks.java:23-36` |
| `chat_box` | `chat_box` | `sendMessage(message, [options])`, `sendFormattedMessage(json, [options])`, `sendToast(options)`, `sendFormattedToast(options)`, `narrateMessage(message, [options])`. Each returns `true` or `nil, error`. Options: `player`, `range`, `prefix`, `brackets`, `bracketsColor`, `utf8`. Fires the `chat` event. | `AP/common/addons/computercraft/peripheral/ChatBoxPeripheral.java:59,252-493,495-545` |
| `distance_detector` | `distance_detector` | `getDistance()`, `calculateDistance()`, `getMaxRange()`, `setMaxRange(n)`, `getDetectionMode()`, `setDetectionMode(...)`, `detectingEntities()`, `detectingBlocks()`, `getLaserVisibility()`, `setLaserVisibility(b)`, `getIgnoreTransparent()`, `setIgnoreTransparency(b)`, `getCalculatePeriodically()`, `setCalculatePeriodically(b)`. | `.../peripheral/DistanceDetectorPeripheral.java:29,132-216` |
| `environment_detector` | `environment_detector` | See section 2.5. | `.../peripheral/EnvironmentDetectorPeripheral.java:56,99-261` |
| `geo_scanner` | `geo_scanner` | `scanBlocks(radius)`, `chunkAnalyze([filter])`. See section 2.2. | `.../peripheral/GeoScannerPeripheral.java:51,75-138` |
| `player_detector` | `player_detector` | See section 2.5. | `.../peripheral/PlayerDetectorPeripheral.java:40,87-276` |
| `energy_detector`, `fluid_detector`, `gas_detector` | `energy_detector`, `fluid_detector`, `gas_detector` | `getTransferRate()`, `getTransferRateLimit()`, `setTransferRateLimit(n)`, `getMaxTransferRate()`, `getLastTransferedId()`, `getReadyTransferId()`. The gas detector's block entity exists only when Mekanism is loaded. | `.../peripheral/BaseDetectorPeripheral.java:14-39`, `EnergyDetectorPeripheral.java:8`, `FluidDetectorPeripheral.java:8`, `GasDetectorPeripheral.java:8`, `AP/common/setup/APBlockEntityTypes.java:32` |
| `block_reader` | `block_reader` | `getBlockName()`, `getBlockState()`, `getBlockData()`, `hasBlockEntity()`, all about the block in front. | `.../peripheral/BlockReaderPeripheral.java:24,43-81` |
| `nbt_storage` | `nbt_storage` | `load()`, `save(data)`. | `.../peripheral/NBTStoragePeripheral.java:24,42-47` |
| `inventory_manager` | `inventory_manager` | `getOwner()`, `size()`, `list()`, `importItem(fromName, [filter])`, `exportItem(toName, [filter])`, `wrapStorageItem(slot)`, `isWearing(index)`, `getEmptySlots()`, `getFreeSlot()`, `getHandSlot()`, `getItemInHand()`, `getItemInOffHand()`. With Curios: `getCuriosSizes()`, `listCurios()`, `importCuriosItem(...)`, `exportCuriosItem(...)`, `wrapCuriosStorageItem(...)`. Acts on a player's inventory. | `.../peripheral/InventoryManagerPeripheral.java:40,110-196`, `AP/common/addons/curios/InventoryManagerCuriosPlugin.java:35-106` |
| `colony_integrator` | `colony_integrator` | 23 read only MineColonies queries such as `getCitizens()`, `getBuildings()`, `getRequests()`, `getWorkOrders()`. The block entity exists only when MineColonies is loaded. | `.../peripheral/ColonyPeripheral.java:41,58-244`, `APBlockEntityTypes.java:27` |
| `me_bridge` | `me_bridge`, also `storage_bridge` and `multi_drive` | Shared storage methods (section 1.6) plus `getCraftingCPUs()` and `getMountPaths()`. The block entity exists only when `ae2` is loaded. | `.../peripheral/MEBridgePeripheral.java:56,84-88,211,522`, `APBlockEntityTypes.java:35` |
| `rs_bridge` | `rs_bridge`, also `storage_bridge` | Shared storage methods plus `getCrafters()`. The block entity exists only when `refinedstorage` is loaded. | `.../peripheral/RSBridgePeripheral.java:45,165-171`, `APBlockEntityTypes.java:38` |
| `smart_rail` | `smart_rail` | `hasCarts()`, `getCarts()`, `getState()`, `setState(...)`, `isActivating()`, `setActivating(b)`. | `.../peripheral/SmartRailPeripheral.java:35,44-95` |

### 1.2 Turtle upgrades

Fourteen upgrade types are registered in `AP/common/setup/CCRegistration.java:37-52` and bound to items in `AP/common/data/TurtleUpgradesProvider.java:30-43`.
The jar holds the same 14 files under `data/advancedperipherals/computercraft/turtle_upgrade/`.

| Upgrade id (`advancedperipherals:`) | Item that equips it | Lua type | Source of the type |
|---|---|---|---|
| `block_reader_turtle` | `advancedperipherals:block_reader` | `block_reader` | `BlockReaderPeripheral.java:24` |
| `chatty_turtle` | `advancedperipherals:chat_box` | `chat_box` | `ChatBoxPeripheral.java:59` |
| `chunky_turtle` | `advancedperipherals:chunk_controller` | `chunky` | `ChunkyPeripheral.java:18` |
| `compass_turtle` | `minecraft:compass` | `compass` | `CompassPeripheral.java:12` |
| `environment_turtle` | `advancedperipherals:environment_detector` | `environment_detector` | `EnvironmentDetectorPeripheral.java:56` |
| `geoscanner_turtle` | `advancedperipherals:geo_scanner` | `geo_scanner` | `GeoScannerPeripheral.java:51` |
| `player_turtle` | `advancedperipherals:player_detector` | `player_detector` | `PlayerDetectorPeripheral.java:40` |
| `saddle_turtle` | `minecraft:saddle` | `saddle` | `SaddlePeripheral.java:43` |
| `weak_automata` | `advancedperipherals:weak_automata_core` | `weak_automata`, also `automata` | `metaphysics/WeakAutomataCorePeripheral.java:21`, `AP/lib/peripherals/AutomataCorePeripheral.java:34-37` |
| `husbandry_automata` | `advancedperipherals:husbandry_automata_core` | `husbandry_automata`, also `automata` | `metaphysics/HusbandryAutomataCorePeripheral.java:17` |
| `end_automata` | `advancedperipherals:end_automata_core` | `end_automata`, also `automata` | `metaphysics/EndAutomataCorePeripheral.java:13` |
| `overpowered_weak_automata` | `advancedperipherals:overpowered_weak_automata_core` | `overpowered_weak_automata`, also `automata` | `metaphysics/OverpoweredWeakAutomataCorePeripheral.java:9` |
| `overpowered_husbandry_automata` | `advancedperipherals:overpowered_husbandry_automata_core` | `overpowered_husbandry_automata`, also `automata` | `metaphysics/OverpoweredHusbandryAutomataCorePeripheral.java:9` |
| `overpowered_end_automata` | `advancedperipherals:overpowered_end_automata_core` | `overpowered_end_automata`, also `automata` | `metaphysics/OverpoweredEndAutomataCorePeripheral.java:9` |

The saddle upgrade lets an entity or player ride the turtle: `capture()`, `release()`, `hasRider()`, `getRider([detailed])`, with events `saddle_capture`, `saddle_release`, and `saddle_control` (`SaddlePeripheral.java:149-195`, `AP/common/setup/CCEvents.java:171-189`).

### 1.3 Pocket upgrades

Seven are registered in `CCRegistration.java:54-61` and bound in `AP/common/data/PocketUpgradesProvider.java:21-27`.

| Upgrade id | Item | Lua type |
|---|---|---|
| `chatty_pocket` | `chat_box` | `chat_box` |
| `colony_pocket` | `colony_integrator` | `colony_integrator` |
| `distance_pocket` | `distance_detector` | `distance_detector` |
| `environment_pocket` | `environment_detector` | `environment_detector` |
| `geoscanner_pocket` | `geo_scanner` | `geo_scanner` |
| `inventory_manager_pocket` | `inventory_manager` | `inventory_manager` |
| `player_pocket` | `player_detector` | `player_detector` |

Pocket peripherals use no fuel by default (`disablePocketFuelConsumption = true`, `AP/common/configuration/PeripheralsConfig.java:368-370`).

### 1.4 Methods every Advanced Peripherals peripheral has

- `getName()`, `setName(name)`, and `getConfiguration()` (`AP/lib/peripherals/BasePeripheral.java:122-141`).
- `getConfiguration()` returns a table with an `operations` entry for each operation the peripheral uses.
  Each entry carries its defaults plus two functions: `getCost(...)` and `getCooldown()`, the remaining cooldown in milliseconds (`AP/common/addons/computercraft/owner/OperationAbility.java:136-145`).
- Peripherals with fuel also have `getFuelLevel()`, `getMaxFuelLevel()`, `getFuelConsumptionRate()`, and `setFuelConsumptionRate(rate)` (`.../owner/FuelAbility.java:88-113`).
  On a turtle these read and spend the turtle's own fuel (`.../owner/TurtleFuelAbility.java:13-41`).
- A peripheral that the server config disables still attaches, but every method except `peripheralDisabled()` throws (`AP/lib/peripherals/DisabledPeripheral.java:25,69-74`).

### 1.5 Other Lua surface

- A global table `advancedperipherals` on every computer and turtle: `getAddonVersions()`, `getMCVersion()`, `getAPVersion()`, `iterPlayerStatKeys()` (`AP/common/addons/computercraft/luaapi/APLuaAPI.java:25-65`, registered at `CCRegistration.java:71`).
- Smart glasses, a wearable computer with a `smartglasses` API and a `smart_glasses` peripheral, plus a smart chestplate (`CCRegistration.java:72`, `AP/common/setup/APItems.java:56-77`).
  None of it runs on a turtle.
- Generic peripherals for other blocks: vanilla beacon and note block, and blocks from Create, Powah, and DimStorage (`AP/common/addons/computercraft/integrations/IntegrationPeripheralProvider.java:13-37`).
  With Mekanism loaded the environment detector gains `getRadiation()` and `getRadiationRaw()` (`AP/common/addons/mekanism/EnvironmentRadiationPlugin.java:14-19`).
  The instance's launch log shows the integrations for create, curios, dimstorage, mekanism, and powah loading (`PACK/logs/latest.log:3057-3061`).

### 1.6 ME Bridge and RS Bridge

Both exist at this tag and both are blocks.
A turtle uses one by standing next to it and wrapping that side.

Shared methods, all from `AP/common/addons/computercraft/peripheral/AbstractStorageSystemPeripheral.java:87-817`:

- State: `isConnected()`, `isOnline()`.
- Lookup: `getItem(filter)`, `getFluid(filter)`, `getChemical(filter)`, `getItems([filter])`, `getFluids([filter])`, `getChemicals([filter])`, `getCraftableItems([filter])`, `getCraftableFluids([filter])`, `getCraftableChemicals([filter])`, `getPatterns([filter])`, `getCells()`, `getDrives()`.
- Moving: `importItem(fromName, [filter])`, `exportItem(toName, [filter])`, and the same pair for fluids and chemicals. Each returns the amount moved.
- Crafting: `craftItem(filter)`, `craftFluid(filter)`, `craftChemical(filter)`, `isCraftable(filter)`, `isCrafting(filter)`, `getCraftingTasks()`, `getCraftingTask(id)`, `cancelCraftingTasks(filter)`.
- Capacity and energy: `getStoredEnergy()`, `getEnergyCapacity()`, `getEnergyUsage()`, `getAverageEnergyInput()`, and the `getMax...`, `getUsed...`, and `getAvailable...` storage counters.

An item filter is a table with `name`, and optionally `count`, `components`, `nbtHash`, `fromSlot`, and `toSlot` (`AP/common/util/inventory/ItemFilter.java:52-84`).

How a turtle receives items:
`fromName` and `toName` are either the name of a peripheral the calling computer can see, or `@` followed by a direction measured from the bridge block (`AP/lib/peripherals/BasePeripheral.java:200-209`).
The direction may be `north`, `south`, `east`, `west`, `up`, `down`, or a side of the bridge such as `front` (`AP/common/util/CoordUtil.java:111-138`).
The bridge then uses the item handler of the block on that side (`AP/common/util/inventory/ItemUtil.java:140-147`).
CC: Tweaked exposes a turtle's inventory as an item handler (`CCFORGE/ComputerCraft.java:159-166`).
So `bridge.exportItem("@up", {name = "minecraft:iron_ingot", count = 64})` fills a turtle that sits on top of the bridge (derived).

Version fit:

- The source was built against Refined Storage 2.0.0 and AE2 19.2.13 (`REPO/gradle.properties:34,43`).
  The instance loads Refined Storage 2.0.9, Refined Storage Mekanism Integration 1.2.0, and AE2 19.2.20 (`PACK/logs/latest.log:692,1066,1069`).
- The RS Bridge is written against the Refined Storage 2 API, for example `com.refinedmods.refinedstorage.api.network.Network` (`RSBridgePeripheral.java:3-13`).
- I checked every class member the Advanced Peripherals jar references in those mods against the installed jars.
  All resolved: 163 into Refined Storage, 201 into AE2, 70 into Mekanism, 5 into Applied Mekanistics, and 518 into CC: Tweaked 1.120.2, with none missing.
  The 27 CC: Tweaked references the script could not resolve are methods inherited from JDK or unpatched Minecraft classes, such as `Map.get` and `Enum.ordinal`.
  The script is `/private/tmp/claude-501/s/927867156173/scratchpad/scripts/linkcheck.py`.
- That proves the bridges link against the installed versions.
  It does not prove they behave correctly, since nothing was run.
- The ME Bridge needs an AE2 channel and draws 10 AE per tick by default (`AP/common/blocks/blockentities/MEBridgeEntity.java:68-69`, `PeripheralsConfig.java:309-314`).
  The RS Bridge draws 10 per tick (`AP/common/blocks/blockentities/RSBridgeEntity.java:42`, `PeripheralsConfig.java:317-322`).

### 1.7 Absent or changed since older versions

- **Peripheral type names are snake_case only.**
  There are no aliases for the old names (the only `getAdditionalTypes` overrides add `automata`, `storage_bridge`, and `multi_drive`).
  The repo's own Lua tests still use the old names and old methods, `peripheral.find("geoScanner")`, `p.scan(3)`, and `peripheral.find("weakAutomata")`, so they are stale (`REPO/src/testMod/server-files/computers/computer/0/tests/peripherals.geoscanner.lua:1-3`, `.../tests/automata.weak.lua:1`).
- **Geo scanner:** `scan`, `cost`, and `getScanCooldown` are gone. Use `scanBlocks` and `getConfiguration().operations.scanBlocks`.
- **End automata:** there is no `points()` and no `getWarpCooldown()`. The list method is `listPoints()` (`AP/common/addons/computercraft/peripheral/plugins/AutomataWarpingPlugin.java:123-127`).
- **Player detector:** there is no `getPlayerPos`. The method is `getPlayer` (`PlayerDetectorPeripheral.java:163-175`).
- **Chat box:** there are no `sendMessageToPlayer` or `sendToastToPlayer` variants. The target player goes in the options table.
- **Redstone Integrator:** not registered. Only commented code and leftover textures remain (`PeripheralsConfig.java:208-212`).
- **AR Controller and AR Goggles:** not registered. Smart glasses replace them.
- **Valkyrien Skies support:** disabled. The files end in `.java.disabled` under `AP/common/addons/valkyrienskies/`, and the `scanShips` and `mountShip` operations are defined but unused.
- **Compass turtle:** only `getFacing()` remains. Precise placing moved to the automata core's `placeBlock`, which requires a compass on the other side.

Source search counts for the removed names (`sendMessageToPlayer`, `getPlayerPos`, `getWarpCooldown`, `getScanCooldown`, `REDSTONE_INTEGRATOR` outside comments) were all zero.

## 2. Turtle upgrades in depth

### 2.1 Chunky turtle

Lua surface: type `chunky`, one method `getRadius()` that returns the configured radius (`ChunkyPeripheral.java:18,34-37`).

**Which chunks.**
The upgrade forces a square of chunks centred on the turtle's chunk, `radius` chunks out in each direction (`AP/common/util/ChunkManager.java:110-118`).
The default radius is 0, which is the turtle's own chunk only.
The config allows 0 to 16 (`PeripheralsConfig.java:353-355`).
The radius is a server setting, not something Lua can change.

**How.**
The mod registers a NeoForge ticket controller named `advancedperipherals:chunkcontroller` and forces each chunk with `ticking = true` (`ChunkManager.java:35,86-89`).
Each chunk controller item gets its own random id, stored in the upgrade's data the first time it is used (`AP/common/addons/computercraft/owner/TurtlePeripheralOwner.java:98-116`).
Every tick the upgrade compares the turtle's chunk with the chunk it last forced, moves the forced square when the turtle has crossed a chunk border, and marks its record as alive (`ChunkyPeripheral.java:39-65`).

**Limit.**
There is none in the mod.
`addForceChunk` checks no count (`ChunkManager.java:100-120`), and the only use of the count is an admin command that prints it (`AP/common/commands/APCommands.java:121-122`).

**Must the turtle be running?**
No Lua program is needed.
The work happens in the upgrade's `update`, which CC: Tweaked calls from the turtle block's server tick whether the computer is on or off (`AP/lib/turtle/PeripheralTurtleUpgrade.java:62-69`, `CC/turtle/core/TurtleBrain.java:121-125`, `CC/turtle/blocks/TurtleBlockEntity.java:104-106`).
The upgrade only acts once its peripheral object exists.
CC: Tweaked builds that object when it creates the turtle's server computer or when an upgrade is set on a placed turtle (`TurtleBlockEntity.java:82-91`, `TurtleBrain.java:486-498`).
I could not settle from these sources whether a turtle that was placed and never switched on builds it.

**After a server restart.**

- NeoForge saves forced chunk tickets in the level and reinstates them on load (jar: `ForcedChunkManager.writeModForcedChunks`, `readModForcedChunks`, and `reinstatePersistentChunks` in `INSTALL/libraries/net/neoforged/neoforge/21.1.268/neoforge-21.1.268-universal.jar`).
- The mod saves its own records in the overworld's data as `advancedperipherals_ForcedChunks` and reloads them with a fresh timestamp (`ChunkManager.java:32,47-59,251-256`).
- On server start it only adjusts chunks if the configured radius changed (`ChunkManager.java:159-202`).
- So the chunk loads, the turtle block ticks, and the upgrade keeps its record alive.
  CC: Tweaked turns the computer back on if it was on at shutdown (`CC/computer/blocks/AbstractComputerBlockEntity.java:109-112,174`).

**When the record stops being refreshed.**
Removing the upgrade or breaking the turtle does not release the chunks at once, because `detach` deliberately does nothing (`ChunkyPeripheral.java:76-87`).
A record that has gone `chunkLoadValidTime` seconds without a tick, 600 by default, is purged by a cleanup that runs every tenth of that time (`ChunkManager.java:75-84,204-224,288-290`).
So chunks stay forced for 10 to 11 minutes after the upgrade stops ticking.
The turtle's own chunk cannot unload while the record is alive.

**Moving with radius 0.**
CC: Tweaked refuses a move into an unloaded chunk with "Cannot leave loaded world" (`CC/turtle/core/TurtleMoveCommand.java:84`).
NeoForge adds the forced ticket at distance 2 (jar: `iconst_2` in `ForcedChunkManager.forceChunk`), and Minecraft gives that ticket level 31 where 33 is a fully loaded chunk (jar: `DistanceManager.addRegionTicket` and `ChunkLevel` in the 1.21.1 client jar).
So the chunks next to the forced one should already be loaded, and the upgrade forces the new chunk on the next tick (derived; I did not trace how Minecraft spreads ticket levels to neighbours).

### 2.2 Geo scanner

Type `geo_scanner`.
The turtle version spends turtle fuel at a fixed consumption rate of 1 (`GeoScannerPeripheral.java:62-64`).

**`scanBlocks(radius)`** (`GeoScannerPeripheral.java:75-84,140-168`):

- Scans a cube, not a sphere: every block from `-radius` to `+radius` on each axis, skipping air (`AP/common/util/ScanUtil.java:12-23`).
- Returns a list with one table for each block: `name`, `tags`, `item` when the block has an item, `state`, then `x`, `y`, `z`, `f`, `r`, `u` (`AP/common/util/LuaConverter.java:258-271`, `AP/common/util/CoordUtil.java:180-204`).
- `x`, `y`, `z` are offsets from the turtle along the world axes.
  `f`, `r`, `u` are the same offset in the turtle's frame: forward, right, up.
- The turtle itself is in the list at offset 0.
- Returns `nil, "Radius is exceed max value"` above radius 16, and `nil, "scanBlocks is on cooldown"` during the cooldown (`GeoScannerPeripheral.java:79-81`, `OperationAbility.java:85-91`).

**Cost and cooldown** (`AP/common/addons/computercraft/operations/SphereOperation.java:14,53-65`):

| Radius | Fuel |
|---|---|
| 1 to 8 | 0 |
| 9 | 330 |
| 12 | 1,821 |
| 16 | 5,274 |
| above 16 | refused |

The formula is `floor(((2r+1)^3 - 17^3) * 0.17)`.
The cooldown is 2,000 ms after every scan, free or not.
Cooldowns use wall clock time and are stored in the upgrade's data (`OperationAbility.java:28-38`).
A radius 8 scan can return up to 4,913 tables and a radius 16 scan up to 35,937.

**`chunkAnalyze([filter])`** (`GeoScannerPeripheral.java:86-138`):

- Counts matching blocks in the turtle's whole chunk, top to bottom, and returns a table of block id to count.
- With no filter it counts blocks in the `c:ores` tag.
  A filter starting with `#` is a block tag, and any other filter is one block id.
- It is free and shares the `scanBlocks` cooldown.

### 2.3 Automata cores: tiers, costs, and methods

Tiers (`AP/common/addons/computercraft/operations/AutomataCoreTier.java:7-10`, and the peripheral classes cited in section 1.2):

| Core | Interaction radius | Max fuel consumption rate |
|---|---|---|
| Weak | 2 | 2 |
| Husbandry, End | 4 | 3 |
| Overpowered weak | 4 | 3 |
| Overpowered husbandry, overpowered end | 6 | 4 |

`setFuelConsumptionRate(n)` multiplies every fuel cost by `2^(n-1)` and divides every cooldown by `n` (`FuelAbility.java:69-75`).

Every operation follows the same sequence (`OperationAbility.java:77-129`):
it refuses if on cooldown, then spends the fuel, then acts, then starts the cooldown.
The fuel is spent and the cooldown starts even when the action itself fails.

Operation defaults (`AP/common/addons/computercraft/operations/SingleOperation.java:15-25`, confirmed in the jar):

| Operation | Cooldown | Fuel | Used by |
|---|---|---|---|
| `dig` | 1,000 ms | 1 | `digBlock` |
| `useOnBlock` | 5,000 ms | 1 | `useOnBlock` |
| `updateBlock` | 500 ms | 1 | `updateBlock` |
| `accurePlace` | 1,000 ms | 1 for each block of offset beyond 1, on each axis | `placeBlock` |
| `suck` | 1,000 ms | 1 | `collectItems`, `collectSpecificItem` |
| `useOnAnimal` | 2,500 ms | 10 | `useOnAnimal` |
| `captureAnimal` | 50,000 ms | 100 | `captureAnimal` |
| `warp` | 1,000 ms times count | count times floor(sqrt(distance)) | `warpToPoint` |
| `preparePortal` | 3,000 ms | 600 | `preparePortalWarp` |
| `activePortal` | 60,000 ms | 1 | `activePortalWarp` |

A new core starts with a cooldown already running for any operation whose first cooldown is 6,000 ms or more, which means `captureAnimal` and `activePortal` (`OperationAbility.java:54-75`, `AP/lib/LibConfig.java:30-31`).

**All automata cores** (weak, husbandry, end, and the overpowered three):

- `digBlock([{sneak, yaw, pitch}])` digs the block the turtle looks at, using the item in the selected slot as the tool.
  It returns `true, "block"` or `false, reason`.
  One call may only make progress, so hard blocks need several calls (`plugins/AutomataBlockHandPlugin.java:56-77`, `AP/common/util/fakeplayer/APFakePlayer.java:241-293`).
- `useOnBlock([{sneak, yaw, pitch}])` right clicks with the selected item (`AutomataBlockHandPlugin.java:79-97`).
- `placeBlock({x, y, z, anchor, front, top, text, backText})` places the selected block at an offset of up to 3 on each axis and can write sign text.
  It needs a compass upgrade on the other side (`AutomataBlockHandPlugin.java:168-207`, `PeripheralsConfig.java:326-334`).
- `updateBlock({yaw, pitch, text, backText})` rewrites a sign. It also needs the compass (`AutomataBlockHandPlugin.java:110-152`).
- `lookAtBlock([{yaw, pitch}])` and `lookAtEntity([{yaw, pitch}])` are free and have no cooldown.
  They return the target's name and tags with `x`, `y`, `z`, `f`, `r`, `u` offsets (`plugins/AutomataLookPlugin.java:33-91`).
- `scanItems()` is free and lists dropped items within the interaction radius.
  `collectItems([count])` and `collectSpecificItem(itemId, [count])` pick them up (`plugins/AutomataItemSuckPlugin.java:37-41,79-136`).
- `chargeTurtle([fuel])` turns energy from an item in the selected slot into turtle fuel at 575 FE for each fuel point, and returns `true, fuelAdded` (`plugins/AutomataChargingPlugin.java:25-53`, `AP/common/configuration/MetaphysicsConfig.java:24`).

**Weak core only:** `feedSoul()` feeds the entity in front to a second weak automata core held in the selected slot (`plugins/AutomataSoulFeedingPlugin.java:20-34`).

**Husbandry cores:** `useOnAnimal([opts])`, `inspectAnimal([opts])`, `searchAnimals([detailed])`, `captureAnimal([opts])`, `releaseAnimal()`, `getCapturedAnimal([detailed])` (`plugins/AutomataEntityHandPlugin.java:45-107`, `plugins/AutomataEntityTransferPlugin.java:91-145`).

**End cores:** the warp methods in section 2.4.

**Overpowered cores** do not wear the tool down, but each successful action has a 0.2% chance of destroying the core (`AP/lib/peripherals/AutomataCorePeripheral.java:100-109`, `AutomataBlockHandPlugin.java:72-74`, `MetaphysicsConfig.java:29`).
They add nothing to warping.

### 2.4 Warp points and teleporting

All from `AP/common/addons/computercraft/peripheral/plugins/AutomataWarpingPlugin.java`.

**Points.**

- `savePoint(name)` saves the turtle's current dimension and position under `name` (lines 93-107).
  There is no way to save coordinates the turtle is not standing on.
- A core holds at most 64 points (`MetaphysicsConfig.java:28`).
- `listPoints()` returns names only (lines 123-127). `deletePoint(name)` removes one (lines 109-121).
- `distanceToPoint(name)` returns the Manhattan distance, or -1 for a point in another dimension (lines 168-181).
- The points live in the upgrade's data, which is written onto the item when the core is taken off (`AP/lib/turtle/PeripheralTurtleUpgrade.java:35-43`, `AP/common/util/DataComponentUtil.java:97-109`).
  So a core can save a point on one turtle and warp a different turtle there (derived).

**`warpToPoint(name)`** (lines 129-155):

- Same dimension: no range limit beyond the world border and build height (`TurtlePeripheralOwner.java:139-148`).
  Fuel is `floor(sqrt(Manhattan distance))`, so 31 fuel for 1,000 blocks and 100 fuel for 10,000.
  The cooldown is 1,000 ms.
- Another dimension: allowed.
  Fuel and cooldown both scale with a fixed count for the destination: 10,000 for the overworld, 20,000 for the nether, 50,000 for the end, and 10,000 for any other dimension (lines 81-85, 298-307, and `SingleOperation.java:21`).
  That is 10,000 to 50,000 fuel and a cooldown of 10,000,000 to 50,000,000 ms, which is 2.8 to 13.9 hours.
  The pack's fuel limits are 20,000 for a normal turtle and 100,000 for an advanced one (`PACK/config/computercraft-server.toml:206,210`), so only an advanced turtle can afford a warp to the end.
- `estimateWarpCost(name)` returns the fuel figure including the consumption rate multiplier (lines 157-166).
- Before moving, the core force loads the destination chunk under its own id (line 143).
  NeoForge loads a newly forced chunk at once (jar: `ServerLevel.getChunk` inside `ForcedChunkManager.forceChunk`), which CC: Tweaked's teleport needs (`CC/turtle/core/TurtleBrain.java:243`).
  Nothing refreshes that record afterwards, so the chunk stays forced for 10 to 11 minutes and is then released, unless a chunky upgrade on the same turtle is holding it.

**Portal warps** (lines 206-296, and `AP/common/entity/TurtleEnderPearl.java:46-55,79-112,160-194`):

- `preparePortalWarp([direction])` sends a probe one block `front`, `up`, or `down`.
  If a portal is there, it returns `{name, pos = {x, y, z}, facing, costs, canSpawn, warpId}` for the far side.
  `pos` is an absolute position in the destination dimension.
  Otherwise it returns `nil, "NO_PORTAL_FOUND"`.
- `activePortalWarp(warpId)` moves the turtle to that position.
  The probe expires about 5 seconds after it settles.
- By the operation table this route costs 600 fuel plus 1, with cooldowns of 3 and 60 seconds.
  The `costs` field in the returned table shows the 10,000 to 50,000 figure, but the `activePortal` operation ignores that count (`SingleOperation.java:24,45-47`).

### 2.5 Compass, environment detector, player detector, chat box

**Compass** (type `compass`): `getFacing()` returns `north`, `south`, `east`, or `west` (`CompassPeripheral.java:27-30`; jar: `Direction.toString` returns the lower case name).
It also unlocks `placeBlock` and `updateBlock` on an automata core on the other side.
The item is a vanilla compass.

**Environment detector** (type `environment_detector`, `EnvironmentDetectorPeripheral.java:99-261`):

- `getBiome()`, `getDimension()`, `listDimensions()`, `getTime()`, `getMoon()`.
- `getBlockLightLevel()`, `getSkyLightLevel()`, `getDayLightLevel()`.
- `isRaining()`, `isThunder()`, `isSunny()`, `isSlimeChunk()`, `canSleepHere()`, `canPlayerSleep(name)`.
- `scanEntities(radius, [detailed], [filter])` returns living entities in a cube with `x`, `y`, `z`, `f`, `r`, `u` offsets, `id`, `uuid`, `name`, `health`, and more.
  It uses the same radius, fuel, and cooldown numbers as the geo scanner (`SphereOperation.java:15`).
- It gives no absolute coordinates.

**Player detector** (type `player_detector`, `PlayerDetectorPeripheral.java:87-276`):

- `getOnlinePlayers()` lists names.
- `getPlayer(name, [detailed])` returns the player's absolute `x`, `y`, `z`, the offsets `f`, `r`, `u` from the turtle, and with `detailed` the player's `dimension`, inventory, and respawn point.
- `getPlayersInRange(range)`, `getPlayersInCubic(x, y, z)`, `getPlayersInCoords(pos1, pos2)`, and the `isPlayer...` and `isPlayers...` forms of each.
- `getPlayerStat(name, statId, ...)`.
- Events `player_join`, `player_leave`, `player_changed_dimension`, and `player_death` (`AP/common/setup/CCEvents.java:65-118`).
- By default it has unlimited range, sees players in other dimensions, and returns exact positions (`PeripheralsConfig.java:219-248`).
- It uses no fuel and has no cooldown.

**Chat box** (type `chat_box`):

- The five send methods in section 1.1, with a 1,000 ms cooldown between sends (`AP/common/addons/computercraft/operations/SimpleFreeOperation.java:13`).
- A `chat` event with `uuid, name, message, isHidden, utf8Message` for every chat line (`ChatBoxPeripheral.java:522-545`).
- A chat line that starts with `$` is hidden from other players and still reaches chat boxes with `isHidden = true` (`AP/common/events/Events.java:108-111,133-136`).
- By default it has unlimited range and works across dimensions (`PeripheralsConfig.java:161-169`).
- It gives a turtle a command channel through game chat, and nothing about position.

### 2.6 Can a turtle learn its facing or its absolute position?

**Facing: yes, five ways.**

| Upgrade | How | Condition |
|---|---|---|
| Compass | `getFacing()` | none |
| Geo scanner | Compare `x`, `z` with `f`, `r` on any scanned block beside the turtle. | a block within the radius that is not air and not directly above or below |
| Any automata core | `lookAtBlock()` returns both sets of offsets for the block in front. | a block within reach |
| Environment detector | `scanEntities` returns both sets of offsets. | a living entity nearby |
| Player detector | See below. | a player online |

`f`, `r`, `u` are the offset projected on the turtle's front, right, and up (`CoordUtil.java:199-204`, `AP/common/addons/computercraft/owner/IPeripheralOwner.java:115-147`).
Right is east when the turtle faces north, south when it faces east, west when it faces south, and north when it faces west (`IPeripheralOwner.java:126-129`).

**Absolute position: yes, with the player detector.**

`getPlayer` writes the player's absolute position and then the turtle frame offset from the turtle's block centre (`PlayerDetectorPeripheral.java:186,192-194,228-231`):

```java
boolean showAbsCoords = true;
...
if (showAbsCoords) {
    CoordUtil.putXYZCoords(info, x, y, z);
}
CoordUtil.putFRUCoords(info, x - selfPos.x, y - selfPos.y, z - selfPos.z, owner.getOrientation());
```

With the facing known, the turtle's block centre is:

- `cx = p.x - (p.f * frontX + p.r * rightX)`
- `cz = p.z - (p.f * frontZ + p.r * rightZ)`
- `cy = p.y - p.u`

The block position is the floor of each.
Without a known facing there are four candidates, and only the true one lands on a block centre unless the player stands exactly on a matching grid line (derived).

Conditions:

- A real player must be online. Fake players are filtered out (`PlayerDetectorPeripheral.java:332-334`).
- The player must be in the turtle's dimension, or the numbers are meaningless.
  `getPlayer(name, true)` returns the player's `dimension` to check against (`LuaConverter.java:167`).
- The server must not have set `enablePlayerPosFunction = false`, which makes `getPlayer` throw, or `enablePlayerPosRandomError = true`, which blurs positions beyond 100 blocks (`PlayerDetectorPeripheral.java:69-73,196-227`).

**Other routes to an absolute position.**

- The end automata core's `preparePortalWarp` returns the absolute position on the far side of a portal (section 2.4).
- Item tables that the mod returns include the item's full `components` (`LuaConverter.java:318-336`).
  An end automata core that has saved a point carries the point's dimension and position in its `stored_data` component.
  So a core lying on the ground, read by another core's `scanItems()`, should reveal where its points are (derived; I did not check the exact table shape).

**Routes that do not work.**

- The block reader's `getBlockData()` saves the block entity with `saveWithId`, which adds the type id but not `x`, `y`, `z` (`BlockReaderPeripheral.java:66-68`; jar: `BlockEntity.saveWithId` calls `saveId`, and only `saveMetadata` writes the position).
- The chat box, compass, environment detector, and geo scanner return no absolute coordinates.

## 3. Config defaults and what the pack overrides

### 3.1 Where the settings live

The mod registers four config files under `Advancedperipherals/` (`AP/common/configuration/APConfig.java:12,28-41`):

| File | Type | In the pack? |
|---|---|---|
| `general.toml` | common | Yes, all defaults (`PACK/config/Advancedperipherals/general.toml:1-18`) |
| `world.toml` | common | Yes, one override (below) |
| `peripherals.toml` | server | No |
| `metaphysics.toml` | server | No |

The peripherals and metaphysics configs are server type (`PeripheralsConfig.java:400-402`, `MetaphysicsConfig.java:49-51`).
On NeoForge 21.1.268 a server config is read from `<instance>/config/<path>` and can be overridden per world from `<world>/serverconfig/<path>`.
The evidence is the readme text inside `ServerLifecycleHooks.class` in the installed NeoForge jar: "Any server configs put in this folder will override the corresponding server config from `<instance path>/config/<config path>`."
Server configs load when a world starts, so the file should be written on a server's first start (derived).
This instance has an empty `saves` folder, so the two files were never generated here, and the pack shipped neither.
The pack's `defaultconfigs` folder has nothing for the mod either.

So the defaults below apply on a fresh server.
The real values are in `config/Advancedperipherals/peripherals.toml` and `metaphysics.toml` on the server, or under the world's `serverconfig` folder, which I could not read.

**The one pack override:** `givePlayerBookOnJoin = false` in `world.toml`, against a default of `true` (`PACK/config/Advancedperipherals/world-1.toml.bak:4`, `AP/common/configuration/WorldConfig.java:23`).
The launch log shows NeoForge filling in the rest of that file (`PACK/logs/latest.log:2258`).

### 3.2 `peripherals.toml` defaults

All from `AP/common/configuration/PeripheralsConfig.java`.

| Section | Key | Default | Range | Line |
|---|---|---|---|---|
| Chat_Box | `enableChatBox` | true | | 155-157 |
| Chat_Box | `defaultChatBoxPrefix` | "AP" | | 158-160 |
| Chat_Box | `chatBoxMaxRange` | -1 (unlimited) | -1 to 30,000,000 | 161-163 |
| Chat_Box | `chatBoxMessageSize` | 1024 | 0 to 8192 | 164-166 |
| Chat_Box | `chatBoxMultiDimensional` | true | | 167-169 |
| Chat_Box | `chatBoxBroadcast` | true | | 170-172 |
| Chat_Box | `chatBoxPreventRunCommand` | false | | 173-175 |
| Chat_Box | `chatBoxWrapCommand` | true | | 176-178 |
| Distance_Detector | `enableDistanceDetector` | true | | 185-187 |
| Distance_Detector | `distanceDetectorRange` | 64 | 0 and up | 188-190 |
| Distance_Detector | `maxUpdateRate` | 2 | 1 to 100 | 191-194 |
| Environment_Detector | `enableEnvironmentDetector` | true | | 198-200 |
| Geo_Scanner | `enableGeoScanner` | true | | 204-206 |
| Player_Detector | `enablePlayerDetector` | true | | 216-218 |
| Player_Detector | `playerDetMaxRange` | -1 (unlimited) | -1 and up | 219-221 |
| Player_Detector | `enablePlayerEvents` | true | | 222-224 |
| Player_Detector | `enablePlayerPosFunction` | true | | 225-227 |
| Player_Detector | `showSpectators` | true | | 228-230 |
| Player_Detector | `morePlayerInformation` | true | | 231-233 |
| Player_Detector | `playerDetMultiDimensional` | true | | 234-236 |
| Player_Detector | `enablePlayerPosRandomError` | false | | 237-239 |
| Player_Detector | `playerPosRandomErrorAmount` | 1000 | 0 and up | 240-242 |
| Player_Detector | `playerPosPreciseMaxRange` | 100 | 0 and up | 243-245 |
| Player_Detector | `playerSpyStatistics` | true | | 246-248 |
| Energy, Fluid, Gas detectors | `enable...Detector` | true | | 252-275 |
| Block_Reader | `enableBlockReader` | true | | 279-281 |
| NBT_Storage | `enableNBTStorage`, `nbtStorageMaxSize` | true, 1,048,576 | | 285-290 |
| Inventory_Manager | `enableInventoryManager`, `enableItemsTransfer` | true, true | | 294-299 |
| Colony_Integrator | `enableColonyIntegrator` | true | | 303-305 |
| ME_Bridge | `enableMeBridge`, `mePowerConsumption` | true, 10 | 0 and up | 309-314 |
| RS_Bridge | `enableRsBridge`, `rsPowerConsumption` | true, 10 | 0 and up | 317-322 |
| Compass_Turtle | `enableCompassTurtle` | true | | 326-328 |
| Compass_Turtle | `compassAccurePlaceRadius` | 3 | 0 to 8 | 329-331 |
| Compass_Turtle | `compassAccurePlaceFreeRadius` | 1 | 0 to 4 | 332-334 |
| Saddle_Turtle | `enableSaddleTurtle`, `allowSaddleTurtleCapturePlayer` | true, true | | 338-343 |
| Chunky_Turtle | `enableChunkyTurtle` | true | | 347-349 |
| Chunky_Turtle | `chunkLoadValidTime` | 600 seconds | 60 and up | 350-352 |
| Chunky_Turtle | `chunkyTurtleRadius` | 0 | 0 to 16 | 353-355 |
| Powered_Peripherals | `enablePoweredPeripherals` | false | | 359-361 |
| Pocket_Peripherals | `disablePocketFuelConsumption` | true | | 368-370 |
| Smart_Chest | `disableSmartChestplate` | false | | 374-376 |

With `enablePoweredPeripherals = false`, block peripherals such as a placed geo scanner pay no fuel (`.../owner/BlockEntityFuelAbility.java:37-40`).
Turtle upgrades pay turtle fuel because the pack sets `need_fuel = true` (`PACK/config/computercraft-server.toml:202`, `TurtleFuelAbility.java:23-26`).

The `Operations` section holds the cooldowns and costs:

- For each single operation a subsection with `Cooldown` and `Cost` (`SingleOperation.java:84-89`): `dig`, `useOnBlock`, `updateBlock`, `suck`, `useOnAnimal`, `captureAnimal`, `warp`, `accurePlace`, `preparePortal`, `activePortal`, `mountShip`, with the defaults in section 2.3.
- `scanBlocksCooldown` 2000, `scanBlocksMaxFreeRadius` 8, `scanBlocksMaxCostRadius` 16, `scanBlocksExtraBlockCost` 0.17, and the same four for `scanEntities` (`SphereOperation.java:14-15,36-39`).
- `chatMessageCooldown` 1000 and `saddleCaptureCooldown` 5000 (`SimpleFreeOperation.java:13-14,24-26`).

### 3.3 `metaphysics.toml` defaults

All from `AP/common/configuration/MetaphysicsConfig.java:24-31` and `AutomataCoreTier.java:7-10,36-37`.

| Key | Default | Range |
|---|---|---|
| `energyToFuelRate` | 575 | 575 and up |
| `enableWeakAutomataCore` | true | |
| `enableEndAutomataCore` | true | |
| `enableHusbandryAutomataCore` | true | |
| `endAutomataCoreWarpPointLimit` | 64 | 1 and up |
| `overpoweredAutomataBreakChance` | 0.002 | 0 to 1 |
| `tier1AutomataCoreInteractionRadius` / `...MaxFuelConsumptionRate` | 2 / 2 | 1 to 64 / 1 to 32 |
| `tier2AutomataCore...` | 4 / 3 | same |
| `overpoweredTier1AutomataCore...` | 4 / 3 | same |
| `overpoweredTier2AutomataCore...` | 6 / 4 | same |

### 3.4 `general.toml` and `world.toml` defaults

- `enableDebugMode` false (`AP/common/configuration/GeneralConfig.java:19`).
- `isInitialCooldownEnabled` true and `initialCooldownSensitiveLevel` 6000 (`AP/lib/LibConfig.java:30-31`).
- `enableUnsafe` false and `ignoreTurtlePeripheralItemNBT` false, the second marked unused (`AP/common/configuration/UnsafeConfig.java:11-12`).
- `enableVillagerStructures` true, `givePlayerBookOnJoin` true, `villagerStructureWeight` 10, `enableWanderingTraderTrades` true, `enableComputerScientistTrades` true (`WorldConfig.java:22-26`).

## 4. Crafting recipes

All from `GEN/recipe/`, and byte identical in the jar.
A tag is written with a leading `#`.
Each recipe makes one item.

| Item | Pattern | Key |
|---|---|---|
| Peripheral Casing | `IBI / BRB / IBI` | I `#c:ingots/iron`, B `minecraft:iron_bars`, R `#c:storage_blocks/redstone` |
| Chunk Controller | `IRI / RAR / IRI` | I `#c:ingots/iron`, R `#c:dusts/redstone`, A `minecraft:ender_eye` |
| Geo Scanner | `DMD / DCD / ROR` | D `#c:gems/diamond`, M `computercraft:wired_modem_full`, C casing, R `#c:storage_blocks/redstone`, O `minecraft:observer` |
| Weak Automata Core | `RAR / DSD / RLR` | R `#c:storage_blocks/redstone`, A casing, D `#c:gems/diamond`, S `minecraft:soul_lantern`, L `minecraft:potion` holding `minecraft:long_regeneration` |
| Overpowered Weak, End, or Husbandry Core | shapeless | the matching core plus `minecraft:nether_star` |
| Chat Box | `PPP / PAP / PGP` | P `#minecraft:logs`, A casing, G `#c:ingots/gold` |
| Player Detector | `SSS / SAS / SRS` | S `minecraft:smooth_stone`, A casing, R `#c:storage_blocks/redstone` |
| Environment Detector | `WSW / LAL / WCW` | W `#minecraft:wool`, S `#minecraft:saplings`, L `#minecraft:leaves`, A casing, C `#c:crops` |
| Block Reader | `IRI / MAO / IRI` | I `#c:ingots/iron`, R `#c:storage_blocks/redstone`, M `computercraft:wired_modem_full`, A casing, O `minecraft:observer` |
| ME Bridge | `FIF / IAI / FIF` | F `ae2:fluix_block`, I `ae2:interface`, A casing. Loads only with `ae2`. |
| RS Bridge | `PXP / ECR / PIP` | P `refinedstorage:advanced_processor`, X `#refinedstorage:external_storages`, E `#refinedstorage:exporters`, C casing, R `#refinedstorage:importers`, I `refinedstorage:interface`. Loads only with `refinedstorage`. |

Files: `peripheral_casing.json`, `chunk_controller.json`, `geo_scanner.json`, `weak_automata_core.json`, `overpowered_weak_automata_core.json`, `overpowered_end_automata_core.json`, `overpowered_husbandry_automata_core.json`, `chat_box.json`, `player_detector.json`, `environment_detector.json`, `block_reader.json`, `me_bridge.json`, `rs_bridge.json`.
The ingredient ids and tags in the two bridge recipes and the wired modem exist in the installed Refined Storage, AE2, and CC: Tweaked jars.

**Compass upgrade:** no recipe from the mod. The upgrade item is a vanilla `minecraft:compass` (`GEN/computercraft/turtle_upgrade/compass_turtle.json`).

**End and husbandry automata cores:** no recipe file exists for either.
A turtle with a weak automata core equipped selects a second weak automata core and calls `feedSoul()` on the mob in front.
Ten endermen turn the held core into an end automata core.
Three cows, three sheep, and three chickens turn it into a husbandry automata core.
Only a fake player can feed a core, so a real player cannot do this by hand (`AP/common/items/WeakAutomataCore.java:38-51,76-111`).

**KubeJS changes:** none that name the mod or CC: Tweaked.
A search of `PACK/kubejs` for `advancedperipherals`, `advanced_peripherals`, `computercraft`, and `cctweaked` found only two Portuguese language files and one tag line that lets a hoe turtle harvest Mystical Agriculture crops (`PACK/kubejs/server_scripts/mods/MysticalAgriculture/Tags.js:48`).
No folder under `PACK/kubejs/data`, `PACK/datapacks`, or `PACK/defaultconfigs` is named for either mod.

**A server side banlist exists.**
The pack ships a script that, on a dedicated server only, reads `server_banlist_config.json` from the server's root and can block item use, replace banned block entities with a sign, and remove recipes (`PACK/kubejs/server_scripts/banlist_script.js:14-37,70-90`, `PACK/kubejs/server_scripts/Tweaks/remove_recipes_from_banlist.js`).
Its default lists are empty.
I could not read the server's copy.

## 5. Equipping and swapping upgrades from Lua

```lua
turtle.select(slot)                 -- the slot holding the upgrade item
local ok, err = turtle.equipLeft()  -- or turtle.equipRight()
local geo = peripheral.wrap("left") -- or peripheral.find("geo_scanner")
```

- A turtle has two upgrade sides, left and right.
- `equipLeft` and `equipRight` take one item from the selected slot, put the old upgrade's item back in the inventory, and return `true` or `false, "Not a valid upgrade"` (`CC/turtle/core/TurtleEquipCommand.java:20-45`, `CC/turtle/apis/TurtleAPI.java:665-688`).
  With an empty slot selected they just remove the upgrade.
- `turtle.getEquippedLeft()` and `turtle.getEquippedRight()` return the equipped item's details (`TurtleAPI.java:700-720`).
- So a turtle can carry any number of upgrade items and swap them at run time, two at a time.
- An upgrade keeps its data when it comes off: saved warp points, cooldowns, the fuel consumption rate, and the chunk loading id travel on the item (`PeripheralTurtleUpgrade.java:35-53`, `AP/common/setup/APDataComponents.java:46-61`).
  A used item therefore no longer stacks with an unused one, and swapping does not reset a cooldown.
- Taking off the chunk controller leaves its chunks forced for 10 to 11 minutes (section 2.1).
- An automata core digs and uses blocks with the item in the selected inventory slot, so it does not need a pickaxe on the other side (`TurtlePeripheralOwner.java:124-126`).

## 6. Hazards found in the code

All four are derived from the cited code and were not exercised.

1. **Chunky upgrade plus a cross dimension teleport throws.**
   CC: Tweaked keeps the same upgrade peripheral object when a turtle moves (`CC/turtle/blocks/TurtleBlockEntity.java:321-327`; `TurtleBrain.java:559-582` runs only when the computer is created or an upgrade is set).
   After a teleport to another dimension, the chunky upgrade's next tick asks to release its old chunk in the new dimension (`ChunkyPeripheral.java:49-58`).
   The chunk manager then throws `IllegalArgumentException("Incorrect dimension! ...")` (`ChunkManager.java:135-136`).
   Nothing between that call and the block's tick catches it (`PeripheralTurtleUpgrade.java:62-69`, `TurtleBrain.java:121-125`, `TurtleBlockEntity.java:104-106`).
   In vanilla Minecraft an exception in a block's tick stops the server.
   Both `warpToPoint` to another dimension and `activePortalWarp` take this path.
   If the old and new chunk coordinates happen to match, there is no exception, but the new chunk is not forced.
2. **A warp does not check the destination block.**
   A normal turtle move checks that the target is air or replaceable (`CC/turtle/core/TurtleMoveCommand.java:41-45`).
   The warp calls the teleport directly after checking only world bounds and the world border (`AutomataWarpingPlugin.java:142-154`, `TurtlePeripheralOwner.java:139-153`), and the teleport sets the turtle block over whatever is there (`TurtleBrain.java:260`).
   Two turtles that warp to the same saved point would collide.
3. **A failed warp still costs fuel and starts the cooldown** (`OperationAbility.java:101-128`, `AutomataWarpingPlugin.java:144-147`).
   For a cross dimension warp that is up to 50,000 fuel and 13.9 hours.
4. **The environment detector's enable check reads the wrong flag.**
   `isEnabled` returns `enableEnergyDetector` (`EnvironmentDetectorPeripheral.java:94-97`).
   Both flags default to true, so it only matters if a server turns one off.

## 7. Docs cross check

I read three pages of the 0.8 docs at `docs.advanced-peripherals.de` on 2026-12-12.
Where they differ, the source at this tag wins.

| Page | Docs say | Source at the tag |
|---|---|---|
| Geo scanner | `scanBlocks(radius)`, `chunkAnalyze(filter)`, type `geo_scanner` | Same. The docs give no radius, cost, or cooldown numbers. |
| Chunky turtle | "This turtle has no functions or events." | It has `getRadius()` (`ChunkyPeripheral.java:34-37`). |
| End automata | `points()` and `getWarpCooldown()` | Neither exists. The list method is `listPoints()`, and the cooldown comes from `getConfiguration().operations.warp.getCooldown()`. |

## 8. What I could not verify

- **The server's settings.**
  The server's `peripherals.toml`, `metaphysics.toml`, world `serverconfig` folder, and `server_banlist_config.json` are not on this machine.
  Every default in section 3 and every "by default" in section 2 depends on them.
- **Anything at run time.**
  No game was started.
  The bridge check proves linking only.
- **The four hazards in section 6**, and what the pack's crash handling mods do with a throwing block tick.
- **A never started chunky turtle.**
  Whether a turtle that was placed and never switched on force loads its chunk.
- **Vanilla behaviour I leaned on without reading its source:** how ticket levels spread to neighbouring chunks, which portals move the probe entity, and whether a non player entity can create a nether portal exit.
- **The jar against the source, class by class.**
  I compared all 57 data files and disassembled six classes, not all 515.
- **Exact Lua table shapes** for `getConfiguration()`, item `components`, and the storage bridge results.
- **Other mods' block data.**
  Whether any block entity in the pack stores its own position where the block reader could read it.
- **The docs beyond the three pages in section 7.**
