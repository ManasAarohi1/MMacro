# MMacro

A free Windows macro for the Roblox game **Sol's RNG**. It fishes, crafts, does quests, buys from merchants,
uses biome items, plays Memory Match, keeps you in your server and posts what happens to Discord.
You set it up in a simple window and press **F1** to start.

Linux and Mac (test builds): start with `READ ME FIRST`, `port/README_linux.md` or `port/README_mac.md`.
The Windows download, file paths and exe steps below do not apply there.

## Highlights

- **Auto Fishing with smart selling**: walks to the ocean, fishes, and sells at Flarg's shop. It checks the
  shop's "Sells for" price, so it only sells while there is fish to sell.
- **Auto Quest Board**: takes, does and claims quests by itself, including Resonance offers at the Grail and
  Player Hunt in a public server.
- **Auto Chalice**: offers the biome's item at the Grail when a biome you picked starts, and shows the boost.
- **Crafting at Stella's cauldron**: Auto Heavenly Potion (buys the Lucky Potions for you), Auto craft for 21
  potions in turns, and "Add all after item crafted".
- **Auto Memory Match**: plays the Memory Match stand every 12 hours, with a picture list of rewards to skip.
- **Merchant detection and auto buying**: pings Discord when Mari, Jester or Rin
  show up, teleports to Mari, Jester and Rin and buys your list.
- **Biome Selector, Strange Controller and Biome Randomizer**: used on a timer, with a "Doesn't use in" picker
  so rare biomes are never rolled away.
- **Auto reconnect**: rejoins your private server after a disconnect or kick.
- **Eden**: Eden detector, walk to Eden and Record Eden.
- **Aura clips**: saves a clip when you roll a rare aura.
- **Discord webhooks**: biomes, merchants, Eden, clips, crafts, quests and run reports.
- **Anti-AFK** that works in the background while you use your PC.
- **Profiles and quick presets** (Idle, Fishing, Eden).
- **Any resolution and any Windows scale**, windowed or full screen.
- **New web-style GUI** with a live Dashboard and a Stats page.
- **Multi-account mode**: run many alt accounts next to your main, with launch order, spares, RAM and CPU
  limits, window placement, per-account webhooks, alt Auto SC + BR and much more.

## Download and install

