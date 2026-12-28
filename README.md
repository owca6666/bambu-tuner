# Bambu Tuner

A Windows app that helps you tune Bambu Lab printer profiles for speed and quality.

It walks you through a set of test prints for each filament, slices them with the copy of Bambu Studio on your PC, and turns what you measure into tuned presets.

> Early version. The test prints are checked in software, but the results have not yet been confirmed on a real printer.

## Use it

1. Install [Bambu Studio](https://bambulab.com/download/studio) and finish its first-time setup.
2. Download the `.exe` from this repository's Releases page and open it. Windows may warn you because the app is not signed.
3. Check that the printer, nozzle, filament and **build plate** at the top are right. Printing a file made for a different plate causes a "build plate mismatch" warning.
4. Follow the guide from the first test to the last. Before each print, set what the red list says: Timelapse off, speed on Standard, and flow dynamics calibration off where it is listed.

The app opens each test in Bambu Studio. You start the print yourself.

## The tests

Temperature tower, flow dynamics, flow rate (two passes), maximum flow, vertical lines, retraction and size check. The app makes all the shapes itself.

## Where things are kept

- Results: `%LOCALAPPDATA%\BambuTuner`
- Test prints: `Bambu test prints` in your Documents folder

The app runs a small service that only this PC can reach (`127.0.0.1`).

## Run from source

Needs Windows and Python 3, with no extra packages: open `Start Bambu Tuner.cmd`.

To build the app:

```
pip install pyinstaller
python build.py
```

The result is `dist/Bambu Tuner.exe`.

To check the calculations, serve this folder with `python -m http.server` and open `test.html`.

## Files

| File | What it does |
| --- | --- |
| `app.py` | The app window |
| `autotune.py` | Local service: finds Bambu Studio, slices, saves results |
| `testprints.py` | Makes the test shapes |
| `extract_profiles.py` | Reads the stock presets from Bambu Studio |
| `tuner.js` | Tuning calculations |
| `index.html` | The page |
| `profiles.js` | Stock preset values taken from Bambu Studio 2.9.0.93 |
| `test.html` | Checks for the calculations |

Not affiliated with Bambu Lab.

## Credits

`profiles.js` is generated from the stock presets in [Bambu Studio](https://github.com/bambulab/BambuStudio) 2.9.0.93, which is licensed under the GNU AGPL v3. `extract_profiles.py` selects and repacks the values. The licence text is in `third-party/BambuStudio-AGPL-3.0.txt`.

## Licence

Copyright (C) 2026 owca6666

Bambu Tuner is free software under the GNU Affero General Public License, version 3. You can use, change and share it, but if you share a changed version, or let people use one over a network, you must offer them its source code under the same licence. It comes with no warranty. See [LICENSE](LICENSE).
