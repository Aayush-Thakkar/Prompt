from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, ListFlowable, ListItem, PageBreak
)

OUT = r"D:\command\final project\LARC_Build_It_Yourself.pdf"

S = getSampleStyleSheet()
NAVY = colors.HexColor("#16213e")
BLUE = colors.HexColor("#0f3460")
GREY = colors.HexColor("#555555")

title_s = ParagraphStyle("T", parent=S["Title"], fontName="Helvetica-Bold",
                         fontSize=20, leading=24, spaceAfter=4, textColor=NAVY)
sub_s = ParagraphStyle("Sub", parent=S["Normal"], fontName="Helvetica-Oblique",
                       fontSize=11, leading=15, spaceAfter=16, textColor=GREY,
                       alignment=TA_CENTER)
h1_s = ParagraphStyle("H1", parent=S["Heading1"], fontName="Helvetica-Bold",
                      fontSize=15, leading=19, spaceBefore=20, spaceAfter=8, textColor=NAVY)
h2_s = ParagraphStyle("H2", parent=S["Heading2"], fontName="Helvetica-Bold",
                      fontSize=12, leading=15, spaceBefore=12, spaceAfter=5, textColor=BLUE)
h3_s = ParagraphStyle("H3", parent=S["Heading2"], fontName="Helvetica-BoldOblique",
                      fontSize=10.5, leading=14, spaceBefore=9, spaceAfter=4, textColor=BLUE)
body_s = ParagraphStyle("B", parent=S["Normal"], fontName="Times-Roman",
                        fontSize=10.5, leading=15.5, spaceAfter=7)
lbody_s = ParagraphStyle("LB", parent=S["Normal"], fontName="Times-Roman",
                         fontSize=10.5, leading=15)
formula_s = ParagraphStyle("F", parent=S["Normal"], fontName="Courier-Bold",
                           fontSize=9.6, leading=14, spaceBefore=6, spaceAfter=6,
                           alignment=TA_CENTER, textColor=BLUE,
                           backColor=colors.HexColor("#eef2fa"), borderPadding=9)
plain_s = ParagraphStyle("P", parent=S["Normal"], fontName="Times-Italic",
                         fontSize=10, leading=14.5, spaceAfter=9,
                         leftIndent=14, textColor=colors.HexColor("#333333"))
insight_s = ParagraphStyle("I", parent=S["Normal"], fontName="Helvetica",
                           fontSize=10, leading=14.5, spaceBefore=8, spaceAfter=10,
                           backColor=colors.HexColor("#fff8e1"), borderPadding=10,
                           borderColor=colors.HexColor("#f0c14b"), borderWidth=0.9)
example_s = ParagraphStyle("E", parent=S["Normal"], fontName="Times-Roman",
                           fontSize=10, leading=14.5, spaceBefore=8, spaceAfter=10,
                           backColor=colors.HexColor("#eaf6ec"), borderPadding=10,
                           borderColor=colors.HexColor("#8bc79a"), borderWidth=0.9)
bug_s = ParagraphStyle("BUG", parent=S["Normal"], fontName="Times-Roman",
                       fontSize=10, leading=14.5, spaceBefore=8, spaceAfter=10,
                       backColor=colors.HexColor("#fdecea"), borderPadding=10,
                       borderColor=colors.HexColor("#e57373"), borderWidth=0.9)
code_s = ParagraphStyle("C", parent=S["Normal"], fontName="Courier",
                        fontSize=8.2, leading=11, spaceBefore=5, spaceAfter=8,
                        backColor=colors.HexColor("#282c34"),
                        textColor=colors.HexColor("#e6e6e6"), borderPadding=9)
th_s = ParagraphStyle("TH", parent=S["Normal"], fontName="Helvetica-Bold",
                      fontSize=8.8, leading=11.5, textColor=colors.white)
tc_s = ParagraphStyle("TC", parent=S["Normal"], fontName="Helvetica",
                      fontSize=8.6, leading=11.5)
foot_s = ParagraphStyle("FT", parent=S["Normal"], fontName="Helvetica-Oblique",
                        fontSize=8.5, leading=12, textColor=GREY, spaceBefore=16)
toc_s = ParagraphStyle("TOC", parent=S["Normal"], fontName="Times-Roman",
                       fontSize=10.5, leading=17)


def code(lines):
    return Paragraph("<br/>".join(l.replace(" ", "&nbsp;") for l in lines), code_s)


def bullets(items, numbered=False):
    return ListFlowable(
        [ListItem(Paragraph(i, lbody_s), spaceAfter=5) for i in items],
        bulletType="1" if numbered else "bullet",
        start=1 if numbered else None, leftIndent=20,
    )


def tbl(rows, widths):
    data = [[Paragraph(c, th_s) for c in rows[0]]] + \
           [[Paragraph(c, tc_s) for c in r] for r in rows[1:]]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f6fb")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


st = []

# =====================================================================
# COVER
# =====================================================================
st.append(Paragraph("LARC: Build It Yourself", title_s))
st.append(Paragraph(
    "Every piece of logic in the project, explained simply enough to "
    "rebuild from scratch, in the order you would actually build it.", sub_s))
st.append(HRFlowable(width="100%", thickness=1.2, color=NAVY, spaceAfter=14))

st.append(Paragraph("How to use this document", h1_s))
st.append(Paragraph(
    "This is not a summary. It is a manual. Every rule, formula and decision "
    "that exists in the actual LARC code is explained here in plain language, "
    "in the order you would write it if you were building the system by hand "
    "with no code in front of you.", body_s))
st.append(Paragraph(
    "The document has three parts. <b>Part 1</b> explains the one idea the "
    "whole system serves. <b>Part 2</b> walks through every component, in "
    "build order, with the exact rule each one uses. <b>Part 3</b> traces two "
    "complete requests through the whole system step by step, then gives you "
    "a checklist to build it yourself and three real bugs that were found "
    "along the way, so you do not repeat them.", body_s))

# =====================================================================
# PART 1
# =====================================================================
st.append(Paragraph("Part 1 &mdash; The One Idea Everything Serves", h1_s))

st.append(Paragraph(
    "A person types a lazy question. An AI answers it. The system in this "
    "document sits in between, and does two things: it rewrites the question "
    "to be precise, and it picks the cheapest AI model that can still answer "
    "it well. Everything else in this document is machinery built to make "
    "those two things safe and measurable.", body_s))

