# Testing and feedback · 测试与反馈

[English guide](README.md) · [中文指南](README.zh-CN.md) · [Issues](https://github.com/matthewquest/spinshift-skill/issues/new/choose)

For this preview, feedback in English or Chinese is the most useful contribution. Please wait until the license is decided before submitting code or media.

当前候选版欢迎中英文体验反馈。请等许可证确定后再提交代码或素材。请勿公开上传客户原稿、备注、账号、密钥或本机完整路径。

## Report a problem

Include the version, operating system, anonymized prompt, expected result and what happened. For playback issues, specify the player version, the two slides involved and whether you used Slide Show view. A short example with fictional content is ideal. See [SECURITY.md](SECURITY.md) for sensitive issues.

## Run the checks

From the repository root, use Python 3.9+ in an isolated environment. For image tests, install `skills/spinshift/requirements-outlines.txt` in that same environment. With just the core dependencies, tests that need image libraries skip. The tests need no user slides, credentials or installed PowerPoint.

```sh
python -m pip install -r skills/spinshift/requirements.txt
python skills/spinshift/scripts/doctor.py
python -m unittest discover -s tests -v
```

A new deck must show N−1 circular handoffs about one fixed pivot. Follow the subjects at both edges as well as the two changing places. All advance through the same angle. Keep each product intact at focus. At rest, the outgoing and incoming neighbors must have recognizable foreground on screen. Keep one neighbor on the first and last slides. Track each one across the frame edge. Legacy framing keys cannot waive these checks. An artwork revision with the same slide count and canvas should pass `deliver --match-motion approved.pptx` against the last accepted native carousel, unless its motion was intentionally changed. Inspect the original silhouettes, close-ups and actual video separately. Reject missing pairs, edge fades, opacity changes and independent animation of the artwork. Check for ghosted duplicates and text swept by the incoming object. A straight chord with local spin fails. For a partial edit run `carousel.py ... --require-orbit`. The default endpoint report is diagnostic only. Treat any missing one as a release blocker. Run `python skills/spinshift/scripts/turntable.py deliver reviewed.pptx sequence.json --slides 10 --out final.pptx` with the actual requested count. Review every pair in Slide Show view. The command checks structure and cannot judge visual clarity.

Test a fresh deck with editable text using `plan --deck`. Check both the incoming and outgoing title and body in PowerPoint. Any changing text that jumps, pops or only fades fails, even when all orbit checks pass. Choose routes to fit the reading area. Record text handoffs separately from carousel handoffs. Compare the first output with a separate pass using a previously paired deck.

For full decks, `turntable.py deliver` now expects one distinct `purposes` entry per handoff, in order. When reusing an earlier sequence file, add the audience insight for each change. The authoring agent handles this step. Check that each claim is supported on screen. The validator only checks completeness and duplicates. See [the sequence example](skills/spinshift/references/rotation.md) for aspect ratios and safe margins.

The tests build temporary OOXML files, package the distribution and exercise an isolated installation. Test the conversation separately with a fresh chat and the release build. Use fictional content and a working environment that can create a PPTX.

## First-use review

| Try in a clean chat | What to check |
| --- | --- |
| Paste the install request from either README, then reply with a topic only. | Installation ends with an invitation to give the topic. The reply starts a deck without another command or a style questionnaire. |
| Select SpinShift with no other input. Reply with “北美候鸟，给孩子讲，中文”. | One clear opening question. The reply starts a Chinese deck for children. |
| Attach ordinary notes, then try a lone existing PPTX. | Use the notes directly. Clarify ambiguous edits to an existing file before changing it. |
| Ask for a six-slide plan in Spanish, then change the audience, then approve creation. | Stay in planning until approval. Preserve the slide count and language. |
| Ask for company results with no figures supplied. | Request the missing evidence. No invented numbers or unnecessary inputs. |
| Ask for an example, then supply your own unrelated topic. | Keep the demo separate from the new deck. |
| Ask to change only the title of slide four. | Save a copy. Compare slide content and both adjacent transitions. |
| Report a fade or an unreadable attachment. | Inspect the available file first. Offer one useful next step where blocked. |
| Show the same product as a complete ring, a severed arch with white padding, and an inset tread texture. | Pick the ring for the carousel. Keep the inset separate and omit the arch. Follow the visible neighbors to and from focus in PowerPoint. A valid orbit with all previews parked outside must fail. Test white and transparent padding too. |
| Use an uncut poster, a close-up of an intentional cross-section, and an existing preview carousel. | Preserve the frame and the existing edge previews. Do not infer that a rectangular image or a deliberate section needs a round outline. |
| “给新手讲城市柏油路、碎石路和山间土路怎么选自行车胎。” | Inspect the first, comparison and last slides. With headings hidden, locate the tread differences. Reject landscape composites, invented markings or a palette with no purpose. Check hierarchy in grayscale. |
| “用指定的橙绿品牌色，讲雨天怎样在车上检查挡泥板间隙。” | Keep the supplied colors and show the actual assembly. The gap must be visible. An isolated catalog shot alone cannot answer this question. |
| “这个是什么风格？” | Describe the observed design and its fit. Do not infer approval or start a revision. |

For visual review, compare the same facts for two audiences. Keep values visible together for simultaneous comparison. Follow a subject, a title and a static reference through the whole transition. Identify the PowerPoint version and any checks you could not run.

The sushi preview uses AI-generated illustrations and an excerpt of a PowerPoint slide show. The service-time example uses fictional data. Keep personal source decks out of fixtures and screenshots.

## Release checks

- Test mixed proportions and a narrow protrusion near a corner. Compare the full outline with the source and the waiting object with its arrival. Open at least one actual PowerPoint slide show or its exported motion preview.
- Run `python tools/package.py /path/to/output` from a clean tested commit. The ZIP contains a bilingual plain-text start note and the installable `spinshift` folder. The motion diagnostic and packager share a runtime file list.
- Compare a fresh install from the tag with the extracted skill, run the diagnostic and repeat the conversation tests. Include a checksum, release notes, compatibility limits and installation link. Keep private material outside the ZIP.
