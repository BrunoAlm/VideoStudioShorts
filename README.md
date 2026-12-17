<div align="center">

<img src="ui/icon.png" width="96" alt="Video Studio icon">

# Video Studio

**A desktop studio for making YouTube videos, vertical Shorts and horizontal long-form, with Claude Code.**
One channel per series, one conversation per episode, and you approve every step.

**▶ [Watch the tour on YouTube (6 min)](https://youtu.be/JNyVXaey-_w)**

<img src="docs/screenshots/overview.png" alt="An episode in Video Studio: the test video, what happens now, the six steps and the Claude chat" width="100%">

</div>

---

Video Studio is a small desktop app for **Windows, macOS and Linux** that sits on top of [Claude Code](https://claude.com/claude-code).
You talk to Claude in a chat panel. Claude writes the script, makes the voice, and renders the test and the final video with your own pipeline.
The app shows where each episode is, puts every file on screen, and stops at the points where your OK is needed.

It is the **skeleton**: the app, its UI and the flow that turns references into a new channel.
It ships with **one small example engine** and no others. Your channels bring their own (Blender, Remotion, ffmpeg, anything Claude Code can run), described in a Claude Code skill.

> The interface speaks **English, Português and Español**. It starts in the language of your system; change it at the bottom of the sidebar, and Claude answers in it too.

## What it makes

The screenshots show **How It's Built**, a channel of 3D cutaway Shorts ("How a hole becomes a nuclear bunker"). Five of its videos:

<img src="docs/screenshots/showcase.jpg" alt="Frames from five How It's Built Shorts: a bunker, a dam, a gold mine, a car engine and a building" width="100%">

To be clear about what you get:

- **How It's Built runs on the author's own Blender engine, which is not in this repo.** Video Studio drove it: chat, approvals, review notes, delivery. The 3D comes from the engine.
- **The example channel (*Starter*) is what works out of the box.** It makes narrated explainer Shorts with real-time 3D scenes ([three.js](https://threejs.org), drawn in a headless browser), big captions, a free offline voice (Windows speech, or [Piper](https://github.com/rhasspy/piper) on macOS and Linux) and ffmpeg. It needs no API key, no Blender and no strong GPU: a 10 s video renders in about half a minute. Its files are in [`examples/starter/`](examples/starter/), a model for your own engines.
- **A new channel gets a new engine written by Claude** from your references. How good it is depends on the style, the tools on your PC, and the rounds of notes you give it.

## Highlights

- **Channels, not projects.** Each series is a channel with its own skill, folder and episode list. Drag channels in the sidebar to put them in your order.
- **Make a channel from references.** Paste YouTube links, local mp4s or a description. Claude studies the style, writes a style report for you to approve, then writes the channel's skill. No references? Open **My style** and pick the look by clicking: 30 presets, colors, font, caption and motion, shown live in a 9:16 frame.
- **One Claude session per episode.** Headless `claude -p` runs in the background. Close the tab and come back; the conversation is kept. Open episodes of several channels in tabs. A channel can run on Codex (ChatGPT) instead of Claude.
- **Six clear steps.** Idea, Script, Voice, Test, Final, Posting. Nothing renders before the script is OK.
- **Automation per channel.** *Review* (you approve the script and the test), *Mixed* (you approve only the script; the rest runs and posts on a schedule) or *Automatic* (nothing waits for you). Set the posting times for the last two.
- **Review on the frame.** Watch a test, click the picture to pin a note to that frame, and send all notes to Claude in one message.
- **A timeline that reads the episode.** Scenes, beats, words, pace, voice, SFX, music, checks and your notes on one ruler, plus a mixer.
- **Ideas.** Search YouTube for videos in your niche that got far more views than their channel's average. Claude picks the 3 most worth making; queue the topics you like.
- **Analyses.** Claude reads the YouTube numbers and the scripts, and says what to keep and what to change.
- **Post to YouTube from the app.** Upload a delivered episode with its title, description, tags and thumbnail, now or scheduled. See its numbers on the episode, and each channel's analytics on its **Analytics** tab.
- **Setup that fixes itself.** The **Setup** page checks the programs, the Claude login and each channel's keys, with a button for each missing piece.
- **Plan usage at a glance.** The 5-hour and weekly limits of your Claude and Codex (ChatGPT) plans are one click away in the sidebar.
- **Permission requests in the app.** When Claude needs to run something outside its allow list, the request shows in the chat for you to accept or deny.
- **Simple mode for brands.** For a business owner instead of a YouTube channel: **New brand** reads the brand's site and social links for its colors, font and logo; each video starts from a one-line brief and the owner's photos. Claude writes a layered project that the app plays live, the owner tweaks it by hand (text, photos, music, voice), and **Export** renders the mp4 for Reels, Stories, feed or YouTube. A free music pack, the brand's own ElevenLabs voice and phone sharing by QR code are built in.
- **Share a channel.** **Export channel** packs a channel's skill and engine (no episodes) into a zip anyone can import.

## A tour

### Episodes

Each channel opens on its episodes: what is in progress, what is delivered, and the next step for each one.
The bar above the list sets the channel's **Automation** and **YouTube** account, and **Find ideas** opens the idea search. **Queue** holds topics that start on their own when the channel is free.
The chat on the right is the channel's Claude. Ask for a new episode there, or press **New episode**.

<img src="docs/screenshots/episodes.png" alt="Channel page with the automation bar, the queue, episode cards and the chat" width="100%">

### Overview

Open an episode to see its newest video, the YouTube title and description, what happens now, and the six steps.
The step strip at the top marks what is done and what waits for you. Click a step to see its files: script versions, voice takes, stills, tests and finals.

### Review

**Review** opens a test or a final in the editor.
Click the video to drop a note on that frame, draw on it, and read the timeline below.
**Send to Claude** sends the open notes as one message, with the frame and the line of script each note belongs to.

<img src="docs/screenshots/review.png" alt="Review editor: the video, two open notes, and the timeline with scenes, beats, speech, pace, voice, SFX, music, checks and notes" width="100%">

The editor also checks the video for you:

- **Checks** marks black frames, frozen picture, silences and the loudness (YouTube plays Shorts at about -14 LUFS). It also marks a slow hook, fast speech and shots held too long. Click a mark to turn it into a note.
- **Pace** shows the words per second of each beat.
- **Compare** puts another version beside the open one, or under a wipe, synced by the speech. A note follows its words to a newer version, which asks you whether it is fixed there.
- **Player preview** (the phone button) draws the YouTube Shorts buttons and texts over a vertical video, or YouTube's player over a horizontal one. The safe-zone button shades the blocked areas. Each video sets its own shape, so one channel can mix 9:16 and 16:9.
- **Music lane**: click it to turn the music up or down (heard at once, sent as a note) or to write a note about the music at that instant.
- **Retention** shows YouTube's audience retention curve on a posted final.
- **Render frame** asks the engine to render the current instant, when the engine offers it (see [engine commands](#engine-packs)).
- Keys: **Space** plays, the arrows step frame by frame, **I** and **O** mark a range, **Z** zooms, **?** lists every shortcut.

### Analytics

The **Analytics** tab shows a channel's YouTube numbers over 7, 28, 90 or 365 days, each compared with the period before: views, engaged views, watch time, average view duration and % viewed, subscribers, likes, shares and estimated revenue. Below are views per day, traffic sources, countries, devices, age and gender, and a table of every video. Click a video for its retention curve, or tick 2 to 8 to compare them.

<img src="docs/screenshots/analytics.png" alt="Analytics tab with demo numbers: stat tiles, views per day, traffic sources, countries, devices, age and gender, and the video table" width="100%">

### Analyses

**New analysis** has Claude read the YouTube numbers together with each episode's script, and write what to keep and what to change: the best and worst retention, the most views, the most subscribers per view, the hook, title patterns and what to make next. Older analyses stay in the list on the left.

<img src="docs/screenshots/analyses.png" alt="Analyses tab with a demo analysis: headline, best and worst retention cards with why it worked, why it dropped and how to improve" width="100%">

### Ideas

**Ideas** searches YouTube for videos in a niche that got far more views than their own channel's average (the orange multiplier). Filter and sort the results, then **Pick with Claude**: Claude reads the results and the channel's own numbers, and picks the 3 ideas most worth making, each with a title and an angle. **+ Queue** adds a topic to the channel's queue.

<img src="docs/screenshots/ideas.png" alt="Ideas page with demo results: Claude's three picks and ten outlier videos with their multipliers" width="100%">

> The Analytics, Analyses and Ideas screenshots use made-up demo data (numbers, revenue, channels and videos), not a real channel.

### Production

**Production** lists every episode of every channel in three tabs: **In production**, **Ready to post** and **On YouTube**. Filter by channel, search, or open the deliveries folder.
Delivered files stay in the episode folders; the deliveries folder links to them, so they take no extra space.

<img src="docs/screenshots/production.png" alt="Production page, Ready to post tab, with four delivered episodes" width="100%">

### New channel

**New channel** takes a name plus references, a description, or both.
Claude downloads and studies the references, writes `videos/<channel>/_style/STYLE.md`, and waits for your OK.
After that it writes the channel's skill in `~/.claude/skills/<channel>-video/`, and the channel is ready for episodes.
**Start from an example channel** installs *Starter*; **Import a ready channel…** installs an engine pack.

<img src="docs/screenshots/new-channel.png" alt="The new channel dialog with name, references and description" width="100%">

### Setup

**Setup** lists what this PC needs and what each channel needs (programs, the Claude login, API keys), each with a fix button. The first steps on top take a new user from install to a first video.

<img src="docs/screenshots/setup.png" alt="Setup page: the PC is ready, first steps, and the programs on this PC" width="100%">

## Install

On macOS or Linux, see [macOS and Linux](#macos-and-linux) below.

**Windows:** Windows 10 or 11, 64-bit, with [winget](https://learn.microsoft.com/windows/package-manager/winget/) (it comes with Windows 11 and recent Windows 10).
You need a Claude **Pro or Max** plan. Engines may need more: the example needs nothing else; a 3D channel needs Blender; a channel with a cloned voice needs an ElevenLabs key.

1. Download **VideoStudioSetup.exe** from the [Releases](https://github.com/GabrielVigioli/video-studio/releases) page.
2. Double-click it. Pick English, Português or Español, then click **Next** through the steps.
3. The setup copies the app to `%USERPROFILE%\ShortsStudio` and installs what it needs, skipping what your PC already has:

   | What | Why |
   |---|---|
   | Python 3.13 + pywebview | runs the app and its window |
   | ffmpeg | thumbnails, waveforms, timeline |
   | yt-dlp | studies YouTube references for a new channel |
   | Claude Code | does the work |

**Updates:** the app checks the [Releases](https://github.com/BrunoAlm/VideoStudioShorts/releases) when it opens and every 30 minutes. Its version shows at the bottom of the sidebar. When a newer release is out and nothing is working, it downloads that release's setup, installs it silently and opens again by itself; while a video is being made, it waits and shows **Update to …** in the sidebar instead. macOS, Linux and git copies only show that a new version exists.

4. **Connect your Claude plan.** Video Studio runs on your own Claude plan, with no API key. Click **Connect to Claude**, sign in on claude.ai in the browser, click **Authorize**, then **Check**. The page shows **Connected** with your account. Already logged in to Claude Code? The page says so and you click **Next**.
5. On the last page, tick **Open Video Studio**.

The app opens from the desktop or Start menu shortcut. The first time, a welcome page offers **Open the example channel**, so you see the whole path before you create your own channel.
Windows may warn that the file is from an unknown publisher: click **More info**, then **Run anyway**.
If a part fails to install, the setup says which one; run it again, or read `logs\install.log` in the app folder. The **Setup** page in the app also fixes missing pieces later.
To remove the app, use **Settings > Apps**; your channels and videos stay in the folder.

<details>
<summary>Install by hand instead</summary>

Install Python 3.12+ ([python.org](https://www.python.org/downloads/), tick **Add python.exe to PATH**), [Claude Code](https://claude.com/claude-code) (run `claude` once and log in), `winget install Gyan.FFmpeg` and `winget install yt-dlp.yt-dlp`. Then:

```powershell
git clone https://github.com/GabrielVigioli/video-studio.git
cd video-studio
start.cmd
```

`start.cmd` installs `pywebview` on the first run and opens the app window.
To use your browser instead: `python app.py --browser`. The server listens on `127.0.0.1:8765`; set `SS_PORT` to change it.

</details>

### macOS and Linux

There is no setup wizard yet: `install.sh` checks what is missing, tells you the command for each piece, then installs the Python parts in a `.venv` folder.

1. Install what the app needs, if your system does not have it yet:

   | | macOS ([Homebrew](https://brew.sh)) | Debian / Ubuntu |
   |---|---|---|
   | Python 3.12 or newer | `brew install python` | `sudo apt install python3 python3-venv` |
   | ffmpeg | `brew install ffmpeg` | `sudo apt install ffmpeg` |
   | yt-dlp (optional) | `brew install yt-dlp` | `sudo apt install yt-dlp` |
   | [Claude Code](https://claude.com/claude-code) | `curl -fsSL https://claude.ai/install.sh \| bash` | same |

   Other Linux distributions: the same programs from your package manager.
2. Get the app and run the installer:

   ```bash
   git clone https://github.com/GabrielVigioli/video-studio.git
   cd video-studio
   ./install.sh
   ```

   It makes `.venv`, installs `pywebview` (with Qt's web view on Linux) and `playwright` with its Chromium, and writes `start.sh`.
3. Start the app with `./start.sh`. The first time, the **Setup** page checks the Claude login: click **Connect to Claude** and a Terminal window opens the sign-in.

Differences from Windows:

- The **Setup** page shows the `brew` or `apt` command for a missing program instead of an install button.
- The example channel speaks with Piper: the first voice run downloads it (about 60 MB). The 3D scenes use Playwright's Chromium instead of Edge.
- On Linux without a working app window (no Qt/GTK web view), the app opens in your browser instead. `./start.sh --browser` does that on purpose.
- If Chromium fails to start on Linux, install its system libraries once: `sudo .venv/bin/python -m playwright install-deps chromium`.
- Deleted episodes go to the Trash (`~/.Trash` on macOS, `~/.local/share/Trash/files` on Linux).
- Channels you create bring their own engines: a Blender engine needs Blender (on macOS the app finds it in `/Applications/Blender.app`).

## How to use it

0. **Try the example first (optional).** On the welcome page click **Open the example channel**, or click **New channel**, then **Start from an example channel**. Ask its chat for a video about any fact and follow the steps below.
1. **Create a channel.** Click **New channel** in the sidebar. Give it a name and paste references (YouTube links, a channel URL, or paths to mp4s), a description of the style, or both. Press **Create channel**.
2. **Approve the style.** Claude studies the references and writes a style report. Read it in the chat, ask for changes, and say OK. Claude then writes the channel's skill.
3. **Start an episode.** Press **New episode** or type in the chat, for example *"let's make a new video about the Lighthouse of Alexandria"*. Claude proposes ideas; you pick one.
4. **Approve the script.** The **Script** step shows the script. Edit it in place or ask for changes. Nothing renders before your OK.
5. **Check the test.** Claude makes the voice, stills and a low-resolution test. Open it with **Review**, leave notes on the frames, and press **Send to Claude**.
6. **Approve the final.** When the test is right, say so. Claude renders the final and writes the YouTube title and description. In *Review* mode, watch it and click **Approve final**. Claude then lists the test files it wants to delete and asks first, and proposes lessons for the channel's skill, one at a time, for your OK.
7. **Post it.** The **Posting** step uploads the delivered video (see [YouTube](#youtube)). Or post it yourself and paste the link with **Already posted**: the episode moves to **On YouTube** and shows its numbers.

To line up several episodes, open **Queue** on the channel page (or press **+ Queue** on an idea) and write one topic per line. When the channel has nothing running, the next topic starts a new episode on its own. In *Review* mode it stops at the script, so you come back to scripts waiting for approval.

Tip: the chat accepts everything Claude Code does. Ask for a still, a different voice, a shorter hook, or "show me the test again". The chat menu sets the model, the effort and an alert sound, and shows what the conversation cost.

## YouTube

Posting uses your own Google app, so no one else's quota or keys are involved. Set it up once:

1. Open [console.cloud.google.com](https://console.cloud.google.com/) and create a project.
2. In **APIs & Services**, enable **YouTube Data API v3** and **YouTube Analytics API**.
3. On the **OAuth consent screen**, pick **External** and add your Google account as a test user.
4. In **Credentials**, create an **OAuth client ID** of type **Desktop app** and download its JSON.
5. In the app, click **Set up YouTube** on the channel page, paste the JSON and click **Connect**. Sign in with the channel's account in the browser tab that opens and allow access. Each channel can post to its own YouTube account.

The client and its tokens are saved in `youtube.json` next to `app.py`, on your PC only, and kept out of git. **Forget account** in the same dialog deletes them.
A post can be private, unlisted or public, or scheduled: a scheduled video stays private until its time. Vertical videos up to 3 minutes become Shorts. A `thumb.jpg` or `thumb.png` in the episode's `entrega` folder is uploaded as the thumbnail.
Views and likes refresh every 10 minutes at most; the average watch percentage comes from YouTube Analytics, which lags about two days.
While your Google app is in testing mode, Google may ask you to sign in again after a week; publishing the consent screen avoids that.

## Where things live

```
video-studio/
  app.py              the server, the channel list and the Claude sessions
  youtube.py          posting and numbers (YouTube Data and Analytics APIs, standard library only)
  editor.py           the review editor's backend: timeline lanes, waveforms, notes
  ui/                 the interface (plain HTML, CSS and JavaScript, no build step)
  examples/starter/   the example channel as an engine pack folder (three.js + ffmpeg + a free offline voice)
  channels.json       your channels (created on first use, not in git)
  prefs.json          the UI language and the channel order (not in git)
  keys.json           API keys you enter on the Setup page (not in git)
  videos/<channel>/   each channel's episodes and its _style/ report (not in git)
  deliveries/         links to delivered videos (not in git)
  exports/            engine packs made by Export channel (not in git)
  youtube.json        your Google OAuth client and tokens (not in git)
  logs/               app, install and editor logs, and which conversation belongs to which episode (not in git)
~/.claude/skills/<channel>-video/SKILL.md   how Claude makes that channel's videos
```

An episode is a folder in `videos/<channel>/<episode>/`. The app reads it; it never needs a database.

```
videos/<channel>/<episode>/
  script_v1.md, script_v2.md   the script, one file per version (## TITLE, ## DESCRIPTION)
  episode.json                 your approvals and the YouTube video id once posted
  out/                         vo*.wav, stills/*.png, test_v*.mp4, final_v*.mp4, stems and the mix
  out/<video>.json             optional: what the Review timeline shows for out/<video>.mp4 (see below)
  out/timeline.json            optional: the same, for every video without its own file
  editor/notes.json            your Review notes
  entrega/                     the delivered *.mp4, ENTREGA.txt (title and description) and an optional thumb
```

Steps count as done when their files exist (a script, a voice track, a test mp4, a final mp4) or when you approve them, which is written to the episode's `episode.json`.

## Bring your own engine

The app does not render anything itself. It runs Claude Code with the channel's skill, and the skill says how videos are made: which scripts to run, where the outputs go, which checks to pass.
A good channel skill names:

- the folder layout of an episode, so the app finds the script, voice, tests and finals;
- the commands for a test render and a final render;
- the quality rules (length, framing, captions, loudness) and the points where Claude must stop for approval.

The skill that **New channel** writes is a starting point. Edit it as your pipeline grows.
[`examples/starter/`](examples/starter/) is a complete small engine to copy from: one Python script, one three.js scene page, one skill.

### The Review timeline

The Review editor shows the waveforms and runs the ffmpeg checks by itself. For scenes, beats, words, stills and sound effects, have your engine write one JSON file next to each video it renders: `out/test_v2.mp4` gets `out/test_v2.json` (times in seconds). A video without its own file uses `out/timeline.json`.

```json
{
  "duration": 21.4,
  "script": "script_v1.md",
  "beats":  [{ "n": 1, "t0": 0.0, "t1": 3.2, "text": "Octopuses have three hearts." }],
  "words":  [{ "w": "Octopuses", "t0": 0.0, "t1": 0.6, "beat": 1 }],
  "shots":  [{ "id": "b01", "set": "colour card", "beat": 1, "t0": 0.0, "t1": 3.2 }],
  "stills": [{ "file": "stills/b01.png", "shot": "b01", "t": 1.6 }],
  "checks": [{ "t": 3.2, "t1": 4.0, "kind": "caption-wide", "text": "Caption wider than the safe zone" }],
  "sfx":    [{ "t": 1.5, "file": "whoosh.wav", "gain_db": -6 }],
  "beds":   [{ "file": "music.wav", "t0": 0.0, "t1": 21.4, "gain_db": -18 }]
}
```

Only `duration` is required; leave out the lanes you do not have.

- `stills` (paths under `out/`) puts each still on its shot: click it to open it, and its rating goes to that shot.
- `checks` are your engine's own warnings, shown on the **Checks** lane next to the ffmpeg ones.
- Notes sent to Claude name the shot, beat and words under them. A note keeps the beat and word it was made on, so it lands on the same words in a re-timed version.
- When the video's length differs from `duration` by more than 0.5 s, the editor warns that the timeline is out of date.

To fix a caption, double-click its word on the **Speech** lane and type the right one. The app changes the word in the video's JSON file (and in `out/timeline.json`) and adds a note for Claude, so an engine that draws captions from that file (like the example) picks the fix up on the next render.

Each note sent to Claude carries its id, and the message ends with the command that marks notes fixed after a new render:

```
python editor.py fixed <notes folder> test_v3.mp4 #n123 #n124
```

The editor then shows **Fixed in test_v3.mp4 · Compare** on those notes.

### Engine packs

An engine pack installs a ready-made channel: its skill and its engine files. In the **New channel** dialog, click **Import a ready channel…** and pick the pack (`.zip` or `.ssengine`). **Start from an example channel** installs the pack in `examples/starter/`.
The app copies `skill/` to `~/.claude/skills/<skill>/` and `engine/` to `videos/<id>/`, adds the channel, and lists what the engine needs that this PC lacks.
Importing a newer version of an installed engine asks first and replaces its files; the episodes stay.

A pack is a zip with this layout (everything may also sit inside one top folder):

```
engine.json
skill/SKILL.md        and the rest of the skill folder
engine/               the channel root: engine scripts, templates, assets
README.md             optional: setup, licenses, credits
```

```json
{
  "id": "quick_tales",
  "name": "Quick Tales",
  "about": "Fast stories in 2D",
  "skill": "quicktales-video",
  "version": "1.0",
  "needs": { "programs": ["blender", "ffmpeg"], "env": ["ELEVENLABS_API_KEY"] },
  "commands": {
    "frame": "python _engine/make.py frame {ep} {t}",
    "test":  "python _engine/make.py test {ep}"
  }
}
```

`commands` is optional. With it, the editor runs the engine itself, in the channel folder, without Claude: `{ep}` is the episode folder (relative to the channel folder) and `{t}` the time in seconds.
`frame` renders one instant and prints the png's path as its last line (the **Render frame** button; the engine picks the quality). `test` and `stills` re-render after a caption fix (**Redo the test now**). `final` is also accepted. One command runs at a time per channel, for at most 3 hours; the log goes to `logs/editor/`.
A command starts with `python` (the app runs it with its own Python) or with a program inside the channel folder; anything else is refused. No shell: pipes and `&&` do not work.
A channel made in the app has no pack: Claude writes `engine.json` with its `commands` in the channel folder, and the app reads that file each time, so edits count at once.

`id` uses `a-z`, `0-9` and `_`; `skill` uses `a-z`, `0-9` and `-`. Episodes follow the generic layout: `<episode>/script_v*.md`, `out/test_v*.mp4`, `out/final_v*.mp4`, `entrega/*.mp4`.
To share one of your channels, click **Export channel** in the **…** menu on its page. The app writes `exports/<id>_<version>.zip` with `engine.json`, the skill and the channel folder, leaving out the episodes, the reference videos in `_style/refs/`, and files that look like secrets (`.env`, `*.key`, `*.pem`, tokens). Check the zip before you send it.
Pack only files you are allowed to share: many character, music and sound libraries forbid redistributing their raw files.

## Skills

[`skills/`](skills/) holds two Claude Code skills you can use without the app: `shorts-rules` (the rules for a YouTube Short: gates, pacing, safe zone, test renders, sound, QA) and `dub` (a finished video in another language without a new render). Copy a folder into `~/.claude/skills/` to use it.

## Phone access (optional)

Install [Tailscale](https://tailscale.com/) on the PC and the phone, with the same account on both. Run `python app.py --remote` once: it writes `remote.json` and prints the phone link. Then restart the app.
The app then listens on the network, but it answers only Tailscale addresses (100.64.0.0/10) that bring the token. Delete `remote.json` to turn phone access off.
If `remote.json` has an [ntfy](https://ntfy.sh/) topic, the app sends an alert to the ntfy app on the phone when the CPU or GPU runs hot, and when a scheduled post goes up or fails.

## Development

- `python check.py`, `python test_engine.py`, `python test_editor.py` and `python test_routes.py` run the tests. They work on temp folders, never on your channels. `python installer/smoke.py` runs all of them on a clean copy and starts the app once; the installer build runs it first and stops if it fails.
- The code is one topic per file, listed at the top of `app.py`. The comment above `CHANNELS` in `config.py` describes a channel and the episode folder layout. A new HTTP route is one function in `routes.py` plus one `expect(...)` line in `test_routes.py`.
- `python make_icon.py` rebuilds `ui/icon.ico` and `ui/icon.png`.
- The setup is `installer/ShortsStudio.iss` ([Inno Setup 6](https://jrsoftware.org/isinfo.php)) plus `installer/deps.ps1`, one step per dependency. Build it with `ISCC installer\ShortsStudio.iss`; the exe lands in `installer/Output/`.
- Translations live in `ui/lang/en.js` and `ui/lang/es.js`: Portuguese source text on the left, translation on the right; `{}` stands for a value. `ui/i18n.js` applies them as the UI renders.
- The UI is static files in `ui/`. Reload the window to see a change; restart `app.py` only for backend changes.

## Privacy

Everything runs on your PC. The app talks to the local Claude Code CLI, which uses your own Claude account.
It reaches other services only for what you turn on: Google, if you connect YouTube; ntfy.sh, if you set up phone alerts; winget and GitHub, while the setup installs programs. The example engine draws everything on your PC; its optional Piper voice is downloaded from Hugging Face when you ask for it.
Your channels, episodes, keys and deliveries stay in folders that are kept out of git.

## License

[MIT](LICENSE).

---

<div align="center">
Made with Claude Code by <a href="https://github.com/GabrielVigioli">GabrielVigioli</a>.
</div>
