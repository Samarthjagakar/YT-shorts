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

## Phase 15 — Consumer Prices and Subscribe Outro

- Completed December 8, 2026. The [dashboard](output/dashboard.html) and [upload sheet](output/upload_sheet.csv) list all 16 live Shorts at 7:30 p.m. and 11:30 p.m. IST daily from December 8 through December 15.
- Added [the requested topic queue](topics_consumer_batch.txt) and used reviewed narration and upload titles to qualify estimates, illustrative prices, and companywide figures. Each Short uses a bright frame-zero photo, seven audio-timed body beats, five distinct high-resolution Commons photos, and a spoken subscribe cue with the `@MetricFlowHQ` badge on the final 90 frames.
- The isolated Nike `--mock` smoke test passed. FFprobe reported 1,320 H.264/yuv420p frames at 1080×1920 and 60 fps with AAC audio. Both streams ran 22.00 seconds and the final mix measured −14.01 LUFS. Checked the encoded frame-zero photo cover and word highlight.
- Started the forced 16-topic CLI render, then resumed from the verified files after correcting the AriZona cover and the year on the Rolex figure. The initial Trader Joe’s narration ran 24.30 seconds and failed the runtime guard. Two shorter lines brought the live rerender to 22.63 seconds. The final CLI pass exited successfully and recognized all 16 verified exports.
- [Independent verification](output/verification/phase15/batch-checks.json) confirmed all 16 MP4s at 1080×1920, 60 fps, H.264/yuv420p, and AAC at 48 kHz. Durations are 22.27–23.90 seconds. Integrated audio is −14.48 to −14.12 LUFS and true peaks are −1.64 to −1.58 dBTP. The 112 body beats have a median duration of 2.57 seconds. Confirmed live Christopher Neural word timings and cleanup of render intermediates.
- Checked the [encoded openers and outros](output/verification/phase15/openers-and-outros.jpg), all 16 frame-zero thumbnails, all 80 distinct photo credits, and the exact start frame of every subscribe badge.
- Next step is to review the scheduled upload drafts in the dashboard and measure subscriber conversion after the Shorts go live.

## Phase 16 — Documentary Photography and Widescreen Episodes

- Completed December 10, 2026. New scripts include a descriptive, two- to four-term image query on every scene. The per-scene cache searches Wikimedia Commons first and falls back to Openverse. It records source, creator, license, dimensions, and photo fingerprints. Provider URL, decoded pixel hash, and perceptual checks reject repeats within an edit.
- Added a four-cut Ken Burns rotation and the evidence card with a tilted photo, blurred backdrop, source caption, and animated highlight. Long-form scene rendering uses FFmpeg with reusable still layers and a streamed highlight. All four motion directions and the highlight were checked on encoded frames. [Evidence-card frame](output/verification/phase16/evidence-card.jpg)
- Ran `python main.py --mock --mode long --topic "How Rolex Makes Billions Selling Fewer Watches"`. The [5:50 mock MP4](output/20261210_115918_088222_how-rolex-makes-billions-selling-fewer-watches_01/how-rolex-makes-billions-selling-fewer-watches_long.mp4) has 50 seven-second scenes, 40 distinct photos, and 10 graphic cuts. The credited photos include 39 from Wikimedia Commons and one via Openverse. The run used cached photos and procedural narration. [Five chapters](output/20261210_115918_088222_how-rolex-makes-billions-selling-fewer-watches_01/chapters.txt) · [1280×720 thumbnail](output/20261210_115918_088222_how-rolex-makes-billions-selling-fewer-watches_01/thumbnail.png)
- Ran `python main.py --mode shorts --topic "How Rolex Makes Billions Selling Fewer Watches" --force`. The [live 22.13-second MP4](output/20261210_114826_351180_how-rolex-makes-billions-selling-fewer-watches_05/how-rolex-makes-billions-selling-fewer-watches_shorts.mp4) used Christopher Neural, 58 original word boundaries, and seven distinct high-resolution photos. The requested topic spelling maps to the existing Rolex upload entry.
- Independent ffprobe and full FFmpeg decode passed on both exports. The long has 21,000 H.264/yuv420p frames at 1920×1080 and 60 fps with AAC-LC at 48 kHz and −14.00 LUFS. The Short has 1,328 H.264/yuv420p frames at 1080×1920 and 60 fps with AAC-LC at 48 kHz and −14.19 LUFS. Both have matching audio and video durations, fast-start, and zero repeated photos. [Independent checks](output/verification/phase16/checks.json)
- A separate live long-form narration test completed at 5:49.80 with Christopher Neural at +18%. All 50 cuts landed within 6–8 seconds and retained 998 original Edge word offsets.
- Ran `python main.py --mode long --topic "How Rolex Makes Billions Selling Fewer Watches" --force` on December 10, 2026. The [live 5:49.80 MP4](output/20261210_122056_674162_how-rolex-makes-billions-selling-fewer-watches_01/how-rolex-makes-billions-selling-fewer-watches_long.mp4) passed independent ffprobe and full FFmpeg decoding at 1920×1080 and 60 fps, with H.264/yuv420p video and AAC-LC audio. The final mix measured −14.13 LUFS and −1.59 dBTP. Verified 998 Christopher Neural word boundaries, 50 cuts of 6–8 seconds, 40 distinct photos, five embedded chapters, and a 1280×720 thumbnail. [Verification results](output/verification/phase16/live-long-checks.json)
- Next step is to review the live MP4, thumbnail, and source credits before publishing.

