# Bambu Tuner

A Windows app that helps you tune Bambu Lab printer profiles for speed and quality.

It walks you through a set of test prints for each filament, slices them with the copy of Bambu Studio on your PC, and turns what you measure into tuned presets.

![Your filaments, with the tuned values of the chosen one](screenshots/shelf.png)

> Early version. It has been used to tune PLA Basic and PETG Basic on a Bambu Lab X2D with a 0.4 mm nozzle. Other printers and filaments are only checked in software, and the new roll check has not been printed yet.

## Use it

1. Install [Bambu Studio](https://bambulab.com/download/studio) and finish its first-time setup.
2. Download the `.exe` from this repository's Releases page and open it. Windows may warn you because the app is not signed.
3. Your filaments are on the first page. Choose one, or press Add a filament, then open its tests. Check that the **build plate** under Print setup is right. Printing a file made for a different plate causes a "build plate mismatch" warning.
4. Work down the checklist from the first test to the last. Before each print, set what the red list says: Timelapse off, speed on Standard, and flow dynamics calibration off where it is listed.

After each answer you can print the same shape again with your new settings, to check it. That keeps your answer.

The app opens each test in Bambu Studio. You start the print yourself.

## The tests

Temperature tower, flow dynamics, flow rate (two passes), maximum flow, vertical lines, ringing, retraction and size check. After those come four extra tests, if you want them: cooling, large part size (a 145 mm bar), fit, and a final check of the finished profile. The app makes all the shapes itself. If some speeds show vertical lines, mark them and the finished profile stays out of them.

![A test, with the checklist on the left](screenshots/test.png)

## After the tests

- **Finish and install:** choose between quality and speed, then add the presets to Bambu Studio.
- **New roll check:** one small print that shows whether a finished profile still fits a new roll or colour, and which test to redo if it doesn't.
- **Print notes:** notes and photos for each filament. Each note keeps the values the profile had at that moment.

![Finish and install](screenshots/finish.png)

![New roll check](screenshots/roll.png)

## Where things are kept

- Results, notes and photos: `%LOCALAPPDATA%\BambuTuner`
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
