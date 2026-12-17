# Using the WorldFish Digital Brain

![Version](https://img.shields.io/badge/version-0.0.5-blue) · [CHANGELOG](CHANGELOG.md)

The Digital Brain (WDB) is a web app. You sign in with your email (you need an invitation: ask an
admin), then **ask** questions, **consult** it about your own work, **add** what you know, and, if
you are an admin, **review** what others share. Nothing needs installing.

## Ask

Type a question on the **Ask** page, in plain words, in any language. The answer can have up to
four parts, each in its own colour:

- **From documents** — a written answer; each numbered reference opens the passage it quotes.
- **Computed from data** — a figure calculated from a dataset, with the query and the rows behind it.
- **Connections** — how projects, datasets, places and people link, each with the item that says so.
  Links marked **Inferred** are leads, not stated facts. "See them as a graph" draws them.
- **Not found** — anything the brain cannot answer is listed, never made up.

Answers use only what you may see: the organisation's items and your own.

## Add

On the **Add** page, add any of:

| What | How |
|---|---|
| A file | Choose it or drop it: PDF, Word (`.docx`), Markdown, or **one table** (`.csv`, `.xlsx`) |
| A web link | Paste the address of a public web page, or of a PDF, Word file or table on the web |
| A note | Write it: what you know about something |
| An idea | Write it: something to explore, a proposal, a question |

What you add is **private to you** unless you tick **Share with the organisation**. Either way you
can ask questions about it straight away, once it has been read.

**A table must be one clean table:** one row of column headings at the very top, then only data
rows; no merged cells, no title rows above the headings, no second table further down. Either one
row per thing with one column per measurement, or one column naming the measurement and one
holding its value. If it is not, WDB says what to fix and you can add it again.

## What happens to an item

WDB reads each item: it writes a short summary, works out what the item is about, and finds the
connections it states, each with the sentence that states it. Open an item (from **Add**, or from
an answer's reference) to see all this. Its state is shown in words:

| State | Means |
|---|---|
| Being read | WDB is reading it; this takes a minute or two |
| Only you | ready, and private to you; you can share it from its page |
| Waiting for review | you shared it; an admin will look at it |
| Returned to you | an admin sent it back with a reason; fix it and share again |
| In the organisation | approved: everyone's answers can use it |
| Could not be read | the item page says why; add a fixed copy |

On your own item you can correct its title, summary and kind.

## Consult

On the **Consult** page, bring your own text: a draft proposal, an idea, a paper. Paste it or choose
a file (PDF, Word, Markdown or text). On an idea's page, **Consult about this** does the same with
the idea. WDB first tells you what the knowledge base already holds on it: work done before and what
happened, datasets about its places and species, people and partners linked to what it names, and
what the knowledge base does not have. Then talk it through: ask questions, ask for advice, or ask
it to draft text such as a "previous work" paragraph.

Read a reply like this:

- **Serif text with a numbered source** comes from the knowledge base. Each number opens its source
  beside the reply: the item, and the quote, link or query behind the statement.
- **Grey text** is WDB's own advice. It is not from the knowledge base, and WDB never puts a fact
  about WorldFish's work there.
- **Not in the knowledge base** lists what it could not find, rather than making it up.
- **What WDB asked the knowledge base** shows the questions it asked for this reply.

**Copy with references** copies the reply as plain text with its numbered references, ready to paste
into your document. Your text is used only in the conversation and is not added to the knowledge
base (add it on the **Add** page if you want it there). **Only you can see your conversations, not
even WDB's admins.** They are kept until you delete them. A reply takes a minute or two.

## Review (admins)

The **Review** page lists items waiting to join the organisation, oldest first. On each, check the
summary and the connections; remove any connection that is wrong, undo a wrong match (two different
things taken for one), then **approve** it or **return** it with a reason the owner will see.

## Something wrong?

Tell an admin which page you were on, what you did, and the exact message, with a screenshot.
