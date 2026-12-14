# Contributing to Video Studio

Thanks for helping. Bug reports, ideas and pull requests are all welcome.

## Report a bug or ask for a feature

Open an [issue](https://github.com/GabrielVigioli/video-studio/issues/new/choose) and pick a form. For a bug, the steps to repeat it and the log matter most.

Before you paste a log or a screenshot, remove tokens, keys and anything personal.

Found a security problem? Do not open a public issue: see [SECURITY.md](SECURITY.md).

## Run it from source

Windows 10 or 11, Python 3.12+, Claude Code, ffmpeg and yt-dlp (the README has the install commands).

```powershell
git clone https://github.com/GabrielVigioli/video-studio.git
cd video-studio
start.cmd
```

`python app.py --browser` opens it in your browser instead of the app window. Set `SS_PORT` to use another port.

## Before you open a pull request

1. Run the tests. They work on temp folders, never on your channels:

   ```powershell
   python check.py
   python test_engine.py
   python test_editor.py
   python test_routes.py
   ```

2. Keep the pull request to one change. A small pull request gets reviewed fast.
3. For a big change or a new dependency, open an issue first so we agree on the idea before you write the code.

## How the code is laid out

- One topic per file. The list is at the top of `app.py`.
- A new HTTP route is one function in `routes.py` plus one `expect(...)` line in `test_routes.py`.
- The UI is static files in `ui/`, with no build step. Reload the window to see a change; restart `app.py` only for backend changes.
- UI text is written in Portuguese in the code. Add the English and Spanish text to `ui/lang/en.js` and `ui/lang/es.js`.
- Engines are separate from the app. To add your own, read "Bring your own engine" in the README.

## What not to commit

Channels, episodes, videos, keys and tokens (`youtube.json`, `remote.json`) stay out of git. Check `git status` before you commit.

## Other systems

The app runs on Windows only for now. A macOS or Linux port is welcome: open an issue first to plan it.

## Licence

By contributing, you agree that your work is released under the [MIT licence](LICENSE).