st.append(Paragraph("Why shortening the question does not help", h2_s))
st.append(Paragraph(
    "A model reads your whole question at once, which is fast. It writes its "
    "answer one word at a time, which is slow. So the clock and the bill are "
    "controlled almost entirely by how long the <b>answer</b> is, not the "
    "question.", body_s))
st.append(Paragraph(
    "time taken&nbsp;&nbsp;=&nbsp;&nbsp;(time to read the question)&nbsp;&nbsp;+&nbsp;&nbsp;"
    "(answer length&nbsp;/&nbsp;writing speed)", formula_s))
st.append(Paragraph(
    "This is why the rewriting step in this project is not built to make "
    "prompts shorter. It is built to do two other things: <b>state an answer "
    "length limit</b> (which directly controls the slow part of the formula "
    "above), and <b>make the question easy to sort into a difficulty "
    "category</b> (which is what allows a cheap model to be used safely at "
    "all).", body_s))

st.append(Paragraph(
    "<b>Rule to remember.</b> Every decision described in this document "
    "traces back to one of these two goals: cap the answer, or make the "
    "question sortable. If a design choice does not serve one of those two "
    "goals, it does not belong in the system.", insight_s))

st.append(PageBreak())

# =====================================================================
# PART 2 OVERVIEW
# =====================================================================
st.append(Paragraph("Part 2 &mdash; Every Component, In Build Order", h1_s))
st.append(Paragraph(
    "Build these in this order. Each one only depends on the ones before it.", body_s))

st.append(tbl([
    ["#", "Component", "One-line job"],
    ["1", "Configuration", "define the model tiers and the numbers everything else reads"],
    ["2", "The Gate", "answer cache, and \"is this prompt already good?\""],
    ["3", "The Rewrite", "vague question -> structured spec, cached by shape"],
    ["4", "The Router", "which tier is cheapest and still safe"],
    ["5", "Execute + Verify", "run it, score the answer without another AI call"],
    ["6", "Diagnose", "was the PROMPT wrong, or was the MODEL not capable enough"],
    ["7", "Refine", "fix the prompt and retry the same cheap tier"],
    ["8", "Escalate", "climb to a bigger tier"],
    ["9", "Budget + rate limit", "hard ceilings so nothing runs forever"],
    ["10", "Telemetry", "measure it, and check the whole thing was worth it"],
], [0.35*inch, 1.75*inch, 4.4*inch]))

# ---------------------------------------------------------------------
st.append(Paragraph("1. Configuration &mdash; the model ladder", h1_s))
st.append(Paragraph(
    "Before any logic runs, you need a list of AI models ordered from "
    "cheapest to most expensive. Call this list the <b>tiers</b>. Each tier "
    "needs five numbers written down in advance:", body_s))
st.append(tbl([
    ["Number", "Meaning"],
    ["price per input token", "what you pay per word you send in"],
    ["price per output token", "what you pay per word it sends back (usually 3-5x higher)"],
    ["time to first word", "fixed startup delay before it starts writing"],
    ["words per second", "how fast it writes once it starts"],
    ["capability (0 to 1)", "your estimate of how hard a task this tier can reliably handle"],
], [1.9*inch, 4.6*inch]))
st.append(Paragraph(
    "You also fix, once, a small set of thresholds that every later stage "
    "reads rather than deciding for itself:", body_s))
st.append(bullets([
    "<b>Quality floor</b> &mdash; the minimum acceptable answer quality, as a "
    "number from 0 to 1. Everything downstream is built to protect this "
    "number, never to chase a higher one.",
    "<b>Router caution</b> &mdash; how sure the router must be before trusting "
    "a cheap tier. A stricter value means more caution, more cost, fewer "
    "mistakes.",
    "<b>Verify threshold</b> &mdash; the score an answer needs to be accepted "
    "without triggering a refine or an escalation.",
    "<b>Cache similarity threshold</b> &mdash; how similar two questions must "
    "be to count as \"the same question\" for the answer cache.",
    "<b>Well-structured threshold</b> &mdash; how good a prompt must already "
    "be before the system skips rewriting it entirely.",
]))
st.append(Paragraph(
    "<b>Why write these down first.</b> Every later component is a function "
    "of these numbers. If you build the router before deciding the quality "
    "floor, you will end up hard-coding a number somewhere that should have "
    "lived in one place. One file, all the dials.", insight_s))

st.append(PageBreak())

# ---------------------------------------------------------------------
st.append(Paragraph("2. The Gate &mdash; two free checks", h1_s))
st.append(Paragraph(
    "The gate runs before anything costs money. It answers two questions, "
    "and both must be answerable with no AI call at all, or the gate has "
    "defeated its own purpose.", body_s))

st.append(Paragraph("2a. Have we already answered this?", h2_s))
st.append(Paragraph(
    "Keep a list of every question you have fully answered, together with "
    "its answer. To check a new question against it:", body_s))
st.append(bullets([
    "Turn both questions to lowercase, strip punctuation.",
    "Remove filler words that carry no meaning: \"a\", \"the\", \"is\", "
    "\"please\", \"about\", and so on. What is left is the "
    "<b>content words</b> of the question.",
    "Compare the content words of the new question against each stored "
    "question using this rule: count the words the two share, divide by the "
    "total number of distinct words across both. This ratio is called "
    "<b>similarity</b>, and it runs from 0 (nothing shared) to 1 (identical "
    "content words).",
    "If the similarity against any stored question is at or above the cache "
    "similarity threshold, treat it as the same question and hand back the "
    "stored answer immediately. Otherwise, this is a fresh question.",
]))
st.append(Paragraph(
    "similarity&nbsp;=&nbsp;(shared content words)&nbsp;/&nbsp;(all content words in either question)",
    formula_s))
st.append(Paragraph(
    "This word-overlap method is deliberately simple and needs no AI model "
    "to run. If you want it to catch paraphrases that share no words at all "
    "(\"what is docker\" versus \"explain containerisation\"), replace this "
    "step with embedding similarity later &mdash; nothing else in the system "
    "needs to change, because every other component only ever sees the "
    "final similarity number.", plain_s))

st.append(Paragraph("2b. Is this prompt already good enough to skip rewriting?", h2_s))
st.append(Paragraph(
    "Score the raw prompt against four yes/no signals, and average them "
    "(each counts equally, so the score is always a multiple of 0.25):", body_s))
