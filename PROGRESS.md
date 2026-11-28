# Build Progress

## Phase 1 — Scaffold & Scriptwriter

- Status: complete (2026-11-25)
- Added the dependency manifest, environment template, package scaffold, and strict dataclass JSON validation.
- Added deterministic offline data-battle content and the Cloudflare Workers AI client.
- Verification: valid fixture accepted, invalid visual type rejected, and the mock CLI completed.
- Exact next step: implement neural voiceover and structured word timestamps.

## Phase 2 — Neural Voiceover & Word Timestamps

- Status: complete (2026-11-25)
- Added Edge TTS streaming with `en-US-AndrewNeural` and exact `WordBoundary` capture.
- Added deterministic offline mock audio plus scene-indexed structured timestamps.
- Verification: the mock CLI produced narration and timestamps, and Phase 5 exercised live WordBoundary events.
- Exact next step: implement 60 FPS safe-zone motion visuals.

## Phase 3 — 60 FPS Programmatic Motion Visuals

- Status: complete (2026-11-25)
- Added direct RGB24-to-FFmpeg 60 FPS rendering with eased hook, bar-race, and KPI animations.
- Shorts primary visuals respect the bottom 25% and right 15% UI safe zones.
- Verification: ffprobe confirmed 1080×1920 H.264 video at 60 fps in the mock export.
- Exact next step: assemble final video.

## Phase 4 — Assembler & End-to-End Test

- Status: complete (2026-11-25)
- Added concat assembly, word-highlighted ASS captions, procedural whoosh/pop SFX, and H.264/AAC export.
- Added CLI support for `--mode`, `--topic`, `--batch`, and `--mock`.
- Verification: the offline mock CLI produced a 12.50-second 1080×1920, 60 fps H.264/AAC export at output/verification/output/20261125_173715_935317_nvidia-vs-apple_01/.
- Exact next step: validate the live path and render the first upload week.

## Phase 5 — Live Generation & Week 1 Upload Pack

- Completed on 2026-11-25. All seven Week 1 live Shorts passed verification.
- Live generation reads the repo-local environment, validates script structure and duration, repairs fenced JSON and dangling commas, and labels procedural fallback exports as offline drafts.
- The Week 1 plan fixes chart values to dated references and uses Cloudflare to polish 10 narration lines per topic. Metadata includes source URLs and a review flag.
- Edge TTS uses explicit WordBoundary events and retries with a faster read when expanded spoken numbers need more time. Narration, cuts, effects, and captions share a frame-aligned timeline. Two-pass FFmpeg loudnorm targets −14 LUFS and −1.5 dBTP before AAC encoding.
- Mock verification passed. Topic #1 ran live through the requested Workers AI endpoint, which identified its serving model as @cf/meta/llama-3.1-8b-fast-v2. Andrew Neural returned 82 word boundaries.
- The live Topic #1 command passed. After the editorial revision, frames at 0.175 s and 0.320 s highlighted “How” and “did” respectively. Comparing a sampled passage of the encoded mix against the narration measured 0 ms of audio delay.
- The initial batch completed six topics. Day 5 exposed a line that outlasted its cut. The shorter line and adaptive TTS rate resolved it. Running "python main.py --batch 7" again rendered Day 5 and skipped the verified topics.
- Every final file contains 1,920 H.264/yuv420p frames at 1080×1920 and 60 fps. ffprobe measured 32.00 seconds for both the video and AAC streams in each file, starting at 0.000 s. Final integrated loudness ranges from −14.08 to −13.99 LUFS. The highest measured true peak is −1.33 dBTP.
- Running "python main.py --batch 7 --topics-file topics_week1.txt" skipped all seven topics. The aggregate [upload sheet](output/upload_sheet.csv) contains seven rows with linked companion metadata, ten tags per video, and suggested 7:30 p.m. IST slots from November 25 through December 1, 2026.
- Next step is to review the seven descriptions, source links, and suggested slots in the upload sheet before uploading.

## Phase 6 — Natural Narration, Safe Typography & Branded Visuals

