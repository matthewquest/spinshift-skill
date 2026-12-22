# SpinShift

[简体中文](README.zh-CN.md) · [Download ZIP](https://github.com/matthewquest/spinshift-skill/archive/refs/heads/main.zip) · [26-second demo](https://github.com/matthewquest/spinshift-skill/raw/refs/heads/main/skills/spinshift/assets/sushi.mp4)

**Turn a topic or an existing PowerPoint into an editable presentation with motion that helps people follow the story.** SpinShift is a skill for Codex. Give it a subject, a few notes or a `.pptx` and tell it what your audience needs to understand.

<a href="https://github.com/matthewquest/spinshift-skill/raw/refs/heads/main/skills/spinshift/assets/sushi.mp4">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="skills/spinshift/assets/sushi.jpg">
    <img src="docs/spinshift.gif" width="720" alt="Sushi by Sight. One plate turns out as the next moves into the same spot. The chopsticks and soy sauce stay still.">
  </picture>
</a>

*From the PowerPoint slide show for Sushi by Sight. [Still image](skills/spinshift/assets/sushi.jpg) · [Full video](skills/spinshift/assets/sushi.mp4)*

**Preview · 1.0.0-rc.1**  |  [License decision pending](#project-status)

## Get started

Use Codex in a workspace that can create and edit PowerPoint files. Paste this into a Codex chat.

```text
Use $skill-installer to install https://github.com/matthewquest/spinshift-skill/tree/main/skills/spinshift
```

Start a new chat after installation. If Codex doesn't see the skill, restart it. Try a one-line brief.

```text
$spinshift Help first-time visitors to Japan order sushi by sight.
```

New decks default to **10 slides in English**, including a cover, a chapter opener and a distinct closing slide. Ask for a different length, language or style in the same message. SpinShift replies in your language.

**Prefer a walkthrough?** [Download the ZIP](https://github.com/matthewquest/spinshift-skill/archive/refs/heads/main.zip), extract it and open **START-HERE.html**. Choose **Install skill** for guided setup or try the examples and copy a prompt. The bilingual guide works offline. It builds the prompt locally. You choose what to send to Codex.

## What should move?

| Your goal | Try this in Codex |
| --- | --- |
| See each object in turn | `$spinshift Introduce five watch dials. Use a continuous rotating carousel from cover to closing. Settle each watch with 12 o’clock at the top.` |
| Compare two results | `$spinshift Shop A cut prep time from 12 to 9 minutes. Shop B went from 10 to 8. Show who improved more and who is faster now. Label these as sample data.` |
| Review the story first | `$spinshift Plan a six-slide talk on lunar phases for children. Wait for my approval before making the file.` |
| Edit an attached deck | `$spinshift Change only the transition into slide 4. Keep the chart and its labels in place. Save a separate copy.` |

In the sushi demo, each plate turns into the same viewing position. In the service-time comparison, the numbers stay still and the emphasis moves. Open **Compare service times** in the guide to try both questions with the same data.

## Setup and playback

- **Check your setup** with `$spinshift Check the installation and version without making a deck.` The bundled tools use Python 3.9+ with `lxml`. Pillow 9.1+ is optional for overlap sampling. The diagnostic checks the motion tools. Deck creation, image generation and playback depend on your environment.
- **Play the result** in Slide Show view in [PowerPoint with Morph support](https://support.microsoft.com/en-au/powerpoint/training/use-the-morph-transition-in-powerpoint). Advance with the right arrow. Some viewers show a fade. PDFs show still frames. You can request reduced motion.
- **Work on a copy** when editing. Use an editable, macro-free `.pptx`. An edit keeps the source language and slide count unless you request changes. Specify slide numbers in file order, including hidden slides.
- **Update or remove** the skill by locating your installed `spinshift` folder. Back up customizations outside the skills directory before replacing it. To uninstall, move only that folder out. See [Codex skill setup](https://learn.chatgpt.com/docs/build-skills).

## Project status

This is a release candidate. The project has not selected a license. We welcome [feedback](https://github.com/matthewquest/spinshift-skill/issues/new/choose) in English or Chinese. Please keep private decks and customer data out of public issues.

[Testing and feedback](CONTRIBUTING.md) · [Reporting sensitive issues](SECURITY.md) · [Skill instructions](skills/spinshift/SKILL.md)
