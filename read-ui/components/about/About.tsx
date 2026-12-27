import type { ReactNode } from "react";
import a from "@/components/answer/answer.module.scss";
import { Icon } from "@/components/Icon";
import { Page, Section } from "@/components/page/Page";
import { VersionDetail } from "./VersionDetail";
import s from "./about.module.scss";

// Every fact here comes from docs/architecture.md, USER_GUIDE.md and the roadmap's recorded runs.
// The repository is public: no knowledge-base content and no scorecard question goes on this page.

const CONTENTS = [
  ["what", "What WDB is"],
  ["reading", "Reading an item"],
  ["answering", "How it answers"],
  ["consulting", "Your own draft"],
  ["privacy", "Who sees what"],
  ["review", "Review"],
  ["finding", "Library and Map"],
  ["quality", "Quality checks"],
  ["limits", "Limits"],
  ["terms", "Words on screen"],
  ["glossary", "Glossary"],
  ["contact", "Contact"],
] as const;

/** The evidence squares the answers use, so this page names each part as an answer shows it. */
const MARK = {
  doc: `${a.sq} ${a.sqDoc}`,
  data: `${a.sq} ${a.sqData}`,
  graph: `${a.sq} ${a.sqGraph}`,
  inferred: `${a.sq} ${a.sqInferred}`,
  missing: `${a.sq} ${a.sqMissing}`,
};
type Mark = keyof typeof MARK;

function Marked({ mark, children }: { mark?: Mark; children: ReactNode }) {
  return (
    <>
      {mark && <span className={MARK[mark]} aria-hidden />}
      {children}
    </>
  );
}

const ANSWER_PARTS: [Mark, string][] = [
  ["graph", "How it connects"],
  ["doc", "From the documents"],
  ["data", "Computed from the data"],
  ["missing", "Not in the knowledge base"],
];

const FLOW: { inn: [string, string]; does: [string, string]; see: [string, ReactNode] }[] = [
  {
    inn: ["Files, links, notes and ideas", "PDF, Word, Markdown, a one-table spreadsheet, a web page, a GitHub repository, or text written in the app."],
    does: ["Reads each item once", "A summary, searchable passages, the things it is about and the links it states, each with its quote."],
    see: ["The Library, the Map and item pages", "Every item you may see, how its things connect, and what WDB found in each."],
  },
  {
    inn: ["A question", "In plain words, in any language."],
    does: ["Asks three ways", "The links, the passages and the datasets. Each refuses on its own when it has nothing to cite."],
    see: [
      "An answer in parts",
      <ul className={s.parts} key="parts">
        {ANSWER_PARTS.map(([mark, label]) => (
          <li key={label}>
            <Marked mark={mark}>{label}</Marked>
          </li>
        ))}
      </ul>,
    ],
  },
  {
    inn: ["Your own draft", "A proposal, an idea or a paper, attached or pasted into a conversation."],
    does: ["Consults the knowledge base", "Up to three questions each turn, answered the same three ways."],
    see: ["A reply with sources and marked advice", "Your draft is never cited and never stored as knowledge."],
  },
];

const COLUMNS = ["What goes in", "What WDB does", "What you see"];

function FlowBox({ column, title, detail, tone }: { column: string; title: string; detail: ReactNode; tone: "in" | "does" | "see" }) {
  return (
    <div className={`${s.box} ${s[tone]}`}>
      <span className={s.boxColumn}>{column}</span>
      <strong className={s.boxTitle}>{title}</strong>
      {typeof detail === "string" ? <p className={s.boxDetail}>{detail}</p> : detail}
    </div>
  );
}

function Arrow() {
  return (
    <span className={s.arrow} aria-hidden>
      <Icon name="arrow" size={18} />
    </span>
  );
}

const READING_STEPS: [string, string][] = [
  ["Receive", "A file is kept exactly as uploaded and never changed; a link is fetched; a note or an idea is kept as written. Content WDB already holds is caught here, and you are shown the item that has it."],
  ["Read", "A document's text is read with its pages and sections. A table is checked to be one clean table, and each column's type and values are profiled."],
  ["Describe", "Claude writes the item's type, title, summary, authors, date and language and, for a dataset, what each column means and what one row records."],
  ["Passages", "The text is cut into passages, each starting with the item's title and summary so it makes sense alone, and made searchable by words and by meaning."],
  ["Things", "Claude lists what the item is about: people, organisations, places, projects, publications, datasets, species and topics, with standard codes where they exist and the sentence that names each."],
  ["Match", "Each thing is matched to one WDB already knows before a new one is made (below)."],
  ["Links", "The connections the item states between those things are kept, each with the quote that states it."],
];

