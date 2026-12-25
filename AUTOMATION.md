# InThisTown: one new video per run

1. `git pull`, then `sh setup.sh`.
2. Read every `title` and first lines in `stories/*.json`. Write `stories/NNN.json` (next free number), same format as 002.json.
3. Story rules: English, original, starts with "In this town..." or a short shocking hook (then "In this town"), one strange rule, a twist, a clear ending. 12-16 short scenes, 45-70 s. Suitable for young viewers: no real people, brands, violence, self-harm, sex, politics or copied stories. Vary premise, villain role and ending; do not repeat earlier ones.
4. Scene keys: see `SHOTS` and `validate` in `engine/make.py`. Signs (`hero`, `villain`) max 8 characters, leading `!` = red. `crowd` = list of short words. The caption ends with "(AI voice)" and 5 hashtags.
5. `python3 engine/make.py stories/NNN.json /tmp/sheet.png --stills`, look at the sheet, fix cut-off or nonsensical frames.
6. `python3 engine/make.py stories/NNN.json videos/NNN.mp4`
7. `git add stories videos && git commit -m "Video NNN" && git push`
8. Video URL: https://raw.githubusercontent.com/Zerotrace-ac/inthistown-videos/main/videos/NNN.mp4
