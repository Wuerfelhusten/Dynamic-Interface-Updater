# Dynamic Interface Updater (DIU)

DIU brings reskins of SWF interface mods to new versions of those mods.

When a mod author releases a new version of an interface mod (new panels, moved
elements, changed scripts), every reskin of the old version is outdated. Reskinners
usually work only on the finished SWF files in FFDec, so they would have to redo all
their work on the new version by hand. DIU does it for them:

- The **mod author** creates an **update package** from one or more old versions and the
  new version of the mod.
- Whoever **applies** the package to a reskin gets the reskin with the update's changes,
  the reskin's own look kept, and a **report** of what to check.

## How it works

1. **Matching:** DIU finds which characters of two SWF files correspond. Between versions
   of the mod author it never relies on character ids, because Flash renumbers them on
   every build; it uses export names, contents, instance names and positions in
   timelines. Between an old version and a reskin (edited in FFDec, which keeps ids) the
   ids are used as well.
2. **Comparing:** both the update (old → new version) and the reskin (old version →
   reskin) are compared element by element: graphics, text properties, every field of
   every placement in every frame (character, position, color, filters …), frame labels,
   scripts, exports and imports.
3. **Merging:** every change of the update is decided field by field. What the reskinner
   did not touch takes the update's value; equal changes need nothing; matrices and other
   structured values are merged part by part, so an author's horizontal move and a
   reskinner's vertical move both survive. Only different changes of the same part are
   conflicts: by default the update wins, and every conflict can be decided on its own.
4. **Writing:** the changes are written into the reskin; everything else keeps its bytes.
   New parts are copied with their dependencies. A check merges the update into the
   result again and reports anything not found.

## Using DIU

Start `DIU.exe` for the user interface with two tabs, **Apply Update** and **Create
Update**. Inputs can be SWF files, mod folders (loose files and BSAs) or mod archives
(zip, 7z, rar). Versions are read from the names (`OpenRaceMenu-0.9.6-beta.zip`,
`RaceMenu v0-4-20-0-…`) and can be entered by hand.

The same works on the command line:

```
DIU.exe create-update --old "OpenRaceMenu-0.9.4-beta.zip" --old "OpenRaceMenu-0.9.5-beta.zip" --new "OpenRaceMenu-0.9.6-beta.zip" -o "OpenRaceMenu update.zip"
DIU.exe apply-update "OpenRaceMenu update.zip" "My Reskin" -o "My Reskin (updated)"
```

- `--old`/`--new` take `PATH` or `PATH@VERSION`; `--name` sets the mod's name.
- `apply-update` writes the updated reskin as mod folder for MO2 or Vortex and the report
  next to it (`… (DIU report).html` and `.md`).
- `--conflicts update|reskin` sets who wins conflicts; `--choose CONFLICT_ID=reskin`
  decides single conflicts by their id from the report.
- Exit codes: `0` everything applied, `1` applied with conflicts, `2` errors.

An update package contains the old and new SWF files of the mod author, the precomputed
matching, the list of changes, the decompiled old and new versions of changed scripts and
a `SUMMARY.md` readable without DIU. Files the new version moved are recognized.

## Development

### Requirements

1. Install [Python 3.14](https://www.python.org/downloads/) and
   [uv](https://github.com/astral-sh/uv#installation).
2. Install a JDK (17 or newer, for example [Temurin](https://adoptium.net/)); `jlink` must
   be found through `JAVA_HOME` or the PATH.
3. Clone the repository with its submodules and run `uv sync` in it.
4. Build the minimal Java runtime for FFDec's library in `res/runtime`:
   `uv run scripts/build_runtime.py`

### Run, test and build

- Run from source: `uv run src/main.py`
- Tests: `uv run pytest`; type checks: `uv run pyrefly check`; lint: `uv run ruff check`
- Build the executable with `build.bat`; it is written to `dist/DIU`.

New Python code follows [CODESTYLE.md](CODESTYLE.md).

## Credits

- DIU is built on the application base of
  [Dynamic Interface Patcher](https://github.com/Cutleast/Dynamic-Interface-Patcher) and
  [cutleast-core-lib](https://github.com/Cutleast/cutleast-core-lib) by
  [Cutleast](https://github.com/Cutleast); DIP is a different program with another
  purpose.
- [FFDec](https://github.com/jindrapetrik/jpexs-decompiler)'s library by
  [Jindra Petřík](https://github.com/jindrapetrik) reads and writes the SWF files,
  hosted through [JPype](https://github.com/jpype-project/jpype).
- Qt by [The Qt Company Ltd](https://qt.io), [7-zip](https://www.7-zip.org) and
  [sse-bsa](https://pypi.org/project/sse-bsa/).

## License

GNU General Public License v3.0, see [LICENSE](LICENSE); FFDec's library and 7-zip have
their own licenses in `res/ffdec_lib` and `res/7-zip`.
