# Lab tests for deadline 1

Written 2026-12-10 for the owner's lab visits (2026-12-10 afternoon, 2026-12-15 for 3 hours). Everything below has never been tested in the lab (README sections 4 to 6). Deadline 1 (2026-12-17, D155) is Frank working on the wall: standing, behaving naturally, talking with the visitor, following them with the hub's head tracking and seeing them through the frontal camera.

The Moverse app stays off: the hub owns the cameras and does both tracking and vision (owner, D155). Unreal still receives the hub's packets through the Moverse Unreal plugin (D143).

Write down what you see at each check (a phone note is fine, with the time), and bring back the files listed at the end. If something fails, note it and go on with the next step: most checks of Frank work even without tracking.

Bring: clip-on microphone, 3D glasses, phone (slow motion video), USB stick, checkerboard, tape measure.

## Visit 2026-12-15: check the fixes of 2026-12-11, then measure the frame rate
What changed since 2026-12-10 (README section 8): the hub no longer stops sending for 50-70 ms every second; Frank keeps 0.4 s of his voice in reserve so the stream's short pauses do not break it; he stays silent from a quieter level of your voice (the clip-on microphone at its Windows level of 2026-12-10, about 60 %); the Record tracking data button turns red.
1. Lab API key: not solved, the Decisions still failed on 2026-12-15 (README Q46). Command Prompt in the project folder:
   `"C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" Tools\test_openai_key.py`
   It tests the key in `Saved\OpenAIKey.txt` in about 20 s and says whether Frank's Decisions work; send Claude the lines it prints (the key is not in them).
2. Update both PCs: `update.bat` on the LED wall PC (section 1 below) and on the tracking PC (GUIDE.md section 1). Note both versions.
3. Windows sound settings on the LED wall PC: the clip-on microphone at the same level as on 2026-12-10 (about 60 %). The new levels are set for that; if you change it, tell Claude the new value.
4. Frame rate test: done remotely on 2026-12-12, skip it. The wall stays at about 56 fps (README D165). In the editor on the LED wall PC, Editor Preferences > General > Performance > "Use Less CPU when in Background" stays ticked (D164); without it the wall drops to about 33 fps.
5. Recording of a conversation (about 10 minutes): Command Prompt **as administrator** in the project folder, then hub "Record tracking data" (it turns red) and "Start tracking", then nDisplay Launch:
   `"C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" Tools\lab_record.py`
   Ask Frank for long answers, standing and walking; start talking twice while he is silent (he must stay silent until you stop) and twice while he speaks (he must stop at a word end); walk around for 2 minutes. Say aloud what goes wrong (the transcript keeps it) or press Enter. `q` + Enter at the end.
   Without anyone in the lab (over TightVNC): "Stop tracking" on the hub, then in a second Command Prompt in the project folder
   `"C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" Tools\moverse_sim.py stand 2 --lab`
   sends a still fake head 2 m in front of Frank (Ctrl+C stops it). Good for step 4 (same view in every picture); not for step 5.
6. Bring back: the two `Saved\LabRecord\<date_time>` folders, the hub's file in `TrackingPC\recordings\` of the same time, and your notes.

## 1. Update the LED wall PC
1. Close Unreal (editor and nDisplay window).
2. Double-click `update.bat` in the project folder and press a key. The first time it is not there yet: in PowerShell in the project folder run `curl.exe -L -o update.bat https://raw.githubusercontent.com/MatteoWood/MRLab-Agent/main/update.bat`, then double-click it.
3. If it asks about a locked file (`NDC_Basic`):
   - `Content/ExampleConfigs/NDC_Basic.uasset`: if it says the file there is an earlier version from the repo, type `yes` (that brings the view smoothing you asked for, D117; step 4 then checks the 3D). If it says the file has changes made on that PC, press Enter and note the message.
   - `Content/__ExternalActors__/DefaultMap/8/20/BYDHEQD265B040BKAIZ09D.uasset`: press Enter and note the message.
