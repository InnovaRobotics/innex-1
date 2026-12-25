# How we work

This page explains how we choose tasks, share the work and keep each other up to date. For branches, pull requests and commit messages, see [CONTRIBUTING.md](../CONTRIBUTING.md).

## Choose a task

Tasks are in the [UK Lunabotics 2027](https://linear.app/kjdotio/project/uk-lunabotics-2027-ce646930b227) project in Linear, in one list. When you're free, take the most important task that you can do. We don't plan work in sprints. For your first task, ask a lead which workstream to join, then ask the owner of that workstream for something small. [Start here](https://linear.app/kjdotio/document/start-here-workstreams-and-how-we-work-92932ab7323b) in Linear lists the workstreams and milestones.

Each issue says what the result is and how you know it's done. You decide how to reach the result. Write down what you chose and why, in the issue or in your pull request. Everything gets reviewed, so you can change your mind later.

Move an issue to In Progress when you start it, and to Done when its "done when" is met. Have only one issue in progress, with one branch and one pull request. Before you start another, finish the first one, open its pull request or move it back to Todo.

Anyone can add issues. Break your work into sub-issues as you plan it. If you find work that belongs to someone else, put it in Backlog with a "done when", and tell the owner.

## Catch up once a week

We meet for 15 minutes each week. Say what's blocking you and which task you're taking next, and book time on the shared hardware. [Rover safety](safety.md) applies to every hardware session.

## When you're busy

Coursework and exams come first, and nobody minds if you step back for them. Post a short note in Discord when your week fills up. If a task or pull request that's blocking other people hasn't changed for 5 to 7 days, a teammate can take it over, finish it and merge it.

## Before you merge

Run `./scripts/verify.sh` as [CONTRIBUTING.md](../CONTRIBUTING.md#run-the-checks) describes, and wait for the checks on GitHub to pass. Then spend two minutes showing a teammate what you changed, in your own words. You can use any coding agent, but [you're responsible for every line](../CONTRIBUTING.md#using-ai) you submit.

## Changes that affect other people

Each ROS 2 package and firmware target has one owner, so two people don't edit the same files at once. Before you change a package that someone else owns, agree it with them in Discord.

Other people's code depends on our topics, frames, QoS settings, Actions and Teensy serial bytes. If you change one, update [Software interfaces](interfaces.md) in the same pull request.

Every change follows the safety and competition rules in [REVIEW.md](../REVIEW.md) and [AGENTS.md](../AGENTS.md). Never weaken a watchdog or change the recorded protocol test data to make a test pass, use a magnetometer, set `KEEP_ALL` QoS on `/cmd_vel`, or command the real motors without a person at the E-stop and a fixed run time.
