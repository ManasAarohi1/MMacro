# MMacro

A free Windows macro for the Roblox game **Sol's RNG**. It fishes, crafts, does quests, buys from merchants,
uses biome items, plays Memory Match, keeps you in your server and posts what happens to Discord.
You set it up in a simple window and press **F1** to start.

Linux and Mac are test builds. Linux: download `MMacro.AppImage`, allow it to run as a program and open it.
Mac: unpack `MMacro_mac.tar.gz` and open `READ ME FIRST.txt`.
The Windows download, file paths and exe steps below do not apply there.

## Highlights

- **Auto Fishing with smart selling**: walks to the ocean, fishes, and sells at Flarg's shop. It checks the
  shop's "Sells for" price, so it only sells while there is fish to sell.
- **Auto Quest Board**: takes, does and claims quests by itself, including Resonance offers at the Grail and
  Player Hunt in a public server.
- **Auto Daily Quests**: does the daily quests it can (Lucky and Speed Potions, Fortune II and Haste I crafts, the obby)
  and claims every finished one.
- **Auto Obby Blessing**: runs the obby for the Basic Blessing on a timer, in the biomes you pick (Glitched, Dreamspace
  and Cyberspace to start with).
- **Auto Chalice**: offers the biome's item at the Grail when a biome you picked starts, and shows the boost.
- **Crafting at Stella's cauldron**: Auto Heavenly Potion (buys the Lucky Potions for you), Auto Craft for 21
  potions in turns, and "Refill After Crafting".
- **Auto Memory Match**: plays the Memory Match stand every 12 hours, with a picture list of rewards to skip.
- **Merchant Detection and auto buying**: pings Discord when Mari, Jester or Rin
  show up, teleports to Mari, Jester and Rin and buys your list.
- **Biome Selector, Strange Controller and Biome Randomizer**: used on a timer, with a "Biomes to Skip" picker
  so rare biomes are never rolled away.
- **Auto Reconnect**: rejoins your private server after a disconnect or kick.
- **Eden**: Eden Detector, walk to Eden and Record Eden.
- **Aura clips**: saves a clip when you roll a rare aura.
- **Discord webhooks**: biomes, merchants, Eden, clips, crafts, quests and run reports.
- **Anti-AFK** that works in the background while you use your PC.
- **Profiles and quick presets** (Idle, Fishing, Eden).
- **Any resolution and any Windows scale**, windowed or full screen.
- **New web-style GUI** with a live Dashboard and a Stats page.
- **Multi Macro**: run many alt accounts next to your main, with launch order, spares, RAM and CPU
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
| F6, F7, Pause or Scroll Lock | Pause key for alt Actions (Multi Macro, you pick which) |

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
- **Quick Switches** in one place: Anti-AFK, Clip Rare Auras, Auto Equip Aura, Auto Reconnect,
  Auto SC + BR, Auto Potions, Auto Fishing, Auto Merchant Buying, Eden Detector, Background Mode.
- Run clock, and "Alts open" when Multi Macro is on.

### General

**Profiles**

- **Quick Setup**: Idle, Fishing and Eden presets. Idle leaves only Anti-AFK on, so it runs
  while you use your PC. Fishing or Eden turns that one on and the other off, with Auto Reconnect and Merchant
  Detection on.
- **Saved Profiles**: Load, Save as and Delete named sets of settings. A profile saves every setting except the
  webhook, server link, accounts and PC speed.

**Anti-AFK and Reconnect**

- **Anti-AFK**: jumps every 5 minutes so you don't get kicked. Works while Roblox is behind other windows.
- **Auto Reconnect**: rejoins your private server after a disconnect. "Set Play button" shows it where Play is.
- **Rejoin Through Browser**: use this if the Roblox link won't open the game.
- **Fix Missed Clicks**: only needed if a click misses.
- **Daily rewards**: claimed automatically after the daily reset (midnight UK time) and after a rejoin.

**Auras**

- **Auto Equip Aura**: puts your chosen aura back on after every roll.
- **Clip Rare Auras**: saves a clip when you roll an aura from "1 in N" or rarer.
  - Clip quality: 768p, 1080p, 1440p or 4K (above 1080p uses more memory and CPU).
  - **Own Recorder**: presses your recorder's clip key instead (click the key box, press the key).
  - **Open clips** opens the clips folder.

**Speed**

