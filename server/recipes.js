// Writes down every recipe for the crafting grid and the furnace that the pack has, for `server/recipes.py`.
// It is a script for the mod KubeJS, and "Every recipe of the pack" in `docs/storage.md` says how to run it.

const FILE = "kubejs/turtle-gambit-recipes.json"

// What a person digs, grows, or hunts. Most of it can also be made again out of a block that holds nine of it.
const GATHERED = [
  "minecraft:cobblestone", "minecraft:cobbled_deepslate", "minecraft:andesite", "minecraft:diorite", "minecraft:granite",
  "minecraft:tuff", "minecraft:calcite", "minecraft:blackstone", "minecraft:basalt", "minecraft:coal",
  "#c:raw_materials", "#c:gems", "#c:dusts/redstone", "#c:dusts/glowstone", "#c:sands", "#c:gravels", "#minecraft:dirt",
  "#c:obsidians", "#c:netherracks", "#c:end_stones", "#minecraft:logs", "#minecraft:saplings", "#minecraft:flowers",
  "#c:crops", "#c:seeds", "#c:mushrooms", "#c:foods/raw_meat", "#c:foods/raw_fish", "#c:strings", "#c:leathers",
  "#c:feathers", "#c:bones", "#c:gunpowders", "#c:slime_balls", "#c:ender_pearls", "#c:rods/blaze", "#c:eggs",
  "#c:nether_stars",
]
// These count as logs too, and are made out of them.
const MADE_OF_LOGS = /:stripped_|_wood$|_hyphae$/

// No loop here declares anything in its body, since KubeJS gives a `const` or a `let` there its first value every time.
ServerEvents.loaded((event) => {
  const Items = Java.loadClass("net.minecraft.core.registries.BuiltInRegistries").ITEM
  const RecipeType = Java.loadClass("net.minecraft.world.item.crafting.RecipeType")
  const ShapedRecipe = Java.loadClass("net.minecraft.world.item.crafting.ShapedRecipe")
  const ShapelessRecipe = Java.loadClass("net.minecraft.world.item.crafting.ShapelessRecipe")
  const ItemStack = Java.loadClass("net.minecraft.world.item.ItemStack")

  const nameOf = (stack) => String(Items.getKey(stack.getItem()))
  const namesIn = (ingredient) => {
    const names = []
    ingredient.getItemIds().forEach((name) => names.push(String(name)))
    return names
  }

  // Thousands of recipes take the same few things, such as any kind of planks, so each such choice is kept once. The
  // first one is nothing, for an empty place of the grid.
  const choices = [[]]
  const numbers = {}
  const numberOf = (ingredient) => {
    const names = namesIn(ingredient)
    const key = names.join(" ")
    if (!(key in numbers)) numbers[key] = choices.push(names) - 1
    return numbers[key]
  }
  // Nobody can tell a turtle's item from another one that only differs in its components.
  const isPlain = (ingredient) => ingredient.isSimple() && namesIn(ingredient).length > 0

  const recipesOf = (type, partsOf) => {
    const found = []
    event.server.getRecipeManager().getAllRecipesFor(type).forEach((holder) => {
      const recipe = holder.value()
      const made = recipe.getResultItem(event.server.registryAccess())
      if (recipe.isSpecial() || made.isEmpty() || !made.isComponentsPatchEmpty()) return
      const parts = partsOf(recipe)
      if (parts !== null) found.push([nameOf(made), made.getCount(), parts])
    })
    return found
  }

  const grid = recipesOf(RecipeType.CRAFTING, (recipe) => {
    const ingredients = recipe.getIngredients()
    const isShaped = recipe instanceof ShapedRecipe
    if (ingredients.isEmpty() || !(isShaped || recipe instanceof ShapelessRecipe)) return null
    const width = isShaped ? recipe.getWidth() : 3
    const parts = [0, 0, 0, 0, 0, 0, 0, 0, 0]
    let i = 0
    let isKnown = true
    ingredients.forEach((ingredient) => {
      if (!ingredient.isEmpty()) {
        if (isPlain(ingredient)) parts[Math.floor(i / width) * 3 + (i % width)] = numberOf(ingredient)
        else isKnown = false
      }
      i++
    })
    return isKnown ? parts : null
  })
  const furnace = recipesOf(RecipeType.SMELTING, (recipe) => {
    const ingredient = recipe.getIngredients().get(0)
    return isPlain(ingredient) ? numberOf(ingredient) : null
  })

  const stacks = {}
  const leaves = {}
  Items.forEach((item) => {
    const one = new ItemStack(item)
    if (one.isEmpty()) return
    if (one.getMaxStackSize() !== 64) stacks[nameOf(one)] = one.getMaxStackSize()
    const left = one.getCraftingRemainingItem()
    if (!left.isEmpty()) leaves[nameOf(one)] = nameOf(left)
  })

  const gathered = {}
  GATHERED.forEach((tag) => namesIn(Ingredient.of(tag)).forEach((name) => {
    if (!MADE_OF_LOGS.test(name)) gathered[name] = true
  }))
  const ores = namesIn(Ingredient.of("#c:ores"))

  JsonIO.write(FILE, {
    choices: choices, grid: grid, furnace: furnace, stacks: stacks, leaves: leaves, ores: ores,
    gathered: Object.keys(gathered),
  })
  console.log(`Wrote ${grid.length} recipes for the grid and ${furnace.length} for the furnace into ${FILE}`)
})