const METHODS: { mark: Mark; name: string; plain: string; rows: [string, string][] }[] = [
  {
    mark: "graph",
    name: "How it connects",
    plain: "How projects, datasets, places and people link, read from the links WDB keeps.",
    rows: [
      ["How", "The links you may see are read into a small graph, and Claude reasons over it. Every link it cites is checked to exist, and shows the item and the quote that state it."],
      ["Inferred", "A link Claude concluded rather than read is marked Inferred: a lead to check, not a stated fact. A connection a person added is cited with their name, the date and their note."],
      ["Limits", "Only connections some item states. A link nobody wrote down is not there."],
    ],
  },
  {
    mark: "doc",
    name: "From the documents",
    plain: "A written answer from passages of the documents, notes and pages you may see.",
    rows: [
      ["How", "Passages are found by their words and their meaning, then ranked again for the question. Claude answers citing them, and a check confirms every quote is word for word in its passage."],
      ["Refuses when", "The best passages fall below a set score, or none is about the things the question names."],
      ["Limits", "The score below which it refuses was set on the scorecard's own questions, so it is tuned on a small set."],
    ],
  },
  {
    mark: "data",
    name: "Computed from the data",
    plain: "A figure calculated from a dataset, with the query and the rows behind it.",
    rows: [
      ["How", "The dataset and columns are picked from what each column means and what one row records. A query runs over the table, and the answer shows the query and its rows, with a chart when the rows suit one."],
      ["Counting", "It counts at the unit the question asks for, and says what one row of the dataset is and what the query assumed."],
      ["Refuses when", "The query finds nothing or cannot be written. A guessed number is never given."],
    ],
  },
];

const CONSULT_STEPS: [string, string][] = [
  ["Plan", "Claude reads your draft, the earlier turns and your message, and writes up to three questions to the knowledge base, or none when the turn needs nothing new, as when rephrasing."],
  ["Ask", "Each question is answered the three ways above, with the same refusals."],
  ["Compose", "Claude writes the reply citing only those answers. Every cited span must be found in its source."],
];

const STATES: [string, string][] = [
  ["Only you", "What you add, until you share it. Admins can see it too, labelled as yours."],
  ["Waiting for review", "You shared it, and an admin will look at it."],
  ["Returned to you", "An admin sent it back with a reason; fix it and share it again."],
  ["In the organisation", "Approved: everyone's answers can use it."],
];

const FINDING: [string, string][] = [
  ["Library", "Every item you may see, searched by words and narrowed by type, place, who added it and when."],
  ["Map", "Every thing in the items you may see and the links between them. Things linked more to each other than to the rest form a cluster; bridges link one cluster to another; thin clusters rest on one or two items. Choose a thing to inspect its links and quotes, open a radial Focus view, or trace the shortest path between any two things."],
  ["Overview", "How many items there are of each type, place and topic, when they were added, and where the knowledge base is thin."],
  ["Search", "One search over the items and things you may see and your own conversations, from the top bar or Cmd+K (Ctrl+K)."],
];

const SCORES: [string, string, string][] = [
  ["Answered correctly", "34 of 70", "59 of 72"],
  ["Must-refuse questions refused", "6 of 15", "15 of 15"],
  ["Trap claims made", "2 of 37", "0 of 38"],
  ["Errors", "2", "0"],
];

const LIMITS = [
  "It knows only what has been added. Not in the knowledge base means nobody has added it, not that it is untrue or never happened.",
  "Answers speak for the knowledge base, not the world: “all”, “only” and counts are what it records.",
  "A model reads every item, so a summary, a thing or a link can be wrong. Check the quote behind it; an admin can take a wrong one off.",
  "An inferred link is a lead, not a fact.",
  "Figures are computed only from datasets added as one clean table (CSV or Excel). A table inside a PDF is read as text, not computed.",
  "An idea is never used as evidence; you find ideas on their pages, in the Library, and quoted apart under an answer, marked not checked.",
  "A GitHub repository is read for what it is for (its description, README and short docs), never its code.",
  "The scorecard is small, and the score below which passage search refuses was set on its own questions. Consulting is not on it yet.",
  "Reading an item takes about a minute; a reply to a draft takes a minute or two.",
];