- **PC Speed** slider from 0.4x (Slowest) to 4.0x (Fastest). Normal is 1.0x, Fast 1.4x. Slide left if your PC
  lags: slower mouse, longer waits.

### Auto Fishing

- **On** switch: walks to the ocean, fishes and sells at Flarg's shop.
- **VIP**: turn off if you don't own VIP.
- **Fix Missed Clicks**: Set buttons, only if a click misses the bar or the shop.
- **Selling**
  - **Sell When Bag Is Full**: sells when the game says your bag is full.
  - **Sell After**: fish caught before selling (0 turns it off).
  - **Sell All Fish**: sells every fish in your bag.
  - **Types of Fish to Sell**: kinds of fish sold when Sell All Fish is off.
  - Smart selling: checks the "Sells for" price before each sale and stops when nothing is left to sell.
- **This run**: fish caught, per hour, fish points gained, sells and fish lost.
- Fishing and the Eden Detector can't run together.

### Items and potions

**On a timer**

- **Auto SC + BR**: uses a Strange Controller and a Biome Randomizer as each runs out.
- **Biomes to Skip**: pick biomes to wait out. No SC, BR or Biome Selector until they end.
- **Auto Biome Selector**: every hour, picks the biome you choose. Biomes: Starfall, Hell, Null, Corruption,
  Sand Storm, Snowy, Rainy, Windy, Heaven (it shows which Drive it uses).

**Potions**

- **Auto Potions**: uses potions when a biome starts. Add a biome, then add potions and an amount (1 to 9999)
  for it.

