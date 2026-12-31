# SpinShift

[简体中文](README.zh-CN.md) · Codex skill · 1.0.0-rc.13 prerelease

**Turn a topic or a file into an editable PowerPoint carousel.** As one subject rotates out at the top, the next rolls in from below.

In this release, changing titles and body text move in and out along paths that suit the layout. Fixed labels stay in place.

The early sushi demo below illustrates the carousel path only. Watch the plates rotate while the chopsticks stay still.

<a href="https://github.com/matthewquest/spinshift-skill/blob/main/docs/sushi.mp4">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/sushi.jpg">
    <img src="docs/spinshift.gif" width="560" alt="Sushi by Sight. Plates rotate into view one at a time. Chopsticks and soy sauce stay in place.">
  </picture>
</a>

[Watch the 26-second PowerPoint excerpt](docs/sushi.mp4) · [View a still](docs/sushi.jpg)

## First time? Paste this into Codex

Use a Codex workspace that can create and edit PPTX files, with Python 3.9+ and `lxml`. For playback, use PowerPoint with Morph support.

```text
Use $skill-installer to install SpinShift from
https://github.com/matthewquest/spinshift-skill/tree/v1.0.0-rc.13/skills/spinshift
Check the installed version and run the carousel self-test. Tell me the result.
If it passes, ask for my topic and use SpinShift to make a deck from my reply or attachment.
```

**Once installed, reply with your topic.** Try “Help first-time visitors to Japan order sushi by sight.” You can also attach your notes. A new deck defaults to **10 slides in English**, including a cover, a chapter opener and a distinct ending. Ask for a different language or length in the same message.

Already installed or starting a fresh chat? Select **SpinShift** in Codex or replace the topic in this line.

```text
$spinshift Help first-time visitors to Japan order sushi by sight.
```

## Keep working in the same chat

| What you need | What to say |
| --- | --- |
| Use your materials | Attach notes and say “Show new hires what to do on day one. Six slides in Spanish.” |
| Review an idea | “Compare two tall posters for the same concert. Show me the plan first and wait for my go-ahead.” |
| Edit an existing file | Attach an editable PPTX and say “Add a carousel only from slide 3 to 4. Leave everything else alone.” |
| Refine the result | “Shorten the explanation on slide 4 to one sentence. Keep the artwork and the motion.” |

**To see the carousel**, open the PPTX in a version of PowerPoint that supports Morph. Start Slide Show and press **→**. A 10-slide deck has nine rotating handoffs. File previews and PDFs can show stills. If the motion is missing, say “I only see a fade. Can you check my file?”

**Editing in PowerPoint?** When you change text or replace a picture, update its matching copies on neighboring slides, including any off the slide. Keep their names and positions so the motion stays continuous.

<details>
<summary>What if my material is a poster, a product photo or a table?</summary>

A rectangular poster can rotate into view at its original proportions. A passerby needs the start time. Once inside, the same visitor needs the hall name. Rotating between two designs shows how that change in purpose changes the headline. An irregular product can turn along its own outline.

When comparing data, keep the numbers side by side as each subject turns into view. Try “Using fictional data, Shop A cut prep time from 12 to 9 minutes. Shop B went from 10 to 8. Who improved more and who is faster now?” You can also ask for less motion.

</details>

<details>
<summary>Have the ZIP already or need help installing?</summary>

- **Local install.** Extract the [SpinShift ZIP](https://github.com/matthewquest/spinshift-skill/releases/download/v1.0.0-rc.13/SpinShift-1.0.0-rc.13.zip). Open the extracted folder in Codex and paste the installation prompt from `START.txt`.
- **Skill missing.** Try `$spinshift` in a new chat. If Codex still cannot find it, restart Codex or ask “Check whether SpinShift is installed for this Codex workspace. Skip deck creation.”
- **Update or remove.** Ask “Check my version and back up my changes before updating SpinShift” or “Remove only SpinShift. Keep my decks.” Verify any customizations are backed up before replacing a previous version.

</details>

<details>
<summary>Requirements, files and privacy</summary>

Automatic picture outlines are optional. Ask “Check my SpinShift version and run the carousel self-test.” The test covers local motion tools. Deck creation, image generation and live playback need separate verification. See [PowerPoint Morph support](https://support.microsoft.com/en-au/powerpoint/training/use-the-morph-transition-in-powerpoint).

For edits, supply an editable, macro-free PPTX. Count hidden slides in file order. Edits save a copy and keep the original language, length and unrelated work by default. Keep client files, private data and personal details out of public issues.

</details>

License pending. [Share feedback](https://github.com/matthewquest/spinshift-skill/issues/new/choose) · [Testing](CONTRIBUTING.md) · [Sensitive issues](SECURITY.md)