- Completed on 2026-11-26. The offline smoke test and forced live Topic #1 render passed.
- Brian Multilingual uses +2% with Ava Multilingual as alternate. Every scene follows its measured speech plus a quarter-second breath, with frame rounding. Raw word timing is preserved.
- Captions are measured in groups of up to three words and sit in a dark rounded pill at 68% of frame height. Headers use a maximum of two lines. Chart labels use complete names or recognizable short forms.
- Added perspective dot-grid motion, spotlights, branded vector badges, rolling comparisons, sourced trend trails and delta badges. Cached PNG, WebP, JPG and JPEG icons in assets/icons/ can replace the vector mark by asset name.
- The typography and motion audit passed on 210 sampled Week 1 frames. The mock export passed at 12.50 seconds with 750 H.264 frames at 1080×1920 and 60 fps. AAC audio measured −13.99 LUFS and the low-pass bed measured −28.00 LUFS.
- The forced live command was `python main.py --mode shorts --topic "Nvidia vs Apple Market Cap Race 2016 to 2026" --force`. The [final MP4](output/20261126_100126_788018_nvidia-vs-apple-market-cap-race-2016-to-2026_01/nvidia-vs-apple-market-cap-race-2016-to-2026_shorts.mp4) has 2,205 H.264/yuv420p frames at 1080×1920 and 60 fps. The video and AAC streams both start at 0.000 s and run for 36.750 s.
- Final audio measured −14.07 LUFS and −1.47 dBTP. The isolated bed measured −28.00 LUFS. All 101 live Edge boundaries match their original offsets at +2%, and a sampled original-voice-to-mix comparison measured 0 ms of delay. The median cut is 3.48 s, with cuts from 3.07 to 4.57 s and frame-rounded breaths from 0.251 to 0.265 s.
- All rendered caption chunks contain up to three words. The widest sampled caption stayed within x=161–818 with its glyphs centered near y=1304 on the 1080×1920 canvas. Verified the cached icon override and the default vector fallback. The upload sheet has seven rows and selects the new Topic #1 export.
- Next step is to review the new Topic #1 export for upload and use it as the reference for any subsequent Week 1 rerenders.

## Phase 7 — Real Logos, Scene Variety & Storytelling

- Completed on 2026-11-26. The offline smoke test and the forced live Topic #1 export passed.
- The old renderer found only a placeholder in assets/icons/ and drew single-letter badges. The new resolver caches image assets in assets/logos/, preserves provider provenance, and gives dark marks a light backing. Manual icon overrides and offline wordmarks are supported.
- Topic #1 alternates face-off, growth curve, race, spotlight, and finale designs. The curves use comparable dated snapshots. The top-edge progress bar, floating particles, and camera motion continue through the cuts.
- The story uses a question, a reversal, and a payoff. Brian Multilingual keeps the +2% audio-first delivery and reads the authored pauses.
- The offline smoke test passed with a 12.50-second 1080×1920, 60 fps H.264/AAC export. A 280-frame check covered the Week 1 scene plans and confirmed adjacent templates differ. All reviewed narration anchors passed the 8–12-word check.
- The Wikimedia cache contains [nvidia.png](assets/logos/nvidia.png) at 844×622 and [apple.png](assets/logos/apple.png) at 500×615. The render manifest records both, and both marks are visible in the encoded preview. A cache-hit test reused the PNGs with network access disabled.
- Topic #1 was rerendered with `python main.py --mode shorts --topic "Nvidia vs Apple Market Cap Race 2016 to 2026" --force`. The [five-template preview](output/verification/phase7/phase7-preview.png) shows the final layouts. The two growth scenes passed a 14-position check for separate curve-tip badges. The encoded progress bar was checked on the first and last frames.
- The [final MP4](output/20261126_105649_625670_nvidia-vs-apple-market-cap-race-2016-to-2026_01/nvidia-vs-apple-market-cap-race-2016-to-2026_shorts.mp4) has 2,354 H.264/yuv420p frames at 1080×1920 and 60 fps. Video and AAC both start at zero and run for 39.23 s. Final audio measured −14.01 LUFS and −1.50 dBTP. The bed measured −28.00 LUFS.
- Brian’s +2% recording preserved 98 Edge word boundaries. The three sampled reveal pauses measured 600–698 ms. The seven-row upload sheet selects this Topic #1 revision.
- Next step is to review Topic #1’s finished preview and audio before applying this treatment to the Week 1 batch.