**Crafting** (at Stella's cauldron)

- **Auto Heavenly Potion**: turns the recipe's Auto on once, then buys 250 Lucky Potions at Flarg after each
  one is crafted (needs Auto Fishing). Turn **Buy Lucky Potions** off to use the ones already in your bag; then
  Auto Fishing isn't needed.
- **Auto Craft**: takes turns on your picked items. Turns each one's Auto on for its turn, adds everything
  and crafts.
  - **Items to Craft**: one turn each, in your order. Heavenly Potion, Godlike Potion, Potion of Bound, Warp Potion,
    Godly Potion (Zeus / Poseidon / Hades), Fortune Potion I-III, Haste Potion I-III, Jewelry Potion,
    Zombie Potion, Diver Potion, Rage Potion, Forbidden Potion I-III, Void Heart.
  - **Time per Item**: minutes on one item before the next (5 to 1440).
  - **Refill After Crafting**: goes back to add everything as soon as the crafted notification shows.
- Auto Heavenly Potion and Auto Craft can't run together.

**Grail**

- **Auto Chalice**: offers the biome's item at the Grail when a picked biome starts. Every new biome joins
  the boost and the hour starts again. Biomes: Windy, Snowy, Rainy, Sand Storm, Hell, Starfall, Heaven,
  Corruption, Null.
- **Chalice Boost**: biomes offered this hour, total luck and roll speed bonus, and time left.

**Memory Match and Quest Board**

- **Auto Memory Match**: walks to the stand when it's ready (every 12 hours) and plays every pair.
  - **Rewards to Skip**: click rewards you don't want. Every other reward is still matched.
- **Auto Quest Board**: claims and finishes quests. Pick which kinds it does:
  - Aura Hunt, Biome Breakthrough, Meditation.
  - Fishing (only finished with Auto Fishing on).
  - Delivery (Lime, Stella, Jake): walks over and hands the item in; dismissed if you don't have it.
  - Resonance (Grail): walks to the Grail and offers the item once its biome comes.
  - Player Hunt: joins a public server and uses your Player Hunt aura's skills until it's done (30 min max).
  - **Next Visit**: also goes when the Quests dot shows or a quest is done.
  - **Dismiss Other Quests**: removes quests it won't do from the board.
  - **Player Hunt Aura**: the aura it puts on for Player Hunt.

### Merchants and Eden

**Merchants**

- **Merchant Detection**: tells you when a merchant (Mari, Jester, Rin) shows up.
- **Merchant block**: while detection is on, MMacro keeps Roblox ready so merchant visits are caught. If one
  got past, it rejoins your server.
- **Auto Merchant Buying**: teleports to the merchants you tick (Jester, Mari, Rin) and buys the items
  on that merchant's list.
- **Items to buy**: one list per merchant. Type a name or pick from the list. Leave Amount empty to buy all
  they have. Typos are fixed to the real item name.

**Eden**

- **Eden Detector**: pings your webhook when Eden shows up.
- **Walk to Eden**: walks there and takes the Contract. "Set button" only if its click misses. Uses a
  Portable Crack at Start and to get back after a merchant trip or rejoin.
- **Record Eden**: saves a 60 second clip of Eden.
- **Discord Ping**: your Discord user ID, pinged for Eden.

### Stats

- **Runs**: everything MMacro did for Last run, Last hour, Today, Last 7 days, Last 30 days, All time or
  a Custom date range (fish, sells, crafts, merchants, biomes and more).
- **Biomes Seen**: every biome seen while MMacro ran, with counts.
- **Not seen yet** and **Seen least**.

### Discord and Server

- **Discord webhook**: biome, merchant and Eden pings, with a link to your server. Says if the webhook is still active, without
  posting. Show / Hide, and
  **Send a test** with the real answer from Discord.
- **Private server link**: used for reconnects and biome pings.
- What gets posted:
  - Every new biome; Glitched, Dreamspace and Cyberspace ping @everyone. Ado's Concert biomes show when
    they end.
  - Merchants
  - Eden, aura clips, crafts, Lucky Potion buys, Memory Match done, quests claimed, Biome Selector and
    Auto Potions use.
  - Macro started / stopped, disconnects, rejoins and problems (for example a missing Portable Crack).

### Accounts (Multi Macro)

Add an alt, then turn on Multi Macro at the top of the page. Alts are other Roblox accounts on the same PC. Your main account is the one
Roblox is signed in to on this PC: don't add it as an alt. If you do, MMacro skips it and says so.

**Alts and servers**

- **Add** an alt with its .ROBLOSECURITY cookie, **Account Manager Import** (port, group,
  password, merge, overwrite sign-ins or servers), or **Sign in with a browser**.
- Per alt: its own private server, note, group and **Always Open** (opens even when the open limit is reached).
- **Max Alts Open**, **Wait Between Alts**, **Spare Alts** (wait and replace an alt that won't start),
  **Restart Alts Every** N hours.
- **Main Account First**, **Anti-AFK** (Jump, Walk or Zoom every N minutes), **Free Up Memory**, **Arrange Windows**,
  **Low Graphics** (low quality, 30 FPS).
- **Account Servers**: which alt is in which server.
- **Merchant Notification**: sends a Discord message when a merchant arrives in an alt's server.
- **Missing Merchants Fix**: keep it on, or MMacro only notices a merchant the first time it comes (Windows asks for admin).

**Opening and restarting alts**

- **Opening Order** per alt: Move to top, Move up, Move down, or Open last next time.
- **Open One at a Time**: the next alt starts once the last one is in the server.
- **Wait Before the First Alt**, **Join Time Limit**, **Pause**.
- **One Alt per Public Server**: an alt that lands with another alt is started again.

**Stuck alts**

- **No Activity Limit**, **Loading Time Limit** and **Title Screen Time Limit** restart an alt that is stuck.
- **Max Join Tries**: stops trying an alt that fails to get in N times in a row, until you press Try again.
  Signed out alts need a new sign-in. Turned off alts stay closed.

**Close timer and clean up**

- **Close Alts After** N hours, **Discord Warning**, **Discord Ping**.
- Close **Leftover Alt Windows**, or **Close All Roblox**.

**Manage alts (bulk actions)**

- Tick alts, then Open, Restart, Close, Show, Hide, Turn on, Turn off, Try again or Remove.
- **Remove Old Alts** by days not opened and status. **Backups**: daily, before imports and deletes; Restore.

**Alt windows, RAM and CPU**

- **Move New Windows**: Off, One spot or Grid, with spot and size (small like 200 x 150 saves GPU).
  **Hide the Title Bar**, **One Window per Alt**.
- **Close Extra Launchers** and **Close Launcher Errors** for Bloxstrap / Fishstrap.
- **Anti-AFK per alt**: own action, title screen action, key press length and **Mix Actions**; Test.
- **Free Up Every** N seconds, **Only Alts Using More Than** N MB, and a **Memory Limit** per alt.
- **Limit Alt CPU**: pauses alt windows part of the time (separate percent in a server and on the menu), a
  lowest-FPS floor, full speed for sign-in, biomes and merchants, a "Always Full Speed" list, and
  **Close Extra Browser Processes**. Your main account is never paused.

**Roblox settings and Windows tools**

- **Roblox Settings**: Lock Settings, Saved Settings (Save as, Apply, Delete), and an editor for every value.
- **FPS Limit**: every Roblox opened after Start runs at most this many FPS (main and alts), and the walks are timed
  to it. 0 for no limit, 10 at least; 20 or more catches best. Set back to 0 to put Roblox's own limit back.
- **Delete Old Log Files** every hour, or **Delete Logs Now**.
- **Only One Roblox Opens** check and fix, **Fix the Clock** at start or now, **Allow More Windows** past about 15.

**Webhooks**

- Many **Biome webhooks**, each with its own accounts and per-biome rules (Default, Off, Message, Ping, role ID).
- **Merchant webhook**, **Player Webhook** (who joins each server).
- **Skip Incomplete Messages**.
- **Hourly Report**, with **Send now**.
- **Biomes and Merchants Found**: biomes and merchants found in the last hour, day, 7 days or all time.
- **Custom Biomes**: your own biomes with colour, picture and timer.
- **Detection Speed**: how fast finds reach Discord, and webhook sent / failed counts.

**Items and fishing on alts**

- **Auto Strange Controller (SC)** and **Auto Biome Randomizer (BR)**: each has its own switch, for all alts and
  in each alt's Options. Used while your main account is not busy, never in the biomes you keep.
- **Other Items**: any other item, each with its own amount, repeat time, biomes and alts. With no biomes picked it is
  used in any biome except the ones you keep; a biome you pick for it always counts.
- **Auto Fishing on Alts**: while your main fishes, each alt in a server fishes and sells too. After Start every account
  walks to the spot in turn, then all start fishing together; windows are looked at in turn and the one with a bite
  is reeled. Arrange the windows so none covers another, each at least 600 tall.

**Actions**

- Rows of clicks, keys, text and waits run on alt windows on a timer while your main rests.
- Per row: alts, every N minutes, only in / not in biomes, an optional Colour Check. Test now, presets,
  and a pause key.

**Roblox website**

- **Sign in with a browser**, **Open in a browser** as an alt.
- **Block Players** on every account (block or unblock).
- **Private Server Links**: finds each alt's own private server and saves its link.

### Credits

- Who made MMacro and who tested it, with the Discord invite. Multi Macro credits Cresqnt and Jirach1 (M.J.JARAM).

## FAQ and troubleshooting

**A click misses a button.** Use "Set buttons" (General, or Auto Fishing), "Set Play button"
or "Set button" next to Walk to Eden. MMacro works at any screen size and Windows scale, so this is rarely needed.

**My PC is slow and things time out.** Slide PC speed to the left.

**Do I need AutoHotkey?** No. MMacro sends its own clicks and keys.

**Does my keyboard layout matter?** No. It works with non-English layouts too.

**Can I use my PC while it runs?** Use the Idle preset: Anti-AFK keeps running in the background.
Fishing, crafting and other walking features need the Roblox window.

**Can fishing and Eden run together?** No. Turn one off first. Auto Heavenly Potion and Auto Craft can't
run together either.

**Reconnect doesn't open the game.** Set your private server link, then try "Rejoin Through Browser".

**MMacro won't open.** Look in `%LOCALAPPDATA%\MMacro\startup_error.txt`.

**Reporting a bug.** Send `%LOCALAPPDATA%\MMacro\logs.txt` in the Discord server (link on the Credits page).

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
- It can do and claim daily quests, and run the obby for the Basic Blessing.
- It can offer items at the Grail for the Chalice boost.
- It detects Mari, Jester and Rin, and can teleport to Mari, Jester and Rin to buy
  a list of items.
- It detects Eden, can walk to Eden and can record it.
- It keeps an aura equipped and clips rare aura rolls.
- It rejoins your private server after disconnects and claims daily rewards.
- It posts biomes, merchants, Eden, clips and run events to a Discord webhook.
- It has Anti-AFK, profiles, quick presets, a Stats page and a PC speed slider.
- Multi Macro runs many alts with launch control, RAM/CPU limits, window placement, per-alt Anti-AFK,
  many webhooks, alt Auto SC + BR, timed actions and Roblox website tools.
- It does not need AutoHotkey and works with any keyboard layout, screen size and Windows scale.
- Limits: fishing and Eden can't run at the same time; Auto Heavenly Potion and Auto Craft can't run at the
  same time; walking features need the Roblox window; a private server link is needed for reconnects.
- It is not made by or linked to Roblox or the Sol's RNG developers.
