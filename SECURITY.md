# Security policy

## Supported versions

Only the latest [release](https://github.com/GabrielVigioli/video-studio/releases) gets security fixes.

## Report a vulnerability

Do not open a public issue for a security problem.

Report it in private: open the repository's **Security** tab and click **Report a vulnerability**. Only the maintainer sees the report.

Please include:

- what the problem is and what an attacker could do with it
- the steps to repeat it
- the Video Studio version and your Windows version

You can expect a first answer within 7 days. When a fix is released, the release notes credit you, unless you ask to stay anonymous.

## What is in scope

- The local server (`127.0.0.1:8765`) and its HTTP routes.
- Phone access: the token in `remote.json` and the check that only Tailscale addresses are answered.
- How the app stores and uses the YouTube tokens in `youtube.json`.
- The installer and the scripts it runs.
- The example engine.

## What is out of scope

- Problems in Claude Code, Python, ffmpeg, yt-dlp or other programs the app uses: report those to their own projects.
- Engines and skills that you or someone else added to the app.
- An attacker who already controls your Windows account.