st.append(bullets([
    "Does it name an output format? (look for words like \"bullet\", "
    "\"list\", \"table\", \"steps\", \"sentence\", \"json\")",
    "Does it bound the length? (a number followed by \"words\"/\"bullets\"/"
    "\"sentences\", or a word like \"brief\"/\"concise\"/\"short\")",
    "Does it name an audience? (\"beginner\", \"expert\", \"student\", and "
    "so on)",
    "Is it long enough to be specific at all? (at least 10 words)",
]))
st.append(Paragraph(
    "structure score&nbsp;=&nbsp;(number of signals present)&nbsp;/&nbsp;4", formula_s))
st.append(Paragraph(
    "If the structure score is at or above the well-structured threshold, "
    "skip the rewrite step entirely for this question &mdash; paying an AI "
    "call to improve a prompt that is already fine would be a pure loss.",
    body_s))

st.append(PageBreak())

# ---------------------------------------------------------------------
st.append(Paragraph("3. The Rewrite &mdash; vague question to structured spec", h1_s))
st.append(Paragraph(
    "This is the one AI call that turns a vague question into something the "
    "rest of the system can act on. It has to produce six specific pieces of "
    "information, always in the same shape:", body_s))
st.append(tbl([
    ["Field", "What it holds", "Example"],
    ["task type", "one word describing the kind of task", "explanation"],
    ["difficulty", "easy, medium, or hard", "easy"],
    ["audience", "who the answer is for", "beginner"],
    ["output format", "the concrete shape of the answer", "3 bullet points"],
    ["length cap", "maximum words allowed in the answer", "60"],
    ["prompt", "the actual rewritten instruction to send to a model", "(full text)"],
], [1.1*inch, 2.0*inch, 3.4*inch]))
st.append(Paragraph(
    "The rewritten <b>prompt</b> field must always do two things, no matter "
    "what the question was: state the output format and the word limit "
    "inside its own text, and end with an instruction not to write an "
    "introduction. Both of these exist purely to keep the answer short, "
    "because answer length is what costs time and money (Part 1).", body_s))

st.append(Paragraph("If the rewrite output cannot be understood", h2_s))
st.append(Paragraph(
    "AI output is not always well-formed. Have a fixed, safe fallback ready: "
    "medium difficulty, a generous but bounded word cap (about 120 words), "
    "and a prompt built directly from the user's own words plus that word "
    "cap. A broken rewrite must never crash the request; it must degrade to "
    "something reasonable.", body_s))

st.append(Paragraph("3a. The idea that makes rewriting worth its own cost: shape caching", h2_s))
st.append(Paragraph(
    "\"tell me about python\" and \"tell me about java\" are different "
    "questions with the exact same <b>shape</b>. If you have already "
    "rewritten one, you do not need to pay an AI call to rewrite the other "
    "&mdash; you can reuse the same structure and simply swap in the new "
    "subject. This is the single mechanism that decides whether the whole "
    "rewriting step pays for itself (see Part 2, Section 10).", body_s))
st.append(Paragraph("How to compute a question's shape (its signature):", h3_s))
st.append(bullets([
    "Normalise the question the same way as in the gate (lowercase, strip "
    "punctuation, split into words).",
    "Take the first two words. This is the \"frame\" &mdash; questions "
    "starting the same way (\"tell me\", \"how do\", \"what is\") usually "
    "want the same kind of answer.",
    "Count the total words and sort that count into a small number of "
    "length buckets (for example: 6 or fewer, 7 to 15, 16 to 40, more than "
    "40).",
    "Note whether the question ends with a question mark.",
    "Combine these three pieces of information into a single key.",
]))
st.append(code([
    'signature = frame + "|" + length_bucket + "|" + has_question_mark',
    "",
    'signature("tell me about python") == signature("tell me about java")',
    '  -> both are  frame="tell me", bucket=0, question_mark=0',
]))
st.append(Paragraph("How to reuse a cached shape for a new subject:", h3_s))
st.append(bullets([
    "Look up the new question's signature in your store of past rewrites.",
    "If found, do not call the AI again. Instead, build a new prompt by "
    "combining the ORIGINAL question's stored output format and word "
    "limit with the NEW question's own subject text.",
    "Store every rewrite you actually pay for, keyed by its signature, so "
    "future look-alike questions are free.",
]))
st.append(Paragraph(
    "<b>Why this matters more than it looks.</b> Rewriting is not free. If "
    "every single question paid for its own rewrite, the rewriting step "
    "could easily cost more than it saves. Shape caching is what allows a "
    "system serving thousands of similar questions (\"tell me about X\", "
    "\"how do I do Y\") to pay for the rewrite once per shape rather than "
    "once per question.", insight_s))

st.append(PageBreak())

# ---------------------------------------------------------------------
st.append(Paragraph("4. The Router &mdash; which tier is safe and cheap", h1_s))
st.append(Paragraph(
    "Given the difficulty from the spec, decide which tier to try first. "
    "The rule in one sentence: <b>pick the cheapest tier the router is "
    "confident will still meet the quality floor.</b>", body_s))

st.append(Paragraph("4a. Turning difficulty and capability into a confidence number", h2_s))
st.append(Paragraph(
    "Convert the difficulty word into a number: easy is a small number, "
    "medium is a middling number, hard is a large number (all between 0 and "
    "1). Each tier also has its own capability number from configuration. "
    "Subtract one from the other to get a <b>margin</b>:", body_s))
st.append(Paragraph("margin&nbsp;=&nbsp;(tier's capability)&nbsp;-&nbsp;(task's difficulty)", formula_s))
st.append(Paragraph(
    "A positive margin means the tier is probably strong enough. A negative "
    "margin means it probably is not. To turn this margin into a confidence "
    "number between 0 and 1 (rather than a raw positive-or-negative number), "
    "run it through an S-shaped squashing curve:", body_s))
st.append(Paragraph("confidence&nbsp;=&nbsp;1&nbsp;/&nbsp;(1&nbsp;+&nbsp;e^(-margin&nbsp;x&nbsp;sharpness))", formula_s))
st.append(Paragraph(
    "In plain terms: a big positive margin gives a confidence near 1, a big "
    "negative margin gives a confidence near 0, and a margin near zero gives "
    "a confidence near one half. The \"sharpness\" number just controls how "
    "quickly it swings from 0 to 1 around the midpoint &mdash; a higher "
    "sharpness makes the decision more black-and-white.", plain_s))

