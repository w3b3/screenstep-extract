# Screenstep Extract

Turn a phone screen recording into a local, chronological UX review. Each visually distinct screen gets one JPEG. Returning to a previous screen creates another visit pointing to the same file.

## Run on macOS

Use Python 3.10+ and FFmpeg 8 on your PATH. No pip packages or API keys required.

```sh
brew install python ffmpeg
git clone https://github.com/w3b3/screenstep-extract.git
cd screenstep-extract
python3 screenstep.py "$HOME/Downloads/demo.MP4" -o review --zip
open review/storyboard.html
```

Replace the example path with your recording. Choose a fresh output directory each time. Without -o the script creates a sibling directory named after the input with a -steps suffix.

Review the storyboard before sharing. Click a screenshot for the larger version. The optional review.zip includes the HTML, screenshots and timeline.json. Extract the archive before opening the HTML. No audio or source video is included. Screens may contain passwords, notifications or personal information. There is no automatic redaction. Keep output outside public repositories.

## Tune the result

| Goal | Options | Tradeoff |
| --- | --- | --- |
| Detailed walkthrough | defaults | Can capture typing and scrolling pauses |
| Dim HDR screenshots | --pq-screen | Approximate contrast correction for PQ phone screens. Can clip highlights and change colours. Leave off for SDR. |
| Short overview | --stable 4 --pixels 90 | May miss checkboxes and brief errors |
| Catch brief messages | --fps 8 --stable 2 --pixels 10 | More noise and processing |
| Include changes near the top | --ignore-top 0 | Clock changes can produce extra screens |

FFmpeg samples at 4 Hz by default. Each 144 × 256 RGB thumbnail is compared against the first sample of the current candidate. A change needs 18 pixels with a channel difference above 26. The top 4% is ignored only in comparisons. Two matching samples qualify a state. The first and last sampled frames also qualify. Matching an earlier state reuses its first image. A second decode exports the selected frames at up to 1080 pixels wide. Runtime grows with the number of unique states.

Visit times are approximate seconds from the start on the sampling grid. A visit marks the first qualifying sample in a run. The time between visits can include animations, typing and discarded states. Visual similarity can merge different screens or split one screen. The recording alone cannot prove where someone tapped.

## Suggested AI review

Read timeline.json in visit order, including returns. Reference each visit by timestamp and screenshot. Describe the visible state, likely action, result, friction and any evidence gaps. Separate observed changes from inferred actions. Flag ambiguous transitions for review in the original video.

## Tests

Run `python3 -m unittest -v` from the repository root. Tests generate a temporary portrait recording with a small control change, a return, a status change, a flash and a final screen.