const TERMS: [Mark | null, string, string, string][] = [
  ["doc", "From the documents", "A written answer; each number opens the passage it quotes.", "Only passages that score high enough are used."],
  ["data", "Computed from the data", "A figure calculated from a dataset, with the query and rows.", "Counted at the unit one row records."],
  ["graph", "How it connects", "Links between things, each with the item that states it.", "Only links some item states."],
  ["inferred", "Inferred", "A link WDB concluded rather than read.", "A lead to check, not a stated fact."],
  [null, "Curated by", "A connection a person added, with their note and the date.", "Treated as stated, under their name."],
  ["missing", "Not in the knowledge base", "A part of the question nothing could ground.", "Not a “no”: nobody has added it."],
  [null, "WDB's advice", "WDB's own suggestion in a conversation about your draft.", "Not from the knowledge base, and never cited."],
  [null, "Only you", "An item that is private to you.", "Admins can see it, labelled."],
  [null, "Waiting for review", "An item you shared, before an admin approves it.", "Other readers' answers do not use it yet."],
  [null, "In the organisation", "An approved item.", "Everyone's answers can use it."],
  [null, "Could not be read", "Reading the item failed; its page says why.", "Try again, or add a fixed copy."],
];

const GLOSSARY: [string, string][] = [
  ["Admin", "A person who decides what joins the organisation, and can fix or remove what WDB found."],
  ["Citation", "Where a statement comes from: the item, the place in it, and the quote, link or query behind it."],
  ["Cluster", "On the Map, things linked more to each other than to the rest."],
  ["Conversation", "Your questions and WDB's answers and replies, private to you."],
  ["Draft", "Your own text brought into a conversation. It is read, never cited or stored as knowledge."],
  ["Grain", "What one row of a dataset records, said as a subject (“one catch of a trip”), never a shape."],
  ["Item", "Anything someone added: a file, a link, a note or an idea."],
  ["Link", "A connection between two things that an item states, kept with its quote."],
  ["Organisation", "The items admins approved, which every reader's answers can use."],
  ["Passage", "A searchable piece of an item's text, with its page or section."],
  ["Router", "The first step of an answer: it picks which ways to ask and finds the things the question names."],
  ["Scorecard", "Reviewed questions with known answers that every change to reading or answering is measured on."],
  ["Standard code", "A shared identifier: a country code, an FAO species code, a DOI, an ORCID or a ROR."],
  ["Thing", "What items are about, one per real-world entity, in eight categories."],
];

