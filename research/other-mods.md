# Other mods in All the Mods 10 version 8.7 that help or hinder a turtle fleet

Read on 2026-12-12 from the pack install, the mod jars, and each mod's source at the installed version.
CC: Tweaked itself and Advanced Peripherals are left to the other reports.

## What matters most

1. Under the settings this pack ships, FTB Chunks stops force loading a team's chunks when the last team member logs out.
   The pack ships no FTB Chunks server config and no FTB Ranks file, so the mod defaults apply, and the default mode needs a permission that no default rank grants.
   A server admin can change this with one config line or one rank permission.
2. The pack removes the recipe for Mekanism's Anchor Upgrade, and it stops PneumaticCraft chunk loading 300 seconds after the owner logs out.
3. Two chunk loaders in the pack have no owner test in the code I read: the Railcraft World Spike (a turtle can place it, it loads 3 by 3 chunks, and it needs no fuel) and the Mekanism Dimensional Stabilizer (5 by 5 chunks, needs power).
   The Applied Energistics 2 Spatial Anchor, the Immersive Engineering Resonanz Observer, and the Nature's Aura World Eye are also craftable chunk loaders, but I did not read their code for an owner test.
4. A turtle acts in the world as a fake player that carries its owner's UUID and name.
   With FTB Chunks defaults it can dig and place in unclaimed land and in its owner's claim, and it is blocked in another team's claim.
   A turtle placed by a turtle inherits the same owner.
   A turtle with no owner is blocked in claims unless the claiming team opts in.
5. An Ender Storage ender chest keeps its frequency when broken and placed again, and it exposes a normal item inventory, so a roaming turtle can use one as a supply line.
   DimStorage's Dimensional Chest behaves the same way.
6. Mekanism's Digital Miner can be configured, started, and stopped from a computer, and PneumaticCraft drones can be commanded through a Drone Interface.
7. Crash Utilities removes every dropped item in the world when more than 1000 are loaded, checked every 5 minutes, so the fleet must not leave items on the ground.

## How the evidence was gathered

- Pack install: `~/Documents/curseforge/minecraft/Instances/All the Mods 10 - ATM10`.
  Paths below that start with `config/`, `kubejs/`, `defaultconfigs/`, or `mods/` are inside that folder.
- Jars were read as zip files, never run.
  Lua method names come from a script that reads each class file's `@LuaFunction` annotations: `/private/tmp/claude-501/s/927867156173/scratchpad/scripts/luascan.py`, with output in `/private/tmp/claude-501/s/927867156173/scratchpad/out/`.
- A second script searched all 495 jars in `mods/` for the three chunk loading calls (`TicketController`, `setChunkForced`, `addRegionTicket`): `/private/tmp/claude-501/s/927867156173/scratchpad/scripts/needlescan.py`, with output in `/private/tmp/claude-501/s/927867156173/scratchpad/out/chunkload-scan.txt`.
- Source was read at the tag that matches the jar where a tag exists.
  FTB Chunks `v2101.1.25`, FTB Ranks `v2101.1.5`, Mekanism `v1.21.1-10.7.19.85`, PneumaticCraft `8.2.24`, DimStorage `9.1.1`, and Railcraft `1.2.18` match the jars exactly.
  Ender Storage (branch `1.21.1`, the repository has no tags) and Entangled (branch `neoforge-1.21`, which declares version 1.3.21) have no matching tag, so those are branch heads.
- Mekanism, PneumaticCraft, Immersive Engineering, and Extreme Reactors do not use `@LuaFunction`, so their method names come from the sources named in their sections.
- The pack was installed on a client.
  It holds no world, so nothing here shows what the live server's admins have changed.

## 1. ComputerCraft integration in other mods

Peripheral type names below are the string constants found in each peripheral class or its registration class.
None of this was run in the game.

### Mekanism 10.7.19.85

