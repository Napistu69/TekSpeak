# TekSpeak

TekSpeak is a free, open-source text-to-speech reader for Windows. It reads text and documents aloud in the
TekTribe Glass look. Everything runs on your own PC: no cloud, no account, no tracking.

## What it does

* Paste or type text, or open a `.txt`, `.md`, `.pdf`, `.docx` or `.epub` file.
* Reads sentence by sentence and highlights the sentence being read. Click any sentence to read from there.
* Play, Pause, Resume, Stop, Previous and Next. Speed from 0.5x to 2.0x, volume from 0% to 100%.
* **Offline neural voices** (Kokoro, 28 English voices). Download them once on the **Voices** page (about
  132 MB); after that they work without internet. Delete them there too.
* **Windows built-in voices**, ready straight away with no download.
* **Read what I copy**: switch it on in the toolbar or in Settings, then copy text anywhere and TekSpeak reads
  it. Options: start reading straight away or only load the text, ignore the same text copied twice, and a
  shortest-length limit so tiny accidental copies are ignored.
* **Save to Audio**: saves the text, or just the selected text, as a `.wav` file. It runs in the background
  with a progress bar and a Cancel button.
* Settings: theme (Ember by default, Jungle and other presets, four custom colours), font and size (7-28 pt),
  UI scale (Auto or 100-200%, good for 4K screens), voice engine and voice, and an optional update check.
* About: version, licence and links to GitHub and overseer.ae.

## Install

Download from the [Releases page](https://github.com/Napistu69/TekSpeak/releases):

* **TekSpeak-0.1.0-win64-setup.exe**: the Windows Installer. Newer versions install over older ones and keep
  your shortcuts.
* **TekSpeak-0.1.0-win64-portable.zip**: unzip anywhere and run `TekSpeak.exe`.

Check downloads against `SHA256SUMS.txt` if you like.

From source (Python 3.10 or newer):

```
pip install -e .
tekspeak
```

## Use

1. Paste text or click **Open file**.
2. Pick the engine and voice next to the Play button.
3. Press **Play**. Click a sentence to jump there.
4. To read copied text, turn on **Read what I copy**.
5. To save audio, click **Save to Audio**.

Shortcuts: Ctrl+O open, Ctrl+S save to audio, Ctrl+Enter play/pause, Ctrl+, settings.

## Self-check

`TekSpeak.exe --diagnose` prints a JSON report such as `{ "ok": true, "version": "0.1.0", ... }`.

## Licence

MIT, see [LICENSE](LICENSE). Third-party parts and their licences are listed in [NOTICE](NOTICE).