export function About() {
  return (
    <Page
      title="About the Digital Brain"
      lead="WDB answers only from WorldFish's own sources. Every part of an answer says where it came from, and what the knowledge base does not hold is said plainly, never filled in."
    >
      <div className={s.about}>
        <nav className={s.contents} aria-label="On this page">
          <span className={s.contentsLabel}>On this page</span>
          <ul>
            {CONTENTS.map(([id, label]) => (
              <li key={id}>
                <a href={`#${id}`}>{label}</a>
              </li>
            ))}
          </ul>
        </nav>

        <Section id="what" title="What WDB is">
          <div className={s.prose}>
            <p>
              WorldFish&apos;s shared knowledge brain. Staff add what they know (reports, papers, datasets, notes and
              ideas) without labelling or filing anything. WDB reads each item, finds what it is about and the
              connections it states, and joins it to everything else it holds. Anyone signed in can then ask a question
              in plain words and get an answer that cites its sources.
            </p>
            <p>
              The value is in the connections: a dataset from one project and a report from another about the same
              species in the same place meet in WDB, though nobody filed them together.
            </p>
          </div>
          <dl className={s.promise}>
            <div>
              <dt>Only WorldFish&apos;s sources</dt>
              <dd>Answers come from the items you may see, never from the open web or a model&apos;s general knowledge.</dd>
            </div>
            <div>
              <dt>Every part cited</dt>
              <dd>Each statement carries its source: the quote, the link, or the query and its rows.</dd>
            </div>
            <div>
              <dt>Gaps said plainly</dt>
              <dd>What it cannot answer is listed under Not in the knowledge base, never made up.</dd>
            </div>
          </dl>

          <figure className={s.flow} aria-label="How WDB works: what goes in, what WDB does, what you see">
            <div className={s.flowHeads} aria-hidden>
              <span>{COLUMNS[0]}</span>
              <span>{COLUMNS[1]}</span>
              <span>{COLUMNS[2]}</span>
            </div>
            {FLOW.map((row) => (
              <div className={s.flowRow} key={row.inn[0]}>
                <FlowBox tone="in" column={COLUMNS[0]} title={row.inn[0]} detail={row.inn[1]} />
                <Arrow />
                <FlowBox tone="does" column={COLUMNS[1]} title={row.does[0]} detail={row.does[1]} />
                <Arrow />
                <FlowBox tone="see" column={COLUMNS[2]} title={row.see[0]} detail={row.see[1]} />
              </div>
            ))}
          </figure>
          <p className={s.aside}>
            Reading and answering use Claude, Anthropic&apos;s model; search uses Voyage&apos;s models to find passages by
            meaning. The original files are kept as they were added, and everything WDB derives from them can be made
            again.
          </p>
        </Section>

        <Section id="reading" title="How an item is read" hint="No labels, folders or initiative to choose. Every item goes through the same steps; its page says where it is.">
          <Steps steps={READING_STEPS} />

          <h3 className={s.sub}>One thing per real-world entity</h3>
          <div className={s.prose}>
            <p>
              Tilapia, tilápia and <i>Oreochromis niloticus</i> are one thing, not three. A new mention is matched first
              on a standard code, then on a name WDB already knows for it, then against a few close candidates by
              meaning, and Claude decides whether it is the same thing or a new one. Every merge is logged, so an admin
              can undo a wrong one, and an admin merges two things found to be one.
            </p>
          </div>

          <h3 className={s.sub}>Links on meaning, never on format</h3>
          <div className={s.prose}>
            <p>
              Two items are linked only on what they are about: the same study, a shared variable, one feeding the
              other, the same site, species or subject. Never on sharing a file type, a layout or a table&apos;s shape:
              every spreadsheet in one layout would otherwise link to every other, and the links would mean nothing.
              This is checked in code after every reading, and what one row of a dataset records must name a subject,
              never a shape.
            </p>
          </div>
          <Note label="Limits.">
            A model does the reading, so a summary, a thing or a link can be wrong. That is why each link shows its
            quote, the owner can correct the title and summary, and an admin can take a wrong link off or undo a wrong
            match.
          </Note>
        </Section>

        <Section id="answering" title="The three ways it answers">
          <div className={s.prose}>
            <p>
              A question first goes to a router. Claude reads it, picks which ways to ask, and finds the things it names
              by name, other name or code, so a question in Portuguese or Swahili finds the same things. Each way
              answers only from what it can cite.
            </p>
          </div>
          {METHODS.map((m) => (
            <article className={s.method} key={m.name}>
              <h3 className={s.methodName}>
                <Marked mark={m.mark}>{m.name}</Marked>
              </h3>
              <p className={s.methodPlain}>{m.plain}</p>
              <Rows rows={m.rows} />
            </article>
          ))}

          <h3 className={s.sub}>When it says it cannot</h3>
          <div className={s.prose}>
            <p>
              Each way decides for itself, and none fills another&apos;s gap. A part no way can ground is listed under{" "}
              <Marked mark="missing">Not in the knowledge base</Marked>. WDB tells three outcomes apart: an answer with
              its sources; a checked “no”, when it looked at the links and found no connection; and a refusal, when the
              knowledge base does not cover the question.
            </p>
          </div>
        </Section>

        <Section id="consulting" title="Consulting your own draft">
          <div className={s.prose}>
            <p>
              Bring a draft proposal, an idea or a paper into a conversation. WDB first says what the knowledge base
              already holds on it: work done before and what happened, datasets about its places and species, people and
              partners linked to what it names, and what it names that the knowledge base lacks. Then you talk it
              through: ask, ask for advice, or ask it to draft a paragraph. Each turn:
            </p>
          </div>
          <Steps steps={CONSULT_STEPS} />
          <Rows
            rows={[
              ["Your draft", "Used only in its conversation. It is never made an item, searched, linked or cited. To add it to the knowledge base, add it on the Add page."],
              ["WDB's advice", "WDB's own suggestions open with “WDB's advice:” and are set apart. A statement about WorldFish's work never appears as advice: without a source it is left out."],
              ["Limits", "A reply takes a minute or two, and each turn asks at most three questions. The scorecard does not cover consulting yet."],
            ]}
          />
        </Section>

        <Section id="privacy" title="Who sees what">
          <div className={s.prose}>
            <p>
              Every search, answer, list and the Map read through one filter: you see the organisation&apos;s items and
              your own. Another person&apos;s private item never reaches your answers, and tests check this for every way
              of answering. What you add is private until you share it:
            </p>
          </div>
          <Rows rows={STATES} />
          <Note label="Your conversations are yours.">
            Only you can see them, your questions included; the app gives
            admins no way into them. The one exception is an answer you rate: an admin sees that answer, your message and
            your reason, and nothing else. Anyone with access to the database itself could still read them. Deleting a
            conversation deletes it for good.
          </Note>
        </Section>

        <Section id="review" title="Review">
          <div className={s.prose}>
            <p>
              A few admins decide what joins the organisation. An admin opens a shared item and checks its summary, its
              connections and, for a dataset, what one row records. They take off what is wrong (it can be put back) or
              undo a wrong match, then approve the item or return it with a reason its owner sees.
            </p>
            <p>
              Whoever may edit an item can add a connection it does not state in words, with a note saying why; it is
              cited with their name and the date. Every change of an item&apos;s state is kept in its history: when, who
              and why. A deleted item leaves answers, search, the Map and every list at once; an admin can restore it or
              erase it for good.
            </p>
          </div>
        </Section>

        <Section id="finding" title="Library, Map and Search">
          <Rows rows={FINDING} />
        </Section>

        <Section
          id="quality"
          title="Quality checks"
          hint="Only totals are published here; the questions stay out of the public code."
        >
          <div className={s.prose}>
            <p>
              A change to how WDB reads or answers is merged only when a scorecard says it is no worse than the last
              recorded run. The scorecard is 72 reviewed questions with known answers, in six groups: connections,
              passages, numbers, blended, questions it must refuse, and questions not in English. Claude judges each
              answer against the reviewed one: the expected outcome, every expected fact, and no trap claim the sources
              do not support.
            </p>
          </div>
          <div className={s.tableWrap}>
            <table className={s.scores}>
              <caption className="wf-sr-only">Scorecard totals, first run and latest accepted run</caption>
              <thead>
                <tr>
                  <th scope="col">Measure</th>
                  <th scope="col">First run, 15 Dec 2026</th>
                  <th scope="col">Latest accepted, 18 Dec 2026</th>
                </tr>
              </thead>
              <tbody>
                {SCORES.map(([measure, first, latest]) => (
                  <tr key={measure}>
                    <th scope="row">{measure}</th>
                    <td>{first}</td>
                    <td>{latest}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className={s.aside}>
            The first run was on the prototype, before the rebuild; two of its questions crashed and count only as errors.
            The tests run on every change, offline, on recorded answers. A full reprocess, needed only when the rules
            change, is blocked if any reader would see two things with the same standard code or a link resting on a
            file&apos;s format.
          </p>
        </Section>

        <Section id="limits" title="Limits">
          <ul className={s.limits}>
            {LIMITS.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </Section>

        <Section id="terms" title="Words on screen" hint="What each label in an answer or on an item means, and what to keep in mind.">
          <div className={s.tableWrap}>
            <table className={s.terms}>
              <thead>
                <tr>
                  <th scope="col">On screen</th>
                  <th scope="col">What it means</th>
                  <th scope="col">Keep in mind</th>
                </tr>
              </thead>
              <tbody>
                {TERMS.map(([mark, term, means, mind]) => (
                  <tr key={term}>
                    <th scope="row">
                      <Marked mark={mark ?? undefined}>{term}</Marked>
                    </th>
                    <td>{means}</td>
                    <td>{mind}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>

        <Section id="glossary" title="Glossary">
          <dl className={s.glossary}>
            {GLOSSARY.map(([term, def]) => (
              <div key={term}>
                <dt>{term}</dt>
                <dd>{def}</dd>
              </div>
            ))}
          </dl>
        </Section>

        <Section id="contact" title="Contact">
          <dl className={s.contact}>
            <div>
              <dt>Access, or something wrong</dt>
              <dd>
                Ask an admin. Say which page you were on, what you did and the exact message, with a screenshot.
              </dd>
            </div>
            <div>
              <dt>An answer that missed</dt>
              <dd>
                Rate it with the thumbs under it and add a reason. An admin sees that one answer, never the rest of your
                conversation.
              </dd>
            </div>
            <div>
              <dt>How it is built</dt>
              <dd>
                Version <VersionDetail />. The code and its design are public.{" "}
                <a className={s.external} href="https://github.com/WorldFishCenter/WDB" target="_blank" rel="noreferrer">
                  WorldFishCenter/WDB on GitHub <Icon name="external" size={13} />
                </a>
              </dd>
            </div>
          </dl>
        </Section>
      </div>
    </Page>
  );
}

function Steps({ steps }: { steps: [string, string][] }) {
  return (
    <ol className={s.steps}>
      {steps.map(([name, text]) => (
        <li key={name}>
          <strong>{name}.</strong> {text}
        </li>
      ))}
    </ol>
  );
}

/** A term and what it says, on hairlines: a method's how and limits, a state, a page. */
function Rows({ rows }: { rows: [string, string][] }) {
  return (
    <dl className={s.rows}>
      {rows.map(([term, text]) => (
        <div key={term}>
          <dt>{term}</dt>
          <dd>{text}</dd>
        </div>
      ))}
    </dl>
  );
}

function Note({ label, children }: { label: string; children: ReactNode }) {
  return (
    <p className={s.note}>
      <strong>{label}</strong> {children}
    </p>
  );
}
