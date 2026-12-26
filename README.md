# SpinShift

[简体中文](README.zh-CN.md) · [Download ZIP](https://github.com/matthewquest/spinshift-skill/releases/download/v1.0.0-rc.4/SpinShift-1.0.0-rc.4.zip) · [26-second demo](https://github.com/matthewquest/spinshift-skill/raw/refs/heads/main/skills/spinshift/assets/sushi.mp4)

**SpinShift turns a brief into an editable PowerPoint carousel.** As one subject turns out, the next rotates into the same viewing position. Start with just a topic. Codex chooses objects, staging and pacing that suit your audience.

<a href="https://github.com/matthewquest/spinshift-skill/raw/refs/heads/main/skills/spinshift/assets/sushi.mp4">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="skills/spinshift/assets/sushi.jpg">
    <img src="docs/spinshift.gif" width="720" alt="Sushi by Sight. One plate turns out as the next moves into the same spot. The chopsticks and soy sauce stay still.">
  </picture>
</a>

*From the PowerPoint slide show for Sushi by Sight. [Still image](skills/spinshift/assets/sushi.jpg) · [Full video](skills/spinshift/assets/sushi.mp4)*

**Preview · 1.0.0-rc.4**  |  [License decision pending](#project-status)

## From download to first deck

1. **Install once.** Extract the versioned ZIP, open **START-HERE.html** and choose **Install skill**. Open that same folder in Codex and send the setup prompt. You can also install directly from GitHub below. Choose either route.
2. **Give it a topic.** In a new chat, try `$spinshift European butterflies`. To work from your own files, attach them in Codex and send `$spinshift Use these files to introduce the project to a new teammate.` The offline page helps you write the prompt. You choose which files to share in Codex.
3. **Present and refine.** Open the editable PPTX in Slide Show. To make a change, continue in the same chat with “Slow down the handoff into slide 4 only. Save a copy.”

The default is 10 slides in English. You can change the language, length and art direction. Isolated objects can turn along their own contours. Posters keep their proportions. Automatic outlines work best on simple backgrounds when the optional image tools are available.

## Install directly from GitHub

Use Codex in a workspace that can create and edit PowerPoint files. Paste this into a Codex chat.

```text
Use $skill-installer to install https://github.com/matthewquest/spinshift-skill/tree/v1.0.0-rc.4/skills/spinshift
```

Start a new chat after installation. If Codex doesn't see the skill, restart it. Try a one-line brief.

```text
$spinshift Help first-time visitors to Japan order sushi by sight.
```

New decks default to **10 slides in English**, including a cover, a chapter opener and a distinct closing slide. Ask for a different length, language or style in the same message. SpinShift replies in your language.

## What should move?

| Your goal | Try this in Codex |
| --- | --- |
| Compare two designs | `$spinshift Teach beginners how concert posters guide the eye. Compare what matters on the street and in the lobby. Use a fictional event.` |
| See each object in turn | `$spinshift Introduce five watch dials. Use a continuous rotating carousel from cover to closing. Settle each watch with 12 o’clock at the top.` |
| Compare two results | `$spinshift Shop A cut prep time from 12 to 9 minutes. Shop B went from 10 to 8. Show who improved more and who is faster now. Label these as sample data.` |
| Review the story first | `$spinshift Plan a six-slide talk on lunar phases for children. Wait for my approval before making the file.` |
| Edit an attached deck | `$spinshift Change only the transition into slide 4. Keep the chart and its labels in place. Save a separate copy.` |

**Try Posters in the offline guide.** Switch between the start time and the hall. Both posters keep their tall shape. The change in type size shows which fact the audience needs first. Enter a topic to start your own deck. You can add an audience and a takeaway or let SpinShift choose an angle.

A default 10-slide deck has nine connected handoffs, including the chapter openers. Each one needs a reason grounded in the material. A background can establish the setting, a still detail can anchor the eye and a small inset can bring back earlier evidence for comparison. The subject and your brief guide those choices. In a restaurant comparison, each shop’s signature dish can rotate into view while the figures stay put. The guide shows the table separately. For edits, only the requested transitions change.

## Setup and playback

- **Check your setup** with `$spinshift Check the installation and version without making a deck.` The bundled tools use Python 3.9+ with `lxml`. Optional photo outlines use the extra libraries in `requirements-outlines.txt`. The core carousel works without them. The diagnostic checks the motion tools. Deck creation, image generation and playback depend on your environment.
- **Play the result** in Slide Show view in [PowerPoint with Morph support](https://support.microsoft.com/en-au/powerpoint/training/use-the-morph-transition-in-powerpoint). Advance with the right arrow. Some viewers show a fade. PDFs show still frames. You can request reduced motion.
- **Work on a copy** when editing. Use an editable, macro-free `.pptx`. An edit keeps the source language and slide count unless you request changes. Specify slide numbers in file order, including hidden slides.
- **Update or remove** the skill by locating your installed `spinshift` folder. Back up customizations outside the skills directory before replacing it. To uninstall, move only that folder out. See [Codex skill setup](https://learn.chatgpt.com/docs/build-skills).

## Project status

This is a release candidate. The project has not selected a license. We welcome [feedback](https://github.com/matthewquest/spinshift-skill/issues/new/choose) in English or Chinese. Please keep private decks and customer data out of public issues.

[Testing and feedback](CONTRIBUTING.md) · [Reporting sensitive issues](SECURITY.md) · [Skill instructions](skills/spinshift/SKILL.md)
