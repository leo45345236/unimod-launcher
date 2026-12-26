# Unimod Launcher guide

Type what you want in your game, and an AI builds the mod for you. Unofficial app, made with universal-modder.

## Install

1. Download the setup file from the release page and open it. You don't need admin rights.
2. Windows may show "Windows protected your PC", because the app is not signed with a paid certificate. Compare the file's SHA-256 with the one on the release page. If they match, click More info, then Run anyway. If they don't match, delete the file.
3. Open Unimod Launcher from the Start menu. A short tutorial starts by itself. You can see it again from Settings.

## Closing the app

Closing the window doesn't quit the app. It stays next to the clock at the bottom right, maybe behind the small arrow, and running jobs go on. Click the icon to open it again, or right-click it and choose Quit. You can turn this off in Settings.

## Connect your AI

![The setup list in Settings](setup.png)

Making mods needs Claude or Grok Build. You use your own account, and its usage limits count. Claude needs a paid plan; the free plan is not enough.

Open Settings and choose who works on your mods. The list below shows what is missing. Click Install or Sign in next to each red cross, from top to bottom, then Check again. You sign in in the AI's own window; this app never sees your password.

FFmpeg is optional. Some mods use AI-made pictures or sounds from a service called fal, which costs extra. You can always tell the AI not to use it.

## Make your first mod

![The Make a mod tab](make.png)

1. Open Make a mod and tick your game. If it isn't listed, click Add a game that isn't listed and choose the program that starts it.
2. Describe what you want. Say what it does, how it looks and which key starts it.
3. If you ticked two games, choose which one gets modded. The other one is only used for ideas or content.
4. Click Let Claude do it, or Let Grok Build do it. The AI opens in its own window. Answer its questions there.

Start small. One weapon, one creature or one new rule works better than a whole new game. Big ideas can take hours and use a lot of your AI limit, and not every game can be modded.

## Your library

![The library with all mods](library.png)

All mods shows every mod on your PC. By game shows your games; click one to see only its mods, start it, or make a new mod for it. Use the search box and the On, Off and Not finished filters to find a mod quickly.

- Installed: all files of the mod are in place. This doesn't prove that the mod works.
- Partly missing: some files are gone, often after a game update. Try Fix.
- Not finished yet: the AI hasn't marked the mod as done.
- Disabled: you turned the mod off.

What changed shows what the mod does to your game and lists its files.

## Change, Fix and Undo

![A chat about a mod](chat.png)

- Change opens a chat about the mod. Ask for something like "make it faster" or "use another key".
- Fix lets the AI look for the error by itself and repair it. Use it when a mod stops working.
- Undo last change, in the chat window, puts the mod's files back as they were before the last change.

The app saves a copy of the mod's files before every job. It does not save your game saves, so keep your own copy of saves you care about.

## Disable and delete

- Disable takes the mod out of the game and keeps its files safe. Enable puts it back.
- Delete takes the mod out of the game and moves its files to the Recycle Bin. The project folder stays unless you tick the box.

Files that another active mod needs stay in the game. Close the game first; the app never closes it for you. A save made with a mod may not load without it.

Sometimes the app doesn't know yet which files belong to the game itself. It then offers to let your AI find out. Say yes, wait for the answer, then press the button again.

## Stay safe

- Play modded games offline or in private matches. Online games can ban you, even for harmless mods.
- Don't use this app to cheat against other people or to get around anti-cheat.
- The AI works on the real files on your PC. Read what it asks before you say yes.
- Only mod games you own, and don't share a game's own files.

## When something goes wrong

- The button says Finish the setup: open Settings and install what has a red cross.
- An install fails: check your internet connection, then try again. If Windows asks for permission, click Yes.
- The AI stops or says you reached a limit: wait until your limit resets, then use Continue on the mod.
- Files are in use: close the game and its launcher, then try again.
- The game doesn't start any more: disable the mod. If that doesn't help, repair the game in Steam: right-click it, then Properties, Installed Files, Verify.
- The mod is gone after a game update: press Fix.

## Updates

When there is a new version, a Get version button appears in the Library. It opens the download page; install the new version over the old one. Your mods and chats stay. At the start the app asks GitHub for the newest version number. You can turn that off in Settings, under Tell me about new versions.

## Remove the app

Uninstall it from Windows Settings, under Apps. Your mods stay in your games, and your projects stay in the mods folder in your user folder. Turn every disabled mod on again first if you want to keep it.