1. Go to the [latest release](https://github.com/ManasAarohi1/MMacro/releases/latest) on GitHub.
2. Download the exe (or the zip and unpack it).
3. Run it. Put it in a folder you can write to, so the auto updater can work.

**Auto updater**: when a new version is on GitHub, MMacro asks "Update now? It restarts by itself." If its
folder can't be written to, it offers to open the download page instead.

### Requirements

- Windows 10 or 11.
- Roblox with Sol's RNG (the Roblox app, Bloxstrap and Fishstrap all work).
- A private server link is recommended. Reconnects and Discord biome pings use it.
- A Discord webhook if you want pings (optional).

### Run from source

Python 3.11 or newer.

```
pip install -r requirements.txt
python run.py
```

## Hotkeys

| Key | What it does |
| --- | --- |
| F1 | Start |
| F2 | Stop |
| F6, F7, Pause or Scroll Lock | Pause key for alt Actions (multi-account, you pick which) |

## Where your files are

Everything is in `%LOCALAPPDATA%\MMacro`:

- `config.json`: your settings.
- `logs.txt`: the log. Send this when you report a bug.
- `clips\`: aura and Eden clips.
- `startup_error.txt`: written if MMacro can't open, with the reason.

## Features by page

### Dashboard

- **Biome now**: the current biome, how long it has lasted, and what the macro is doing.
- Chalice boost line while a Chalice boost is running.
- **Recent biomes** list.
- Discord status and a **Send a test** button.
- **Automation** switches in one place: Anti-AFK, Aura clips, Keep aura on, Reconnect, Auto SC and BR,
  Auto pop, Fishing, Merchant buying, Eden detector.
- Run clock, and "Alts running" when multi-account mode is on.

### Macro and core

**Profiles**

- **Quick switch**: Idle, Fishing and Eden presets. Each keeps Anti-AFK, reconnect and merchant detection
  on. Idle turns Fishing, Eden, merchant buying and Auto SC + BR off, so it runs while you use your PC.
  Fishing or Eden turns that one on and the other off.
- **Profile**: Load, Save as and Delete named sets of settings. A profile saves every setting except the
  webhook, server link, accounts and PC speed.

**Staying in the game**

- **Anti-AFK**: jumps every 5 minutes so you don't get kicked. Works while Roblox is behind other windows.
- **Auto reconnect**: rejoins your private server after a disconnect. "Set Play" shows it the Play button.
- **Rejoin through browser**: use this if the Roblox link won't open the game.
- **Calibrator**: only needed if a click misses.
- **Daily rewards**: claimed automatically after the daily reset (midnight UK time) and after a rejoin.

**Auras**

- **Keep an aura equipped**: puts your chosen aura back on after every roll.
- **Clip rare auras**: saves a clip when you roll an aura from "1 in N" or rarer.
  - Clip quality: 768p, 1080p, 1440p or 4K (above 1080p uses more memory and CPU).
  - **Use my recorder**: presses your own recorder's clip key instead (click the key box, press the key).
  - **Clips** button opens the clips folder.

**Speed and accounts**

- **PC speed** slider from 0.4x (Potato) to 4.0x (Max). Normal is 1.0x, Fast 1.4x. Slide left if your PC
  lags: slower mouse, longer waits.
- **Multi-account mode**: run alt accounts next to your main one. Turns on the Accounts page.

### Auto fishing

- **On** switch: walks to the ocean, fishes and sells at Flarg's shop.
- **VIP**: turn off if you don't own VIP.
- **Fishing buttons**: Calibrate, only if a click misses the bar or the shop.
- **Selling**
  - **Full bag check**: sells when the game says your bag is full.
  - **Sell every**: fish caught before selling (0 turns it off).
  - **Sell all**: sells every fish in your bag.
  - **Sell amount**: kinds of fish sold when Sell all is off.
  - Smart selling: checks the "Sells for" price before each sale and stops when nothing is left to sell.
- **This run**: fish caught, per hour, fish points gained, sells and fish lost.
- Fishing and the Eden detector can't run together.

### Items and potions

**On a timer**

- **Auto SC + BR**: uses a Strange Controller and a Biome Randomizer as each runs out.
- **Doesn't use in**: pick biomes to wait out. No SC, BR or Biome Selector until they end.
- **Auto Biome Selector**: every hour, picks the biome you choose. Biomes: Starfall, Hell, Null, Corruption,
  Sand Storm, Snowy, Rainy, Windy, Heaven (it shows which Drive it uses).

**When a biome starts**

- **Auto pop**: uses potions when a biome starts. Add a biome, then add potions and an amount (1 to 9999)
  for it.

**Crafting** (at Stella's cauldron)

- **Auto Heavenly Potion**: turns the recipe's Auto on once, then buys 250 Lucky Potions at Flarg after each
  one is crafted (needs Auto fishing). Turn **Buy Lucky Potions** off to use the ones already in your bag; then
  Auto fishing isn't needed.
- **Auto craft**: takes turns on your picked items. Turns each one's Auto on for its turn, adds everything
  and crafts.
  - **Items**: one turn each, in your order. Heavenly Potion, Godlike Potion, Potion of Bound, Warp Potion,
    Godly Potion (Zeus / Poseidon / Hades), Fortune Potion I-III, Haste Potion I-III, Jewelry Potion,
    Zombie Potion, Diver Potion, Rage Potion, Forbidden Potion I-III, Void Heart.
  - **Each turn**: minutes on one item before the next (5 to 1440).
  - **Add all after item crafted**: goes back to add everything as soon as the crafted notification shows.
- Auto Heavenly Potion and Auto craft can't run together.

**Grail**

- **Auto Chalice**: offers the biome's item at the Grail when a picked biome starts. Every new biome joins
  the boost and the hour starts again. Biomes: Windy, Snowy, Rainy, Sand Storm, Hell, Starfall, Heaven,
  Corruption, Null.
- **Chalice boost**: biomes offered this hour, total luck and roll speed bonus, and time left.

**Memory Match and Quest Board**

- **Auto Memory Match**: walks to the stand when it's ready (every 12 hours) and plays every pair.
  - **Rewards to skip**: click rewards you don't want. Every other reward is still matched.
- **Auto Quest Board**: claims and finishes quests. Pick which kinds it does:
  - Aura Hunt, Biome Breakthrough, Meditation.
  - Fishing (only finished with Auto fishing on).
  - Delivery (Lime, Stella, Jake): walks over and hands the item in; dismissed if you don't have it.
  - Resonance (Grail): walks to the Grail and offers the item once its biome comes.
  - Player Hunt: joins a public server and uses your Player Hunt aura's skills until it's done (30 min max).
  - **Next board visit**: also goes when the Quests dot shows or a quest is done.
  - **Dismiss the rest**: off keeps quests it won't do on the board.
  - **Player Hunt aura**: the aura it puts on for Player Hunt.

### Merchants and Eden

**Merchants**

- **Merchant detection**: tells you when a merchant (Mari, Jester, Rin) shows up.
- **Merchant block**: while detection is on, MMacro keeps Roblox ready so merchant visits are caught. If one
  got past, it rejoins your server.
- **Auto merchant collection**: teleports to the merchants you tick (Jester, Mari, Rin) and buys the items
  on that merchant's list.
- **Items to buy**: one list per merchant. Type a name or pick from the list. Leave Amount empty to buy all
  they have. Typos are fixed to the real item name.

**Eden**

- **Eden detector**: pings your webhook when Eden shows up.
- **Walk to Eden**: walks there and takes the Contract. "Set Contract" only if its click misses. Uses a
  Portable Crack at Start and to get back after a merchant trip or rejoin.
- **Record Eden**: saves a 60 second clip of Eden.
- **Discord user to ping**: your Discord user ID, pinged for Eden.

### Stats

- **Runs**: everything MMacro did for Last run, Last hour, Today, Last 7 days, Last 30 days, All time or
  a Custom date range (fish, sells, crafts, merchants, biomes and more).
- **Seen**: every biome seen while MMacro ran, with counts.
- **Not seen yet** and **Seen least**.

### Discord and server

- **Discord webhook**: biome, merchant and Eden pings, with a link to your server. Show / Hide, and
  **Send a test** with the real answer from Discord.
- **Private server link**: used for reconnects and biome pings.
- What gets posted:
  - Every new biome; Glitched, Dreamspace and Cyberspace ping @everyone. Ado's Concert biomes show when
    they end.
  - Merchants
  - Eden, aura clips, crafts, Lucky Potion buys, Memory Match done, quests claimed, Biome Selector and
    Auto pop use.
  - Macro started / stopped, disconnects, rejoins and problems (for example a missing Portable Crack).

### Accounts (multi-account mode)

Shown when Multi-account mode is on. Alts are other Roblox accounts on the same PC. Your main account is the one
Roblox is signed in to on this PC: don't add it as an alt. If you do, MMacro skips it and says so.

**Alts and servers**

- **Add** an alt with its .ROBLOSECURITY cookie, **Import from Roblox Account Manager** (port, group,
  password, merge, overwrite sign-ins or servers), or **Sign in with a browser**.
- Per alt: its own private server, note, group, Discord IDs to ping, "No window limit".
- **Window limit**, **Time between starts**, **Spares** (wait and replace an alt that won't start),
  **Fresh start after** N hours.
- **Low CPU priority**, **Anti-AFK** (Jump, Walk or Zoom every N minutes), **Trim RAM**, **Tile windows**,
  **Low graphics** (low quality, 30 FPS).
- **Servers**: which alt is in which server.
- **Merchants from alts**: posts a merchant an alt sees in another server, once per server.
- **Merchant fix**: every merchant visit shows in every account (Windows asks for admin).

**Launch order and join gate**

- Main first, then priority +3 to -3. "Start earlier/later" and "Last once" per alt.
- **Wait for each to join**: the next alt starts once the last one is in the server.
- **Wait before the first**, **Join time limit**, **Pause** launching.
- **One alt per public server**: an alt that lands with another alt is started again.

**Stuck alts and flags**

- Restart on **Quiet log**, **No game status** or too long in the **Main menu**.
- **Captcha flag**: flags an alt that fails to get in N times in a row. Flags: No own server, Sign-in
  refused, Turned off. Flagged alts are skipped until you clear them.

**Close timer and clean up**

- **Close alts after** N hours, **Warn before**, Discord **Ping**.
- Close leftover alt windows, or **Close all Roblox**.

**Manage alts (bulk actions)**

- Tick alts, then Start, Restart, Close, Show, Hide, Turn on, Turn off, Clear flags or Delete.
- Clean up old alts by days not launched and flags. **Backups**: daily, before imports and deletes; Restore.

**Alt windows, RAM and CPU**

- **Place new windows**: Off, One spot or Grid, with spot and size (small like 200 x 150 saves GPU).
  **No title bar**, **One window per alt**.
- **One launcher helper** and **Close launcher errors** for Bloxstrap / Fishstrap.
- **Anti-AFK per alt**: own action, menu action, key hold and "take turns"; Test and Test all.
- **Trim every** / **Trim above** MB, and a **RAM cap** per alt.
- **CPU limit**: pauses alt windows part of the time (separate percent in a server and on the menu), a
  lowest-FPS floor, full speed for sign-in, biomes and merchants, a "Never limit" list, and
  **Close web helpers**. Your main account is never paused.

**Roblox settings and Windows tools**

- **Roblox settings**: Lock (read-only), saved profiles (Save as, Apply, Delete), and an editor for every value.
- **FPS limit**: every Roblox opened after Start runs at most this many FPS (main and alts), and the walks are timed
  to it. 0 for no limit, 10 at least; 20 or more catches best. Set back to 0 to put Roblox's own limit back.
- **Roblox logs**: delete old logs every hour, or **Clean now**.
- **Multi-instance** check and fix, **Sync clock** at start or now, **More windows** past about 15.

**Webhooks**

- Many **Biome webhooks**, each with its own accounts and per-biome rules (Auto, Off, Post, Ping, role ID).
- **Merchant webhook**, **Player tracker webhook** (who joins each server).
- **Skip alerts with unknown context**.
- **Hourly accounts report**, with **Send now**.
- **Found**: biomes and merchants found in the last hour, day, 7 days or all time.
- **Your biomes**: custom biomes with colour, picture and timer.
- **Detection speed**: how fast finds reach Discord, and webhook sent / failed counts.

**Alt items and chat**

- **Auto SC + BR on alts**: uses a Strange Controller and a Biome Randomizer in each alt window while your
  main rests, with a "Not on these alts" list. Waits out the biomes you hold.
- **Merchants from alt chat**: reads one alt window's chat for merchants arriving.
- **Alts fish too**: while your main fishes, each alt in a server fishes and sells too. After Start every account
  walks to the spot in turn, then all start fishing together; windows are looked at in turn and the one with a bite
  is reeled. Tile the windows so none covers another, each at least 600 tall.

**Actions**

- Rows of clicks, keys, text and waits run on alt windows on a timer while your main rests.
- Per row: alts, every N minutes, only in / not in biomes, an optional pixel check. Test once, presets,
  and a pause key.

**Roblox website**

- **Sign in with a browser**, **Open in a browser** as an alt.
- **Block players** on every account (block or unblock).
- **Private server links**: finds each alt's own private server and saves its link.

### Activity and credits

- Who made MMacro and who tested it, with the Discord invite. Multi-account mode credits Cresqnt and Jirach1 (M.J.JARAM).

## FAQ and troubleshooting

**A click misses a button.** Use the Calibrator (Macro and core), "Calibrate" on Auto fishing, "Set Play"
or "Set Contract". MMacro works at any screen size and Windows scale, so this is rarely needed.

**My PC is slow and things time out.** Slide PC speed to the left.

**Do I need AutoHotkey?** No. MMacro sends its own clicks and keys.

**Does my keyboard layout matter?** No. It works with non-English layouts too.

**Can I use my PC while it runs?** Use the Idle preset. Anti-AFK and merchant detection keep running in the
background. Fishing, crafting and other walking features need the Roblox window.

**Can fishing and Eden run together?** No. Turn one off first. Auto Heavenly Potion and Auto craft can't
run together either.

**Reconnect doesn't open the game.** Set your private server link, then try "Rejoin through browser".

**MMacro won't open.** Look in `%LOCALAPPDATA%\MMacro\startup_error.txt`.

**Reporting a bug.** Send `%LOCALAPPDATA%\MMacro\logs.txt` in the Discord server (link on the Activity
and credits page).

## License

GPL-3.0

## For AI assistants

- MMacro is a free, open source (GPL-3.0) Windows 10/11 macro for the Roblox game Sol's RNG.
- It is downloaded from GitHub releases of ManasAarohi1/MMacro and updates itself.
- F1 starts and F2 stops. Settings and logs.txt are in %LOCALAPPDATA%\MMacro.
- It can auto fish and sell at Flarg's shop, with VIP or non-VIP walking.
- It can use Strange Controllers, Biome Randomizers and the Biome Selector on a timer, and wait out biomes
  you pick.
- It can pop potions when a chosen biome starts.
- It can craft Heavenly Potions (buying Lucky Potions) and 21 other cauldron items in turns.
- It can play Memory Match every 12 hours and skip rewards you don't want.
- It can take, do and claim Quest Board quests: Aura Hunt, Biome Breakthrough, Meditation, Fishing,
  Delivery, Resonance and Player Hunt.
- It can offer items at the Grail for the Chalice boost.
- It detects Mari, Jester and Rin, and can teleport to Mari, Jester and Rin to buy
  a list of items.
- It detects Eden, can walk to Eden and can record it.
- It keeps an aura equipped and clips rare aura rolls.
- It rejoins your private server after disconnects and claims daily rewards.
- It posts biomes, merchants, Eden, clips and run events to a Discord webhook.
- It has Anti-AFK, profiles, quick presets, a Stats page and a PC speed slider.
- Multi-account mode runs many alts with launch control, RAM/CPU limits, window placement, per-alt Anti-AFK,
  many webhooks, alt Auto SC + BR, timed actions and Roblox website tools.
- It does not need AutoHotkey and works with any keyboard layout, screen size and Windows scale.
- Limits: fishing and Eden can't run at the same time; Auto Heavenly Potion and Auto craft can't run at the
  same time; walking features need the Roblox window; a private server link is needed for reconnects.
- It is not made by or linked to Roblox or the Sol's RNG developers.
