# Lab tests for deadline 1

Written 2026-12-10 for the owner's lab visit. Everything below has never been tested in the lab (README sections 4 to 6). Deadline 1 is Frank working on the wall: standing, behaving naturally, talking with the visitor, following them with head tracking and seeing them through the frontal camera (README section 5, D136).

Order: Part 1 needs only the LED wall PC and Moverse (known to work since October), so Frank on the wall gets checked even if the hub has trouble. Part 2 is the hub's tracking and vision. Write down what you see at each check (a phone note is fine, with the time), and bring back the files listed at the end.

Bring: clip-on microphone, 3D glasses, phone (slow motion video), USB stick, checkerboard, tape measure.

## Part 1: LED wall PC

### 1. Update the project
1. Close Unreal (editor and nDisplay window).
2. Double-click `update.bat` in the project folder and press a key. The first time it is not there yet: in PowerShell in the project folder run `curl.exe -L -o update.bat https://raw.githubusercontent.com/MatteoWood/MRLab-Agent/main/update.bat`, then double-click it.
3. If it asks about a locked file (`NDC_Basic`):
   - `Content/ExampleConfigs/NDC_Basic.uasset`: if it says the file there is an earlier version from the repo, type `yes` (that brings the view smoothing you asked for, D117; step 4 then checks the 3D). If it says the file has changes made on that PC, press Enter and note the message.
   - `Content/__ExternalActors__/DefaultMap/8/20/BYDHEQD265B040BKAIZ09D.uasset`: press Enter and note the message.
4. Note the version it shows at the end (short code and date).

### 2. Files and sound devices Frank needs
In the project's `Saved` folder, one line each:
- `OpenAIKey.txt`: the OpenAI key (probably there since October; check).
- `GitLabToken.txt`: the GitLab read token. Not there yet: copy the laptop's `Saved\GitLabToken.txt`.
- `VisionPort.txt`: `8770` (the port for Frank's view, as on the laptop; any free port that is not the Moverse port works).

Windows sound settings: the clip-on microphone as the default recording device, the wall's speakers as the default playback device. Unreal uses the defaults.

### 3. Open the editor
1. Open the project. If a message says `MRLabLive` could not be loaded or was built for another version: stop Part 1 and tell Claude (the engine on that PC changed, the plugin must be rebuilt on the laptop). Note Help > About Unreal Editor (expected 5.8.0, 55116800).
2. Press "Update Knowledge" (right end of the main toolbar). Note whether it downloads the knowledge files or fails (tests the lab PC's access to GitLab, Q14).

### 4. Frank on the wall, with Moverse tracking
1. Moverse running as usual. nDisplay Launch, config `NDC_Basic`, node `Node_0`.
2. 3D with glasses, then walk: does the view follow, does it glide or judder, does it lag (view smoothing, D117)?
3. The room: same colour near and far, walls and ceiling calm while you walk (no shimmer on textures or joint lines), the light against the real lab: warmer or cooler, brighter or darker (Q28, Q41).
4. Frank: standing with his idle (arms down, not spread), skin and hair sharp when you walk close (Q43), his size and place look right.
5. Frame rate: while the node runs, in a Command Prompt in the project folder:
   `"C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" Tools\node_fps.py`
   Note the numbers. Any crash: note the time (Q7).
6. Two quick checks while the node runs (each lasts only until the node closes; run `node_console.py` with the same Python as `node_fps.py` above):
   - Texture pool (Q43): look at Frank's face and hair from close up, then run `Tools\node_console.py "r.Streaming.PoolSize 4000"`, wait 10 s and look again. Sharper afterwards means the pool is too small.
   - Depth of field (Q42): run `node_fps.py` for 20 s, then `Tools\node_console.py "r.DepthOfFieldQuality 0"`, 20 s more of `node_fps.py`. Note both frame rates and whether anything in the picture got sharper.

### 5. Talk to Frank (same nDisplay node)
Wear the clip-on microphone. Check, and note anything wrong with its time:
- He answers from the wall speakers, the lips in sync with his voice.
- He does not react to his own voice (echo into your microphone).
- He stays silent while you speak and answers soon after you stop.
- Talk over him in the middle of an answer: he stops at the end of a word, looks surprised, then listens.
- He nods now and then while you talk; laugh once: he smiles.
- He looks at you while you talk (check from different places, through the 3D) and looks around otherwise.
- Ask a question about the lab (from the knowledge base).
- Ask about your shirt colour: without the hub running he should not know (vision comes in Part 2).
- Stay silent 2 minutes, then talk again: he still answers.

### 6. A recording for Claude (microphone level, Q24)
Whether Frank notices you talking over him depends on how loud his own voice (from the speakers by the wall) is in your microphone. One recording lets Claude set that.
1. Close the nDisplay node. In the editor's Outliner select `BP_Agent`; in its `LiveSession` component tick "Record Session" (category Tests), in its `Behavior` component tick "Trace Behavior".
2. Play in the editor (not nDisplay). Talk for about 3 minutes from where a visitor stands: questions, let him finish some answers, talk over him twice, laugh once, stay silent 20 s once.
3. Stop. Untick both boxes. Do not save the level (if asked when closing: Don't Save).
4. Copy the newest folder in `Saved\Recordings` and the `...-behavior.jsonl` file next to it to the USB stick.

## Part 2: tracking PC (hub tracking and vision)

### 7. Update the hub, and the Moverse question (Q30)
1. Close MRLabHub, double-click `update.bat` in the TrackingPC folder (GUIDE.md, section 1).
2. With Moverse still running: start `MRLabHub.exe`, Cameras page. Note what camera 1's tile says ("in use by another program" means the hub cannot use the frontal camera while Moverse runs).
3. Close Moverse. On the LED wall PC close the nDisplay node and the editor (only one program can receive the tracking).

### 8. Calibrate
As in `TrackingPC/README.md` (Procedure in the lab) and GUIDE.md section 3. Then on the 3D view page: a person standing 2 m in front of the middle of the wall should appear there, at eye height. Measure the distance between cameras 2 and 6 with the tape and compare.

### 9. Tracking into Unreal
1. Hub: press "Record tracking data", then "Start tracking".
2. LED wall PC: open the editor, nDisplay Launch. Does the view on the wall move with you?
   - No: GUIDE.md section 7 (`Tools\udp_listen.py` on the LED wall PC). Note what it prints.
   - Yes: 3D while walking and while standing still (steady?), compared with Moverse earlier; Frank's eyes find you.
3. Delay: GUIDE.md section 8 (slow motion video, five quick head stops). Note the hub's Picture age.

### 10. Vision
1. Hub, Vision page: the LED wall PC's address (as in `runtime\defaults.json`), port `8770`, Start vision. The first start loads the model for a few minutes.
2. Ask Frank: the colour of your shirt, how many fingers you hold up, your pose, what you hold in your hand. Note right or wrong and how long he took.
3. Copy the hub's Log (Vision page).

### 11. If time is left
A test recording with pictures (GUIDE.md section 6), for replays on the laptop.

## Bring back on the USB stick
- LED wall PC: `Saved\Logs\MRLabProject58.log` and `Node_0.log` (the latest ones), the recording from step 6, the version from step 1.
- Tracking PC: today's folders in `TrackingPC\recordings\`, the hub Log.
- Phone: slow motion videos, your notes.
- Anything you changed on the LED wall PC: only the changed files, not the whole project (D139).