## Phase 8 — Windows MP4 Compatibility

- Completed on 2026-11-26. Probed all 130 existing MP4s and inspected their top-level box order. All 12 finished exports already had H.264 High Level 4.2, yuv420p at 60 fps, AAC-LC at 48 kHz, and moov ahead of mdat. The other 118 files were video-only intermediates with moov at the end. No truncated containers were found. The longest path was 152 characters on fixed drive S:.
- Remuxed all 118 intermediates with stream copy and fast-start. Each replacement passed ffprobe with matching stream properties before publication. All 130 existing MP4s then passed full FFmpeg decoding with errors treated as fatal.
- Final export now explicitly sets H.264 High Level 4.2, yuv420p, CRF 18, constant 60 fps, AAC-LC at 192 kbps / 48 kHz, and fast-start. Final videos, scene clips, and joined visual tracks are staged as .tmp.mp4 on the destination volume and atomically published after a successful encode and validation. Simulated encoder failure and an incomplete container both left the destination intact.
- Ran the offline Shorts CLI with --mock --force. The 12.50-second [test export](output/verification/mp4-compat/output/20261126_111416_233992_nvidia-vs-apple_01/nvidia-vs-apple_shorts.mp4) passed ffprobe with H.264 High Level 4.2, 1080×1920, 60 fps, yuv420p, and AAC-LC at 48 kHz. Its five intermediate files passed as well. The final inventory contains 136 fast-start MP4s and zero staged MP4s.
- The file checks did not identify a cause for Windows Media Player error 0xc10100aa. If it recurs, the next step is to reproduce playback with the exact affected file in the same player.

## Phase 9 — Export Permissions and Week 1 Refresh

- Completed on 2026-11-26. The refreshed package is indexed in [the upload sheet](output/upload_sheet.csv).

- Confirmed the permission cause on 2026-11-26. The latest Day 1 final had an explicit owner-only-style DACL while its run directory granted inherited Users read access. Older MP4s also returned Access is denied under the sandbox account.
- Restored parent-folder inheritance with icacls on all 136 pre-existing MP4s. The follow-up checked inherited BUILTIN Users read rights and opened each nonempty file for reading.
- MP4 staging now uses a unique sibling .tmp.mp4, verifies the container, restores the parent policy on Windows, and atomically publishes the final path with chmod 0644. The offline mock confirmed inherited read access for its final MP4 and all five intermediate MP4s.
- Prefetched and verified real raster marks for all 14 Week 1 entities. Added Wikimedia assets for BYD, Walmart and SpaceX where the earlier cache lacked an adequate logo.
- Rerendered Days 2–7 with Phase 7 layouts, cached logos, and live Brian Multilingual narration at +2%. Malformed Cloudflare replies on Days 2, 5, and 6 used the reviewed topic stories. The upload sheet prefers completed live-narrated exports and retains the repaired Phase 7 Day 1 video.
- S: ran short of space. Moved 62 render intermediates created during this run, about 203 MiB, to the local Temp folder yt-week1-20261126-render-work. Days 5 and 6 reused their recordings and completed scenes there before atomic publication to output/. The finished videos are all on S:.
- Checked all 162 MP4s currently in output/ for inherited Users read access and successful file open. All seven selected exports passed ffprobe and fast-start checks at 1080×1920, 60 fps, H.264 High 4.2/yuv420p and AAC-LC at 48 kHz. They run 35.22–41.37 seconds with integrated audio at −14.07 to −14.01 LUFS.
- Verified real logo paths for all seven selected videos and all seven original 7:30 p.m. IST slots from November 25 through December 1. Days 1–6 use all five Phase 7 templates. SpaceX vs NASA uses four, since its cost, payload, and cost-per-kg comparisons are in different units.
- Next step is to open the selected MP4s from the upload sheet for final playback and editorial review before uploading.

## Phase 10 — Continuous Narration and Audio Mastering

