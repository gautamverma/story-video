# Cost optimization for the story video pipeline (agent-driven)

Status: research document, 2026-12-13. Nothing here is built yet.

Goal: lower the cost of each finished video, including human review time, without a visible drop
in the retro comic look. Each method below says what it saves, what it risks, and how sure the
number is.

Tags used in this document:
- **[MEASURED]** comes from a run of this pipeline.
- **[PUBLISHED]** comes from a provider page or AWS documentation (linked).
- **[THIRD-PARTY]** comes from a price tracker or blog, not from the provider.
- **[ESTIMATED]** is my calculation. It must be checked with a real run.

Content from the linked sources was rephrased for compliance with licensing restrictions.

---

## 1. Where the money goes today

Test story: 10 scenes, 40 lines, 2,665 Hindi characters, 13 bubbles [MEASURED].
Default image pipeline: SD3.5 Large, then Style Transfer, 2 candidate pictures for each scene.

| Item | Quantity | Unit price | Cost per story | Share |
|---|---|---|---|---|
| Scene pictures, SD3.5 Large | 20 | $0.08 [THIRD-PARTY] | $1.60 | 47% |
| Style Transfer on each picture | 20 | $0.08 [THIRD-PARTY] ([litellm](https://models.litellm.ai/models/stable-style-transfer)) | $1.60 | 47% |
| Script, Claude Sonnet 5.5 | 2,776 in, 7,744 out tokens [MEASURED] | $2.20 / $11.00 per 1M (US profile) | $0.09 | 3% |
| Polly generative voice | 2,665 characters [MEASURED] | $30 per 1M [PUBLISHED] ([Polly pricing](https://aws.amazon.com/polly/pricing)) | $0.08 | 2% |
| Bubble layout, Claude vision | about 6 calls [ESTIMATED] | Sonnet rates | $0.04 | 1% |
| Render (CPU, local) | about 100 s for a 283 s video [MEASURED] | none | $0 | 0% |
| **Total** | | | **about $3.41** [ESTIMATED] | |

Conclusions:
1. **Pictures are about 94% of the cost.** Most of the savings must come from fewer or cheaper pictures.
2. **The video is 283 s long [MEASURED] for 10 pictures.** That is about $0.72 for each finished minute. AI video tools are priced at about $315 to $750 for each finished minute ([invideo](https://invideo.io/blog/storyboard-to-video/), [THIRD-PARTY]). Still pictures with motion added in code are already about 400 to 1,000 times cheaper. Keep this approach, and do not move to full AI video.
3. **The real cost is human time.** In the comic pipeline, review was the main human cost (20 to 40 minutes for 4 to 5 pages [MEASURED]). Every retake that a person must look at costs more than the picture itself.

---

## 2. How an animator with 20 years in the trade would look at this

An experienced TV animator does not ask how to make every frame cheaper. The question is: **which frames do not need to exist?** The methods that made TV animation affordable since the 1960s (Hanna-Barbera, Indian TV cartoons, and the "motion comic" format) are all about reuse ([Limited animation, Wikipedia](https://en.wikipedia.org/wiki/Limited_animation); [Britannica](https://www.britannica.com/art/How-does-limited-animation-reduce-the-cost-of-television-cartoons)):

| Studio method | What it means | How it maps to this pipeline |
|---|---|---|
| **Background reuse** | One painted background serves many shots in the same place. | One background plate for each location. This story has 3 locations (kingdom, forest, pond), but it uses 10 full pictures. |
| **Held cels, moving parts only** | The body stays still. Only the mouth, eyes or an arm change. | Characters as separate cutout layers. A mouth or blink swap costs $0 in code. |
| **Model sheet** | Each character is drawn once from all sides, with key expressions. Every artist copies it. | A character sheet (turnaround and expressions) made once per series and reused in every story. |
| **Camera on the drawing (rostrum camera)** | Pans, zooms and trucks on one large drawing make many shots from one picture. | One wide picture gives a wide shot, a medium crop and a close-up crop. |
| **Shot grammar** | Establishing shot, then medium, then close-up, then cut back. | The agent plans shots from the plates and does not request a new picture for every beat. |
| **Color script** | Each location has a fixed palette. | One palette per location makes a code-only retro filter consistent and cheap. |
| **Lettering is separate from the art** | The letterer adds the text, not the painter. | Already done: the pipeline draws the bubbles. Never pay an image model for text. |

Two craft rules also cut retakes:
- **One clear action for each shot, readable in silhouette.** Prompts that ask for two actions (the earlier scene 2 and 10 problem) fail more often. The agent should reject such a prompt before it spends money.
- **The length of a hold follows the dialogue.** Scenes 5, 8 and 9 have 70 to 79 words [MEASURED] on one picture, which is a long hold. An animator would cut to a different crop of the same plate halfway. That adds visual rhythm at no cost.

---

## 3. The methods

Each method has: what to do, saving, risk, effort, and status.

### A. Make fewer pictures (largest saving)

**A1. Location plates plus character layers (compositing)**
- What: for each location, make one background plate with no people. For each character, take poses from a pose library (see A2), with the background removed. Place the layers in code. Add a ground shadow and a colour match to the plate palette.
- Saving: this story needs 3 plates instead of 10 full scenes. Characters come from the library at no cost per story. Picture spend falls by about 60 to 80% [ESTIMATED].
- Extra benefit: separate layers allow parallax, mouth swaps and blinks, which give motion at $0.
- Risk: pasted characters can look stuck on (wrong light, scale or contact with the ground). Interactions such as touching or holding are hard to show.
- Effort: medium. Placement code, plus a Claude call that sets the position and scale for each shot.
- Status: not built. A similar cel-style method (separate background and character layers, mouth swaps, code that writes the timesheet) is reported to work for anime-style video without a video model ([note.com](https://note.com/standby_tech/n/n9719af314fad?hl=en), [THIRD-PARTY]).

**A2. Character model sheet and pose library, made once per series**
- What: for each recurring character, make one turnaround and about 8 to 12 standard poses and expressions (stand, walk, kneel, point, bow, surprised, thinking). Remove the backgrounds with Stable Image Remove Background on Bedrock ([AWS docs](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-stability-ai-stable-image-remove-background.html)). Store them next to the series registry.
- Saving: a one-time cost of about 20 to 40 pictures for each character (about $2 to $5 [ESTIMATED]). After that, the cost per story for recurring characters is close to $0.
- Risk: a story can need a pose that the library does not have. The agent then makes one new pose and adds it to the library.
- Status: not built. It fits the existing plan for character sheets (plan section 3, step 3).

**A3. Several shots from one picture (rostrum camera)**
- What: make the plate or scene at a large size. The agent then plans a wide shot, a medium crop and a close-up crop from it. If a crop is too small, upscale it with Stable Fast Upscale (about $0.03 [THIRD-PARTY], [litellm](https://models.litellm.ai/models/stable-fast-upscale)).
- Saving: 2 to 3 shots for each picture. Long-hold scenes get a cut at no extra picture cost.
- Risk: a close-up crop has less detail than a real close-up drawing. A face that is small in the wide picture cannot become a good close-up. Keep true close-ups (for example scene 8) as their own pictures.
- Status: not built. It needs only crop and zoom code in `render.py`.

**A4. One candidate per scene, with an automatic check before a person looks**
- What: make 1 picture, not 2. A vision model checks it against a checklist: the right characters, age, key props (crown, bow), one action, no text or watermark, and space for bubbles. Only failures are made again, at most 2 times. Then the person sees one picture for each scene.
- Saving: about 50% of picture cost when most pictures pass the first time. It also halves review time.
- Risk: research says that vision models used as judges are often wrong on fine detail. One benchmark found below 65% accuracy for visual consistency ([arXiv](https://arxiv.org/html/2610.38611), [PUBLISHED]). Use the check to reject clear failures only. A person still approves.
- Conflict: see C4.

**A5. No new picture when nothing changes**
- What: the agent compares each new shot with the shot before it. If the place, cast and action are the same, it reuses the picture and only moves the camera or changes the bubble.
- Saving: 1 to 3 pictures for each 10-scene story [ESTIMATED]. In this story, scenes 7 and 9 are the same place and the same pair.
- Risk: viewers can find too much reuse boring. Limit it to two shots in a row.

### B. Make each picture cheaper

**B1. Drop Style Transfer and use a code-only retro filter**
- What: posterize to the location palette, add ink edges from edge detection, add a halftone dot screen and paper texture, and add slight colour offset to look like print misregistration. All of this runs in Pillow or NumPy at $0.
- Saving: $0.08 for each picture, which is about 47% of today's cost [ESTIMATED].
- Risk: a filter changes colour and texture, but not the drawing style. A painted SD3.5 picture still looks painted under the filter.
- Status: listed as the fallback in plan section 9. It has not been tested.
- Conflict: see C3.

**B2. Use a cheaper model for plates without people**
- What: in the bake-off, Stable Image Core drew the wrong content for character scenes [MEASURED]. A background plate is a simpler prompt (a palace, a forest, a lotus pond).
- Saving: Core is about $0.03 to $0.04 [THIRD-PARTY] ([litellm](https://models.litellm.ai/models/stable-image-core)) against $0.08 for SD3.5, about 50% per plate.
- Risk: Core and SD3.5 Large are listed as LEGACY in the test account [MEASURED]. Legacy models can be removed later. Keep the model choice in config.

**B3. Sketch-guided pictures for hard layouts**
- What: the agent (or a person, in 30 seconds) makes a simple layout sketch with stick figures, where the giant is, where the prince kneels and the open sky. Stable Image Control Sketch (about $0.07 [THIRD-PARTY], [litellm](https://models.litellm.ai/models/stable-image-control-sketch); [AWS docs](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-stability-ai-stable-image-control-sketch.html)) then draws the picture from the sketch.
- Saving: fewer retakes for complex staging (scale, positions). It costs about the same as one SD3.5 picture.
- Risk: a crude sketch can make crude art. Use it only for shots that failed once.

**B4. Lower resolution drafts: no saving on Bedrock**
- My earlier plan (plan section 4) said to make small drafts first. Bedrock Stability prices are per picture, not per pixel [THIRD-PARTY]. So drafts at a small size save nothing on Bedrock. They save only on a self-hosted GPU (B5). This removes an earlier wrong assumption.

**B5. Self-hosted open model on one GPU instance**
- What: run SDXL or a similar open model on one EC2 GPU instance, only during a batch run, then stop it. A g6.xlarge (1 NVIDIA L4) is about $0.80 per hour on demand and about $0.62 per hour on spot in us-east-1 [THIRD-PARTY] ([usage.ai](https://instances.usage.ai/aws/ec2/g6.xlarge)). Flux needs 12 to 24 GB of GPU memory and is 4 to 10 times slower than SDXL on the same GPU ([dev.to](https://dev.to/jovan_chan_9500711396d4e6/flux-vs-sdxl-vs-sd-15-real-cost-per-image-across-gpus-2026-44f8), [THIRD-PARTY]).
- Saving: if SDXL makes one picture in about 5 to 10 s on an L4 [ESTIMATED, not measured], one hour gives 360 to 720 pictures for under $1. That is under $0.003 per picture, against $0.16 for SD3.5 plus Style Transfer.
- Extra benefit: self-hosting allows the tools that keep characters consistent and that Bedrock does not offer: IP-Adapter, character LoRA and ControlNet (B6, D2).
- Risks:
  - Setup and upkeep take engineer time: drivers, model files, a job queue.
  - Licenses: a license attaches to each checkpoint, not to a model family ([invideo](https://invideo.io/blog/open-source-image-models-licenses/), [THIRD-PARTY]). FLUX.1 Kontext dev has a non-commercial license ([sprites.ai](https://www.sprites.ai/blog/flux-kontext-for-product-photos)). Qwen-Image 2.1 is research-only, and commercial use needs a separate license ([marktechpost](https://www.marktechpost.com/2026/09/21/alibaba-qwen-releases-qwen-image-2-1/)). SDXL ControlNet models often use CreativeML OpenRAIL-M, which has use restrictions ([Hugging Face](https://huggingface.co/lllyasviel/control_v11p_sd15_lineart/blob/refs%2Fpr%2F3/README.md)). Check every checkpoint before use.
  - A new EC2 instance and downloaded model weights need the owner's approval under this project's rules.
- Break-even [ESTIMATED]: the instance must run for at least one whole batch to pay for itself. At $3.20 of Bedrock pictures for each story, one GPU hour costs less than one story. For a series of 100 or more stories, self-hosting is clearly cheaper. For 1 to 5 stories, Bedrock is cheaper, because nothing has to be set up.
- Conflict: see C2.

**B6. Line-art colouring (keep the drawing, let the model colour it)**
- What: a line-art ControlNet colours a clean black line drawing in flat colours ([controlnetXL_line2color](https://huggingface.co/kataragi/controlnetXL_line2color/blob/main/README.md)). The line art can come from the pose library or a quick sketch.
- Saving: no direct saving. It keeps the inked comic look much better than a full new picture, which cuts retakes.
- Risk: self-hosted only (B5). It still needs line art.

**B7. Bedrock discounts: what applies and what does not**
- Batch inference is 50% cheaper than on-demand for supported models ([Bedrock pricing](https://aws.amazon.com/bedrock/pricing/), [PUBLISHED]). The AWS batch support table lists Amazon, Anthropic, Meta, Mistral and others, but **no Stability model** ([AWS docs](https://docs.aws.amazon.com/bedrock/latest/userguide/batch-inference-supported.html), read 2026-12-13). So batch does not help the picture cost. It can help the script stage when many stories run at once.
- The Flex service tier gives a discount for work that can wait ([AWS docs](https://docs.aws.amazon.com/bedrock/latest/userguide/service-tiers-inference.html)). The Stable Image Core model card lists Standard tier only ([AWS docs](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-stability-ai-stable-image-core-1-0.html)). Do not count on Flex for pictures.

### C. Cheaper text calls (small saving, easy)

**C-1. Use Claude Haiku 5.5 for layout and checks, keep Sonnet for the Hindi script**
- Haiku 5.5 is listed at $0.10 / $0.50 per 1M tokens, and Sonnet 5.5 at $2 / $10, which is 20 times more ([morphllm](https://www.morphllm.com/sonnet-vs-haiku), [THIRD-PARTY]; confirm on the Bedrock pricing page).
- Saving: about 95% on layout and check calls. That is only about $0.04 for each story, but the checks in A4 add many calls, so a cheap model keeps them affordable.
- Risk: Haiku's quality for Hindi and for finding faces in comic art is not tested here. Keep Sonnet for the script until a side-by-side test passes.

**C-2. Less model thinking on the script call**
- 2,295 of the 7,744 output tokens were thinking tokens [MEASURED], so about 30% of the script cost. A lower effort setting can save most of that. Risk: worse scene splits. Test on one story.

**C-3. Prompt caching**
- Caching can cut the input token cost by up to 90% for repeated context ([AWS blog](https://aws.amazon.com/blogs/machine-learning/optimizing-cost-and-latency-with-amazon-bedrock-prompt-caching/), [PUBLISHED]). The layout prompt repeats in every scene, but it is short. The saving is cents. Use caching only after the long series registry is in every prompt.

**C-4. One vision call per shot for layout and check together**
- One call returns the face boxes, the free areas for bubbles and the A4 check result. This halves the number of vision calls.

### D. Character consistency (fewer retakes)

Inconsistent characters were the top failure in the bake-off [MEASURED]. Each failed picture costs money and review time, so consistency is a cost item.

**D1. Prompt order and a fixed visual description (done, not retested)**
- Age, gender and look now come first in the prompt. Cost $0. Bedrock-only options stop here.

**D2. Reference-image methods (self-hosted)**
- IP-Adapter passes a reference picture into the model at run time, and needs no training. Reported consistency is about 70 to 85% ([apatero](https://apatero.com/blog/ai-consistent-character-generator-multiple-images-2026), [THIRD-PARTY]).
- A character LoRA trained on 15 to 30 pictures reports about 90% consistency (same source). Its one-time training cost on one GPU is small [ESTIMATED].
- Papers on comic and anime character adapters report better results than IP-Adapter ([arXiv 2605.20237](https://arxiv.org/html/2605.20237v2)). They are research code. Check each license.

**D3. Compositing removes the problem for recurring characters**
- With A1 and A2, the character is the same picture every time. Consistency is solved by reuse, not by the model. This is the studio answer (the model sheet). See C1 for the trade-off.

### E. Audio

**E1. Keep Polly generative for now**
- Polly is $4 (standard), $16 (neural) and $30 (generative) per 1M characters ([Polly pricing](https://aws.amazon.com/polly/pricing); [activepieces](https://www.activepieces.com/blog/amazon-polly-pricing-rates-and-costs-in-2026), [THIRD-PARTY]). The only Hindi male voice, Arjun, uses the generative engine [MEASURED]. So the male voices cannot move to neural without losing the male voice.
- The audio is about 2% of the cost. Do not spend effort here.

**E2. Voice cloning for distinct voices, not for savings**
- Polly voice cloning supports Hindi. Creating a voice is free, and you pay for speech at the generative rate ([Polly pricing](https://aws.amazon.com/polly/pricing); [AWS blog](https://aws.amazon.com/blogs/machine-learning/amazon-polly-launches-voice-cloning-a-unique-voice-for-your-brand/)). It is a gated release, and it needs a speaker who consents. It improves quality at the same cost.

**E3. Audio cache (done)**
- Each line is cached by voice and text. A re-render costs $0 for audio.

### F. Human time (the largest real cost)

**F1. Review one page, not many pictures.** One page shows each shot with its picture, check result, lines and a regenerate button. The agent fixes the prompt from a short comment such as "crown missing".

**F2. Approve once for each series.** The style, palette, plates and model sheets are approved once. After that, each story review covers only the new poses and new places.

**F3. Spending gate.** The agent shows the expected spend before each paid stage and stops at a budget set for each story. This removes surprise reruns.

---

## 4. Conflicting optimizations

These pairs pull in opposite directions. The right choice depends on the stage of the project.

**C1. Full scene pictures vs layered compositing (A1, A2)**
- Full scenes: the best natural light and interaction, no compositing code, but one picture for each shot and characters that drift.
- Compositing: the cheapest per story, consistent characters and free motion. But it can look pasted on, and it needs a pose library and placement code first.
- Reasoning: an animator would composite. That is how TV cel animation worked. For a 1-story test, full scenes are faster to build. For a series, compositing wins.
- **Recommendation:** composite recurring characters on plates. Use a full scene picture only for shots with physical interaction (for example the bow to the Yaksha) or with a one-off crowd (the statues).

**C2. Bedrock (managed) vs a self-hosted GPU (B5)**
- Bedrock: no setup and no idle cost. It stays inside the managed service. But it costs about $0.08 to $0.16 per picture and has no IP-Adapter or LoRA.
- Self-hosted: under $0.01 per picture [ESTIMATED] and full control. But it needs setup time, license checks, an approved EC2 resource, and someone to stop the instance.
- Reasoning: the saving grows with volume, and the setup cost does not.
- **Recommendation:** stay on Bedrock until the look and the process are proven on 2 to 3 stories. Move to a spot GPU for batch runs only when a series of many stories starts, and only with the owner's approval.

**C3. Style Transfer vs Style Guide vs a code filter (B1)**
- Style Transfer: good retro look, but it copied the content of the style picture, with old faces and a rake [MEASURED]. It costs $0.08 per picture.
- Style Guide: the best Nanhe Samrat look, but the wrong content [MEASURED].
- Code filter: $0 and predictable, but it cannot change a painted drawing into an inked one.
- Reasoning: the ideal tool keeps the content and changes the line and fill style. None of the three does both today.
- **Recommendation:** run the planned `bg` and `bgsoft` tests first. If faces still change, use the code filter with flat-colour prompts ("flat cel colors, thick black outlines"), and add line-art colouring (B6) later if you self-host.

**C4. One candidate with an automatic check vs two candidates with a human pick (A4)**
- One candidate: half the cost and half the review time. Vision-model checks are not reliable on fine detail.
- Two candidates: better pick quality, double the cost.
- **Recommendation:** one candidate plus the check for routine shots. Two candidates only for key shots (title card, the reveal of a new character, the climax).

**C5. Crops of one picture vs new pictures (A3, A5)**
- Crops: free and visually consistent, but they lose detail and can look repetitive.
- New pictures: richer and fresher, but they cost more and can drift.
- **Recommendation:** use at most 3 shots from one plate, and always make true close-ups as their own pictures.

**C6. Haiku vs Sonnet (C-1)**
- Haiku: 20 times cheaper. Hindi quality is not tested.
- Sonnet: proven on the script [MEASURED].
- **Recommendation:** Haiku for layout and checks, Sonnet for the script, until a side-by-side test says otherwise.

**C7. Reference adapter vs LoRA vs prompt only (D)**
- Prompt only: free, inconsistent.
- Reference adapter: no training, medium consistency.
- LoRA: best consistency, needs training for each character and self-hosting.
- **Recommendation:** for a series with recurring characters, choose either a LoRA or the pose library (D3). The pose library also works on Bedrock.

---

## 5. Recommended agent design

The agent acts as a small studio with four roles. Each role can be one prompt in the same agent.

1. **Director:** writes the script (done today). It adds a shot list: for each shot, the type (establishing, medium, close-up, action, interaction), the location and the cast.
2. **Art director:** chooses the cheapest method that meets the bar for each shot.

   | Shot type | Method | Cost per shot [ESTIMATED] |
   |---|---|---|
   | Establishing | New location plate (Core), then reuse | $0.04, once per location |
   | Dialogue, same place | Plate + pose library cutouts, or a crop of an earlier shot | about $0 |
   | Close-up | Own picture, or an upscaled crop if the face is large in the plate | $0.03 to $0.08 |
   | Interaction or crowd | Full scene picture (SD3.5) | $0.08 |
   | Retake after a failed check | Sketch-guided picture (Control Sketch) | $0.07 |

3. **Checker:** one Haiku vision call per shot. It returns the checklist result and the bubble layout (C-4).
4. **Editor:** renders in code: cuts on long holds, parallax from layers, blinks and mouth swaps, bubbles, voice and music.

Rules for the agent:
- Show the expected spend for each stage and stop at the story budget (F3).
- Never send a prompt that has two actions or that asks for text.
- Reuse first: library, then crop, then a new picture.
- Log the cost of each shot to `output/<story>/cost.json`, so that each change in this document can be measured.

### Expected cost per 10-scene story [ESTIMATED, to be measured]

| Path | What changes | Cost | Saving vs today |
|---|---|---|---|
| Today | 20 SD3.5 + 20 Style Transfer | about $3.41 | none |
| Quick wins, Bedrock only | 1 candidate + check (A4), code filter (B1), Haiku checks (C-1), crop reuse (A3, A5) | about $0.80 to $1.00 | about 70 to 75% |
| Studio method, Bedrock only | A1 + A2 with a series pose library, 3 plates per story | about $0.35 to $0.50, plus a one-time $2 to $5 per character | about 85 to 90% |
| Studio method, self-hosted GPU | As above, pictures on a spot GPU in batch | about $0.20 to $0.30 | about 91 to 94% |

The script and voice (about $0.17 together) become most of the remaining cost on the last two paths.

---

## 6. Suggested order of work

1. Add cost logging for each shot (needed to measure everything else).
2. Run the planned `bg` and `bgsoft` Style Transfer tests. Decide between Style Transfer and the code filter (C3).
3. Build the shot list, crop reuse and long-hold cuts (A3, A5). This is cheap code with a direct saving.
4. Change to 1 candidate plus a Haiku check (A4, C-1).
5. Build the pose library and compositing for one series (A1, A2).
6. Only if a large series goes ahead: test a self-hosted GPU with the owner's approval (B5, D2).

## 7. What I could not verify

- The Bedrock prices for SD3.5 Large, Style Transfer, Core, Control Sketch and Fast Upscale come from third-party trackers. The Bedrock pricing page did not load in my fetch tool.
- Whether Claude Sonnet 5.5 supports batch inference on Bedrock. The support table I read did not show it in the part I saw.
- The SDXL speed on an L4 GPU. No benchmark was run.
- The quality of Haiku 5.5 for Hindi scripts and for finding faces in comic art.
- Whether composited cutouts look acceptable in this retro style. A one-scene test is needed.