st.append(Paragraph("4b. The decision rule", h2_s))
st.append(Paragraph(
    "Walk the tiers from cheapest to most expensive. Pick the first one "
    "whose confidence is at or above (1 minus the router's caution "
    "setting). If none of them clear that bar, fall back to the most "
    "capable tier available, and mark the decision as \"forced\" so it can "
    "be reported honestly rather than looking like a normal choice.", body_s))

st.append(Paragraph("4c. The confusion score: how sure was the router, really?", h2_s))
st.append(Paragraph(
    "It is useful to know not just which tier was picked, but how confident "
    "the router actually was. Compute, for each tier in order, the chance "
    "that it is the FIRST tier that would succeed (every cheaper tier having "
    "already failed):", body_s))
st.append(code([
    "remaining = 1.0",
    "for each tier, cheapest first:",
    "    chance_this_is_the_first_success = remaining * tier.confidence",
    "    remaining = remaining * (1 - tier.confidence)",
    "# whatever chance is left over is folded into the last tier",
]))
st.append(Paragraph(
    "This turns the list of tiers into a probability distribution &mdash; a "
    "set of numbers that add up to 1, one per tier. Now measure how spread "
    "out that distribution is, using a standard measure called entropy:", body_s))
st.append(Paragraph(
    "confusion&nbsp;=&nbsp;-(sum of&nbsp;p&nbsp;x&nbsp;log2(p)&nbsp;for each tier's probability&nbsp;p)&nbsp;/&nbsp;log2(number of tiers)",
    formula_s))
st.append(Paragraph(
    "Dividing by log2(number of tiers) squeezes the result into the range 0 "
    "to 1, so it means the same thing regardless of how many tiers you "
    "have. A confusion of 0 means the router was completely sure which tier "
    "would work. A confusion near 1 means it was essentially guessing.",
    plain_s))
st.append(Paragraph(
    "<b>Why bother measuring this at all.</b> A high confusion score is a "
    "signal that the REWRITE step produced a prompt that is hard to sort "
    "into a difficulty category &mdash; which is precisely the thing "
    "rewriting is supposed to prevent (Part 1). Tracking confusion lets you "
    "measure whether your rewriter is doing its real job, not just whether "
    "it makes prompts shorter.", insight_s))

st.append(PageBreak())

# ---------------------------------------------------------------------
st.append(Paragraph("5. Execute and Verify &mdash; run it, then grade it yourself", h1_s))
st.append(Paragraph(
    "Send the structured prompt to the chosen tier. Then score the answer "
    "WITHOUT calling another AI model &mdash; if grading required its own AI "
    "call, it would eat into the very savings the system exists to create.",
    body_s))

st.append(Paragraph("5a. Hard gates first", h2_s))
st.append(Paragraph(
    "Two failures are not \"a bit worse\", they are complete failures, and "
    "must be scored as zero rather than averaged in with everything else:",
    body_s))
st.append(bullets([
    "The answer is empty or almost empty (fewer than about 3 words).",
    "The answer is a refusal (contains phrases like \"I cannot\", "
    "\"I'm unable\", \"as an AI\").",
]))
st.append(Paragraph(
    "<b>This is the exact bug that was found and fixed while building this "
    "project</b> &mdash; see Part 3, Section B, for the full story of why "
    "averaging these in in is dangerous.", body_s))

st.append(Paragraph("5b. Soft checks second", h2_s))
st.append(Paragraph(
    "If the answer passed the hard gates, check two more things and "
    "average them equally:", body_s))
st.append(bullets([
    "Did it respect the word limit? (allow some slack, such as up to 1.4 "
    "times the stated cap, since models are not perfectly precise)",
    "Did it use the requested format? (for example, if bullets were "
    "requested, does the text actually contain bullet-like lines?)",
]))
st.append(Paragraph("final score&nbsp;=&nbsp;0&nbsp;if a hard gate failed, otherwise the average of the soft checks", formula_s))
st.append(Paragraph(
    "Compare this score against the verify threshold from configuration. "
    "At or above it, the answer is accepted. Below it, something has to be "
    "done about it &mdash; which is decided by the next step.", body_s))

# ---------------------------------------------------------------------
st.append(Paragraph("6. Diagnose &mdash; why did it fail, exactly?", h1_s))
st.append(Paragraph(
    "This is the decision that keeps the system cheap. There are two "
    "completely different reasons an answer can fail, and they call for two "
    "completely different fixes:", body_s))
st.append(tbl([
    ["What went wrong", "The real cause", "The right fix"],
    ["refused, or produced nothing", "the model was not capable enough",
     "no prompt wording fixes this &mdash; use a bigger model"],
    ["ran on far too long", "the prompt did not constrain it firmly enough",
     "rewrite the prompt with a stricter limit, same model"],
    ["ignored the requested format", "the prompt was not explicit enough",
     "rewrite the prompt to spell the format out, same model"],
], [1.9*inch, 2.3*inch, 2.3*inch]))
st.append(Paragraph(
    "Check for a refusal or emptiness first (a <b>capability problem</b>). "
    "If neither applies, check whether it ran too long or missed the "
    "format (a <b>prompt problem</b>). If none of these are true, the "
    "answer did not actually fail at all.", body_s))
st.append(Paragraph(
    "<b>Why this distinction is the most important idea in the whole "
    "system, after Part 1.</b> Without it, every failure looks the same, "
    "and the only safe response to any failure is to reach for a bigger, "
    "more expensive model. That would mean every prompt mistake gets paid "
    "for with a bigger AI bill instead of being fixed for free. Diagnosing "
    "the failure is what lets a cheap, fixable mistake be fixed cheaply.",
    insight_s))

st.append(PageBreak())

# ---------------------------------------------------------------------
st.append(Paragraph("7. Refine &mdash; fix the prompt, try again, same tier", h1_s))
st.append(Paragraph(
    "When diagnose finds a prompt problem, ask the rewriter (the same cheap "
    "model used in step 3) to correct its own earlier prompt. Give it three "
    "things: what specifically went wrong in plain words, the prompt that "
    "failed, and an instruction to keep the user's original intent "
    "unchanged while fixing only the problem. It should return the same six "
    "fields as the original rewrite, corrected.", body_s))