- Completed on 2026-11-26. Christopher Neural is the default at `+0%` rate and `+0Hz` pitch. `--voice en-US-GuyNeural` and `--voice en-US-AriaNeural` were both tested against Edge.
- Edge synthesizes the full story in one pass with ellipsis pauses. The original MP3 and absolute word offsets are preserved. Text alignment assigns each boundary to `scene_00` through `scene_09`. The video aims for a quarter-second breath at each cut and can cut earlier if the next word starts sooner.
- The bundled FFmpeg lacks SoX support. Mastering uses its double-precision SWR resampler at 48 kHz, a constant narration gain, the −28 LUFS ambient bed, and soft effects. The AAC master is measured after encoding and muxed without a second audio encode.
- Ran the forced Topic #1 CLI. After switching resamplers, resumed assembly from that run's live Christopher recording and ten completed clips. The [final export](output/20261126_121657_557853_nvidia-vs-apple-market-cap-race-2016-to-2026_01/nvidia-vs-apple-market-cap-race-2016-to-2026_shorts.mp4) passed ffprobe and full decoding at 1080×1920, 60 fps, H.264/AAC, and 43.17 seconds. It measured −14.10 LUFS and −1.54 dBTP with a −28.00 LUFS bed. Verified inherited Windows Users read access. The seven-row upload sheet selects the new Day 1 export.
- All 98 original word boundaries matched the scene timeline. All ten cuts followed the last word by 250–262.5 ms. The encoded narration measured zero lag at ten sampled passages, and four encoded karaoke frames showed active highlighting. The [offline mock](output/verification/continuous-voice/output/20261126_122205_951101_nvidia-vs-apple_01/nvidia-vs-apple_shorts.mp4) passed at 12.50 seconds.
- Saved same-script voice previews for [Christopher](output/voice_samples/sample_christopher.mp3) at 10.24 seconds and [Guy](output/voice_samples/sample_guy.mp3) at 10.12 seconds. Next step is to listen to both previews and choose the narrator before applying the voice change to other topics.

## Phase 11 — Week 1 Launch Pack

- Completed on 2026-11-26. The [upload sheet](output/upload_sheet.csv) now lists only the seven launch Shorts and links each final file and its metadata.
- Replaced the Week 1 topic list with seven consumer-hook stories. The launch schedule starts at 7:30 p.m. IST on November 26, 2026 and runs daily through December 2. The new queue takes over the upload sheet once all seven live exports verify.
- Added a video-time money clock, a segmented receipt, a two-curve portfolio simulator with drawdown markers, and proportional scale comparisons. The six-template launch rotation uses original graphics, cached brand PNGs, and the existing audio-timed captions. Ten logo PNGs were verified in the asset cache.
- The scripts use sourced chart data, an immediate spoken hook, and eight to eleven words per scene with continuous Christopher Neural delivery. The iPhone story labels the roughly $700 as a retail-to-build gap. The Costco story labels combo profit as undisclosed. Figures, scope, and source links are recorded in each upload draft.
- Verified on an offline Starbucks Short that the final export is published before scene clips, the joined visual track, procedural SFX, and staging files are removed. A separate 12.50-second mock verified that `--keep-intermediates` retains the scene clips and assembly inputs.
- `python main.py --batch 7 --topics-file topics_week1.txt --force` finished with exit code 0. Six selected exports used reviewed narration after Cloudflare replies failed validation. The revised prompt passed on the Amazon rerender. Its closing counter runs through the exact 35.00-second finish with Christopher’s natural pace.
- Independent ffprobe checks passed for all seven selected MP4s at 1080×1920, 60 fps, H.264/yuv420p, AAC at 48 kHz, and fast-start. Video and audio matched within one frame. Durations span 30.03–35.40 seconds. Integrated loudness spans −14.32 to −14.01 LUFS and true peaks span −1.63 to −1.52 dBTP. All seven opened with inherited Windows Users read access and passed the intermediate-file cleanup audit.
- Next step is the YouTube Studio publishing review using the exact files and 7:30 p.m. IST slots in the upload sheet.

## Phase 12 — MetricFlow Thumbnails and Days 8–30 Queue

