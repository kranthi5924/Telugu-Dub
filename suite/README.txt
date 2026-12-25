QuickDub Suite • Windows 10/11 x64
===================================
Extract the complete ZIP to a short local path like C:\QDSetup.
Close QuickDub first. Back up projects and keep the older installation.
Allow 30 GB free for both editions plus working space. Unsigned launchers.
The Microsoft Visual C++ 2015-2022 x64 runtime may be needed.

Run Setup.exe and choose Yes for both programs or No for Fresh alone.
These are separate applications. They do not share project databases.
Fresh tests an actual Telugu WAV before committing the install.
Launch QuickDub Fresh from Start or %LOCALAPPDATA%\QuickDubFresh\Start_QuickDub.cmd.
Select a local video, import Sample_Telugu.srt, then Dub & listen.
See Fresh.txt for controls and limitations.

Pro setup is fetched from the owner's GitHub release and verified before
launch. Existing managed Pro users can skip reinstalling it. For Pro alone
run Pro_Only.cmd. If the download fails, save this exact file beside Setup.exe
and retry Pro_Only.cmd.
https://github.com/kranthi5924/Telugu-Dub/releases/download/v1.5.0/QuickDub_Setup_v1.5.0.exe
SHA-256 24464af57fcbe3c108d163d22e2e4200e06d9ef9e9b5042436430a97395ffec8

In QuickDub Pro, choose Video > Set up models. Review terms and download
models on your PC. OmniVoice weights are for non-commercial use. Svara
requires separate compatible weights via Video > Svara files. Only use
authorized voices. Translation needs compatible local resources.
To exchange lines between apps export QuickDub SRT and import it in the
other app. Audio takes, voice assignments and projects stay separate.

Optional legacy Portable Saffron owners only
Portable_Update.cmd installs previous editor changes in the existing portable
folder. Portable_Restore.cmd rolls back those app changes. Never choose the
managed QuickDubPro folder. See PortableUpdate/Editor.txt.

Tests here use simulated Windows launch and voice results. The real Pro
download, model setup, Windows playback and final exports need on-device
verification. See QuickDub-Setup.log if an install step fails.
