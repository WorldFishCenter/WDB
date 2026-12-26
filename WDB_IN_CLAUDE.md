# Using WDB in Claude

You can ask the WorldFish Digital Brain (WDB) your questions in Claude, on the web, in the Claude
desktop app or on your phone. Claude looks up what WDB holds and answers with its sources: the
same knowledge base as the WDB web app, and the same rules about who sees what.

## Before you start (once)

You need a Claude account, on any plan (Free allows one custom connector, so WDB would be yours), and
a WDB account: WDB is by invitation, so ask a WDB admin. In the WDB web app, **Ask in Claude**, under
the question box (or **Use WDB in Claude** in the menu on a phone), has everything below, with a
button to copy the address and one to open Claude.

1. **Add WDB to Claude.** In Claude's settings, add a custom connector, name it WDB and paste this
   address:
   `https://wdb-mcp-lhktrrddha-ew.a.run.app/mcp`
   Then connect it and sign in with your WDB email and the code it sends you. This connects Claude on
   the web, the desktop app and your phone.
2. **Keep your chats private.** On a personal plan, turn off the privacy setting that lets Anthropic
   use your chats to improve Claude, and ask about sensitive private data only with WorldFish's
   approval.
3. **WDB's rules come with it.** The connector gives Claude the WDB skill, which makes Claude cite
   WDB the way WDB does, and keeps it up to date. On a Team or Enterprise plan the Owner turns
   this on once (**Skills over MCP**, in the organisation's connector settings); it is on by
   default from 21 January 2027. On the Free plan, or if Claude doesn't use it,
   [download the WDB skill](https://wdb-mcp-lhktrrddha-ew.a.run.app/wdb-brain.zip) and upload it
   in Claude's settings, where skills are added, with Claude's code execution turned on.

Claude's menus change from time to time, so these steps name what to do rather than where to click.
In December 2026 connectors and skills are both under **Settings → Plugins → Add**. When that no longer
matches, Anthropic's help has the current steps for
[custom connectors](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)
and [skills](https://support.claude.com/en/articles/12512180-using-skills-in-claude).

Later, on WorldFish's Claude Team, the Team owner adds WDB and its skill for everyone, and you only
click **Connect**.

## Asking

1. In a chat, switch **WDB** on among its connectors.
2. Ask in plain words, in any language. Say "in WDB" when you want only what WDB holds.
3. The first time Claude uses WDB it asks your permission. Its WDB tools only read, so
   **Allow always** is safe.

Things you can ask:

- **How things connect:** "In WDB, which projects work in Mozambique?"
- **What the documents say:** "What does WDB say about how Peskas estimates catch?"
- **Figures from the data:** "Using WDB's datasets, what is the average catch per trip by landing site?"
- **Your own work:** attach or paste your proposal or concept note and ask "What does WDB hold on
  this?": datasets on its places and species, people and partners, related projects, and what is
  missing. Then ask Claude to draft or improve a section with WDB's evidence.

## Reading the answer

- **Every WDB fact names its source**: the item's title, its date and a link. Click it to open the item
  in WDB.
- **"WDB doesn't hold this" is an honest answer**, not an error: WDB had nothing on that part.
- **"Inferred"** means WDB concluded a link rather than finding it stated: treat it as uncertain.
- **Paragraphs starting "Advice:"** are Claude's suggestions, not WDB facts.
- **Anything from outside WDB** (the web, your files, other connectors) is labelled as such.
- **A colleague's idea** is shown as an idea, never as evidence.

## Good to know

- **You see what you would see in WDB:** the organisation's items and your own private ones, never
  another person's private items.
- **Claude cannot change WDB.** To add or review items, use the WDB web app.
- **Figures come from one dataset at a time**, at most 50 rows per answer.
- **Searches are limited** to 60 every 10 minutes for each person, so a chat that loops cannot run up
  WDB's search bill. A normal chat stays well under it.
- **Privacy:** with that privacy setting off, or on WorldFish's Claude Team, chats are not used to
  train Claude. WDB checks your account on every request and keeps no copy of your chats.

## Something wrong?

If an answer looks wrong, cites nothing, or WDB stops responding, send a screenshot to a WDB admin.