4. Note the version it shows at the end (short code and date).
5. In the project's `Saved` folder, one line each:
   - `OpenAIKey.txt`: the OpenAI key (probably there since October; check).
   - `GitLabToken.txt`: the GitLab read token. Not there yet: copy the laptop's `Saved\GitLabToken.txt`.
   - `VisionPort.txt`: `8770` (the port for Frank's view, as on the laptop; any free port that is not the Moverse port works).
6. Windows sound settings: the clip-on microphone as the default recording device, the speakers by the wall as the default playback device. Unreal uses the defaults.

## 2. Start the hub (tracking PC)
1. Close MRLabHub, double-click `update.bat` in the TrackingPC folder (GUIDE.md, section 1). Note the version.
2. Start `MRLabHub.exe`, Cameras page, Connect.
3. Calibration: look at the calibration watch on the Tracking page and the 3D view check (a person standing 2 m in front of the middle of the wall appears there, at eye height). Calibrate again (GUIDE.md section 3) only if a camera is marked "MOVED?" or the check is off.
4. Press "Record tracking data", then "Start tracking".
5. Vision page: the LED wall PC's address (as in `runtime\defaults.json`), port `8770`, "Start vision".

## 3. Open the editor (LED wall PC)
1. Open the project. If a message says `MRLabLive` could not be loaded or was built for another version: tell Claude (the engine on that PC changed, the plugin must be rebuilt on the laptop). Note Help > About Unreal Editor (expected 5.8.0, 55116800).
2. Press "Update Knowledge" (right end of the main toolbar). Note whether it downloads the knowledge files or fails (tests the lab PC's access to GitLab, Q14).

## 4. Frank on the wall
1. nDisplay Launch, config `NDC_Basic`, node `Node_0`.
2. Does the view on the wall move with you (hub tracking into Unreal, never tested)?
   - No: note it and go on with 3 to 6 (the view stays fixed). At the end, try GUIDE.md section 7 (`Tools\udp_listen.py` on the LED wall PC, Unreal closed) and note what it prints.
   - Yes: 3D while walking and while standing still: does the view follow, glide or judder, lag (view smoothing, D117)?
3. Tops of the wall panels by the ceiling (fixed 2026-12-10, D159): no pale strip in the gap under the ceiling tiles, also at the first panels by the wall.
   Skirting boards (fixed 2026-12-10: view height D157, model D158; needs the update of step 1 after that; the first editor start then rebuilds the room mesh for a minute): the virtual side skirting boards continue the real ones at the same height (7 cm), close to the wall and from 3 m away, also when you crouch; the virtual floor does not rise towards the back.
   The room: same colour near and far, walls and ceiling calm while you walk (no shimmer on textures or joint lines), the light against the real lab: warmer or cooler, brighter or darker (Q28, Q41).
4. Frank: standing with his idle (arms down, not spread), skin and hair sharp when you walk close (Q43), his size and place look right.
   Looking at you (changed 2026-12-16, D170): when you start speaking from the side he turns to you within about 2 s, not slower and not snappy; while he speaks he looks at you most of the time; tell him something for 30 s with pauses: he keeps looking at you, nods now and then about 1 s after a finished sentence (not in the middle of one), and says no "mm-hmm"; no clicks or cut-off sounds before he answers. Ask two yes/no questions: he must still answer them aloud.
5. Frame rate: while the node runs, in a Command Prompt in the project folder:
   `"C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" Tools\node_fps.py`
   Note the numbers. Any crash: note the time (Q7).
6. Two quick checks while the node runs (each lasts only until the node closes; run `node_console.py` with the same Python as `node_fps.py` above):
   - Texture pool (Q43): look at Frank's face and hair from close up, then run `Tools\node_console.py "r.Streaming.PoolSize 4000"`, wait 10 s and look again. Sharper afterwards means the pool is too small.
   - Depth of field (Q42): run `node_fps.py` for 20 s, then `Tools\node_console.py "r.DepthOfFieldQuality 0"`, 20 s more of `node_fps.py`. Note both frame rates and whether anything in the picture got sharper.

## 5. Talk to Frank (same nDisplay node)
Wear the clip-on microphone. Check, and note anything wrong with its time:
- He answers from the speakers, the lips in sync with his voice.
- He does not react to his own voice (echo into your microphone).
- He stays silent while you speak and answers soon after you stop.
- Talk over him in the middle of an answer: he stops at the end of a word, looks surprised, then listens.
- He nods now and then while you talk; laugh once: he smiles.
- He looks at you while you talk (check from different places, through the 3D) and looks around otherwise.
- Ask a question about the lab (from the knowledge base).
- Vision: ask the colour of your shirt, how many fingers you hold up, your pose, what you hold in your hand. Note right or wrong and how long he took. Copy the hub's Log (Vision page).
- Mute key (new 2026-12-16, D173): click the wall window once, press `M` and talk: he does not react. Press `M` again: he hears you. Nothing shows on the wall.
- Stay silent 2 minutes, then talk again: he still answers.

## 6. A recording for Claude (microphone level, Q24)
Whether Frank notices you talking over him depends on how loud his own voice (from the speakers by the wall) is in your microphone. One recording lets Claude set that.
1. Close the nDisplay node. In the editor's Outliner select `BP_Agent`; in its `LiveSession` component tick "Record Session" (category Tests), in its `Behavior` component tick "Trace Behavior".
2. Play in the editor (not nDisplay). Talk for about 3 minutes from where a visitor stands: questions, let him finish some answers, talk over him twice, laugh once, stay silent 20 s once.
3. Stop. Untick both boxes. Do not save the level (if asked when closing: Don't Save).
4. Copy the newest folder in `Saved\Recordings` and the `...-behavior.jsonl` file next to it to the USB stick.

## 7. Delay (if tracking reached Unreal)
GUIDE.md section 8: slow motion video, five quick head stops. Note the hub's Picture age.

## 8. If time is left
A test recording with pictures (GUIDE.md section 6), for replays on the laptop.

## Bring back on the USB stick
- LED wall PC: `Saved\Logs\MRLabProject58.log` and `Node_0.log` (the latest ones), the recording from section 6, the version from step 1.
- Tracking PC: today's folders in `TrackingPC\recordings\`, the hub Log.
- Phone: slow motion videos, your notes.
- Anything you changed on the LED wall PC: only the changed files, not the whole project (D139).