st.append(Paragraph("The one rule that stops this from ever looping forever", h2_s))
st.append(Paragraph(
    "After getting the corrected prompt back, compare it to the one that "
    "just failed. <b>If they are word-for-word identical, do not use it.</b> "
    "Instead, apply a fixed, mechanical correction yourself: cut the word "
    "limit in half, and append an explicit, impossible-to-miss instruction "
    "about the format and the new limit. This guarantees the next attempt "
    "is measurably different from the one before it.", body_s))
st.append(Paragraph(
    "<b>Why this rule exists.</b> An AI model asked to \"fix this prompt\" "
    "will sometimes return something that looks different but behaves "
    "identically, or occasionally the exact same text. A refinement step "
    "that can produce an unchanged prompt is a loop with no way to end on "
    "its own &mdash; it will simply keep failing the same way until a "
    "budget elsewhere stops it by force. Guaranteeing forward progress here "
    "means the loop can, in principle, succeed by itself.", insight_s))

st.append(Paragraph(
    "Every refinement counts against the SAME limit as the original "
    "rewrite (see Section 9). There is one number controlling the total "
    "amount of prompt-optimising work a single question is allowed, not "
    "two separate numbers that could be reasoned about wrongly.", body_s))

# ---------------------------------------------------------------------
st.append(Paragraph("8. Escalate &mdash; climb to a bigger tier", h1_s))
st.append(Paragraph(
    "When diagnose finds a capability problem, or the refine budget has "
    "run out, move to the next more capable tier in the list and try again "
    "with the same prompt. This is called a <b>cascade</b>: you only ever "
    "pay for the expensive model on the specific requests that actually "
    "needed it, never on every request just in case.", body_s))
st.append(Paragraph(
    "One detail worth getting right: when counting how many times the "
    "system has escalated (for the budget in Section 9), count the number "
    "of DIFFERENT tiers tried, not the number of attempts. A question that "
    "was refined twice at the cheap tier and then escalated once has made "
    "one escalation, not three &mdash; refining and escalating must not be "
    "allowed to drain each other's budget.", body_s))

st.append(PageBreak())

# ---------------------------------------------------------------------
st.append(Paragraph("9. Budget and Rate Limiting &mdash; nothing runs forever", h1_s))
st.append(Paragraph(
    "Two separate kinds of limit are needed, and they protect against two "
    "different failures.", body_s))
st.append(tbl([
    ["Limit type", "Protects against", "Applies to"],
    ["Budget", "one single question spiralling out of control", "one request"],
    ["Rate limiter", "the whole system overwhelming the AI provider", "all requests together"],
], [1.3*inch, 3.0*inch, 2.2*inch]))

st.append(Paragraph("9a. The budget, per request", h2_s))
st.append(Paragraph("Fix five ceilings before a request is allowed to run at all:", body_s))
st.append(bullets([
    "Total AI calls allowed (rewrite, refinements, and every cascade "
    "attempt, all counted together).",
    "Total prompt optimisations allowed (the rewrite plus every "
    "refinement &mdash; one single number for both, as explained in "
    "Section 7).",
    "Total tier climbs allowed.",
    "Maximum money one request may spend.",
    "Maximum wall-clock time one request may take.",
]))
st.append(Paragraph(
    "Check every one of these BEFORE spending anything further, never "
    "after. A limit that is only checked after the fact is not a limit, it "
    "is a very late warning.", body_s))

st.append(Paragraph("9b. The rule that must never be broken", h2_s))
st.append(Paragraph(
    "<b>The very first attempt to answer a question is always allowed, "
    "even if every budget number is set to zero.</b> Budgets only ever "
    "restrict EXTRA work on top of that first attempt: retries, "
    "refinements, escalations.", body_s))
st.append(Paragraph(
    "<b>Why.</b> A limiter that can refuse to answer at all turns a cost "
    "problem into an availability problem, and an availability problem is "
    "worse than an expensive one. The correct behaviour on a spent-out "
    "budget is: stop trying to improve the answer, and hand back the best "
    "one obtained so far &mdash; never hand back nothing.", insight_s))
st.append(Paragraph(
    "For the same reason, always remember the BEST answer seen across "
    "attempts, not simply the most recent one. If a budget cuts the process "
    "short partway through a cascade, the system should still return the "
    "strongest thing it already paid for.", body_s))

st.append(Paragraph("9c. Rate limiting across the whole system", h2_s))
st.append(Paragraph(
    "Keep a running list of the exact times of your last several AI calls. "
    "Before every new call:", body_s))
st.append(bullets([
    "Discard any timestamps from more than sixty seconds ago.",
    "If the number of timestamps remaining is below your allowed calls per "
    "minute, record a new timestamp now and proceed immediately.",
    "Otherwise, work out how long until the OLDEST remaining timestamp "
    "turns sixty seconds old, wait that long, and check again.",
]))
st.append(Paragraph(
    "This pattern is called a <b>sliding window</b>: rather than counting "
    "calls in fixed one-minute blocks (which allows a burst right at the "
    "boundary between two blocks), it always looks at a continuously "
    "moving sixty-second window ending right now.", plain_s))
st.append(Paragraph(
    "Waiting, rather than simply refusing, is the correct behaviour here "
    "too: the request is still wanted, it only needs to wait its turn.",
    body_s))

st.append(PageBreak())

# ---------------------------------------------------------------------
st.append(Paragraph("10. Telemetry &mdash; measuring whether any of this was worth it", h1_s))
st.append(Paragraph(
    "For every single request, whether it hit the cache, whether the "
    "prompt had to be rewritten, how much the rewrite cost, how much the "
    "answer cost, which tier answered it, how many times it was refined, "
    "how many times it was escalated, and its final quality score. Nothing "
    "here is optional: any one of these being missing makes the final "
    "measurement dishonest.", body_s))

st.append(Paragraph("10a. The comparison that actually matters", h2_s))
st.append(Paragraph(
    "Run the exact same list of questions twice: once through the whole "
    "system, and once straight to the biggest, most expensive tier with no "
    "rewriting, no routing, and no caching at all. That second run is your "
    "baseline. Compare total cost, total time, and average quality between "
    "the two. The system is only worth using if it wins on cost and time "
    "while quality does not meaningfully drop.", body_s))

st.append(Paragraph("10b. The honesty check: does the rewriting step pay for itself?", h2_s))
st.append(Paragraph(
    "Rewriting is not free. It is an extra AI call, which itself costs "
    "money and time. The whole system can, in principle, make things "
    "WORSE, if the routing it enables does not save more than the "
    "rewriting costs. Check this directly:", body_s))
