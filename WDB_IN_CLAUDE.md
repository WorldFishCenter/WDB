# Using WDB in Claude

You can ask the WorldFish Digital Brain (WDB) your questions in Claude, on the web, in the Claude
desktop app or on your phone. Claude looks up what WDB holds and answers with its sources: the
same knowledge base as the WDB web app, and the same rules about who sees what.

## Before you start (once)

1. **A seat on WorldFish's Claude Team.** Ask your Claude Team owner.
2. **A WDB account.** WDB is by invitation: ask a WDB admin.
3. **Connect WDB to Claude.** Open [claude.ai/customize/connectors](https://claude.ai/customize/connectors),
   find **WDB** and click **Connect**. Sign in with your WDB email and the code it sends you. This
   connects Claude on the web, the desktop app and your phone.
4. **Check the WDB skill is on.** Under **Customize → Skills**, **wdb-brain** should be switched on. It
   is what makes Claude cite WDB the way WDB does.

On a personal Claude plan instead of the Team: ask a WDB admin for the connector's address and add it
under **Customize → Connectors → Add custom connector**. Then, under **Settings → Privacy**, turn off
**Help improve Claude** before you ask about WorldFish's work.

## Asking

1. In a chat, click **+** → **Connectors** and switch **WDB** on.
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
- **Privacy:** on WorldFish's Claude Team, chats are not used to train Claude. WDB checks your account
  on every request and keeps no copy of your chats.

## Something wrong?

If an answer looks wrong, cites nothing, or WDB stops responding, send a screenshot to a WDB admin.
