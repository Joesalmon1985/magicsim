# P1: playing in a client with your own card images

## What was found (14 Dec 2026)

Discovery is read-only and does not search the disk. It reads the XMage client's Java preferences in the
registry, the XMage shortcuts on the desktop and in the Start menu, and the install's
`installed.properties`. Run it yourself with `.\lab.cmd xmage`.

| Item | Found |
|---|---|
| Install | `%USERPROFILE%\Documents\Games\mage-full_1.4.58-dev_2025-10-06_20-40` (desktop shortcut `XMageLauncher-0.3.8`) |
| Installed XMage client | **1.4.63-dev** (2026-11-17), jars `mage-client-1.4.63.jar`, `mage-common-1.4.63.jar` |
| Launcher Java | bundled Java 1.8.0_201; client options `-Xmx2000m -Djava.net.preferIPv4Stack=true` |
| Magicsim's engine | mage-bench fork at `cbc30e40`, **XMage 1.4.61 V1** |
| Card images | `...\xmage\mage-client\plugins\images`: 587 set folders, about 19 GB, plain files (not zip), default location |
| Client preferences | 155 values in `HKCU\Software\JavaSoft\Prefs\mage\client` (window layout, stops, card sizes, last server) |
| Decks | `%USERPROFILE%\Documents\Decks` (from the client's last-deck preferences) |

## Option 1, your own client against Magicsim's server: not possible

XMage's server refuses any client whose version differs from its own. `MageServerImpl.connectUser`
compares `MageVersion` major, minor, release and release info ("Wrong client version ..., expecting
version ..."). Your client is 1.4.63, the lab's server is 1.4.61 V1. Even with that check removed, the two
builds exchange Java-serialised view objects whose classes changed between releases, so a mismatched
client is not safe to use. Moving the lab's engine to 1.4.63 would mean rebasing the mage-bench fork onto
upstream, which is a separate project.

## Option 2, Magicsim's client reusing your image collection: implemented

Magicsim's GUI client is the mage-bench build, which matches the server. Copying 19 GB of images is not
needed, and pointing the client straight at your folder is not safe. Reading the client code showed two
things:

- At every start the client walks its image folder and **deletes** files it considers broken: zero-byte
  files, `*.tmp` and `*.thumb.zip` (`CardImageUtils.checkAndFixImageFiles`, called from `MageFrame`).
- It downloads mana symbols into, and writes SVG temp files under, the same folder.

So the lab's client now gets:

1. **A private, writable image folder** (`data\xmage-client\images`, gitignored). Downloads, mana symbols,
   temp files and the start-up clean-up stay there. The small `symbols` and `default` folders are copied in
   once from your collection, so nothing is downloaded.
2. **Your image folder as a read-only fallback for card and token images.** Engine patch
   `0002-client-read-only-image-fallback.patch` adds `-Dxmage.images.readOnlyFallbackDir`. It is consulted
   only by the image cache's read path (`ImageCache` → `CardImageUtils.buildImagePathToCardOrTokenForRead`).
   Downloads keep using the private folder, even in "redownload" mode.
3. **Private preferences seeded from yours.** The client runs with
   `-Djava.util.prefs.PreferencesFactory=commanderlab.SeededPreferencesFactory`, which loads a snapshot of
   your 155 client settings (window layout, stops, card sizes) and keeps every change in memory. Passwords,
   cookies and per-server sessions are left out of the snapshot. Your registry node is never written.

Before this change, `lab play` started the client with the default Java preferences, which are the same
registry node your own XMage client uses. Each lab session could therefore overwrite your saved server
address, port and user name (your registry currently shows `localhost:17171` and the user `Joe`, consistent
with that). From now on the lab's client cannot touch them. Your own XMage client's server settings may
need resetting once if you play online.

## Automated checks (run by me, results in the report)

- `.\lab.cmd xmage runs\perf-b0-c1\decks\pantlaza.resolved.dck ...`: every card of the four benchmark decks
  has an image at the exact printing the engine uses (84/84, 73/73, 87/87, 75/75).
- `tests\test_performance.py::test_client_profile_reads_owner_images_without_touching_them`: preparing the
  client profile copies only `symbols` and `default`, leaves secrets out of the seed, and leaves the source
  folder byte-for-byte unchanged (file list, sizes and modification times).
- A before/after snapshot of your whole image folder around a real `lab play` session (14 Dec 2026): 96,502 files, 18.44 GB; names, sizes and modification times identical after the lab client had started, connected and run its start-up image clean-up. Card art in a game was not checked by eye (step 2 below).

## Manual acceptance test (about 10 minutes, needs you)

```powershell
.\lab.cmd xmage
```
1. Check that it names your install and says the lab client reuses the images.

```powershell
.\lab.cmd play --deck eowyn --name Joe
```
2. The XMage client opens and connects as Joe. Card art should show in the lobby's deck editor and in the
   game, not text-only card frames. Window layout and card sizes should look like your own client.
3. In the lobby, join the table "AI Puppeteer" with the deck file the console prints. You can instead pick
   one of your own decks from `%USERPROFILE%\Documents\Decks`; it must be a legal Commander deck in the
   1.4.61 card pool.
4. Play a few turns against the three Generalist opponents and check that your cards and theirs show
   images. Close the client or press Ctrl+C in the console to end.
5. Open your normal XMage from its own launcher and check that it is unchanged (server, user name, images).

Claude opponents work the same way (`.\lab.cmd play --config configs\human-vs-3-claude.toml`). That uses
your Claude subscription, so it was not run during this exercise.