- Completed on 2026-11-27. Every new render saves a MetricFlow `thumbnail.png` at 1080×1920 for Shorts or 1280×720 for Long-Form. The Pillow layout uses a dark grid, spotlight, cached logo medallions, fitted three- or four-word headlines, and emerald or gold stat cards.
- Ran `python main.py --generate-thumbnails-from-csv output/upload_sheet.csv`. All seven Week 1 images are linked by `thumbnail_path` in the [upload sheet](output/upload_sheet.csv). Their run folders hold the PNGs and metadata. The sheet points directly to the existing MP4s in `output final/`. SHA-256 checks confirmed all seven MP4s stayed byte-for-byte identical. A standard sheet rebuild preserved both sets of links.
- Visually reviewed all seven portrait thumbnails. Reprobed the seven Week 1 exports with ffprobe and verified automatic PNG generation with an offline 12.00-second Shorts render and 12.50-second Long-Form render. Both mock exports passed H.264/AAC checks. The mock Day 8 export used the December 3 slot.
- Added [23 topics for Days 8–30](topics_days8_to_30.txt) covering pricing and unit economics, historical investment simulations, revenue clocks, and scale comparisons. The queue maps to 7:30 p.m. IST from December 3 through December 25. The new topics are planning prompts and still need sourced figures before publication.
- Next step is to review the figures and sources for Days 8–14 and run `python main.py --batch 7 --topics-file topics_days8_to_30.txt` to render the Week 2 queue.

## Phase 12 — Documentary Edition and Week 1 Rerender

- Completed on 2026-11-27. The [upload sheet](output/upload_sheet.csv) and [review dashboard](output/dashboard.html) select the seven new edits for November 27 through December 3 at 7:30 p.m. IST.
- Added a no-key Wikimedia Commons photo cache, licensed image credits in the upload copy, and portrait plates with safe product framing. Added contextual photo cuts, pictogram comparisons, split wipes, U.S. pricing maps, and myth/reality stamps.
- Added three story palettes, source tickers, background grain, spring entrances, callout boxes, quarter-second inter-scene transitions, and 0.18-second camera punches tied to the saved word timestamps. The seven story plans cut top heading/category copy from 321 to 112 words, excluding data labels, captions, and the new source ticker.
- Added procedural counter clicks and reveal impacts, plus FFmpeg sidechain ducking under the continuous Christopher Neural narration. Reviewed spoken endings now lead back into their opening hooks.
- Added three title choices, playlist groupings, and pinned comments to metadata and the upload sheet. The local dashboard previews the video and thumbnail and copies upload text.
- An offline 28.00-second editorial Short passed FFprobe. A separate `--mode long --compile-from-csv` test passed at 1920×1080 and 60 fps with three embedded chapters, YouTube chapter text starting at 00:00, and a 1280×720 thumbnail.
- Ran `python main.py --batch 7 --topics-file topics_week1.txt --force` successfully. A separate iPhone rerender corrected framing on the tall product photo. Costco and Ferrari used reviewed scripts after Cloudflare responses failed validation. All seven use live Christopher Neural narration.
- Audited 19 attributed Commons photos and 56 frame-aligned number punches. All five new templates appear in the launch pack. The dashboard has seven matching video and thumbnail previews and 42 copy buttons.
- FFprobe verified all seven selected exports at 1080×1920 and 60 fps with H.264/AAC and fast-start. Durations span 30.43–35.82 seconds, including exactly 35.00 seconds for Amazon. Audio measured −14.20 to −14.08 LUFS and −1.65 to −1.50 dBTP. Checked inherited Windows read permissions and automatic removal of staged clips and procedural SFX.
- The existing 23-topic Days 8–30 queue now maps to December 4–26 at 7:30 p.m. IST, following the revised Week 1 slots. The next step is to review and replace the scheduled files in Studio using the local dashboard.

### Week 1 photo and comparison revision

- Completed on 2026-11-27. Replaced rotating photo assignments with story-specific cuts. The launch pack now uses ten unique photos at one or two per Short. The iPhone and Nvidia photos appear on separate narration beats. Ferrari and Toyota cut between individually framed shots with matching logos. Maps and stamps use dedicated graphics.
- A 12.50-second offline render and all seven revised exports passed ffprobe. The seven Shorts retain their original AAC packets and frame counts. Reviewed the updated photography and comparison timing in encoded frames. The [dashboard](output/dashboard.html) and [upload sheet](output/upload_sheet.csv) point to the revised cuts at the established local slots.
- Next step is to review the seven revised cuts in the dashboard before publishing.

