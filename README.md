# Cursors for Omarchy

A bar widget for the [Omarchy](https://omarchy.org) shell: download a cursor theme in your browser, then install and switch cursors from the bar.

## Features

- **Install downloads.** Lists cursor themes in your downloads folder, both archives (`.tar.gz`, `.tar.xz`, `.tar.bz2`, `.tar.zst`, `.zip`, `.7z`) and already-extracted folders. Click one to install it to `~/.local/share/icons` and switch to it.
- **Install from a file.** **Install from a file…** opens a file picker: choose the `.zip` (or `.tar.gz`, `.tar.xz`, or a single Windows `.cur` / `.ani`) you downloaded, wherever it is. It's installed to `~/.local/share/icons` and switched to, and stays in the list so you can switch back to it any time.
- **Pick the folder.** Uses `~/Downloads` by default; **Change…** picks another folder (with zenity, kdialog or yad).
- **Switch cursors.** Every installed cursor theme is listed; click one to use it. Right-click the bar icon to jump to the next one.
- **Size.** Choose 24, 32, 48 or 64.
- **Remove.** Hover over a theme you installed to show a trash icon.
- **Remembered.** Your choice comes back after a reboot.

Supports Linux cursor themes, both xcursor (a folder with `cursors/` inside) and hyprcursor, and Windows cursor themes (`.cur` / `.ani` files, animated ones included).

### Windows cursor themes

A Windows theme is converted to xcursor as it's installed, at sizes 24, 32, 48 and 64:

- If the pack has an `install.inf`, it decides which file is which cursor. Otherwise the file names do (`normal`, `help`, `busy`, `text`, `hand`, `link`, `move`, `vert`, `horz` and so on). A pack with only one file uses it as the arrow.
- A missing hand, help or up-arrow cursor reuses the arrow. Anything else missing (text, resize and so on) comes from Adwaita.
- Packs from sites that name the arrow `cursor` and the hand `pointer` (as in CSS) are recognized too.

If a pack has both Linux and Windows versions, the Linux one is installed.

## Install

Requires Omarchy. The plugin runs inside the Omarchy shell, so it won't work on other distros, even Arch-based ones, without Omarchy.

```bash
omarchy plugin add https://github.com/Azen600/Omacursor.git --enable
```

To remove it:

```bash
omarchy plugin remove Omacursor
```

### Dependencies

These come with Omarchy: `hyprctl`, `gsettings` (glib2), `bsdtar` (libarchive), `xdg-user-dir` (xdg-user-dirs) and `python3` (only used to convert Windows cursors; standard library only).
For the file and folder pickers you need one of `zenity`, `kdialog` or `yad`; without one, use the terminal commands below.

## What it changes on your system

Plugins run unsandboxed, so here is everything this one touches:

| What | Where |
|------|-------|
| Installed themes | `~/.local/share/icons/<theme>/` |
| Live cursor | `hyprctl setcursor <theme> <size>` |
| GTK apps | `gsettings` keys `org.gnome.desktop.interface cursor-theme` and `cursor-size` |
| XWayland / fallback | `~/.icons/default/index.theme` (`Inherits=<theme>`) |
| Saved choice | `~/.local/state/omarchy-cursors/current` |
| Downloads folder | `~/.local/state/omarchy-cursors/folder` |

It doesn't connect to the network. Archives are extracted into a temporary folder first. Symlinks that point outside the theme are dropped, and archives over 200 MiB are refused. Windows cursor files are only read and decoded, never run; files over 8 MiB, images over 256 px and more than 256 frames are refused.

## Command line

The helper script behind the widget also works from a terminal:

```bash
CURSORS=~/.config/omarchy/plugins/Omacursor/bin/cursors

$CURSORS list                     # installed themes
$CURSORS archives                 # themes found in the downloads folder
$CURSORS import <archive|folder|.cur|.ani>  # install one
$CURSORS pick-file                # choose a file in a dialog; prints its path
$CURSORS apply <theme> <size>     # switch now and remember it
$CURSORS remove <theme>           # delete a theme from ~/.local/share/icons
$CURSORS folder [<dir>|--reset]   # show, set or reset the downloads folder
```

## Where to find cursor themes

Look for **Linux / X11** cursor themes, for example on [pling.com](https://www.pling.com/browse?cat=107) or in GitHub releases (Bibata, BreezeX, Phinger and others). Theme authors set their own licenses; this repo doesn't ship any themes.

## Files

```
manifest.json    plugin manifest
BarWidget.qml    the bar icon and popup
bin/cursors      helper: list, import, apply, remove, folder
bin/wincursor.py converts Windows .cur/.ani themes to xcursor
i18n/en.json     English strings; add <code>.json files for other languages
```

## License

MIT, see [LICENSE](LICENSE).