st.append(Paragraph(
    "(1&nbsp;-&nbsp;cache hit rate)&nbsp;x&nbsp;(cost of one rewrite)&nbsp;&nbsp;&lt;&nbsp;&nbsp;"
    "(what the baseline would have cost)&nbsp;-&nbsp;(what routing actually cost)",
    formula_s))
st.append(Paragraph(
    "In plain words: take the average rewrite cost per request (which "
    "drops toward zero as the shape cache from Section 3a fills up), and "
    "compare it against how much money the routing saved on execution. If "
    "the left side is smaller, rewriting earned its keep. If not, the "
    "correct engineering decision is to turn the rewriter off for this "
    "workload, and reporting that outcome honestly is a real result, not a "
    "failure of the project.", body_s))

st.append(PageBreak())

# =====================================================================
# PART 3
# =====================================================================
st.append(Paragraph("Part 3 &mdash; Watching It All Work Together", h1_s))

st.append(Paragraph("A. Full trace: an easy question", h2_s))
st.append(Paragraph("Question: <b>&ldquo;tell me about python&rdquo;</b> (first time it is ever asked)", body_s))
st.append(code([
    "STEP 0  GATE",
    "  answer cache miss (never asked before)",
    "  structure score = 0/4 -> not well-structured -> continue to rewrite",
    "",
    "STEP 1  REWRITE",
    "  shape signature = \"tell me|0|0\"  -> not in pattern cache -> pay 1 call",
    "  spec extracted:",
    "    task_type=explanation, difficulty=easy, audience=beginner,",
    "    output_format=\"3 bullet points\", length_cap=60",
    "  structured prompt built, stating format + limit + \"no preamble\"",
    "  this shape is now SAVED for every future \"tell me about X\"",
    "",
    "STEP 2  ROUTE",
    "  difficulty score (easy) = 0.25",
    "  margin against small tier = capability(0.45) - 0.25 = +0.20 -> high confidence",
    "  -> small (cheapest) tier chosen, confusion score low",
    "",
    "STEP 3  EXECUTE",
    "  small tier answers in the requested 3-bullet format, under 60 words",
    "  hard gates pass (not empty, not a refusal)",
    "  soft checks pass (within length, bullets present)",
    "  score = 1.0  ->  at or above verify threshold  ->  DONE",
    "",
    "FINALIZE   answer stored in the answer cache for next time",
    "TOTAL COST   1 rewrite call + 1 answer call, both on the cheapest tier",
]))

st.append(Paragraph("Question: <b>&ldquo;tell me about java&rdquo;</b> (asked right after)", body_s))
st.append(code([
    "STEP 0  GATE     answer cache miss (different subject, so no exact hit)",
    "STEP 1  REWRITE  shape signature = \"tell me|0|0\"  -> FOUND in pattern cache",
    "                 reuse the SAME format and limit, subject swapped to java",
    "                 cost of this step: ZERO - no AI call made",
    "STEP 2  ROUTE    same as before -> small tier, high confidence",
    "STEP 3  EXECUTE  succeeds first try",
    "TOTAL COST       1 answer call only. The rewrite was free.",
]))

st.append(Paragraph("B. Full trace: a hard question that goes wrong twice", h2_s))
st.append(Paragraph(
    "Question: <b>&ldquo;design a distributed rate limiter for a multi "
    "region service&rdquo;</b>, where the rewriter under-estimates the "
    "difficulty as easy.", body_s))
st.append(code([
    "STEP 1  REWRITE   (mistake) difficulty labelled EASY instead of HARD",
    "STEP 2  ROUTE     margin = capability(0.45) - difficulty(0.25) = +0.20",
    "                  -> small tier chosen (a misjudgement, but the safety",
    "                     net below exists for exactly this case)",
    "STEP 3  EXECUTE   small tier writes 500 words of unstructured prose",
    "  DIAGNOSE:  not a refusal, not empty  ->  check prompt problems",
    "             way over the word limit   ->  \"too_long\"  = PROMPT PROBLEM",
    "  DECISION:  refine (cheaper than escalating; try fixing the prompt first)",
    "",
    "STEP 1  REFINE    rewriter is told exactly what went wrong",
    "                  returns a stricter prompt, word limit cut down hard",
    "STEP 3  EXECUTE   (again, same small tier) still produces plain prose,",
    "                  no bullet structure at all",
    "  DIAGNOSE:  not a refusal, not empty, now WITHIN the word limit",
    "             but missing the requested format -> \"format\" = PROMPT PROBLEM",
    "  DECISION:  refine budget is used up (2 of 2 optimisations spent)",
    "             -> fall through to ESCALATE instead of giving up",
    "",
    "STEP 8  ESCALATE  move to the medium tier",
    "STEP 3  EXECUTE   medium tier answers correctly in the required format",
    "  score = 1.0 -> DONE",
    "",
    "TOTAL COST   1 rewrite + 1 refine + 3 answer attempts (small, small, medium)",
    "             more expensive than the easy case, but it still finished,",
    "             it never exceeded its budget, and every step is accounted for",
]))

st.append(Paragraph(
    "<b>Notice what did NOT happen.</b> The system did not immediately jump "
    "to the most expensive model the instant something looked wrong. It "
    "tried the cheap fix first (refine), and only escalated once refining "
    "was genuinely exhausted. This ordering &mdash; cheap fix before "
    "expensive fallback &mdash; is the same idea as Section 6, applied.",
    insight_s))

st.append(PageBreak())

# ---------------------------------------------------------------------
st.append(Paragraph("C. Build-it-yourself checklist", h1_s))
st.append(Paragraph(
    "In order. Do not skip ahead &mdash; each step assumes the ones above "
    "it already work.", body_s))