### iPhone editorial polish pilot

- Completed on 2026-11-27. The iPhone Short opens with the estimated $714 retail-to-build gap, then changes composition for the product shot, build estimate, calculation, other costs, and disclosure. The result reads “Before other costs.” The final shot returns to the opening question.
- The calculation resolves at 13.85 seconds and holds for 2.20 seconds. The edit keeps the original Christopher narration and 77 word timestamps, with 16 phrase captions and one synchronized camera punch and sound cue.
- The 28.00-second offline render and the [30.43-second live-narrated pilot](output/20261127_143727_766151_iphone-editorial_01/how-apple-makes-700-profit-on-one-1-200-iphone_shorts.mp4) passed ffprobe. Reviewed encoded opening, reveal and disclosure frames on mute. The pilot measures −14.20 LUFS and −1.58 dBTP. The dashboard and upload sheet link the pilot in the Day 1 slot.
- Next step is to build the Amazon money-clock edit around the sales-versus-profit reveal and test alternate opening frames one at a time.

### Week 1 editorial rollout and opening A/B review

- Completed on 2026-11-27. The [dashboard](output/dashboard.html) and [upload sheet](output/upload_sheet.csv) link seven editorial cuts and seven alternate openers at the established launch slots.
- Extended the editorial treatment across Week 1. Amazon starts its estimated sales clock at $0 and compares sales with net income on one scale. Ferrari starts with one car and shows the estimated 51-Toyota equivalent. Each main reveal gives the source and calculation basis in the same frame.
- The edits reuse the existing narration and timings, group captions into phrases, and reserve the camera punch and effects for one reveal per Short.
- Added local opener A/B review to the upload dashboard. Each full-length B export changes the opening graphic during the first 1.20 seconds. Audio packets, captions, and edit timing are shared.
- The six-story rerender and the 35.00-second offline Amazon test passed. All 14 final exports passed ffprobe and Windows read-access checks. Each pair matched frame counts and AAC hashes. Sampled opening frames differed visibly and the shared frames after the cut matched within encoding noise.
- Reviewed the encoded Amazon and Ferrari evidence frames on mute. All seven payoffs hold for 1.28–3.30 seconds. The original Christopher narration and edit timelines were reused.
- Rebuild opener pairs with `python main.py --opening-review-from-csv output/upload_sheet.csv`. The next step is to compare early viewer retention after both variants receive comparable traffic with the same title and thumbnail.

## Phase 13 — Week 2 Photo Hooks and Sunday Compilation