**Which blocks.**
Mekanism attaches a peripheral to each block type declared with `withComputerSupport(name)`, and the name is the peripheral type.
`TileEntityMekanism.getComputerName()` returns that name ([TileEntityMekanism.java#L1639-L1645](https://github.com/mekanism/Mekanism/blob/v1.21.1-10.7.19.85/src/main/java/mekanism/common/tile/base/TileEntityMekanism.java#L1639-L1645)).
[MekanismBlockTypes.java](https://github.com/mekanism/Mekanism/blob/v1.21.1-10.7.19.85/src/main/java/mekanism/common/registries/MekanismBlockTypes.java) has 61 such lines.
Factories add their own as tier plus type plus `Factory` ([Factory.java#L64](https://github.com/mekanism/Mekanism/blob/v1.21.1-10.7.19.85/src/main/java/mekanism/common/content/blocktype/Factory.java#L64)), and Mekanism Generators adds 11 more ([GeneratorsBlockTypes.java](https://github.com/mekanism/Mekanism/blob/v1.21.1-10.7.19.85/src/generators/java/mekanism/generators/common/registries/GeneratorsBlockTypes.java)).
So most machines, tanks, bins, energy cubes, and multiblock ports are peripherals, but not every block is: a block type without that line has none.

Type names that matter here: `digitalMiner`, `teleporter`, `quantumEntangloporter`, `dimensionalStabilizer`, `formulaicAssemblicator`, `logisticalSorter`, `electricPump`, `qioDriveArray`, `qioImporter`, `qioExporter`, `qioDashboard`, `qioRedstoneAdapter`.
Tiered blocks prefix the tier, as in `basicBin` or `ultimateEnergyCube` ([BlockType.java#L140-L146](https://github.com/mekanism/Mekanism/blob/v1.21.1-10.7.19.85/src/main/java/mekanism/common/content/blocktype/BlockType.java#L140-L146)).

**Method list.**
The jar ships its own method table at `data/mekanism/computer_help/methods.csv` inside `mods/Mekanism-1.21.1-10.7.19.85.jar` (776 rows, extracted to `/private/tmp/claude-501/s/927867156173/scratchpad/jar-mekanism/data/mekanism/computer_help/methods.csv`).
Every method name below is copied from that file.

**Setters need Public security.**
Methods marked "Requires Public Security" in that file throw "Setter not available due to machine security not being public." unless the machine's security mode is Public ([TileEntityMekanism.java#L1647-L1651](https://github.com/mekanism/Mekanism/blob/v1.21.1-10.7.19.85/src/main/java/mekanism/common/tile/base/TileEntityMekanism.java#L1647-L1651)).

**Digital Miner** (`digitalMiner`, 33 methods, methods.csv lines 157 to 189).
- Control: `start`, `stop`, `reset`, `isRunning`, `getState`, `getToMine`.
- Area: `setRadius`, `getRadius`, `getMaxRadius`, `setMinY`, `getMinY`, `setMaxY`, `getMaxY`.
  These setters need the miner stopped or reset first.
- Filters: `addFilter`, `removeFilter`, `getFilters`.
  Filters are built with the global `mekanismFilterHelper` ([CCCapabilityHelper.java#L42-L43](https://github.com/mekanism/Mekanism/blob/v1.21.1-10.7.19.85/src/main/java/mekanism/common/integration/computer/computercraft/CCCapabilityHelper.java#L42-L43)): `createMinerItemFilter`, `createMinerModIdFilter`, `createMinerTagFilter`.
- Options: `setSilkTouch`, `getSilkTouch`, `setAutoEject`, `getAutoEject`, `setAutoPull`, `getAutoPull`, `setInverseMode`, `getInverseMode`, `setInverseModeReplaceTarget`, `getInverseModeReplaceTarget`, `clearInverseModeReplaceTarget`, `setInverseModeRequiresReplacement`, `getInverseModeRequiresReplacement`.
- Inventory and energy: `getItemInSlot`, `getSlotCount`, `getEnergyItem`, `getEnergyUsage`.
- Pack settings: radius limit 32 blocks and 80 ticks per block before upgrades (`config/Mekanism/general.toml:119-131`).
- The pack replaces the miner's recipe with one that needs vibranium ingots, a Robit, and a Teleportation Core (`kubejs/server_scripts/mods/Mekanism/Recipes.js:35-49`).

**Teleporter** (`teleporter`, 12 methods, lines 744 to 755): `createFrequency`, `setFrequency`, `getFrequency`, `getFrequencies`, `hasFrequency`, `getActiveTeleporters`, `getStatus`, `getEnergyItem`, and four frequency colour methods.
The table has no method that triggers a teleport.
It moves entities, and a turtle is a block, so it does not move turtles.

**Quantum Entangloporter** (`quantumEntangloporter`, 17 methods, lines 668 to 684): `createFrequency`, `setFrequency`, `getFrequency`, `getFrequencies`, `hasFrequency`, `getBufferItem`, and buffer getters for fluid and chemical.
`setFrequency` needs a public frequency, and `createFrequency` makes one as the block's owner.

**Dimensional Stabilizer** (`dimensionalStabilizer`, 7 methods, lines 190 to 196): `enableChunkLoadingFor(radius)`, `disableChunkLoadingFor(radius)`, `setChunkLoadingAt(x, z, load)`, `toggleChunkLoadingAt(x, z)`, `isChunkLoadingAt(x, z)`, `getChunksLoaded`, `getEnergyItem`.
Radius is 1 to 2 and x, z are minus 2 to 2, so a computer can switch each of the 25 chunks on and off.

**Shared by most machines.**
`getEnergy`, `getMaxEnergy`, `getEnergyNeeded`, `getEnergyFilledPercentage`, `getDirection`, `getRedstoneMode`, `setRedstoneMode`, `getComparatorLevel` (lines 421 to 428), plus side configuration (`getMode`, `setMode`, `setEjecting`, lines 520 to 528), ejector colours (lines 503 to 514), `getInstalledUpgrades`, `getSupportedUpgrades`, `getOwnerName`, `getOwnerUUID`, `getSecurityMode`.

**Formulaic Assemblicator** (`formulaicAssemblicator`, lines 347 to 367): `craftSingleItem`, `craftAvailableItems`, `fillGrid`, `emptyGrid`, `encodeFormula`, `setAutoMode`, `setStockControl`, `hasRecipe`.
This is a computer driven crafter that could stand in for a crafty turtle at a base.

### PneumaticCraft: Repressurized 8.2.24

**A computer can command a drone.**
The Drone Interface block is a peripheral of type `drone_interface` ([DroneInterfaceBlockEntity.java#L809-L811](https://github.com/TeamPneumatic/pnc-repressurized/blob/8.2.24/src/main/java/me/desht/pneumaticcraft/common/thirdparty/computer_common/DroneInterfaceBlockEntity.java#L809-L811)).
The drone must be running the Computer Control program piece, whose area must contain a Drone Interface that no other drone holds ([DroneAICC.java#L40-L57](https://github.com/TeamPneumatic/pnc-repressurized/blob/8.2.24/src/main/java/me/desht/pneumaticcraft/common/thirdparty/computer_common/DroneAICC.java#L40-L57)).
One interface holds one drone.
The interface queues `droneConnected` and `droneDisconnected` events (same file, `setDrone`, lines 818 to 823).
The pack keeps the integration on (`config/pneumaticcraft/thirdparty.cfg:7`).

The 58 methods, from the `new LuaMethod("...")` lines of that file:

| Group | Methods |
|---|---|
| Connection and state | `isConnectedToDrone`, `getDronePressure`, `getDronePosition`, `getDronePositionVec`, `getDroneName`, `getOwnerName`, `getOwnerID`, `getUpgrades`, `exitPiece` |
| Run an action | `getAllActions`, `setAction`, `getAction`, `abortAction`, `isActionDone`, `forgetTarget`, `evaluateCondition` |
| Area | `addArea`, `removeArea`, `clearArea`, `getAreaTypes`, `showArea`, `hideArea` |
| Item, liquid, and text filters | `addWhitelistItemFilter`, `addBlacklistItemFilter`, `clearWhitelistItemFilter`, `clearBlacklistItemFilter`, `addWhitelistLiquidFilter`, `addBlacklistLiquidFilter`, `clearWhitelistLiquidFilter`, `clearBlacklistLiquidFilter`, `addWhitelistText`, `addBlacklistText`, `clearWhitelistText`, `clearBlacklistText` |
| Action options | `setBlockOrder`, `setSide`, `setSides`, `setDropStraight`, `setUseCount`, `setCount`, `setIsAndFunction`, `setOperator`, `setUseMaxActions`, `setMaxActions`, `setSneaking`, `setCanSteal`, `setRightClickType`, `setPlaceFluidBlocks`, `setRequiresTool`, `setCheckLineOfSight`, `setAllowStandbyPickup`, `setEmittingRedstone`, `setRenameString`, `setCraftingGrid`, `setSignText`, `setSignBack` |
| Variables | `setVariable`, `getVariable` |

`setAction` takes a program piece name and assumes the `pneumaticcraft` namespace when none is given (lines 600 to 625).
The registered pieces include `dig`, `place`, `harvest`, `pickup_item`, `drop_item`, `inventory_import`, `inventory_export`, `liquid_import`, `liquid_export`, `goto`, `teleport`, `crafting`, `block_right_click`, `entity_attack`, `standby`, and `logistics` ([ModProgWidgetTypes.java](https://github.com/TeamPneumatic/pnc-repressurized/blob/8.2.24/src/main/java/me/desht/pneumaticcraft/common/registry/ModProgWidgetTypes.java)).
`getAllActions` returns the ones a computer may run.

**Other blocks.**
Every PneumaticCraft block entity that implements `ILuaMethodProvider` gets a peripheral ([PneumaticTilePeripheral.java#L52-L60](https://github.com/TeamPneumatic/pnc-repressurized/blob/8.2.24/src/main/java/me/desht/pneumaticcraft/common/thirdparty/computercraft/PneumaticTilePeripheral.java#L52-L60)).
I did not list their methods.

### Create 6.0.10

Eighteen peripheral classes are in `mods/create-1.21.1-6.0.10.jar` under `com/simibubi/create/compat/computercraft/implementation/peripherals/` (scan output: `/private/tmp/claude-501/s/927867156173/scratchpad/out/luascan-create-1.21.1-6.0.10.jar.txt`).
Create's own pages: <https://wiki.createmod.net/users/cc-tweaked-integration/logistics/packager> and its siblings.

| Block | Type | Methods | Events |
|---|---|---|---|
| Packager | `Create_Packager` | `makePackage`, `list`, `getItemDetail`, `getAddress`, `setAddress`, `getPackage` | `package_created`, `package_received` |
| Repackager | `Create_Repackager` | same six as the Packager | `package_repackaged`, `package_received` |
| Frogport | `Create_Frogport` | `setAddress`, `getAddress`, `getConfiguration`, `setConfiguration`, `list`, `getItemDetail` | `package_sent`, `package_received` |
| Postbox | `Create_Postbox` | same six as the Frogport | |
| Stock Ticker | `Create_StockTicker` | `stock`, `getStockItemDetail`, `requestFiltered(address, filter...)`, `list`, `getItemDetail` | |
| Redstone Requester | `Create_RedstoneRequester` | `request`, `setRequest`, `setCraftingRequest`, `getRequest`, `getConfiguration`, `setConfiguration`, `setAddress`, `getAddress` | |
| Table Cloth shop | `Create_TableClothShop` | `isShop`, `getAddress`, `setAddress`, `getPriceTagItem`, `setPriceTagItem`, `getPriceTagCount`, `setPriceTagCount`, `getWares`, `setWares` | |
| Train Station | `Create_Station` | `assemble`, `disassemble`, `setAssemblyMode`, `isInAssemblyMode`, `getStationName`, `setStationName`, `isTrainPresent`, `isTrainImminent`, `isTrainEnroute`, `getTrainName`, `setTrainName`, `hasSchedule`, `getSchedule`, `setSchedule`, `canTrainReach`, `distanceTo` | |
| Train Signal | `Create_Signal` | `getState`, `isForcedRed`, `setForcedRed`, `listBlockingTrainNames`, `getSignalType`, `cycleSignalType` | `train_signal_state_change` |
| Train Observer | `Create_TrainObserver` | `isTrainPassing`, `getPassingTrainName` | `train_passing`, `train_passed` |
| Sequenced Gearshift | `Create_SequencedGearshift` | `rotate`, `move`, `isRunning` | |
| Rotation Speed Controller | `Create_RotationSpeedController` | `setTargetSpeed`, `getTargetSpeed` | |
| Creative Motor | `Create_CreativeMotor` | `setGeneratedSpeed`, `getGeneratedSpeed` | |
| Speedometer | `Create_Speedometer` | `getSpeed` | `speed_change` |
| Stressometer | `Create_Stressometer` | `getStress`, `getStressCapacity` | `stress_change`, `overstressed` |
| Sticker | `Create_Sticker` | `isExtended`, `isAttachedToBlock`, `extend`, `retract`, `toggle` | |
| Display Link | `Create_DisplayLink` | `setCursorPos`, `getCursorPos`, `getSize`, `isColor`, `isColour`, `write`, `writeBytes`, `clearLine`, `clear`, `update` | |
| Nixie Tube | `Create_NixieTube` | `setText`, `setTextColour`, `setTextColor`, `setSignal` | |

A package object returned by `getPackage` has `isEditable`, `getAddress`, `setAddress`, `list`, `getItemDetail`, `getOrderData`.
The event names are string constants in the jar, and I matched each to its block by the class that holds it, not by reading the code that fires it.
The Stock Ticker's `requestFiltered` lets a base computer order items out of a Create logistics network to a named address.

### Immersive Engineering 12.4.2

Peripherals are built from callback classes in `blusunrize/immersiveengineering/common/util/compat/computers/generic/` inside `mods/ImmersiveEngineering-1.21.1-12.4.2-194.jar` (listing: `/private/tmp/claude-501/s/927867156173/scratchpad/out/ie-callbacks.txt`).
The registry class `Callbacks` attaches them to these multiblocks, with these names: `crusher`, `arc_furnace`, `bottling_machine`, `diesel_generator`, `exavator` (the excavator, spelled that way in the jar), `fermenter`, `squeezer`, `mixer`, `refinery`, `assembler`, `auto_workbench`, `silo`, `sawmill`.
It also covers the three capacitors, `floodlight`, `current_transformer`, `sample_drill`, and `tesla_coil`.

The methods are mostly status reads.
- Shared callback classes hold `getEnabled`, `setEnabled`, `getEnergyStored`, and `getMaxEnergyStored`.
  I did not check which machines receive them.
- Most processing machines: `isRunning`.
- Excavator: its own class holds only `isRunning`.
- Core Sample Drill: `getSampleProgress`, `isSamplingFinished`, `getVeinNames`, `getVeinIntegrities`, `getVeinWeights`, `getVeinSaturations`, `reset`.
- Automatic Workbench: `selectRecipe`, `unselectRecipe`, `getAvailableRecipes`, `getSelectedRecipe`.
- Assembler: `isValidRecipe`, `getRecipeInputStack`.
- Crusher: `getInputQueueElement`, `getQueueSize`.
- Mixer: `getFluid`, `getCapacity`, `getNumFluids`.
- Floodlight: `setEnabled`, `turnAroundXZ`, `turnAroundY`, `canTurn`, `waitUntilTurnable`.
- Tesla Coil: `setRSMode`, `setPowerMode`.

Inventory and tank methods are declared with a placeholder (`getDescStack`, `getDescFluid`), and the code swaps `Desc` for a slot name when it registers them.
I did not resolve the final names, or which face of a multiblock a computer must touch.
The mod also links its bundled redstone connector to computers.

### Extreme Reactors 2.4.28 through ZeroCore 2

Three computer port blocks are peripherals.
Names and methods are string constants in `mods/ExtremeReactors2-1.21.1-2.4.28.jar`, in the three `...ComputerPeripheral` classes.

| Port | Type string | Methods |
|---|---|---|
| Reactor Computer Port | `extremereactor-reactorComputerPort` | Control: `setActive`, `setControlRodLevel`, `setAllControlRodLevels`, `setControlRodsLevels`, `setControlRodName`, `doEjectWaste`, `doEjectFuel`. Reads: `getActive`, `getEnergyStored`, `getEnergyCapacity`, `getEnergyProducedLastTick`, `getFuelTemperature`, `getCasingTemperature`, `getFuelAmount`, `getFuelAmountMax`, `getWasteAmount`, `getFuelReactivity`, `getFuelConsumedLastTick`, `getNumberOfControlRods`, `getControlRodLevel`, `getControlRodsLevels`, `getControlRodName`, `getControlRodLocation`, `isActivelyCooled`, `getCoolantAmount`, `getCoolantAmountMax`, `getCoolantType`, `getHotFluidAmount`, `getHotFluidAmountMax`, `getHotFluidType`, `getHotFluidProducedLastTick`, `getEnergyStats`, `getFuelStats`, `getHotFluidStats`, `getCoolantFluidStats`, `getVariant`, `getEnergyStoredAsText` |
| Turbine Computer Port | `extremereactor-turbineComputerPort` | Control: `setActive`, `setFluidFlowRateMax`, `setVentNone`, `setVentOverflow`, `setVentAll`, `setInductorEngaged`. Reads: `getActive`, `getRotorSpeed`, `getEnergyStored`, `getEnergyCapacity`, `getEnergyProducedLastTick`, `getFluidFlowRate`, `getFluidFlowRateMax`, `getFluidFlowRateMaxMax`, `getFluidAmountMax`, `getInputAmount`, `getInputType`, `getOutputAmount`, `getOutputType`, `getNumberOfBlades`, `getBladeEfficiency`, `getRotorMass`, `getInductorEngaged`, `getEnergyStats`, `getVariant`, `getEnergyStoredAsText` |
| Energizer Computer Port | `extremereactor-energizerComputerPort` | `getActive`, `setActive`, `getEnergyStored`, `getEnergyCapacity`, `getEnergyIoLastTick`, `getEnergyInsertedLastTick`, `getEnergyExtractedLastTick`, `getEnergyStats`, `getEnergyStatsAsText` |

ZeroCore 2 adds shared multiblock methods: `mbIsConnected`, `mbIsAssembled`, `mbIsDisassembled`, `mbIsPaused`, `mbGetMultiblockControllerTypeName`, `mbGetMinimumCoordinate`, `mbGetMaximumCoordinate` (class `MultiblockComputerPeripheral` in `mods/ZeroCore2-1.21.1-2.4.21.jar`).

### The minor ones

| Jar | Peripheral types | What a computer can do |
|---|---|---|
| `ars_controle-1.21.1-1.6.16.jar` | `warping_spell_prism`, `scroll_holder` | Prism: `setTarget`, `setTargetWithLevel`, `target`, `sourceNeeded`. Scroll holder: `target`. |
| `createaddition-1.7.2.jar` | `electric_motor`, `servo_motor`, `modular_accumulator`, `portable_energy_interface`, `redstone_relay`, `digital_adapter` | Motor: `setSpeed`, `stop`, `getSpeed`, `rotate`, `translate`, `getStressCapacity`, `getEnergyConsumption`. Servo: `setTargetAngle`, `getAngle`, `assemble`, `disassemble`, plus speed and angle limits. Accumulator: `getEnergy`, `getCapacity`, `getPercent`. Digital adapter: text lines (`print`, `clear`, `setLine`) and reads of nearby Create parts (`getKineticSpeed`, `getKineticStress`, `setTargetSpeed`, `getPulleyDistance`, `getBearingAngle`, `gotoElevatorFloor`). |
| `Draconic-Evolution-1.21.1-3.1.4.633.jar` | `draconic_rf_storage`, `flow_gate`, `draconic_reactor` | Energy pylon: `getEnergyStored`, `getMaxEnergyStored`, `getTransferPerTick`. Flow gate: `getFlow`, `setOverrideEnabled`, `setFlowOverride`, `setSignalHighFlow`, `setSignalLowFlow`. Reactor: `getReactorInfo`, `chargeReactor`, `activateReactor`, `stopReactor`, `toggleFailSafe`. |
| `enderio-8.2.14-beta.jar` | none | Only a bundled redstone provider (`EIOBundledRedstoneProvider`). |
| `energymeter-neoforge-1.21.1-0.6.0.jar` | `energymeter` | Reads only: `getEnergyRate`, `getTotalEnergy`, `getTransferLimit`, `getData`, and 12 more getters. Events `energymeter_changed`, `energymeter_removed`. |
| `logisticsnetworks-1.21.1-1.18.1.jar` | `logistics_computer` | Reads only: `listNetworks`, `getChannels`, `getNodes`, `getGraph`, `watch`, `unwatch`, `getFlow`. Event `logistics_flow`. |
| `ModularBees-1.21.1-3.4-neoforge.jar` | `modularbees:hive` | `getBeesCount`, `getBeeInfo`. |
| `MoreRed-CCT-Compat-1.21.1-1.3.0.jar` | none | Carries bundled redstone between More Red cables and computers. |
| `neovitae-1.21.1-1.1.55.jar` | nine, such as `neovitae:ara_vitae`, `neovitae:master_ritual_stone`, `neovitae:sanguine_crafter` | Status reads only, such as `getEssence`, `getProgress`, `isActive`. |
| `supplementaries-1.21.1-4.1.4-neoforge.jar` | `cannon`, `speaker_block` | Cannon: `setYaw`, `setPitch`, `setPower`, `ignite`, and matching getters. Speaker: `setMessage`, `setVolume`, `activate`. |

Full method lists are in the `luascan-*.txt` files in `/private/tmp/claude-501/s/927867156173/scratchpad/out/`.

## 2. Chunk loading

### FTB Chunks 2101.1.25 force loading

**The pack ships no server config for it.**
FTB Chunks reads pack defaults from `config/ftbchunks-world.snbt` and admin overrides from `world/serverconfig/ftbchunks-world.snbt` ([FTBChunksWorldConfig.java#L23-L29](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/FTBChunksWorldConfig.java#L23-L29)).
The pack's `config/` folder holds `ftbchunks-client.snbt` and no `ftbchunks-world.snbt`, and neither `config/` nor `defaultconfigs/` holds any FTB Ranks file.
The public pack repository has neither file as well (checked on `main` of <https://github.com/AllTheMods/ATM-10>).
So the mod's built in defaults apply unless the server's admins changed them.

**Limits, from the mod defaults.**

```java
IntValue MAX_CLAIMED_CHUNKS = CLAIMING.addInt("max_claimed_chunks", 500)
        .comment("Max claimed chunks.", "You can override this with FTB Ranks 'ftbchunks.max_claimed' permission");
IntValue MAX_FORCE_LOADED_CHUNKS = FORCE_LOADING.addInt("max_force_loaded_chunks", 25)
        .comment("Max force loaded chunks.", "You can override this with FTB Ranks 'ftbchunks.max_force_loaded' permission");
```

([FTBChunksWorldConfig.java#L70-L71 and L86-L87](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/FTBChunksWorldConfig.java#L70-L87).)
The installed jar holds the same numbers (500 and 25 in `dev/ftb/mods/ftbchunks/FTBChunksWorldConfig.class`).
These are per player.
A party uses the limits of its member with the largest limits, because `party_limit_mode` defaults to `LARGEST` (same file, lines 80 to 81, and [PartyLimitMode.java](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/data/PartyLimitMode.java)).
`hard_team_claim_limit` and `hard_team_force_limit` default to 0, which means no hard limit (lines 78 to 79 and 90 to 91).
Each limit also adds a per team "extra chunks" number (lines 137 to 151).
I did not check how that number is set.

**Force loaded chunks do not stay loaded while the whole team is offline, by default.**

```java
EnumValue<ForceLoadMode> FORCE_LOAD_MODE = FORCE_LOADING.addEnum("force_load_mode", ForceLoadMode.NAME_MAP)
        .comment("Control how force-loaded chunks work.","NEVER: only allow chunk force-loading if the owning team has at least one online player.","ALWAYS: always allow force-loading, even if no players are online.","DEFAULT: allow force-loading IF the team has at least one player with the 'ftbchunks.chunk_load_offline' FTB Ranks permission.");
```

([FTBChunksWorldConfig.java#L84-L85](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/FTBChunksWorldConfig.java#L84-L85).)
The default value is `DEFAULT` ([ForceLoadMode.java#L10](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/data/ForceLoadMode.java#L10)).
The permission is read with a fallback of false:

```java
static boolean canPlayerOfflineForceload(ServerPlayer player) {
    // note: purely checking the player's own permission here; not interested in server defaults or party data
    return player != null && PermissionsHelper.getChunkLoadOffline(player, false);
}
```

(Same file, lines 153 to 156.)
When the last online member of a team logs out and the team cannot force load offline, FTB Chunks releases the team's chunk tickets ([FTBChunks.java#L262-L269](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/FTBChunks.java#L262-L269)), and it takes them again when the first member logs in (lines 242 to 247).
FTB Ranks creates three default ranks, `member`, `vip`, and `admin`, and sets no `ftbchunks` permission on any of them ([RankManagerImpl.java#L259-L275](https://github.com/FTBTeam/FTB-Ranks/blob/v2101.1.5/common/src/main/java/dev/ftb/mods/ftbranks/impl/RankManagerImpl.java#L259-L275)).

Three things make it work offline:
- the server sets `force_load_mode: "always"` in `world/serverconfig/ftbchunks-world.snbt`;
- the server grants `ftbchunks.chunk_load_offline: true` to a rank in `world/serverconfig/ftbranks/ranks.snbt`;
- another member of the same party stays online.

Other settings that can take force loading away: `max_idle_days_before_unforce` (default 0, off; lines 88 to 89), and Crash Utilities' purge of loaded chunks for players absent for 7 days, which the pack ships switched off (`config/crashutilities-server.toml:33-38`).
FTB Chunks force loads with full chunk ticks ([FTBChunksExpectedImpl.java#L12-L13](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/neoforge/src/main/java/dev/ftb/mods/ftbchunks/neoforge/FTBChunksExpectedImpl.java#L12-L13), last argument `true`).

### Mekanism

Chunk loading is allowed in the pack: `allowChunkloading = true` (`config/Mekanism/general.toml:3-4`).

**Anchor Upgrade.**
The Digital Miner, the Teleporter, and the Quantum Entangloporter accept it ([MekanismBlockTypes.java#L331, L402, L503](https://github.com/mekanism/Mekanism/blob/v1.21.1-10.7.19.85/src/main/java/mekanism/common/registries/MekanismBlockTypes.java#L331)).
With it installed the machine loads chunks, with no check on whether the owner is online ([TileComponentChunkLoader.java#L61-L63](https://github.com/mekanism/Mekanism/blob/v1.21.1-10.7.19.85/src/main/java/mekanism/common/tile/component/TileComponentChunkLoader.java#L61-L63)).
The Teleporter and Entangloporter load their own chunk, and the Digital Miner loads its own chunk plus the chunk it is mining ([TileEntityDigitalMiner.java#L1202-L1216](https://github.com/mekanism/Mekanism/blob/v1.21.1-10.7.19.85/src/main/java/mekanism/common/tile/machine/TileEntityDigitalMiner.java#L1202-L1216)).
**The pack removes its recipe:**

```js
allthemods.remove({ id: 'mekanism:upgrade/anchor' })
```

(`kubejs/server_scripts/mods/Mekanism/Recipes.js:21`.)
I found no replacement recipe and no quest that gives one.
So in this pack the upgrade is not craftable.

**Dimensional Stabilizer.**
It loads up to 5 by 5 chunks around itself with full chunk ticks, while it has power, and does not check the owner ([TileEntityDimensionalStabilizer.java#L46-L47, L86-L103, L354-L365](https://github.com/mekanism/Mekanism/blob/v1.21.1-10.7.19.85/src/main/java/mekanism/common/tile/machine/TileEntityDimensionalStabilizer.java#L46-L47)).
It uses 5000 joules per chunk per tick (`config/Mekanism/machine-usage.toml:121-124`).
Its recipe is in the jar (`data/mekanism/recipe/dimensional_stabilizer.json`) and no pack script removes it.
It is a computer peripheral (see section 1).

**A sign of the pack authors' intent.**
`kubejs/assets/emi/index/stacks/removals.json:11-13` hides `ae2:spatial_anchor`, `mekanism:upgrade_anchor`, and `mekanism:dimensional_stabilizer` from the EMI recipe viewer.
EMI is not installed in this version, so the file has no effect, but it shows the authors have tried to steer players away from these three.

### Every other chunk loader the jar scan found

The scan covers all 495 jars.
Hits that looked tied to a teleport, a boss fight, a camera, or one special machine are in the last row and were not examined.

| Mod | Block or item | Works with owner offline | Evidence |
|---|---|---|---|
| Railcraft Reborn 1.2.18 | World Spike | Yes. Placing it force loads the 3 by 3 chunks around it, and breaking it releases them. No fuel, no power, no owner check. Recipe: 4 gold ingots, 2 diamonds, 2 obsidian, 1 ender pearl. No pack script touches it. | [WorldSpikeBlock.java#L41-L65](https://github.com/Sm0keySa1m0n/Railcraft/blob/1.2.18/src/main/java/mods/railcraft/world/level/block/worldspike/WorldSpikeBlock.java#L41-L65), `data/railcraft/recipe/world_spike.json` in the jar |
| Railcraft Reborn 1.2.18 | Personal World Spike | Probably. It extends the World Spike and records the placing player as owner, and only the owner or an operator can break it. I found no online test in its block or block entity source. | [PersonalWorldSpikeBlock.java#L20-L41](https://github.com/Sm0keySa1m0n/Railcraft/blob/1.2.18/src/main/java/mods/railcraft/world/level/block/worldspike/PersonalWorldSpikeBlock.java#L20-L41) |
| Railcraft Reborn 1.2.18 | World Spike Minecart | Not checked. | `data/railcraft/recipe/world_spike_minecart.json` in the jar |
| Applied Energistics 2 19.2.20 | Spatial Anchor | Its guide page names no owner condition, and I did not read the code. Loads every chunk its network touches, for AE power: 80 + x(x+1)/2 per tick for x chunks. The pack has a quest that asks for one. | `assets/ae2/ae2guide/items-blocks-machines/spatial_anchor.md` in the jar, `config/ae2-common.toml:11`, `config/ftbquests/quests/chapters/applied_energistics_2.snbt:1451-1455` |
| AE Infinity Booster | Wireless Access Point with a Dimension or Infinity Card | The config says it keeps that one chunk loaded "even when no players are nearby". Code not read. | `config/aeinfinitybooster-common.toml:11-13` |
| Immersive Engineering 12.4.2 | Resonanz Observer (multiblock) | Not checked for an owner test. Defaults: 128 Flux per tick, one paper per 60 seconds, radius 32 blocks. | `IEServerConfig$Machines.class` and `ChunkLoaderLogic.class` in the jar |
| Nature's Aura | World Eye | Not checked for an owner test. Needs a redstone signal (stronger means wider, about 30 blocks at most) and drains aura. Enabled in the pack. | `assets/naturesaura/patchouli_books/book/en_us/entries/using/chunk_loader.json` in the jar, `config/naturesaura-common.toml:26-27` |
| PneumaticCraft | Programmable Controller options, drone Chunkloader Upgrade | No. The pack stops both 300 seconds after the owner logs out (the mod default is no limit). | `config/pneumaticcraft-common.toml:471-474`, [PlayerLogoutTracker.java#L42-L45](https://github.com/TeamPneumatic/pnc-repressurized/blob/8.2.24/src/main/java/me/desht/pneumaticcraft/common/util/chunkloading/PlayerLogoutTracker.java#L42-L45) |
| Additional Enchanted Miner | The quarry loads its own chunks | Not checked. Enabled in the pack. | `config/quarryplus.toml:13-14` |
| RFTools Builder | Builder in quarry mode loads one chunk at a time | Not checked. Default on. The Builder block itself must already be loaded. | `quarryChunkloads` in `BuilderConfiguration.class` in the jar |
| Steve's Carts | Chunk Loader cart module | Not checked. | `ModuleChunkLoader.class` in the jar |
| Flux Networks | Flux devices | Off in the pack. | `config/fluxnetworks-server.toml:19-20` |
| Ars Additions | Ritual of Arcane Permanence | Recipe off in the pack. | `config/ars_additions-common.toml:1-4` |
| Pylons | Infusion Pylon | No. One pylon per player, only while that player is online. | `config/pylons-server.toml:39-41` |
| MineColonies | Colony chunks | No. Kept loaded only while an owner or officer has part of the colony loaded, then for a set time. | `assets/minecolonies/lang/en_us.json` in the jar, keys `minecolonies.config.forceloadcolony` and `minecolonies.config.loadtime` |
| Compact Machines | A chunk loader room upgrade class exists | Not checked whether it is enabled. | `dev/compactmods/machines/room/upgrade/example/ChunkLoaderUpgradeComponent.class` in the jar |
| Advanced Peripherals | Uses the chunk ticket API | Covered by the other report. | `de/srendi/advancedperipherals/common/util/ChunkManager.class` in the jar |
| Neo Vitae, Mahou Tsukai, Ice and Fire, Just Dire Things, Tempad, SecurityCraft, Ars Nouveau, and others | Sanguine Crafter, familiar, summoning crystal, portals, time doors, cameras | Not examined. | `/private/tmp/claude-501/s/927867156173/scratchpad/out/chunkload-scan.txt` |

**The World Spike is the one a turtle can carry.**
It takes effect when the block is placed (`onPlace`), with no test of who placed it, so a turtle that places one loads the 3 by 3 chunks around it and can dig it up to move on.
Its tickets are the kind without full chunk ticks ([WorldSpikeBlock.java#L62](https://github.com/Sm0keySa1m0n/Railcraft/blob/1.2.18/src/main/java/mods/railcraft/world/level/block/worldspike/WorldSpikeBlock.java#L62), last argument `false`), as are the Mekanism anchor's.
NeoForge describes that flag as "true to make the chunk receive full chunk ticks even if there is no player nearby" ([TicketController.java#L42-L48](https://github.com/neoforged/NeoForge/blob/1.21.1/src/main/java/net/neoforged/neoforge/common/world/chunk/TicketController.java#L42-L48)).
Whether a turtle keeps running in a chunk loaded without full chunk ticks needs a test in the game.

## 3. Claim protection

### How CC: Tweaked 1.120.2 builds the turtle's fake player

The fake player takes the turtle owner's profile, or a fixed fallback when the turtle has no owner:

```java
private static final GameProfile DEFAULT_PROFILE = new GameProfile(
    UUID.fromString("0d0c4ca0-4ff1-11e4-916c-0800200c9a66"),
    "[ComputerCraft]"
);
...
var profile = turtle.getOwningPlayer();
var player = new TurtlePlayer(PlatformHelper.get().createFakePlayer(world, getProfile(profile)));
...
return profile != null ? profile : DEFAULT_PROFILE;
```

(`/private/tmp/claude-501/s/927867156173/scratchpad/cct-src/repo/projects/common/src/main/java/dan200/computercraft/shared/turtle/core/TurtlePlayer.java:29-32, 45-56`.)
On NeoForge the object is a subclass of NeoForge's `FakePlayer` (`.../projects/forge/src/main/java/dan200/computercraft/shared/platform/FakePlayerExt.java:20-26`).

The owner is whoever placed the turtle block:

```java
if (!level.isClientSide && level.getBlockEntity(pos) instanceof TurtleBlockEntity turtle && entity instanceof Player player) {
    turtle.setOwningPlayer(player.getGameProfile());
}
```

(`.../projects/common/src/main/java/dan200/computercraft/shared/turtle/blocks/TurtleBlock.java:143-149`.)
The owner is saved with the block as `Owner` (`.../shared/turtle/core/TurtleBrain.java:161-170, 179-187`).

Two consequences for replication:
- `turtle.place()` uses the turtle's fake player as the placing player (`.../shared/turtle/core/TurtlePlaceCommand.java:169, 204`), so a turtle placed by a turtle gets its parent's owner profile.
  A fleet grown from one turtle the user placed all acts as the user.
- A turtle placed by something that is not a player (the `entity instanceof Player` test fails) has no owner and acts as `[ComputerCraft]`.
  A turtle placed by another mod's fake player gets that fake player's profile.

### How FTB Chunks 2101.1.25 treats it

FTB Chunks counts any `ServerPlayer` subclass as fake: Architectury's `PlayerHooksImpl.isFake` in `mods/architectury-13.0.12-neoforge.jar` returns true when the object is a `ServerPlayer` whose class is not exactly `ServerPlayer`.
Digging and placing both go through the "edit block" check ([FTBChunks.java#L333-L351](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/FTBChunks.java#L333-L351), [FTBChunksExpectedImpl.java#L24-L34](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/neoforge/src/main/java/dev/ftb/mods/ftbchunks/neoforge/FTBChunksExpectedImpl.java#L24-L34)).

The decision ([ClaimedChunkManagerImpl.java#L202-L232](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/data/ClaimedChunkManagerImpl.java#L202-L232)):

```java
boolean isFake = PlayerHooks.isFake(player);
if (isFake && FTBChunksWorldConfig.ALLOW_FAKE_PLAYERS.get().isOverride()) {
    return FTBChunksWorldConfig.ALLOW_FAKE_PLAYERS.get().shouldPreventInteraction();
}

ClaimedChunkImpl chunk = getChunk(new ChunkDimPos(player.level(), pos));
if (chunk == null && !FTBChunksWorldConfig.noWilderness(player)) {
    return false;
}

ProtectionPolicy policy = protection.getProtectionPolicy(player, pos, hand, chunk, targetEntity);
boolean prevented = policy.isOverride() ? policy.shouldPreventInteraction() : isFake || !player.isSpectator();
```

Inside a claim, a fake player passes only through the team's settings ([ChunkTeamDataImpl.java#L303-L321](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/data/ChunkTeamDataImpl.java#L303-L321)):

```java
private boolean canFakePlayerUse(Player player, PrivacyMode mode) {
    if (team.getProperty(FTBChunksProperties.ALLOW_ALL_FAKE_PLAYERS)) {
        return mode == PrivacyMode.ALLIES;
    }

    boolean checkById = team.getProperty(FTBChunksProperties.ALLOW_FAKE_PLAYERS_BY_ID) && player.getUUID() != null;
    if (mode == PrivacyMode.ALLIES) {
        return checkById && isAlly(player.getUUID()) || fakePlayerMatches(player.getGameProfile());
    } else if (mode == PrivacyMode.PRIVATE) {
        return checkById && team.getRankForPlayer(player.getUUID()).isMemberOrBetter();
    }

    return false;
}
```

The settings and their defaults ([FTBChunksWorldConfig.java#L31-L38, L63-L65, L102-L107, L113-L115](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/FTBChunksWorldConfig.java#L31-L115)).
The defaults of `fake_players`, `def_fake_players`, `def_fake_player_ids`, and `def_block_edit` were also read from the installed jar and match:

| Setting | Where | Default | Effect |
|---|---|---|---|
| `fake_players` | server config, group `fake_players` | `CHECK` | `ALLOW` or `DENY` overrides everything below for every fake player on the server. |
| `disable_protection` | server config | `false` | `true` turns all claim protection off. |
| `no_wilderness` | server config | `false` | `true` blocks editing in unclaimed land. |
| `def_fake_players` | team default, shown to teams as `ftbchunks:allow_fake_players` | `false` | Team lets all fake players in. |
| `def_fake_player_ids` | team default, shown as `ftbchunks:allow_fake_players_by_id` | `true` | A fake player is treated as the real player with the same UUID. |
| `def_named_fake_players` | team default, shown as `ftbchunks:allow_named_fake_players` | empty | Names or UUIDs of fake players the team lets in. |
| `def_block_edit` | team default, shown as `ftbchunks:block_edit_mode` | `ALLIES` | Who may break and place: `PUBLIC`, `ALLIES`, or `PRIVATE`. |

Team properties are listed in [FTBChunksProperties.java#L15-L40](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/api/FTBChunksProperties.java#L15-L40).

### The answer, under those defaults

| Where the turtle digs or places | Turtle owned by the user | Turtle with no owner (`[ComputerCraft]`) |
|---|---|---|
| Unclaimed land | Allowed | Allowed |
| The owner's own claim | Allowed, because the fake player's UUID is a member of the team | Blocked, unless the team adds `[ComputerCraft]` to its named fake players or sets block edit mode to public |
| A claim of a team that has the owner as an ally or member | Allowed | Blocked |
| Another team's claim | Blocked, and the attempt is logged for that team | Blocked |

Two edge cases in the code:
- If a team switches "allow all fake players" on and sets block edit mode to `PRIVATE`, every fake player is refused, the owner's turtles included (first branch of `canFakePlayerUse`).
- If the owner has FTB Chunks admin bypass on, their turtles bypass protection too, because the bypass is looked up by UUID ([ClaimedChunkManagerImpl.java#L186-L191 and L203-L207](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/data/ClaimedChunkManagerImpl.java#L186-L207)).

These checks cover digging, placing, and right clicking.
I did not trace whether moving items in and out of an inventory in someone else's claim is checked.

## 4. Supply lines

| Mod | Block | Keeps its link when a turtle breaks and places it | Normal item inventory | Cost in this pack |
|---|---|---|---|---|
| Ender Storage 2.13.0 | Ender Chest | Yes | Yes, 27 slots | Cheap: 4 blaze rods, 2 obsidian, 1 wool, 1 wooden chest, 1 ender pearl |
| DimStorage 9.1.1 | Dimensional Chest | Yes | Yes, unless locked | Mod's own recipe (walls and a core), not changed by the pack |
| Entangled 1.3.21 | Entangled Block | Yes | It passes through whatever the bound block offers, while the bound block's chunk is loaded | End game: unobtainium, an 8x ender generator, a Quantum Entangloporter |
| Mekanism | Quantum Entangloporter | Yes, by the loot table | Yes, on sides set for items | Not checked |
| Functional Storage | Ender Drawer | Probably, not traced | One item type per drawer | Not checked |

### Ender Storage

The dropped item carries the frequency, and placing it restores the frequency:

```java
// BlockEnderStorage.getDrops
drops.add(createItem(tile.getFrequency()));
// ItemEnderStorage.updateCustomBlockEntityTag
tile.setFreq(getFreq(stack));
```

([BlockEnderStorage.java#L66-L93](https://github.com/TheCBProject/EnderStorage/blob/1.21.1/src/main/java/codechicken/enderstorage/block/BlockEnderStorage.java#L66-L93), [ItemEnderStorage.java#L27-L37](https://github.com/TheCBProject/EnderStorage/blob/1.21.1/src/main/java/codechicken/enderstorage/item/ItemEnderStorage.java#L27-L37).)
Neither step tests who is placing or breaking.
The owner of a personal chest is part of the frequency and is kept, because the pack leaves `anarchyMode` false (`config/EnderStorage.cfg:5`).
The chest registers the standard item handler:

```java
event.registerBlockEntity(Capabilities.ItemHandler.BLOCK, ENDER_CHEST_TILE.get(), (object, context) -> object.getItemHandler());
```

([EnderStorageModContent.java#L104](https://github.com/TheCBProject/EnderStorage/blob/1.21.1/src/main/java/codechicken/enderstorage/init/EnderStorageModContent.java#L104); the handler is an `InvWrapper` over the shared storage, [TileEnderChest.java#L146-L150](https://github.com/TheCBProject/EnderStorage/blob/1.21.1/src/main/java/codechicken/enderstorage/tile/TileEnderChest.java#L146-L150).)
The pack sets 27 slots (`config/EnderStorage.cfg:8`, value 1 means 3 by 9).
The contents live in the mod's own saved storage, keyed by frequency, not in the chest's chunk.
The recipe is in the jar (`data/enderstorage/recipe/ender_chest.json`) and no pack script changes it.
The Ender Tank does the same for fluids.

### DimStorage

The frequency is an item component that the loot table copies from the block and the block reads back when placed ([dimensional_chest.json](https://github.com/Edivad99/DimStorage/blob/9.1.1/src/generated/resources/data/dimstorage/loot_table/blocks/dimensional_chest.json) and [BlockEntityFrequencyOwner.java#L107-L118](https://github.com/Edivad99/DimStorage/blob/9.1.1/src/main/java/edivad/dimstorage/blockentities/BlockEntityFrequencyOwner.java#L107-L118)).
The chest registers the standard item handler, and returns none while the chest is locked ([DimStorage.java#L121-L126](https://github.com/Edivad99/DimStorage/blob/9.1.1/src/main/java/edivad/dimstorage/DimStorage.java#L121-L126), [BlockEntityDimChest.java#L80-L82](https://github.com/Edivad99/DimStorage/blob/9.1.1/src/main/java/edivad/dimstorage/blockentities/BlockEntityDimChest.java#L80-L82)).
The locked flag is not among the copied components, so a chest placed again starts with the flag at its default.

### Entangled

The block saves its binding into the dropped item and reads it back on placement: it is built with the "save tile data" flag ([EntangledBlock.java#L61](https://github.com/SuperMartijn642/Entangled/blob/neoforge-1.21/src/main/java/com/supermartijn642/entangled/EntangledBlock.java#L61)), and the binding is the saved data ([EntangledBlockEntity.java#L292-L301](https://github.com/SuperMartijn642/Entangled/blob/neoforge-1.21/src/main/java/com/supermartijn642/entangled/EntangledBlockEntity.java#L292-L301)).
It forwards any capability to the bound block, and only reads the bound block when that block's chunk is already loaded (same file, lines 87 and 172 to 183).
The pack allows binding across dimensions at any distance (`config/entangled-common.toml:13, 17`), forbids binding to Applied Energistics blocks (`kubejs/server_scripts/Tweaks/tags.js:23-26`), and makes both recipes end game (`kubejs/server_scripts/mods/Entangled/Recipes.js:5-19`).

### Others

- Mekanism Quantum Entangloporter: the loot table copies `mekanism:inventory_frequency`, `mekanism:owner`, `mekanism:security`, `mekanism:side_config`, and `mekanism:upgrades` to the item (`data/mekanism/loot_table/blocks/quantum_entangloporter.json` in the jar).
  It also moves fluids, chemicals, and energy.
- Functional Storage Ender Drawer: the block has a `copyTo` method that writes the block's data to the item, and the item tooltip reads a frequency (`EnderDrawerBlock.class` in the jar).
  I did not trace it end to end.
- Blocks that expose a player's inventory exist in Just Dire Things (`playeraccessor`), Actually Additions (`player_interface`), and PneumaticCraft (Aerial Interface).
  They are no help while the player is offline, and I did not check them further.

### Fuel

Fuel can come through the same chest: the base keeps a frequency stocked with fuel items, and the turtle places the chest, takes fuel, and digs the chest up.
Whether a turtle can fill a bucket from an Ender Tank was not checked.
Flux Networks and the Wireless Chargers mod move Forge Energy, which is not turtle fuel unless CC: Tweaked or Advanced Peripherals says otherwise in the other reports.

## 5. Anything else that is clearly relevant

Blocks and items named in these tables were confirmed in the mod's jar by an asset file, except those of Environmental Tech, Construction Sticks, and SecurityCraft, which come from the mod list alone (`/private/tmp/claude-501/s/927867156173/scratchpad/modlist.txt`).
What each does is from general knowledge of the mod, not from reading its code, except where a config file is cited.

### Programmable or scriptable automation

| Mod | What it does | Why it matters |
|---|---|---|
| Super Factory Manager 4.34.0 | A Manager block runs a text program that moves items, fluids, and energy between labelled inventories over cables. | Can run base sorting and stocking, such as keeping an ender chest full of fuel, with no computer. |
| Integrated Dynamics, Integrated Tunnels, Integrated Scripting 1.1.1 | Logic networks, with scripts on a Scripting Drive. Integrated Tunnels has world block importers and exporters that break and place blocks. | A second scripting system for base logistics. |
| PneumaticCraft drones | Programmable flying workers, also commandable from a computer (section 1). | The closest thing to a second fleet: they dig, place, carry, and craft. |
| Modular Routers 13.2.7 | A router block with breaker, placer, and activator modules. | Fixed position block breaking and placing. |
| KubeJS | Server side scripts that only an admin can install. | Not a player tool, but the pack uses it to change recipes and to ban things (below). |

### Bulk mining that could replace turtles

| Mod | Block | Note |
|---|---|---|
| Mekanism | Digital Miner | Computer controlled (section 1). Radius limit 32. Pack recipe needs vibranium. |
| Additional Enchanted Miner | Quarry | Pack recipe is expensive, with allthemodium and unobtainium tools (`kubejs/server_scripts/mods/AdditionalEnchantedMiner/`). The Chunk Destroyer is disabled (`config/quarryplus.toml:23-24`). |
| RFTools Builder 7.0.11 | Builder with a quarry shape card | Pack recipe needs allthemodium nuggets (`kubejs/server_scripts/mods/rftools/Recipes.js:5-11`). |
| Modern Industrialization | Steam Quarry, Electric Quarry | |
| Immersive Engineering | Excavator | Mines mineral veins. A computer can switch it on and off. |
| Occultism | Dimensional Mineshaft | Produces ores without digging the world. |
| Industrial Foregoing | Laser Drill with ore laser base | Produces ores without digging the world. |
| Oritech | Laser Arm, Deep Drill, Block Destroyer | |
| Actually Additions | Vertical Digger | |
| Just Dire Things | Block Breaker, two tiers | |
| Applied Energistics 2, Refined Storage | Annihilation Plane, Destructor | Break the block in front of them. |
| Create | Mechanical Drill on a contraption | |
| Railcraft Reborn, Steve's Carts | Tunnel Bore, drill cart modules | |
| Environmental Tech | Void miners | Not checked in the jar. |
| The pack's mining dimension | Extra ore generation defined in `kubejs/server_scripts/modpack/miningDim.js` | A dimension made for mining. I did not check how players reach it or whether claims work there. |

### Building that could replace turtles

| Mod | Tool | Note |
|---|---|---|
| RFTools Builder | Builder with shape cards | Builds and moves structures from a fixed block. |
| Create | Schematicannon and Schematic Table | Builds from a schematic file. The install has a `schematics` folder. |
| MineColonies with Structurize | Builder's Hut worker, build tool, scan tool | Colonists build from blueprints. The install has a `blueprints` folder. |
| Building Gadgets 2 | Building, Exchanging, Copy Paste, Cut Paste, Destruction gadgets | Hand held, so a player must be present. |
| Construction Sticks | Hand held wands | A player must be present. |
| Just Dire Things, Actually Additions, Industrial Foregoing, Oritech | Block Placer blocks | Place one block in front of them. |
| Applied Energistics 2, Refined Storage | Formation Plane, Constructor | Place blocks from network storage. |

### Server tools that could interfere

| Mod or script | What it does | Why it matters |
|---|---|---|
| Crash Utilities | Every 5 minutes, if more than 1000 item entities are loaded, it removes all of them (`config/crashutilities-server.toml:1-10`, `enabled = true`). | Items a turtle drops or fails to pick up can vanish. A large fleet that spills items can trigger the clear for the whole server. |
| The pack's ban list script | A server admin can list banned block entities, items, and entities in `server_banlist_config.json`. Banned block entities are replaced with a sign when their chunk loads (`kubejs/server_scripts/banlist_script.js:16-36, 72-87, 106-138`). The list is empty by default. | An admin who objects to the fleet can delete every turtle with one line. |
| FTB Chunks and FTB Ranks | Claim limits, force load limits, fake player rules (sections 2 and 3). | Sets where the fleet can work and whether it runs offline. |
| MineColonies | Colony protection inside colony borders. | Not checked whether it stops fake players. Avoid colonies. |
| SecurityCraft, Modular Force Field Systems | Reinforced blocks and force fields. | Other players' defences may stop or harm turtles. Not checked. |
| Observable, spark | Profilers that show what is slowing the server. | A large fleet will show up by name. |
| FTB Chunks claim expiry | `max_idle_days_before_unclaim`, default 0, off (`FTBChunksWorldConfig.java` lines 76 to 77). | If a server turns it on, an absent owner loses the claim. |

The mods named Restrictions and Unrestricted are not relevant: the first adds blocks that push and pull mobs and players, and the second is about chat reporting (`META-INF/neoforge.mods.toml` in each jar).

## Not verified

- Anything on the live server: its FTB Chunks config, its FTB Ranks file, its ban list, and any other admin change.
- Nothing was run in the game, so every behaviour here is read from code, config, or data files.
- Whether a turtle keeps running in a chunk held by a World Spike or a Mekanism anchor, which load without full chunk ticks.
- Whether a turtle's dig returns an ender chest with its frequency.
  The code path is the block's normal drop list, but I did not trace CC: Tweaked's dig through it.
- The Ender Storage and Entangled source was read at a branch head, not at a tag that matches the jar.
  For Ender Storage I confirmed only the capability registration in the jar.
- Whether the Spatial Anchor, the Resonanz Observer, the World Eye, the quarry loaders, the World Spike Minecart, or the Steve's Carts module test for an online owner.
  For the Personal World Spike I read only its block and block entity classes.
- Immersive Engineering's final inventory and tank method names, its capacitor type names, and where a computer must touch a multiblock.
- Which Create block fires which event, beyond the class that holds the event name.
- Method lists for PneumaticCraft blocks other than the Drone Interface.
- Whether FTB Chunks checks item transfers into inventories inside another team's claim.
- Whether MineColonies, SecurityCraft, or Modular Force Field Systems stop a turtle's fake player.
- What the mods in section 5 do in detail: the blocks exist in the jars, and the descriptions are from general knowledge.