## Phase 17 — Daily Rendering and Private YouTube Drafts

- Completed implementation and dry-run verification on December 10, 2026. Installed the three Google client dependencies in `.venv` and ran `pip check`. The Git ignore rules cover both OAuth cache filenames and Google's downloaded client filename. Prepared the provided Desktop OAuth JSON as the ignored `client_secrets.json`.
- Added resumable private uploads, OAuth refresh, hashtag-free title validation, chapter and tag metadata, and thumbnail attachment after YouTube processing. The daily runner saves an upload receipt before sending media and indexes each confirmed video ID before attaching thumbnails. The CSV and dashboard now include Studio edit links and thumbnail status. Rebuilt both outputs and preserved all 17 existing rows.
- Added the [ten-topic daily queue](topics_long_queue.txt), seven-chapter documentaries targeting 70 cuts and eight minutes or longer, and matching 22-second trailers. The Louis Vuitton queue entry keeps the requested wording and its draft title frames the unsupported unsold-bag claim as a question. [LVMH 2025 disclosures](https://urd.lvmh.com/en/2025)
- Ran `run_daily.py --dry-run`, `run_daily.py --dry-run --mock`, and the standalone uploader dry run. The Nike mock documentary ran 8:17 across 70 scenes and seven embedded chapters. The trailer ran 22.00 seconds. Both passed independent ffprobe and full FFmpeg decoding at 60 fps with H.264/AAC. Both upload thumbnails measured 1280×720. [Verification results](output/verification/phase17/checks.json)
- The simulated API verified token refresh, multi-chunk upload, recovery after a lost final response, retrying a failed thumbnail with the same video IDs, CSV and dashboard links, and advancement to the next topic. The dry runs made no YouTube API requests.
- Next step is to complete the one-time browser consent with `.\.venv\Scripts\python.exe -m src.youtube_uploader --auth-only` and then run `.\.venv\Scripts\python.exe run_daily.py` for the first live private pair.

### Phase 17 — Live chapter generation recovery

- Updated the Cloudflare outline prompt to require seven unique titles and ten scenes per chapter. Short, duplicate, or malformed outlines now use seven topic-specific fallback titles. Simulated Cloudflare replies verified the fallback and the 70-scene timeline.
- The documentary parser accepts standalone scene arrays, ignores model-added shot numbers, and normalizes display fields and image queries. An incomplete chapter can retry as two five-scene batches.
- The live Nike run accepted seven chapters and 70 scenes. Christopher Neural narration timed the documentary to 8:01.95. Photo resolution yielded 40 distinct images.
- The live daily command exited successfully on December 10, 2026. Independent ffprobe checks confirmed the 8:01.95 documentary at 1920×1080 and the 22.88-second trailer at 1080×1920, both with 60 fps H.264 video and AAC audio. The documentary has seven embedded chapters, and the trailer uses eight distinct photos. YouTube confirmed both uploads are Private and accepted both 1280×720 custom thumbnails. [Documentary in Studio](https://studio.youtube.com/video/C55MUziMY9o/edit) · [Trailer in Studio](https://studio.youtube.com/video/1wpuLgzGsnc/edit)
- The [upload sheet](output/upload_sheet.csv) and [dashboard](output/dashboard.html) record both video IDs and thumbnail attachments. The next daily invocation will pick the airline credit-card topic.

## Phase 18 — 22-Second Shorts Retention Edit

- Completed December 11, 2026. New Shorts use 52–62 words across five beats starting at 0.0, 2.5, 6.0, 12.0, and 17.0 seconds. The script validator checks the dollar amounts and the unfinished connector. The latte pilot uses Starbucks FY2025 company-wide results scaled to a $7 sale. [Source filing](https://www.sec.gov/Archives/edgar/data/829224/000082922425000114/sbux-20250928.htm)
- Edge TTS requests `+12%` for each beat. Narration removes silence below −45 dB, shortens sentence pauses, fits each beat, and remaps the word timings. Visuals change at least every 2.5 seconds. Procedural whooshes and pops are set to −18 dBFS per cue before mastering. Two- to three-word karaoke captions sit at 55% of frame height. The `Follow @MetricFlowHQ` badge runs from 19.50 to 20.50 seconds before the edit returns to the opening card.
- Ran `pytest` with 11 passing tests, then verified the [mock export](output/20261211_133650_517262_how-much-profit-starbucks-makes-on-one-7-iced-latte_01/how-much-profit-starbucks-makes-on-one-7-iced-latte_shorts.mp4) and the [live latte export](output/20261211_133644_917512_how-much-profit-starbucks-makes-on-one-7-iced-latte_01/how-much-profit-starbucks-makes-on-one-7-iced-latte_shorts.mp4). FFprobe and full FFmpeg decoding passed for both. Each has 1,320 H.264 frames at 1080×1920 and 60 fps and a matching 22.00-second AAC stream at 48 kHz.
- The live script has 60 words. FFmpeg measured the longest gap in the isolated narration at 88 ms at −45 dB, with at most 27 ms at the four beat joins and about 24 ms across the loop seam. The final AAC mix measured −14.21 LUFS and −1.62 dBTP. Encoded frames showed the highlighted captions, follow badge, and return to the opening card.
- Uploaded the live latte edit to MetricFlow on December 11, 2026. YouTube verified private visibility and accepted the custom thumbnail. [Review in YouTube Studio](https://studio.youtube.com/video/QLXH9FiP1AA/edit)
- Next step is to review the private upload in Studio, then compare its 3.5-second retention and completion rate with the existing 22–24-second consumer-price Shorts when comparable analytics are available.

## Phase 19 — Illustrated Shorts

- Completed the illustrated pipeline and local review sample on December 11, 2026. Five narration beats drive a storyboard of eight 2.5–3.0-second shots with distinct illustration prompts. Each shot has eased camera motion and animated particles. The edit uses whip transitions, glowing data badges, two- to three-word animated captions, and a return to the opening artwork.
- Brian Multilingual Neural uses per-beat Edge prosody with rates from +9% to +15% and pitch from −5 Hz to +8 Hz. The soundtrack has a rhythmic bed at −24 LUFS and cut effects at −16 dBFS per cue before mastering. The isolated live narration’s longest quiet segment was 98 ms at −45 dB. The master measured −14.17 LUFS and −1.64 dBTP.
- Ran `pytest` with 15 passing tests. The [mock render](output/20261211_174951_688164_how-rolex-makes-billions-selling-fewer-watches_05/how-rolex-makes-billions-selling-fewer-watches_shorts.mp4) and [Brian-narrated Rolex review cut](output/20261211_174954_210403_how-rolex-makes-billions-selling-fewer-watches_05/how-rolex-makes-billions-selling-fewer-watches_shorts.mp4) both passed FFprobe and full FFmpeg decoding. Each has 1,320 frames of 1080×1920 H.264 at 60 fps with a matching 22.00-second AAC track at 48 kHz. All 1,319 adjacent frame pairs differed in the Brian-narrated export. The figures are 2025 Morgan Stanley and LuxeConsult estimates. [Rolex figures](https://www.hodinkee.com/articles/with-rolex-and-cartier-in-another-league-a-deep-dive-on-whos-making-gains-and-whos-feeling-pain-in-t)
- The sample uses eight procedural illustrations. The FLUX request, image decoding, and cache reuse passed simulated tests. The existing token cannot read the Workers plan, so live FLUX generation remains disabled while the plan is unconfirmed. [Cloudflare pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)
- Next step is to review the local Rolex cut. For a live FLUX comparison, confirm a Workers Free account, set `CF_WORKERS_FREE_PLAN=true` in `.env`, and run `python main.py --topic "How Rolex Makes Billions Selling Fewer Watches" --format short --force`.

### Phase 19 — Rolex visual revision

- Replaced the flat procedural pilot with eight locally saved, original painterly illustrations. The new edit varies framing between the watchmaker’s portrait, a wide boutique shot, the workbench, a movement close-up, the velvet tray, and the sales payoff. The footage uses softer cuts, outlined captions, and unboxed gold figures. [Artwork and generation prompts](assets/storyboards/rolex/prompts.md)
- Synced the number graphics and sound cues to word timestamps. In the Brian-narrated cut, the −2% output figure appears at 12.50 seconds and the +4% sales figure appears at 16.20 seconds. Checked both moments in the encoded frames.
- Ran `pytest` with 16 passing tests and verified both the mock and the [revised review MP4](output/20261211_175926_246337_how-rolex-makes-billions-selling-fewer-watches_05/how-rolex-makes-billions-selling-fewer-watches_shorts.mp4) with FFprobe and full decoding. Both are 22.00 seconds at 1080×1920, 60 fps, H.264/AAC. The revision used the built-in imagegen tool and local artwork files.
- Uploaded the revised Rolex cut to MetricFlow on December 11, 2026. YouTube verified private visibility, finished processing, and accepted the custom thumbnail. [Review in YouTube Studio](https://studio.youtube.com/video/Nbv6sUdPj-4/edit)
- Next step is to review the private Rolex upload in Studio and use the approved cut as the visual reference for the next illustrated Short.

### Phase 19 — Starbucks illustrated cut

- Applied the Rolex visual treatment to the Starbucks latte Short with eight original painterly illustrations, Brian Multilingual narration, outlined karaoke captions, and dollar callouts synced to speech. The figures still use Starbucks FY2025 company-wide results scaled to a $7 sale. [Artwork and generation prompts](assets/storyboards/starbucks/prompts.md)
- Ran `pytest` with 17 passing tests. FFprobe and full FFmpeg decoding passed for the mock and the [Brian-narrated illustrated cut](output/20261211_180806_330809_how-much-profit-starbucks-makes-on-one-7-iced-latte_01/how-much-profit-starbucks-makes-on-one-7-iced-latte_shorts.mp4). Both run 22.00 seconds at 1080×1920 and 60 fps with H.264/AAC. Checked all eight illustrated shots and the five dollar callouts. The $0.55 payoff appears at 17.47 seconds in the live cut.
- Uploaded the illustrated cut to MetricFlow on December 11, 2026. YouTube verified private visibility, finished processing, and accepted the custom thumbnail. [Review in YouTube Studio](https://studio.youtube.com/video/cY2MoMmWrMk/edit)
- Next step is to review the illustrated Starbucks and Rolex cuts in Studio.

## Phase 20 — Full-bleed Shorts and the 1.8-second hook

- Completed December 12, 2026. Shorts artwork uses cover cropping at 1080×1920. The bottom vignette rises from transparent at y=1150 to 75% black at the bottom edge. Karaoke captions are centered at y=1421, and source notes and number callouts sit above them. Workers AI portrait requests use FLUX.2 Klein with multipart dimensions of 576×1024. The request was covered by a mocked API test. [Cloudflare model documentation](https://developers.cloudflare.com/changelog/post/2026-01-15-flux-2-klein-4b-workers-ai/)
- New openers require 8–10 words and reject repeated titles. The Ferrari cut opens on an illustrated F80 with an eased 1.15× punch-in, a 50 ms bass cue, and a hard cut at frame 108. It explains how the F80 sold out before the reveal and addresses the rumored blanket celebrity ban. [Ferrari’s F80 release](https://cdn.ferrari.com/cms/network/media/pdf/CS_F80_gbr_v2.pdf) · [Reuters launch reporting](https://www.latribune.fr/depeches/reuters/KBN3BN112/ferrari-devoile-sa-supercar-f80-a-3-6-millions-d-euros.html) · [Ferrari response to the ban rumor](https://www.thedrive.com/news/ferrari-reveals-the-truth-about-rumored-kardashian-bieber-ban)
- Ran `pytest` with 19 passing tests. Both the mock and the [Brian-narrated Ferrari Short](output/20261212_125950_092049_why-ferrari-refuses-to-sell-cars-to-celebrities_01/why-ferrari-refuses-to-sell-cars-to-celebrities_shorts.mp4) passed FFprobe and full decoding at 22.00 seconds, 1080×1920, 60 fps, H.264/AAC. A top and bottom border scan found zero letterbox rows across the 1,320 narrated frames. Sampled caption pixels occupied y=1357–1483. Verified the cut at 1.80 seconds and the isolated 50 ms cue. Both renders used eight local illustrations. [Artwork and imagegen prompts](assets/storyboards/ferrari-f80/prompts.md)
- Next step is to review the Ferrari test cut and measure its Stayed to Watch rate against earlier Shorts once comparable viewer data is available.

## Phase 8 — Storyboard retention edit

- Implemented December 14, 2026. Eight full-bleed storyboard shots share a recurring character description, with a 1.8-second spotlight opener and seven 2.85–3.00-second shots. Artwork uses centered 1080×1920 cover cropping. Number badges sit near y=260, source notes are off the canvas, and two- to three-word karaoke pills center at y=1421 over a fade starting at y=1200.
- Ferrari opens with its reported $3.9 million launch price and a 50 ms bass cue. The final three words, “It explains why,” connect directly to the opening line. The Rolex script uses an estimated $13 billion in sales, rounded using the 2025 average exchange rate. The YouTube descriptions have two editorial sentences followed by source links. [Ferrari launch reporting](https://www.gmanetwork.com/news/money/motoring/924051/ferrari-unveils-new-3-9-million-f80-supercar/story/) · [Rolex sales estimates](https://www.hodinkee.com/articles/with-rolex-and-cartier-in-another-league-a-deep-dive-on-whos-making-gains-and-whos-feeling-pain-in-t) · [Federal Reserve exchange rate](https://fred.stlouisfed.org/series/AEXSZUS)
- `python -m pytest -q` passed all 21 tests, including the FLUX response and cache tests.
- The [mock Ferrari Short](output/20261214_123012_896353_why-ferrari-refuses-to-sell-cars-to-celebrities_01/why-ferrari-refuses-to-sell-cars-to-celebrities_shorts.mp4) and the [Brian-narrated Ferrari Short](output/20261214_123040_972765_why-ferrari-refuses-to-sell-cars-to-celebrities_01/why-ferrari-refuses-to-sell-cars-to-celebrities_shorts.mp4) passed FFprobe and full decoding at 22.00 seconds, 1080×1920, 60 fps, H.264/AAC. Scanned the top and bottom 24 rows of all 1,320 frames in each export and found zero letterbox rows. Sampled highlighted caption pixels landed at y=1358–1482. The isolated Brian narration had a 6.6 ms loop seam below −45 dB. [Eight-shot review](output/20261214_123040_972765_why-ferrari-refuses-to-sell-cars-to-celebrities_01/phase8-review.jpg)
- The initial narrated run used local Ferrari illustrations after the standalone Cloudflare subscription check returned HTTP 403 with the configured token.

### Phase 8 — Direct FLUX.1 Schnell artwork

- Live storyboard renders now call Cloudflare's FLUX.1 Schnell endpoint directly when both credentials are set. The image path needs no subscription request or plan flag. Mock mode stays local, and the existing plan flag still applies to consumer-price text generation. The image request uses JSON and the renderer center-crops the returned artwork to 1080×1920. [Cloudflare model documentation](https://developers.cloudflare.com/workers-ai/models/flux-1-schnell/)
- Ran `python -m pytest -q` with 21 passing tests, including the direct endpoint, credential fallback, and cache reuse.
- The first live Ferrari run returned eight distinct 1024×1024 images. The [visual manifest](output/20261214_131127_173402_why-ferrari-refuses-to-sell-cars-to-celebrities_01/visual_plan.json) records FLUX.1 Schnell and a cache miss for every shot. A frame scan found that the original fade crushed a dark edge in the opener, and the envelope close-up overlapped the caption. The revised render preserves shadow detail and reframes that close-up using the same cached artwork.
- The [final narrated FLUX export](output/20261214_131520_523139_why-ferrari-refuses-to-sell-cars-to-celebrities_01/why-ferrari-refuses-to-sell-cars-to-celebrities_shorts.mp4) and the [mock export](output/20261214_131457_517360_why-ferrari-refuses-to-sell-cars-to-celebrities_01/why-ferrari-refuses-to-sell-cars-to-celebrities_shorts.mp4) passed FFprobe and full FFmpeg decoding. Each has 1,320 H.264 frames at 1080×1920 and 60 fps, an AAC track, and a 22.00-second runtime. The border scan found zero black rows across the top and bottom 24 rows of all frames in both exports. Sampled highlighted caption pixels fell at y=1358–1482 with the pill centered at y=1421. [Eight-shot review](output/20261214_131520_523139_why-ferrari-refuses-to-sell-cars-to-celebrities_01/phase8-review.jpg)
- Next step is to review the final Ferrari edit before publishing. The collector's facial hair and eyewear vary between generated shots.

### Phase 8 — Rolex follow-up Short

- Rendered [How Rolex Makes Billions Selling Fewer Watches](output/20261214_143054_035065_how-rolex-makes-billions-selling-fewer-watches_05/how-rolex-makes-billions-selling-fewer-watches_shorts.mp4) with all eight FLUX.1 Schnell illustrations and Brian Multilingual narration. Retried the rejected image requests and verified that all eight shots in the final manifest used Cloudflare artwork.
- FFprobe and full decoding passed at 22.00 seconds, 1080×1920, 60 fps, H.264/AAC. All 1,320 frames passed the border scan, and the karaoke caption pill is centered at y=1421.
- Next step is to review the Rolex export before publishing.

### Phase 8 — Rolex product-focused revision

- Replaced the portrait-led Rolex storyboard with eight newly generated product shots. The watch dial is the main subject, with inventory, sparse trays, and the retail counter illustrating the narration. Gloved hands appear only as supporting detail. The artwork is generated, and dial lettering and case details can vary between shots.
- Timed the inventory and sales cuts against the spoken figures. The 1.15 million watch cut starts at frame 513 and its badge appears at frame 514. The 4% sales cut and badge both start at frame 972.
- All 21 pytest tests passed. The mock render completed, and FFprobe and full decoding verified the [revised Rolex Short](output/20261214_145227_489895_how-rolex-makes-billions-selling-fewer-watches_05/how-rolex-makes-billions-selling-fewer-watches_shorts.mp4) at 22.00 seconds, 1080×1920, 60 fps, H.264/AAC. The border scan found zero black rows across all 1,320 frames. [Encoded storyboard](output/20261214_145227_489895_how-rolex-makes-billions-selling-fewer-watches_05/storyboard-review.jpg)
- Next step is to review the product-focused export before publishing.

### Phase 8 — Starbucks editing trial

- Rendered one [Starbucks $7 iced latte Short](output/20261214_152021_901740_how-much-profit-starbucks-makes-on-one-7-iced-latte_01/how-much-profit-starbucks-makes-on-one-7-iced-latte_shorts.mp4) with eight product-focused FLUX shots and Brian Multilingual narration. The first frame shows the price and the “less than $1 left” contrast. A cumulative bar fills as each cost is spoken, and the narration resolves the $0.55 operating-income estimate before the visual loop. The calculation scales company-wide results to a single illustrative sale. [FY2025 filing](https://www.sec.gov/Archives/edgar/data/829224/000082922425000114/sbux-20250928.htm)
- All 21 pytest tests passed. FFprobe and full FFmpeg decoding verified the mock and narrated exports at 22.00 seconds, 1080×1920, 60 fps, H.264/AAC. The narrated export passed the border scan on all 1,320 frames. The three cost segments start at 7.50, 10.62, and 13.70 seconds, with operating income appearing at 17.53 seconds. [Encoded storyboard](output/20261214_152021_901740_how-much-profit-starbucks-makes-on-one-7-iced-latte_01/storyboard-review.jpg)
- Next step is to review the opener, cost bar, and payoff together before deciding which choices to keep for future Shorts.

### Phase 8 — Rolex and Ferrari comparison edits

- Updated the Rolex and Ferrari Shorts using the Starbucks trial's first-frame contrast, numbers timed to narration, quieter effects, and a complete spoken payoff. Each cut uses a credited Wikimedia Commons product photograph for the opener and closer plus six generated b-roll shots. Rolex now shows the watch-volume and sales comparison in the first half, and Ferrari shows the allocation and demand figures together.
- All 21 pytest tests passed. The Rolex mock and both final narrated cuts passed FFprobe and full FFmpeg decoding at 22.00 seconds, 1080×1920, 60 fps, H.264/AAC. The border scan found zero black rows across all 1,320 frames in each narrated export.
- Uploaded both revised cuts as new private drafts on MetricFlow, disclosed their synthetic b-roll, confirmed private visibility in the YouTube API, and attached both custom thumbnails. The older drafts retain their original IDs. [Rolex in Studio](https://studio.youtube.com/video/M-NK-LN6Tw4/edit) · [Ferrari in Studio](https://studio.youtube.com/video/IRiVVkvmV_M/edit)
- Next step is to confirm whether to extend the edit to the 15 older Shorts and whether to include the finished Starbucks trial in the upload batch.

### Phase 8 — Narration and caption quality pass

- Audited the December 14 Rolex, Ferrari, and Starbucks edits on December 15. The storyboard narrator was Brian in all three. Five separate syntheses used different pitch and rate settings and were then forced into fixed slots. The Ferrari hook occupied 1.8 seconds at roughly 300 written words per minute. The old subtitle splitter separated “799” and “F80s” across cards, and large caption pills covered parts of the products.
- Replaced the per-beat syntheses with a single continuous Brian take and one pitch setting per storyboard. The Ferrari and Rolex hooks now run about 3.6 and 3.5 seconds. Starbucks retains a faster overall delivery. Rebuilt the caption timing around phrases and numbers, used a fixed subtitle position at y=1358, and feathered the product framing into the lower backdrop. The comparison card centers a single figure until the second figure arrives.
- All 22 pytest tests passed. FFprobe and full FFmpeg decoding passed for the Rolex mock and all three final narrated files at 22.00 seconds, 1080×1920, 60 fps, H.264/AAC. Reviewed encoded stills and scanned all 1,320 frames per live export with zero black border rows. Audio verification used the stored settings and word timings because the review session could not play audio. [Ferrari](output/20261215_103946_516863_why-ferrari-refuses-to-sell-cars-to-celebrities_01/why-ferrari-refuses-to-sell-cars-to-celebrities_shorts.mp4) · [Rolex](output/20261215_103946_517446_how-rolex-makes-billions-selling-fewer-watches_05/how-rolex-makes-billions-selling-fewer-watches_shorts.mp4) · [Starbucks](output/20261215_104329_485692_how-much-profit-starbucks-makes-on-one-7-iced-latte_01/how-much-profit-starbucks-makes-on-one-7-iced-latte_shorts.mp4)
- On December 15, uploaded the three corrected cuts as new private MetricFlow drafts. Verified private visibility and attached the custom thumbnail for each. The earlier drafts retain their original video IDs. [Ferrari](https://studio.youtube.com/video/WtkiVhN2Ebg/edit) · [Rolex](https://studio.youtube.com/video/dEAVk6JxaUs/edit) · [Starbucks](https://studio.youtube.com/video/3SHRNtnW9jU/edit)
- Next step is to review the corrected narration and subtitle placement in YouTube Studio.

### Phase 8 — Costco voice trial

- Rendered a 22-second Costco Short about keeping the $1.50 combo and adding bottled water as an option at some American food courts. The first frame shows the price. The drink comparison starts with soda at 7.68 seconds and adds water at 11.17 seconds. The opening and closing use Saimmx's credited Costco photo, with six generated supporting shots. [Axios reporting](https://www.axios.com/2026/05/02/costco-hot-dog-combo-options-water)
- Made two 4.38-second previews with the same words and byte-identical video streams. Both use Brian. The dry read speaks for 4.11 seconds and the cheerful read for 3.50 seconds. The full Short uses the dry take. [Dry surprise](output/20261215_120710_790780_costco-changed-its-1-50-hot-dog-combo_01/Costco-opening-A-dry-surprise.mp4) · [Cheerful](output/20261215_120710_790780_costco-changed-its-1-50-hot-dog-combo_01/Costco-opening-B-cheerful.mp4)
- All 23 pytest tests passed. The mock and final 22-second MP4s passed FFprobe and full decoding at 1080×1920, 60 fps, H.264/AAC. All 1,320 final frames passed the border scan. Uploaded the dry version as a private MetricFlow draft, disclosed the generated shots, and verified processing and thumbnail attachment. [Costco in YouTube Studio](https://studio.youtube.com/video/2og4eLP9sFQ/edit)
- Next step is to compare the two reads by ear and review the private draft before deciding on public release.

### Phase 8 ? Next five consumer Shorts

- On December 15, 2026, made new edits for the next five unuploaded consumer topics in queue order. Each uses eight full-bleed Cloudflare shots, a continuous Brian read, lower-third phrase captions, and voice-timed comparison figures. Rewrote the queue headlines around verified claims and put the source links in the descriptions. The AMC example uses concession costs before other expenses, and the Chipotle example scales company-wide cost shares.
- All 23 pytest tests passed. The AriZona mock and five narrated exports passed FFprobe at 1080?1920, 60 fps, H.264/AAC, and 22.00 seconds. The live masters passed full decoding and the frame-edge scan across 1,320 frames each. Reviewed encoded stills, caption placement, speech timestamps, and measured loudness. Audio verification used timings and levels. [Encoded storyboard review](output/reviewed-five-encoded-board.jpg)
- Uploaded all five to MetricFlow as private drafts for review, disclosed the generated shots, and verified successful processing and custom thumbnails. [AriZona](https://studio.youtube.com/video/AO2HTKAiMuY/edit) ? [IKEA](https://studio.youtube.com/video/Xj1kvoxHkY4/edit) ? [AMC popcorn](https://studio.youtube.com/video/JY-_fyenVWg/edit) ? [Chipotle](https://studio.youtube.com/video/d6lJncxW2W0/edit) ? [Razor blades](https://studio.youtube.com/video/g4bP8N0dkWA/edit)
- Next step is a playback review in YouTube Studio before any public release.

### Render folder reuse

- December 16, 2026. Rerenders and previews reuse a single output folder per topic and format. A verified export replaces the working version after validation. Files tied to completed or resumable uploads stay available inside the topic folder.
- All 23 pytest tests passed. Two forced AriZona mock renders in an isolated workspace produced the same folder and MP4 path, with one upload-sheet row. FFprobe verified both 22-second exports at 1080×1920, 60 fps, H.264/AAC. Also checked legacy folder reuse, upload receipt protection, and recovery from a failed render.
- Next render uses the existing topic folder when available.

- Recycled 63 older or incomplete render folders. Verified 20 topic folders and 22 retained exports, including the Short and long-form versions of both Nike and Rolex. Refreshed the upload sheet and dashboard and verified the daily upload receipts.
- The current layout keeps both video formats in the same topic folder. All 23 pytest tests passed, and FFprobe verified a new 22-second AriZona mock export at 1080×1920, 60 fps, H.264/AAC. The next production render uses its topic folder.

### Phase 9 — Hook scoring, trend discovery, and Studio CSV audit

- Added 21 hook patterns across three formula families. Script generation compares three leads, locks the highest-scoring eligible lead within an estimated 1.8-second read, and records the alternatives in the script and render manifest. Shorts emit three title drafts under 55 characters in the manifest and upload sheet. Added the publishing rules to AGENTS.md. [Hook scoring](https://github.com/Jakeschincariol/youtube-agent-skill) · [Outlier title research](https://github.com/TubeLabHQ/youtube-research-skills)
- Added `--discover-topics 7` and saved seven ranked leads in [topics_trending.txt](topics_trending.txt). The live run used Google News RSS because all three Reddit feeds returned HTTP 403. Added `--audit-csv` to rank Studio exports separately by watch seconds per view and impression CTR and suggest five ideas based on the winning title pattern. [30-day discovery](https://github.com/mvanhorn/last30days-skill) · [Channel analytics workflow](https://github.com/AgriciDaniel/claude-youtube) · [Studio Advanced Mode](https://support.google.com/youtube/answer/9717005?hl=en)
- All 34 pytest tests passed, with network calls blocked in the Phase 9 fixtures. Verified both CLI workflows, using a fixture CSV for the audit and live Google News for discovery. The AriZona mock rendered for 22 seconds and passed FFprobe at 1080×1920, 60 fps, H.264/AAC. Verified the locked hook in the manifest and all three title columns in the CSV.
- Next step is to run `python main.py --audit-csv "Table data.csv"` against the next exported Studio report and use its highest-ranked pattern to choose a follow-up.

### Phase 9 — Walmart holiday ham Short

- Added the reviewed holiday ham basket script and rendered it through the regular Shorts command. The lead "Ten for $35" completes at 1.53 seconds. The narration then gives the $3.50-per-person estimate and explains that the basket contains ingredients to cook at home. [Walmart announcement](https://corporate.walmart.com/news/2026/11/walmart-holiday-ham-meal-basket)
- Verified 22.00 seconds at 1080×1920, 60 fps, H.264/AAC with FFprobe and full decoding. Reviewed encoded stills, confirmed eight Cloudflare illustrations and three indexed title options, and passed all 34 tests. The generic fallback preview was recycled. [Local Walmart Short](output/how-walmart-sells-a-full-holiday-meal-for-3-50-per-person-b6963ffcaf93/shorts/render/how-walmart-sells-a-full-holiday-meal-for-3-50-per-person_shorts.mp4)
- Uploaded the Walmart Short as a private MetricFlow draft. Verified that YouTube finished processing, attached the custom thumbnail, and refreshed the upload sheet. [Walmart in YouTube Studio](https://studio.youtube.com/video/SGoXlyuk4AU/edit)
- Next step is playback review in YouTube Studio.

### Consumer queue — Red Bull Short

- Uploaded the finished Red Bull Short, the next unuploaded Short in the consumer queue, as a private MetricFlow draft. Verified full local decoding, successful YouTube processing, and custom thumbnail attachment. Refreshed the upload sheet. [Red Bull in YouTube Studio](https://studio.youtube.com/video/QaFf4RZj1jw/edit)
- Dyson is the next unuploaded Short in the consumer queue.

### Four-beat storytelling engine

- December 19, 2026. The Shorts CLI now builds a 55–65-word story with a shock at 0 seconds, a trap at 2 seconds, a clever move at 6 seconds and a twist at 16 seconds. It validates plainspoken narration, scores three leads, and saves three supported titles under 55 characters in the manifest and upload sheet. Red Bull uses a reviewed account of the Thai tonic, the founders' investment, the initial German restriction and the Austrian launch. The story leaves out the unverified claim that the salesman was broke. [Formula 1 account](https://www.formula1.com/en/latest/article/obituary-remembering-dietrich-mateschitz-red-bull-and-alphatauris-quiet.7CNRiGEhYVanRPbQAx79y) · [University of Potsdam case study](https://www.uni-potsdam.de/fileadmin/projects/professional-services/downloads/skripte-ws/Wintersemester2018/MS270_Red_Bull_Business_Case_080415.pdf)
- The renderer prefers 1080×1920-or-better vertical Pexels footage for eligible cutaways and fills other shots with FLUX or local art. The Red Bull edit uses twelve 1.67–2.00-second cuts and matches the final frame back to the opener. Karaoke captions sit at y=1421. The mix adds a 1.8-second riser, varied cut and reveal effects with −16 dBFS peaks per cue, and a −24 LUFS tension bed before ducking. With local Kokoro files and dependencies available, narration runs locally. The verified test used Andrew Neural at +12% with lifted pitch on the question and twist.
- All 36 pytest tests passed. The mock and forced live Red Bull renders passed FFprobe and full decoding at 22.00 seconds, 1080×1920, 60 fps, H.264/AAC and 1,320 frames each. After trimming a matte baked into one FLUX still, the full-frame scan reported zero black edge rows. The live cut has 59 written words, 57 word boundaries, twelve FLUX shots, −14.26 LUFS integrated and −1.64 dBTP. All three final title variants were verified in the upload sheet. [Live MP4](output/how-a-broke-toothpaste-salesman-built-red-bull-without-a-fac-eb0100a1b787/shorts/render/how-a-broke-toothpaste-salesman-built-red-bull-without-a-fac_shorts.mp4) · [Mock MP4](output/how-a-broke-toothpaste-salesman-built-red-bull-without-a-fac-eb0100a1b787/shorts/preview/how-a-broke-toothpaste-salesman-built-red-bull-without-a-fac_shorts.mp4)
- The daily trailer selector accepted both the new verification manifest and the legacy eight-shot manifest in an isolated check. The supplemental end-to-end daily mock stopped while publishing its long-form test file with a 262-character Windows destination path (`WinError 3`).
- Next step is to set `PEXELS_API_KEY` and provision the optional local Kokoro files described in `.env.example`, then repeat the Red Bull command to verify those providers on a mixed-media export. Pexels selection and attribution passed an offline fixture. Live Pexels and Kokoro were unavailable in this workspace.

### Photorealistic Shorts shot direction

- December 19, 2026. The scriptwriter and renderer share the 35mm live-action cinema prefix and exclusions for drawn styles, deformed hands and distorted text. The scriptwriter favors macro objects, over-the-shoulder angles and single-subject close-ups. Red Bull now cuts to a tight profile of the Thai drink maker at 00:06. Live micro-stories stop before replacing a verified export if a generated shot is unavailable. Procedural art remains available for offline previews.
- All 38 pytest tests passed. The mock render and final forced Red Bull render passed FFprobe and full FFmpeg decoding at 22.00 seconds, 1080×1920, 60 fps, H.264/AAC. Scanned the outer two rows and columns on all 1,320 frames of each export without finding a black edge. The live export uses twelve FLUX stills, 1.67–2.00-second shots, and yellow and cyan karaoke captions centered at y=1421. Reviewed an encoded frame from every shot and the exact frame at 00:06. [Red Bull MP4](output/how-a-broke-toothpaste-salesman-built-red-bull-without-a-fac-eb0100a1b787/shorts/render/how-a-broke-toothpaste-salesman-built-red-bull-without-a-fac_shorts.mp4) · [Encoded storyboard](output/how-a-broke-toothpaste-salesman-built-red-bull-without-a-fac-eb0100a1b787/review.jpg) · [00:06 frame](output/how-a-broke-toothpaste-salesman-built-red-bull-without-a-fac-eb0100a1b787/cinema-06.jpg)
- Next step is playback review of the updated Red Bull master. Check the 00:06 cut and opening-to-closing dissolve during that review.