- Started on November 28, 2026. Day 1's reported baseline was 190 views and 17% stayed to watch. The new opener starts on the actual Commons photo at frame 0, with a visible sparkline that moves from the first frame interval. The headline settles by 0.35 seconds and the photo reaches 1.14× zoom by 1.50 seconds. The renderer preserves a full-bleed photo crop separately from the inset editorial plates.
- Reviewed seven Week 2 scripts and linked their primary sources in the upload metadata. The McDonald's offer is the June 2024 bundle. Microsoft uses dated total returns with dividends reinvested. Visa uses annual averages. ChatGPT uses reported worldwide traffic and states that single-site capacity was undisclosed. Spotify uses its Premium segment reporting. Netflix uses December closes beginning in its streaming launch year. Walmart's clock uses the FY2026 total revenue average.
- The batch command is `python main.py --batch 7 --topics-file topics_days8_to_30.txt --start-day 8`. Days 8–14 map to December 4–10 at 7:30 p.m. IST. The Sunday compilation uses Days 1–5 in scheduled order because comparable per-video performance data was unavailable.
- Ran `python main.py --mode long --compile-from-csv output/upload_sheet.csv --count 5`. The [Sunday episode](output/20261128_101833_724609_metricflow-compilation/metricflow-compilation_long.mp4) is 2:54.70. Independent ffprobe checks confirmed 1920×1080 at 60 fps, H.264/yuv420p, AAC, matching stream durations, and five embedded chapters. The [1280×720 thumbnail](output/20261128_101833_724609_metricflow-compilation/thumbnail.png) and [YouTube chapter list](output/20261128_101833_724609_metricflow-compilation/chapters.txt) are in the same folder. Chapter cards use the reviewed upload titles.
- The [offline Week 2 mock](output/phase13_verification/output/20261128_101600_261513_what-you-really-pay-for-in-a-5-mcdonald-s-meal_08/what-you-really-pay-for-in-a-5-mcdonald-s-meal_shorts.mp4) passed the render and ffprobe checks at 28.00 seconds. Used procedural narration and the attributed cached McDouble photo. The 29.88-second live Day 8 export also passed, including decoded opening frames 0, 1, 21, and 90.
- Completed November 28, 2026. The [upload sheet](output/upload_sheet.csv) and [review dashboard](output/dashboard.html) include all 14 rows. A row-by-row comparison confirmed the seven Week 1 entries were preserved. Days 8–14 are assigned December 4–10, 2026, at 7:30 p.m. IST. All seven use live Christopher Neural narration, sourced story data, cached real logos, and two credited Commons photos per video. [Frame-zero review](output/phase13_verification/encoded_frame_zero.jpg) shows the seven published-resolution encodes sampled at frame 0. Frames 1, 21, and 90 were also decoded from each MP4 to verify the opening changed immediately.
- Independent ffprobe checks passed for all seven Shorts at 1080×1920, 60 fps, H.264/yuv420p and AAC at 48 kHz. Durations span 29.08–35.00 seconds with audio and video matching within one frame. Checked fast-start and intermediate cleanup. Integrated loudness spans −14.48 to −13.97 LUFS with true peaks no higher than −1.50 dBTP.
- The first Walmart AAC master missed the loudness tolerance at −14.55 LUFS. The encoder now retries from the measured loudness and true peak. Reused the completed visuals and verified the recovered 35.00-second master at −14.48 LUFS and −1.50 dBTP. Reran the original batch command and it exited 0, skipping all seven verified exports.
- Live Shorts require an attributed opening photo. An asset-free offline mock can still use its procedural opening for diagnostic runs.
- Next step is to review the [seven finished Shorts](output/dashboard.html) and compare their Stayed-to-Watch and first-two-second retention with the Day 1 baseline after publication.

### Phase 13 — Week 1 opener update

- Prepared six credited Commons photos for Videos 2–7. Each new first scene uses the same frame-zero sparkline and 1.00× to 1.14× zoom over 1.50 seconds as Week 2, with the three-word headline settled by 0.35 seconds. Used each existing, audio-timed first-scene boundary for the cut back to the approved edit.
- Ran `python main.py --upgrade-week-one-openings output/upload_sheet.csv --mock` with the cached Nvidia photo. The isolated 35.20-second test passed ffprobe at 1080×1920, 60 fps, H.264/yuv420p and AAC at 48 kHz. It uses the same AAC packets and audio/video timing as the approved render. The mock does not update the upload sheet.
- Completed November 28, 2026. Ran `python main.py --upgrade-week-one-openings output/upload_sheet.csv` and verified all six exports. The [upload sheet](output/upload_sheet.csv) and [dashboard](output/dashboard.html) link the new edits. Nvidia and Amazon are listed for November 28, Starbucks and Costco for November 29, and Ferrari vs Toyota and OpenAI vs TikTok for November 30. The first video each day is at 7:30 p.m. IST and the second at 11:30 p.m. IST.
- Independently decoded frames 0, 1, 21, and 90 from each MP4 and checked them against the Phase 13 animation. The [encoded frame-zero montage](output/verification/week-one-photo/encoded-frame-zero.jpg) shows all six credited photos. Compared sampled frames after the opening cut and confirmed identical AAC packet hashes, frame counts, and stream timings against the approved cuts. The previous cuts and their A/B previews are archived in their original run folders.
- FFprobe confirmed 1080×1920 at 60 fps, H.264/yuv420p, AAC at 48 kHz, and fast-start. Integrated loudness ranges from −14.18 to −14.08 LUFS with peaks no higher than −1.55 dBTP. All six MP4s inherit Windows Users read access and passed temporary-file cleanup checks. Compared the upload rows and SHA-256 hashes for the videos, thumbnails, and metadata for Day 1 and Days 8–14 against the pre-render snapshot.
- Next step is to use the verified MP4s and revised local slots in the dashboard for the November 28–30 YouTube uploads.
