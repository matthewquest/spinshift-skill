# Testing and feedback · 测试与反馈

[English guide](README.md) · [中文指南](README.zh-CN.md) · [Issues](https://github.com/matthewquest/spinshift-skill/issues/new/choose)

For this preview, feedback in English or Chinese is the most useful contribution. Please wait until the license is decided before submitting code or media.

当前候选版欢迎中英文体验反馈。请等许可证确定后再提交代码或素材。请勿公开上传客户原稿、备注、账号、密钥或本机完整路径。

## Report a problem

Include the version, operating system, anonymized prompt, expected result and what happened. For playback issues, specify the player version, the two slides involved and whether you used Slide Show view. A short example with fictional content is ideal. See [SECURITY.md](SECURITY.md) for sensitive issues.

## Run the checks

From the repository root, use Python 3.9+ in an isolated environment and Node.js 18+ for the guide tests. For the isolated photo tests, install `skills/spinshift/requirements-outlines.txt` in that same environment. With just the core dependencies, the four image cases skip. The tests need no user slides, credentials or installed PowerPoint.

```sh
python -m pip install -r skills/spinshift/requirements.txt
python skills/spinshift/scripts/doctor.py
python -m unittest discover -s tests -v
node tests/guide.cjs
```

A new deck must show N−1 rotating handoffs. Treat any missing one as a release blocker. Run `python skills/spinshift/scripts/turntable.py deliver reviewed.pptx sequence.json --slides 10 --out final.pptx` with the actual requested count. Review every pair in Slide Show view. The command checks structure and cannot judge visual clarity.

For full decks, `turntable.py deliver` now expects one distinct `purposes` entry per handoff, in order. When reusing an earlier sequence file, add the audience insight for each change. The authoring agent handles this step. Check that each claim is supported on screen. The validator only checks completeness and duplicates. See [the sequence example](skills/spinshift/references/rotation.md) for aspect ratios and safe margins.

The Python tests create temporary OOXML packages and exercise the command-line tools. The Node tests run the guide logic with simulated browser controls. Neither test suite renders a PowerPoint slide show.

## Review a change

- From the extracted release ZIP, open `START-HERE.html` offline in a browser. Try both languages, keyboard navigation, a narrow viewport and a blocked clipboard. Check that switching examples or modes preserves the draft.
- Give Codex a topic, then ask for a plan only. Try a different slide count and language. Check that preferences override defaults. Use a synthetic deck to check an isolated edit.
- Test the same facts with two audience questions. If the audience needs simultaneous comparison, keep both values visible. On every new deck, follow one subject, one title and one static reference through the whole transition.
- Use Slide Show view in a Morph-capable PowerPoint version for playback claims. Identify the player, version and any checks you could not run.
- Keep release numbers in `SKILL.md`, the guide and both READMEs aligned. Check the extracted ZIP and a clean installation of `skills/spinshift`.

The sushi preview uses AI-generated illustrations and an excerpt of a PowerPoint slide show. The service-time example uses fictional data. Keep personal source decks out of fixtures and screenshots.

## Release checks

- Check a single topic, attachments without text, a plan-only request and a text edit that must preserve the existing transitions. Check that people can edit the suggested follow-up.
- Test mixed proportions and a narrow protrusion near a corner. Compare the full outline with the source and the waiting object with its arrival. Open at least one actual PowerPoint slide show or its exported motion preview.
- Build the ZIP from the tested commit using `git archive`. Confirm its version, local links, media, self-check and tests in a fresh directory. Include a digest, release notes, compatibility limits and the verified installation link with the prerelease. Keep private test materials outside the archive.
