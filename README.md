# Cursors for Omarchy

A bar widget for the [Omarchy](https://omarchy.org) shell: download a cursor theme in your browser, then install and switch cursors from the bar.

## Features

- **Install downloads.** Lists cursor themes in your downloads folder, both archives (`.tar.gz`, `.tar.xz`, `.tar.bz2`, `.tar.zst`, `.zip`, `.7z`) and already-extracted folders. Click one to install it to `~/.local/share/icons` and switch to it.
- **Pick the folder.** Uses `~/Downloads` by default; **Change…** picks another folder (with zenity, kdialog or yad).
- **Switch cursors.** Every installed cursor theme is listed; click one to use it. Right-click the bar icon to jump to the next one.
- **Size.** Choose 24, 32, 48 or 64.
- **Remove.** Hover over a theme you installed to show a trash icon.
- **Remembered.** Your choice comes back after a reboot.

Supports Linux cursor themes, both xcursor (a folder with `cursors/` inside) and hyprcursor. Windows cursors (`.cur` / `.ani` files) aren't supported yet.

## Install

Requires Omarchy. The plugin runs inside the Omarchy shell, so it won't work on other distros, even Arch-based ones, without Omarchy.

```bash
omarchy plugin add https://github.com/Azen600/Omacursor.git --enable
```

Update later with:

```bash
omarchy plugin update azen600.cursors
```

Remove with:

```bash
omarchy plugin remove azen600.cursors
```

### Dependencies

These come with Omarchy: `hyprctl`, `gsettings` (glib2), `bsdtar` (libarchive) and `xdg-user-dir` (xdg-user-dirs).
For the folder picker you need one of `zenity`, `kdialog` or `yad`; without one, set the folder from a terminal (see below).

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

It doesn't connect to the network. Archives are extracted into a temporary folder first. Symlinks that point outside the theme are dropped, and archives over 200 MiB are refused.

## Command line

The helper script behind the widget also works from a terminal:

```bash
CURSORS=~/.config/omarchy/plugins/azen600.cursors/bin/cursors

$CURSORS list                     # installed themes
$CURSORS archives                 # themes found in the downloads folder
$CURSORS import <archive|folder>  # install one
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
i18n/en.json     English strings; add <code>.json files for other languages
```

## License

MIT, see [LICENSE](LICENSE).
