---
layout: wiki
title: AI assistant
permalink: /wiki/ai-assistant/
---

Describe a study in plain words, and your own Claude Code or Codex sets it up in TI-Toolbox. It plans the runs, you approve them, and the app does the work.

> **You:** "Preprocess sub-101, find electrodes for the bilateral thalamus, then simulate the best montage."

## Start

You need the desktop app, a project on this computer, and [Claude Code](https://claude.com/claude-code) or [Codex](https://github.com/openai/codex) with your own account. If neither is installed, the page shows the command that installs it.

1. Open **Assistant** in the app's side bar, pick **Claude Code** or **Codex**, and press **Start**. The first time, sign in inside the pane.
2. Type what you want, or click an example and edit it.
3. Answer its questions. It asks when the subject, target or goal is unclear.
4. Approve its plan on the **Jobs** page.

You can also ask it questions: *"Which subjects still need a head model?"*, *"Why is my simulation missing from the Analyzer?"*, or *"Write a script that simulates three montages."* It reads this guide, the source code and your project's folder listing before it answers.

## Approve the plan {#approving-a-plan}

By default, no job runs until you approve it. The plan shows each step with its subjects, settings, output folder and estimated time, and marks in red any result it would replace.

{% include figure.html src="/assets/imgs/v3/ai-assistant-plan.png" alt="A plan card on the Jobs page from Claude Code, waiting for you: step 1 Flex-search for one subject with its goal, target, current, electrodes and run name; step 2 Simulate the flex-search result after step opt; Reject and Approve and run buttons" caption="A two-step plan waiting on the Jobs page." %}

- **Approve and run** queues every step. You can close the assistant; the app carries on.
- **Edit** changes a step first. **Open in form** does it on the step's own page, such as the Simulator.
- **Reject…** sends the plan back, with a note if you like: *"use the right thalamus"*.

If a step fails, the steps that depend on it are skipped. Fix the cause and press **Retry step**. Results are the same files and reports you get when you start a job yourself.

To skip approval, turn on **Settings ▸ Project ▸ AI assistant ▸ Agent may submit without approval**.

## What it can see {#privacy}

- **Your login stays yours.** TI-Toolbox never sees your Claude or ChatGPT credentials, and has no AI service of its own.
- **Your assistant's provider receives what the assistant reads,** including project and subject names. The TI-Toolbox tools list your files but don't open imaging data. Your assistant also has file tools of its own, which follow its own permission settings.
- **Raw scans are copied, never moved.** If you ask it to organize scans, it copies them into the project and asks your permission.

To use the assistant in your own terminal, or in Cursor and other tools, see [Agent plugin]({{ site.baseurl }}/wiki/agent-plugin/#install).