st.append(bullets([
    "Write down your tiers (price in, price out, startup delay, words per "
    "second, capability) and your five thresholds. Nothing else yet.",
    "Build the answer cache and the structure-score check (Section 2). "
    "Test them with no AI model connected at all &mdash; both are pure "
    "text logic.",
    "Build the rewriter and the shape-signature cache (Section 3). Test "
    "that two questions with the same shape actually produce the same "
    "signature before you connect a real model.",
    "Build the router and the confusion score (Section 4). Test it against "
    "a handful of made-up (difficulty, tier) pairs and confirm the cheapest "
    "safe tier is chosen every time.",
    "Build the verifier with hard gates checked BEFORE soft checks are "
    "averaged (Section 5). Test it on a refusal, an empty string, an "
    "over-long answer, and a correct answer, and confirm all four score "
    "differently.",
    "Build diagnose (Section 6) and confirm a refusal is always classified "
    "differently from a too-long or badly-formatted answer.",
    "Build refine (Section 7), including the identical-prompt safety check. "
    "Deliberately feed it a rewrite that returns the exact same prompt and "
    "confirm the mechanical fallback kicks in instead of looping.",
    "Build escalate (Section 8) and confirm it counts distinct tiers, not "
    "attempts.",
    "Build the budget and the rate limiter (Section 9) LAST, once every "
    "other piece works, and confirm two things above all else: a "
    "zero-budget request still returns an answer, and no request can ever "
    "exceed the call ceiling no matter what the model does.",
    "Wire it all together and build telemetry (Section 10). Run the same "
    "questions through the full system and through a plain no-rewriting, "
    "no-routing baseline, and check the amortisation inequality before you "
    "claim any saving at all.",
]))

st.append(Paragraph(
    "<b>The order is not arbitrary.</b> Every later component in this list "
    "reads a number or a decision produced by an earlier one. Building the "
    "budget before the pipeline it protects exists would leave you "
    "guarding nothing; building telemetry first would leave you measuring "
    "nothing.", insight_s))

st.append(PageBreak())

# ---------------------------------------------------------------------
st.append(Paragraph("D. Three real mistakes made while building this &mdash; and the lesson in each", h1_s))

st.append(Paragraph("Mistake 1: averaging a refusal into a passing score", h2_s))
st.append(Paragraph(
    "The very first version of the verifier (Section 5) treated all four "
    "checks as equal and simply averaged them: not empty, not a refusal, "
    "within length, correct format. A refusal like &ldquo;I cannot answer "
    "this&rdquo; is empty of content but not empty of TEXT, so it passed "
    "the length and format checks by default. That gave it a score of 0.75 "
    "&mdash; comfortably above the 0.70 acceptance threshold. <b>A flat-out "
    "refusal was being accepted as a good answer.</b>", bug_s))
st.append(Paragraph(
    "<b>The lesson.</b> Not every failure is a matter of degree. Some "
    "failures are total, and averaging them with unrelated passing checks "
    "hides them. Separate your checks into things that disqualify an "
    "answer outright (hard gates, scored as an instant zero) and things "
    "that merely reduce quality a little (soft checks, safe to average).",
    insight_s))

st.append(Paragraph("Mistake 2: writing a decision into state where the write is silently thrown away", h2_s))
st.append(Paragraph(
    "The system's flow-control graph has two kinds of function: NODES, "
    "which do work and hand back updates that get saved, and ROUTERS, "
    "which only answer \"what happens next\" and are not allowed to save "
    "anything. The function that decided whether to refine, escalate, or "
    "stop was written as a router, but it also tried to record WHY it was "
    "stopping by writing directly into the shared state. That write was "
    "silently discarded every single time, because routers in this kind of "
    "graph framework are only asked a question, never trusted to save an "
    "answer. Every logged reason for stopping was empty. <b>The bug was "
    "invisible in isolated tests of the function, and only appeared once "
    "the function was tested running inside the real graph.</b>", bug_s))
st.append(Paragraph(
    "<b>The lesson.</b> When a workflow is split into \"decide what happens "
    "next\" pieces and \"do the work and save the result\" pieces, never let "
    "a decide-only piece try to save anything. If a decision needs to be "
    "remembered, have a proper do-the-work piece derive and save it "
    "afterwards, even if that means recomputing the same logic a second "
    "time. And test every piece of logic BOTH on its own AND wired into "
    "the full running system &mdash; a unit test that calls a function "
    "directly can pass while the exact same function fails silently once "
    "it is actually plugged in.", insight_s))

st.append(Paragraph("Mistake 3: a &ldquo;weak model&rdquo; threshold that excluded the weakest model", h2_s))
st.append(Paragraph(
    "The offline stand-in model (Section E) is meant to simulate a weak model "
    "failing outright on a hard-sounding request (words like &ldquo;prove&rdquo; "
    "or &ldquo;derive&rdquo;), so the safety-net cascade has something real to "
    "catch. The rule was written as: refuse the task if this tier's capability "
    "number is STRICTLY LESS THAN one half. The cheapest tier's capability "
    "number was set to exactly one half. Because the comparison excluded equal "
    "values, the very tier the test was built around never actually hit the "
    "refusal path &mdash; it produced ordinary, over-long filler text instead "
    "of refusing. Diagnose (Section 6) then read that as a PROMPT problem "
    "(too long) rather than a CAPABILITY problem, so the system correctly "
    "chose to refine instead of escalate &mdash; the opposite of what the test "
    "expected, even though every piece of logic involved was individually "
    "correct.", bug_s))
st.append(Paragraph(
    "<b>The lesson.</b> When a boundary value in your configuration (a "
    "capability of exactly one half) lands exactly on a boundary in your "
    "comparison logic (strictly less than one half), decide on purpose which "
    "side of the line it falls on &mdash; don't let it be an accident of "
    "which comparison operator was typed. Here the fix was to include the "
    "boundary (LESS THAN OR EQUAL TO) so the weakest configured tier is "
    "actually treated as weak. This is also why the two-part test in the "
    "checklist (Section C) matters: the unit-level pieces (diagnose, "
    "after_execute) were each behaving exactly as written, and the bug was "
    "only visible by tracing a full request through the real stand-in model.",
    insight_s))

# ---------------------------------------------------------------------
st.append(Paragraph("E. What is simulated here versus what is real", h1_s))
st.append(bullets([
    "Every formula and rule in this document describes REAL logic that "
    "runs. None of it is hypothetical.",
    "The actual AI models are not: if you test this offline with a "
    "stand-in model, its answer lengths and its occasional refusals are "
    "manufactured to exercise the logic, not measured from a real model.",
    "Cost and time figures are only meaningful once real prices, real "
    "speeds, and a real model are plugged into Section 1's configuration. "
    "Figures produced against a stand-in model prove the machinery runs; "
    "they are not evidence the approach saves money or time.",
    "The router's confidence formula (Section 4a) is a simple hand-built "
    "curve, not something learned from data. Once you have logged enough "
    "real requests through telemetry (Section 10), replace it with a "
    "proper classifier trained on that log.",
]))

st.append(PageBreak())

