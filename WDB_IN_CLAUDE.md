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

WDB's skills come with the connector and stay up to date. They tell Claude how to cite WDB and how
to help with your drafts and proposals.

- **Free plan:** download the two WDB skills,
  [for questions](https://wdb-mcp-lhktrrddha-ew.a.run.app/wdb-brain.zip) and
  [for ideas and proposals](https://wdb-mcp-lhktrrddha-ew.a.run.app/wdb-proposal.zip). Upload each
  in Claude's settings, where skills are added, and turn on Claude's code execution.
- **Team or Enterprise plan:** the Owner turns on **Skills over MCP** once, in the organisation's
  connector settings. It is on by default from 21 January 2027.

Claude's menus change from time to time, so these steps name what to do rather than where to click.
In December 2026 connectors and skills are both under **Settings → Plugins → Add**. When that no longer
matches, Anthropic's help has the current steps for
[custom connectors](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)
and [skills](https://support.claude.com/en/articles/12512180-using-skills-in-claude).

Later, on WorldFish's Claude Team, the Team owner adds WDB and its skills for everyone, and you only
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
- **A call for proposals:** paste or attach what the funder published, or give its link, and ask for
  help writing the proposal. Claude:
  - sums up what the call asks for and how it scores;
  - shows where WorldFish's work in WDB fits, including what that funder paid for before and projects
    that could be combined;
  - mentions useful sources outside WDB, labelled as such;
  - suggests a few angles.

  Once you choose one, it builds the proposal with you section by section, in the call's own
  structure, and marks every choice that is yours to confirm. To check a draft, paste it with the
  call and ask Claude to review it as the funder's reviewers would.

  A proposal takes weeks, so make a Claude project for it, with the call and your latest draft in
  its files: each chat then starts from them. Once the proposal is sent, add it to WDB, and later
  the funder's answer and the reviewers' comments. The next proposal starts from them.
- **Your own work:** describe your idea in the chat, or attach or paste your concept note or
  proposal, and ask "What does WDB hold on this?": Claude goes through it section by section with the earlier work, datasets, partners and
  related projects WDB holds, and what is missing. It also points out, with WDB's evidence, where the
  plan is weak: earlier work that found otherwise, work already done, an objective with no method or
  data. Then ask it to draft or improve a section, such as
  previous work, with WDB's evidence; where WDB holds nothing, it leaves a marked gap for you.

## Reading the answer

- **Every WDB fact names its source**: the item's title, its date and a link. Click it to open the item
  in WDB.
- **"WDB doesn't hold this" is an honest answer**, not an error: WDB had nothing on that part.
- **"Inferred"** means WDB concluded a link rather than finding it stated: treat it as uncertain.
- **Paragraphs starting "Advice:"** are Claude's suggestions, not WDB facts.
- **Anything from outside WDB** (the web, your files, other connectors) is labelled as such.
- **An idea or proposal**, yours or a colleague's, is shown as an idea, never as evidence.
- **"Proposals say (not checked)"** is what past proposals and ideas in WDB plan or claim, each with
  its title, authors, date and link: worth building on, but nobody has checked it. Claude can also
  open a past proposal's full text to reuse it.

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
