# Using the WorldFish Digital Brain

![Version](https://img.shields.io/badge/version-1.2.0-blue) · [CHANGELOG](CHANGELOG.md)

The Digital Brain (WDB) is a web app. You sign in with your email (you need an invitation: ask an
admin), then **ask** questions and talk through your own work in one conversation window, browse
every item in the **library**, see the knowledge base on a **map**, **add** what you know, and, if
you are an admin, **review** what others share. **Search** from any page. The **`?`** button in the
top bar opens a short **Quickstart** overview anytime (new users also see a small checklist in the
sidebar that hides once finished), and **About** explains how WDB reads items and answers, who sees
what, how it is checked and its limits. Nothing needs installing.

## Your Claude API key

WDB uses Claude to answer and to read what people add, and it does so with **your own Claude API
key**: before you ask or add anything, add yours once. Until you do, Ask, Add and the Quickstart
say so, with an **Add your key** button; you can also open your account menu (your picture, top
right) and choose **Claude API key**.

1. In the [Claude Console](https://platform.claude.com/keys/api-keys), open **API keys** and create a
   key linked to you, for one workspace ([Anthropic's steps](https://platform.claude.com/docs/en/get-api-key)).
2. Make sure that workspace's organisation has credit: Anthropic bills it for every question you ask
   and every item you add.
3. Paste the key in WDB and press **Save key**.

WDB checks the key with Anthropic, keeps it encrypted, and never shows it again, here or anywhere: the
dialog shows only its last four characters. **Replace** it with another key, or **Remove key**, at
any time. What you ask runs on your key; an item you add is read on yours, including when it is read
again later (a new version, or a link that changed). If Claude refuses your key (a wrong key, or no
credit left), WDB says so instead of answering; fix it in the Console, then try again.

Asking WDB from Claude itself ([WDB in Claude](WDB_IN_CLAUDE.md)) needs no API key: it runs on your
Claude plan.

## Ask

**Ask** opens a new conversation. Type a question in plain words, in any language, and press Enter
(Shift+Enter adds a line). While WDB is answering, press **Stop** (in the composer or beside the
progress message) to cancel the request and put your message—and any attached draft—straight back
in the box so you can edit or resend it. Your conversations are listed on the left, newest first;
open one to go on with it, or **New conversation** to start again. On a smaller screen the list
opens from **Conversations** above the thread, and the main menu opens from **`☰`** on the right
of the top bar. **Search your conversations**, above the list, keeps those whose name or messages
hold every word you type. Above a conversation, **Rename** gives it a name of your own and **Pin**
keeps it at the top of the list, under **Pinned**.

The first answer to a question opens with one line saying what it is based on, then up to four parts,
each headed by where it comes from:

- **From the documents** — a written answer; each numbered reference opens the passage it quotes.
- **Computed from the data** — a figure calculated from a dataset, with the query and the rows behind it.
  When the rows suit a chart it is drawn under them: a bar chart for one value per place, species or
  other group (largest first; past ten, the rest are in the table), a line for one value over months
  or years. Its caption says the main values in words, and the query and every row sit under it.
  Point at the line, or tab to it and use the arrow keys, to read each month's value.
- **How it connects** — how projects, datasets, places and people link, each with the item that says so.
  Links marked **Inferred** are leads, not stated facts. "See them as a graph" draws them.
- **Not in the knowledge base** — anything the brain cannot answer is listed, never made up.

Under it, apart, **Proposals say (not checked)** quotes what ideas and proposals you may see say on
the question, each with its title, authors and date. Nobody has checked it, and nothing in the answer
rests on it. When the knowledge base does not cover the question, it can still show, and then says
so first: WDB has no checked answer, and these are plans or claims from past proposals.

Answers use only what you may see: the organisation's items and your own. Each source says **as
of** when its content is from, so you can tell how current the evidence is.

Ask a follow-up in the same conversation ("and in Tanzania?", "who led it?"): WDB reads the earlier
turns, so "it" and "that project" mean what you meant.

Under every answer and reply:

- **Copy** copies it as plain text, each statement with its source number and the numbered sources
  at the end, ready to paste into your document. **Markdown** and **Word** download it as a file,
  with the same numbered sources. WDB's advice stays marked as advice; a draft you brought is never
  listed as a source, and what proposals say comes after the answer, quoted, never as a source.
- The **thumb up** and **thumb down** say whether it helped. Add a reason if you like, then
  **Send feedback**. An admin then sees that one answer: your message, WDB's answer and your reason,
  never the rest of the conversation or who you are. The form says so before you send. **Withdraw**
  takes the feedback back.

**Ask in Claude**, under the question box, shows how to ask WDB from your own Claude instead, on the
web, the desktop app or your phone: the same knowledge base and the same rules on who sees what,
every fact cited with a link back to its item here. See [Using WDB in Claude](WDB_IN_CLAUDE.md).

## Search everywhere

The **Search** box in the top bar, or **Cmd+K** (Mac) / **Ctrl+K** (Windows, Linux) on any page,
opens one search over the items and things you may see and your own conversations. Type a few
words: items whose title, summary or things hold them all, things (projects, places, species,
people…) by name, and conversations by their title or what you wrote. Move with **↑** and **↓**,
press **Enter** to open: an item opens its page, a thing opens on the **Map**, a conversation
opens in **Ask**. **See all … items in the Library** lists every item that matches. **Esc** closes
it. Nobody else's private items or conversations ever appear.

## Light or dark

The sun or moon button in the top bar, beside your account (or at the bottom of the **`☰`** menu on
smaller screens), sets the look: **Light**, **Dark**, or **Match this device** (**Auto**), which
follows your computer's or phone's setting. It is remembered in this browser.

## Library

**Library** lists every item you may see: the organisation's and your own (your private ones are
marked, such as **Only you**). Each shows its summary, the places it is about, who added it, when,
and how many things it names; its icon downloads the original file, or opens a link's source.
**Search** finds items whose title, summary or the things they name
hold all your words; capitals and accents do not matter. Narrow the list by **Type**, **Place**,
**Added by** and **Added** (in the last 7 or 30 days, or before), and sort it by **Newest**,
**Oldest** or **Most connected** (naming the most things). Long lists come 25 at a time, with
**Previous** and **Next**.

## Map

**Map** shows how the knowledge base is structured: every thing WDB found in the items you may see
(people, organisations, places, projects, publications, datasets, species, topics) and the links
between them. Each dot's colour is its category, named in the panel beside it; a bigger dot is
mentioned in more items. Things linked more to each other than to the rest form a **cluster**,
framed by a translucent card named by its main topic (click a frame's title to highlight that
cluster). Unlinked things are listed in the panel under **Not linked** and can be shown on the
canvas with **Show unlinked**; **Hide cross-cluster links** / **Show cross-cluster links** toggles
links spanning between clusters.

Hover any dot or line for a quick preview card, or click any line to read the exact quote and open
the source item. The panel lists the clusters, the **bridges** (things that link one cluster to
another), the **thin clusters** (resting on two items or fewer) and the things not linked. Use
**Clear all**, **Select all**, or individual category checkboxes to filter the map; type in **Find
a thing** to jump straight to one; or choose **Find how two things connect** to highlight the
shortest recorded path between any two things and read each step with its quote.

Choose a thing, on the map or in a list, to highlight its connections (**Direct** or **Up to 2
steps**) and read its links with their quotes and the items that mention it. Use **Focus view** to
arrange just that thing and its neighbourhood in clean concentric rings with relation labels on the
lines (**Full map** returns to the whole map), or **Find connection** to trace a path from it to
another thing. **List** shows the same things as tables, cluster by cluster, for reading or with a
screen reader.

## Overview

**Overview** counts what the knowledge base holds, from the items you may see (the organisation's
and your own): how many items of each **type**, how many name each **country or place** and each
**topic**, and **when they were added** (by week, or by month or year over a longer span). Each
chart says its largest value in words above it; **Show as a table** lists every value. **Type** and
**Added** above the charts narrow every count at once. Choose a bar to open what it counts: a type
or a place opens the **Library** with that filter (and yours) already set, so it lists exactly that
many items; a topic opens on the **Map**.

**Where it is thin** lists, folded until you open them, the topics and places that rest on one or
two items, the Map's clusters that do, and the things linked to no other thing: where more would
help. The last two come from the Map, across everything you may see. Counting costs nothing: no
model is asked.

## Add

On the **Add** page, add any of:

| What | How |
|---|---|
| Files | Choose them or drop them: PDF, Word (`.docx`), Markdown, or **one table** (`.csv`, `.xlsx`) each |
| Web links | Paste them, one per line: the address of a public web page, or of a PDF, Word file or table on the web. For a GitHub repository (`github.com/owner/repo`) WDB reads what it is for: its description, README and short docs, never its code |
| A note | Write it: what you know about something |
| An idea | Write it: something to explore, a proposal, a question |

What you add is **private to you** unless you tick **Share with the organisation**. Either way you
can ask questions about it straight away, once it has been read. **Your items**, below, lists
everything you added, in every state, with the Library's search and sort.

**Up to 20 files or links at a time.** Each is added on its own, so one that fails never holds up
the rest. The list under them says how each went: **Added**, **Already in WDB** (you, or the
organisation, already have the same content: it opens that item), or **Not added** with the reason
and a **Retry**. **Share with the organisation** counts for everything added in one go. Links over
the limit stay in the box for next time.

**A table must be one clean table:** one row of column headings at the very top, then only data
rows; no merged cells, no title rows above the headings, no second table further down. Either one
row per thing with one column per measurement, or one column naming the measurement and one
holding its value. If it is not, WDB says what to fix and you can add it again.

## What happens to an item

WDB reads each item: it writes a short summary, works out what the item is about, and finds the
connections it states, each with the sentence that states it. Open an item (from **Add**, or from
an answer's reference) to see all this: things named by one sentence share a row, each name opens
that thing on the Map, and **See on Map** highlights every thing the item mentions together. Its
state is shown in words:

| State | Means |
|---|---|
| Being read | WDB is reading it; this takes about a minute, and the page updates by itself |
| Only you | ready, and private to you; you can share it from its page |
| Waiting for review | you shared it; an admin will look at it |
| Returned to you | an admin sent it back with a reason; fix it and share again |
| In the organisation | approved: everyone's answers can use it |
| Could not be read | the item page says why; **Try again** reads it again (when WDB's AI service was down, or once your [Claude API key](#your-claude-api-key) works), or add a fixed copy |

On your own item you can correct its title and summary.

**Delete** your own item, in any state, from its page or from **Your items** on the Add page. WDB
asks first, naming the item. A deleted item leaves answers, search, the Map and every list at once,
and you can no longer open it. Only an admin can bring it back: ask one if you deleted it by mistake.

Each item has a **type** saying what it is: scientific paper, report, proposal, presentation,
protocol or manual, dataset, code repository, application or website, project, note, idea, or
other. WDB
picks it when it reads the item (a link to a GitHub repository is a code repository); nobody is
asked when adding. If it is wrong, pick another in one click at the top of the item's page or in
**Your items** on the Add page, while you can edit the item. An admin can change it at review and
after.

**Add a connection** the item does not state in words: pick two things WDB knows, say how they
relate ("works in", "funds") and why. It is shown and cited with your name and the date, and
answers treat it as stated. You can edit or remove it while you can edit the item; once the item
is in the organisation, an admin can. A connection is about what things are, never a file's shape
or format. **Part of**, offered in the relation box, joins a project to the project it belongs to
(a country deployment to its platform, a pipeline to its deployment): a question about the whole
then reads what is known about the part.

**As of**, at the top of an item's page, says when its content is from: the source's own date when
WDB knows it (a repository's last change, a web page's last update, or the date the item states),
else the day WDB read it. Answers show it beside each source.

**Download original** on an item's page saves the file as it was added, under its own name (the
current version, if there are several). For a link it is **Open the source**; a note or idea has no
file. You can download what you may see, with one exception: an item its owner never shared stays
theirs alone, even for admins. The download link works for a few minutes, so open it from the page.

**Versions.** A file you upload is a snapshot. When there is a newer one, such as next month's
dataset, press **Upload a new version** on your item's page and choose the file (an admin can too,
once it is shared). WDB reads the new file and it becomes the item: answers use only it, and
connections people added stay. The item keeps its place: an approved item stays in the organisation
with no new review, and admins see that you uploaded it. The **Versions** section lists the earlier ones. A link or GitHub
repository is checked every week instead: WDB asks whether it changed and reads it again only if it
did, as a new version of the same item. **Versions** says when it was last checked and what WDB found.

A dataset's page says **what one row records**, such as "one catch item of a trip". WDB drafts the
line; **Confirm** it or **Edit** it while you can edit the item. Answers with numbers count at that
unit and say it. Write a subject, never the table's shape: "one row per record" or "long format"
is refused.

### Bring your own work

In any conversation, bring your own text: a draft proposal, an idea, a paper. **Attach a draft**
(PDF, Word, Markdown or text), drop the file on the conversation, or paste it: a long paste becomes
the draft, with **Put it in the message instead** if you meant it as a message. You can also just
write your idea or proposal in the box, at any length: WDB reads whether a message is a question or
your own work, and if it is your work it becomes the conversation's draft. The line above the reply
says how WDB read it. On an idea's page,
**Consult about this** opens a new conversation with the idea brought in. Add a message, or just
press **Send**: WDB first reads what kind of draft it is and says so in a line above its reply,
such as "Read as a proposal: 6 sections checked". It looks for what the draft is about, by meaning
as well as by the names it uses, and works it as that kind of draft:

- **An idea:** what you could build on (work done before and what happened), the data that exists,
  the people and partners who worked on it, other initiatives it connects to, what the knowledge
  base does not have, and what WDB suggests adding.
- **A proposal:** section by section, what the knowledge base adds to each one, then what WDB
  suggests for it, and which sections it has nothing for.
- **A paper:** the earlier work it should cite or compare with, and the data behind it.

Then talk it through: ask questions, ask for advice, or ask it to draft text such as a "previous
work" paragraph or a whole section ("draft the Methods section"). In a drafted section, what comes
from your own draft is marked as WDB's advice; only what comes from the knowledge base carries a
source. A conversation holds one draft; start a new one for another.

Read a reply like this:

- **Text with a numbered source** comes from the knowledge base. Each number opens its source
  beside the reply: the item, and the quote, link or query behind the statement. A statement
  resting on many sources carries one range, such as 3–42.
- **WDB's advice:** opens WDB's own advice, set smaller and in grey. It is not from the knowledge base, and WDB never puts a fact
  about WorldFish's work there.
- **Proposals say (not checked)** quotes what ideas and proposals say on the questions WDB asked,
  with title, authors and date. Nothing in the reply rests on it.
- **Ideas and proposals on the same things** lists every idea and proposal you may see about what
  your draft is about, yours marked "added by you", with who had them (a proposal's authors). The
  closest come first: sharing something few items mention counts more than sharing something most
  do. Ten show at a time with how many there are; **Show more** shows the next ten. They are ideas,
  not sources: nothing in the reply rests on them.
- **Not in the knowledge base** lists what it could not find, rather than making it up.
- **What WDB asked the knowledge base** shows the questions it asked for this reply.

**Copy** copies the reply as plain text with its numbered sources, ready to paste into your
document (or download it as **Markdown** or **Word**). Your draft is used only in the conversation,
shown above it, and is never added to the knowledge base or cited (add it on the **Add** page if you
want it there).

**Only you can see your conversations**, your questions included. The one exception is an answer you
rate: an admin sees that answer, your message and your reason, and nothing else. Conversations are
kept until you delete them (**Delete** above the conversation). A reply takes a minute or two; you
can open another conversation meanwhile.

## Review (admins)

The **Review** page lists items waiting to join the organisation, oldest first, with a count on
each tab: **To review** and **Deleted**. Each item shows its name, the start of WDB's summary, who
shared it and when; narrow the list by **Type**, **Shared by** or **Shared** (when). Open an item to
check the summary, the connections and, for a dataset, what one row records; take off any that is
wrong (**Not about this**, **Not right**; **Undo** puts it back), undo a wrong match (two different things taken for one), then **approve** it or
**return** it with a reason the owner will see. A wrong match found later is undone from the item's
page too, once it is the organisation's. To approve several at once, tick them (or **Select
all**) and press **Approve**: each is approved on its own and kept in its history; one that cannot
be approved stays ticked, with the reason.

**Deleted** lists the items people deleted, with who deleted them and when. An admin can delete any
item from its page too. On a deleted item's page, **Restore** puts it back in the state it was
deleted from (an approved item returns to the organisation). **Erase for good** removes it with its
file, its passages and connections, and the things no other item mentions; things other items
mention stay. WDB asks twice, the second time saying it cannot be undone.

**Admin tools**, at the bottom of the page, lists the items stuck being read (still being read an
hour after their last change, as when WDB's AI service was down); **Read again** puts them back on
the queue. **Weekly link check** lists the links and GitHub repositories whose last check found a
change (WDB read the new version) or could not reach them (the item keeps the version it has).
**New versions uploaded** lists the files people replaced in the last 30 days, by whom and when:
a new version needs no review, so open one to check it.

## Feedback (admins)

The **Feedback** page lists the answers readers rated, newest first: **Not helpful**, **Helpful**,
and **For the scorecard**. Each shows the rating, the reader's reason and message, and **WDB's
answer** (open it to read). It never shows the rest of the conversation or who rated it. Tick **Add
to the scorecard** on an answer worth testing WDB against; it is a flag only. Write the question
into the scorecard in the knowledge base yourself: scorecard questions never go in the code.

## Duplicates (admins)

The **Duplicates** page lists what may be the same, and merges nothing by itself. It takes up to
half a minute to look, and opens on the tab with pairs waiting. The number beside **Duplicates** in
the **Admin** menu counts those pairs. **Things** pairs two things that share a name (case, accents and punctuation
aside) or mean nearly the same, with how alike they are; only things the same people can read are
paired. One name filed under two kinds (a project and a dataset, say) is paired too. Press
**Keep this one** on the one to keep: it keeps its kind, the other's names, codes and connections
move to it and the other goes. **Merged** lists those merges; **Undo** puts the other thing back as it was.
**Items** pairs items that share most of their wording or summary, such as two versions of a report
or the PDF and Word file of one text; items are never merged, so open the copy and delete it.

## About

**About**, last in the top bar, explains in plain words how WDB works: what it promises, how an
item is read, the three ways it answers and when it refuses, consulting your own draft, who sees
what, review, the Library and Map, its quality checks and its limits, then the words on screen, a
glossary and whom to contact. **On this page** jumps to each part.

## Something wrong?

Tell an admin which page you were on, what you did, and the exact message, with a screenshot.
