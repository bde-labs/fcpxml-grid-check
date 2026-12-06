# fcpxml-grid-check

Check Final Cut Pro XML timeline times against the sequence frame grid.

[![Checks](https://github.com/bde-labs/fcpxml-grid-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/fcpxml-grid-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/fcpxml-grid-check fcpxml-grid-check path/to/file.fcpxml

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/fcpxml-grid-check
fcpxml-grid-check path/to/file.fcpxml

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/fcpxml-grid-check.git && cd fcpxml-grid-check
python3 -B -m fcpxml_grid_check samples/on-grid.fcpxml
```

The bundled invented on-grid sample exits 0:

```
samples/on-grid.fcpxml - version info: fcpxml version 1.10
samples/on-grid.fcpxml sequence[1] frame-rate info: 30.00 frames per second (frameDuration 1/30s)
samples/on-grid.fcpxml - grid info: 10 time values checked in 1 sequence(s), 0 not on the frame grid
result files=1 errors=0 warnings=0 infos=3
not checked: whether Final Cut Pro imports the file, connected clips, nested spines, clip start and media times, timeMap retiming, compound clips in resources
```

An offline checker for Final Cut Pro XML files (`.fcpxml`). It tests whether the start and length of every item on a project's main timeline land exactly on a video frame, whether the frame rate is a common one, and whether the main-track clips follow each other.

Engineering demo. It checks the file's arithmetic against the sequence's own frame grid. It does not say whether Final Cut Pro will import or play the file, and it was not tested against Final Cut Pro. It does not judge the edit. Apple's FCPXML documentation wins over this tool.

Final Cut Pro can show "The item is not on an edit frame boundary" when a time falls between frames, and then recalculates the time on import, so an edit can move by a frame. Files written by scripts that start from seconds instead of frames are the usual cause.

## Run

```
python3 -B -m fcpxml_grid_check [--json] FILE.fcpxml...
```

Python 3.9 or newer, standard library only. The tool reads the files you name, writes nothing and never opens a network connection.

Each finding is one line:

```
<file> <place> <check> <severity>: <message>
```

`<place>` is `-` for the whole file, `sequence[N]` for the Nth sequence inside a project, or `sequence[N]/spine/<element>[K]` for the Kth element of that name on the sequence's main track. After the findings come a `result files=... errors=... warnings=... infos=...` line and a `not checked:` line. `--json` prints the same findings as one JSON object.

Exit codes: `0` no errors; `1` at least one error; `2` a usage error, a file that cannot be read, or a file that is not an FCPXML document.

## Times

A time is written `N/Ds` or `Ns` with whole numbers and an optional minus sign, for example `1001/30000s` or `3600s`. Anything else, such as `1.5s`, is a `layout` error. Times are compared as exact fractions, never as floating-point numbers. A time is on the frame grid when it is a whole number of the sequence format's `frameDuration`.

## Checks

| Check | Severity | When |
|---|---|---|
| `layout` | error | The file declares an entity (it is not parsed); the file is not well-formed XML; the root element is not `fcpxml`; `version` is missing or not `N.N`; a format `id` is defined twice; a time is not `N/Ds` or `Ns`; a `duration` is negative; a sequence has no spine or more than one; a spine child is not a known clip element. |
| `layout` | warning | A spine child has no `offset` or `duration`, or a sequence has no `duration`. The spine checks are skipped for that sequence. |
| `version` | info | The FCPXML version. |
| `sequence` | info | The file has no sequence inside a project. |
| `format-ref` | error | The sequence's `format` is missing or does not name a `format` with a readable, positive `frameDuration`. |
| `frame-rate` | info | The sequence's frame rate. |
| `frame-duration` | warning | The sequence's `frameDuration` is not one of 1/24, 1001/24000, 1/25, 1/30, 1001/30000, 1/50, 1/60 or 1001/60000 of a second (any equal spelling, such as `100/3000s`, counts). |
| `grid` | error | The sequence's `tcStart` or `duration`, or the `offset` or `duration` of a spine child, is not a whole number of frames. The message gives the frame count to two decimals and the two frames it falls between. |
| `grid` | info | How many time values were checked and how many are off the grid. |
| `spine-start` | warning | The first spine child that is not a `transition` does not start at the sequence's `tcStart`. |
| `spine-gap` | warning | A spine child that is not a `transition` does not start where the previous one ends (a gap or an overlap). |
| `spine-end` | warning | The sequence's `tcStart` plus `duration` is not where the last spine child ends. |

A missing `tcStart` counts as `0s`. For an `audition` on the spine, its effective duration comes from its active (first) child element. Formats are read from the top-level `resources` and, for FCPXML 1.2 and older, from the project's own `resources`.

## Not checked

Whether Final Cut Pro imports the file; connected clips and nested spines (they are in their parent clip's time); clip `start` values and media times; `timeMap` retiming; compound clips and other sequences in `resources`; media files on disk; DTD or schema rules.

## Tests

```
bash check
```

The tests build tiny made-up FCPXML strings in memory with invented numbers. `samples/on-grid.fcpxml` is that same invented document for the quickstart. No real Final Cut Pro file is included.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/fcpxml-grid-check/issues) or start a [discussion](https://github.com/bde-labs/fcpxml-grid-check/discussions). Run `bash check` from the repository root to verify all tests offline.