# ---------------------------------------------------------------------
st.append(Paragraph("F. Limitations", h1_s))
st.append(Paragraph(
    "This section lists what the design does not solve, not just what it "
    "does not yet measure (Section E covered that separately). Read this "
    "before presenting the project as finished, and before trusting any of "
    "its judgement calls without a human able to override them.", body_s))

st.append(Paragraph("Quality is checked cheaply, not verified truthfully", h2_s))
st.append(bullets([
    "The verifier (Section 5) checks that an answer is non-empty, is not a "
    "refusal, respects the word limit, and uses the requested format. None "
    "of that checks whether the answer is actually CORRECT. A confident, "
    "well-formatted, entirely wrong answer scores exactly the same as a "
    "correct one.",
    "This was a deliberate trade-off, not an oversight: a verifier that "
    "called another AI model to judge correctness would itself cost money "
    "and time, eating into the very savings the system exists to produce. "
    "The trade-off is real and should be stated out loud, not hidden.",
    "A correct answer that happens to use unusual phrasing or a slightly "
    "different but still reasonable structure can be marked as a format "
    "failure and sent through an unnecessary refine or escalation.",
    "If the task genuinely needs correctness checking (medical, legal, "
    "financial content, for example), this verifier is not sufficient on "
    "its own; add a sampled AI-judge check or a human review step on top of "
    "it, not instead of it.",
]))

st.append(Paragraph("The router is a hand-built guess, not a learned decision", h2_s))
st.append(bullets([
    "The capability number for each tier, and the difficulty number for "
    "each task type, are both numbers a person chose by hand. They are "
    "estimates, not measurements.",
    "The confidence curve (Section 4a) is a simple fixed formula. It has no "
    "memory of past requests and does not improve on its own as the system "
    "is used.",
    "A wrong guess is not free: it costs a wasted attempt at the wrong "
    "tier before diagnose and refine or escalate can correct it (Part 3, "
    "trace B). The system recovers from bad routing, but recovery is not "
    "free.",
    "Once telemetry (Section 10) has logged real outcomes, this hand-built "
    "formula should be replaced with a proper classifier trained on that "
    "log. Until then, every routing decision is an educated guess, not a "
    "certainty.",
]))

st.append(Paragraph("The caches are simple pattern matching, not understanding", h2_s))
st.append(bullets([
    "The shape signature (Section 3a) is only the first two words of a "
    "question, a rough length bucket, and whether it ends in a question "
    "mark. Two questions that start the same way but differ hugely in "
    "actual difficulty &mdash; \"tell me about python\" and \"tell me about "
    "quantum field theory\" &mdash; can be assigned the SAME shape, and the "
    "system will wrongly reuse an easy prompt structure for a hard "
    "question.",
    "The answer cache's similarity check (Section 2a) is plain word "
    "overlap. It can produce a false match between two superficially "
    "similar but differently-intended questions, and it can completely "
    "miss two questions that mean the same thing but share no words at "
    "all (a true paraphrase).",
    "Both caches live only in memory for the lifetime of one running "
    "program. Nothing here is saved to disk, so every restart starts from "
    "an empty cache with none of the savings earned so far.",
]))

st.append(Paragraph("The limits protect one machine, not a whole system", h2_s))
st.append(bullets([
    "The rate limiter (Section 9c) keeps its list of recent call times in "
    "the memory of one running program. If the system is ever run as "
    "several separate processes or on several machines at once, each copy "
    "enforces its own limit independently, and the provider could still "
    "receive far more calls per minute in total than intended.",
    "Waiting for a rate limit slot pauses whatever part of the program "
    "asked for it. In a system answering many questions at once, this "
    "needs to be handled so that one waiting question does not block "
    "others that have nothing to do with it.",
    "Every ceiling in the budget (Section 9a) is a fixed number chosen up "
    "front. It does not adjust itself if prices change, if a provider "
    "becomes slower, or if a particular kind of question turns out to "
    "reliably need more attempts than expected.",
]))

st.append(Paragraph("Things the design does not attempt to handle at all", h2_s))
st.append(bullets([
    "Real-world failures of the AI provider itself &mdash; network errors, "
    "timeouts, a service outage &mdash; are not addressed anywhere in this "
    "document. A real build needs its own retry-with-backoff handling for "
    "these, separate from the refine and escalate logic described here, "
    "which only handles a model successfully replying with a poor answer.",
    "Nothing here defends against a user deliberately writing a question "
    "designed to manipulate the rewriter or refiner into ignoring its own "
    "instructions. The rewritten prompt is built by directly combining "
    "fixed instructions with the user's raw text; a determined user can "
    "attempt to override those instructions.",
    "The whole design assumes one question in, one answer out. It has no "
    "concept of a multi-turn conversation, earlier context, or memory "
    "across requests.",
    "There is no human review step anywhere in the pipeline. Every "
    "decision described in this document &mdash; whether to rewrite, which "
    "tier to use, whether an answer is good enough &mdash; is made "
    "entirely by the rules in this document, with no point at which a "
    "person is asked to confirm a risky or low-confidence case.",
]))

st.append(Paragraph(
    "<b>The honest summary.</b> This design is built to be cheap and fast "
    "on ordinary, low-stakes questions, and to fail visibly rather than "
    "silently when it is wrong. It is not built to guarantee correctness, "
    "to defend against a hostile user, or to run unattended on tasks where "
    "a wrong answer would actually matter. Treat every number in Part 3 as "
    "a demonstration that the machinery runs, and treat every limitation "
    "on this page as a real gap to close before trusting it with anything "
    "important.", insight_s))

st.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#999999"),
                     spaceBefore=18, spaceAfter=6))
st.append(Paragraph(
    "This document describes the LARC project as actually implemented: "
    "config.py (tiers and thresholds), gate.py (answer cache and structure "
    "score), models.py (spec and shape cache), router.py (tier choice and "
    "confusion score), nodes.py (execute, verify, diagnose, refine, "
    "escalate), budget.py (per-request ceilings and rate limiting), and "
    "telemetry.py (measurement and the amortisation check).", foot_s))

doc = SimpleDocTemplate(
    OUT, pagesize=letter,
    leftMargin=0.85*inch, rightMargin=0.85*inch,
    topMargin=0.8*inch, bottomMargin=0.8*inch,
    title="LARC - Build It Yourself",
    author="Project reference",
)
doc.build(st)
print("OK ->", OUT)
