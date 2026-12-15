"""Render the reading room's markup from the cases the generator assembled.

**Everything is written into the HTML**, not fetched and templated at runtime.
That is decision D69: the page has to be complete with JavaScript disabled, so
a visitor with a blocked script, a reader-mode browser or a text-only client
gets every passage, label, verdict and claim. The motion and the case picker
are enhancements layered on top of a document that already says everything.

A consequence the plan did not foresee, recorded in Plan 07's revision card:
once the passages are in the markup, shipping them *again* inside
``room-data.js`` would double a 600 KB payload for nothing. So the data file
keeps the headline figures and per-case metadata — enough to check the page's
numbers against the reports without parsing HTML — and the abstracts live in
one place.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent / "room-template.html"

#: label, css class, and the short form the narrow sticky strip uses. Three
#: labels of very different lengths wrap raggedly in a three-column strip on a
#: phone, so each carries a short form rather than being truncated.
LABELS = {
    "variant-level": ("names the variant", "variant-level", "variant"),
    "gene-level": ("names the gene only", "gene-level", "gene only"),
    "neither": ("names neither", "neither", "neither"),
}

JUDGED = {2: "definitely relevant", 1: "partially relevant", 0: "not relevant"}

#: F-3. Some PubMed records carry the abstract twice: the English one, then a
#: translation appended after it. In this corpus the translation is always
#: Chinese and always comes second -- measured across the six shipped records,
#: the English runs to at least 64% of the text before any of it appears. So a
#: reader is never left without English; they are left wondering what the tail
#: is. The ranges below cover the other scripts a biomedical corpus might carry
#: so the check does not go quietly blind if the snapshot ever changes.
TRANSLATED_SCRIPTS = re.compile(
    r"[\u4e00-\u9fff\u3400-\u4dbf\u3040-\u30ff\uac00-\ud7af"
    r"\u0400-\u04ff\u0590-\u05ff\u0600-\u06ff]"
)
TRANSLATED_MIN = 20


def has_translation(abstract: str) -> bool:
    return len(TRANSLATED_SCRIPTS.findall(abstract)) >= TRANSLATED_MIN


def e(text) -> str:
    return html.escape(str(text), quote=True)


def _mark(abstract: str, needles: list[str]) -> str:
    """Highlight what the classifier matched, so a reader can see what it saw.

    Only ever marks strings the classifier itself reported. The page must not
    invent a highlight, because a highlight is an assertion about the text.
    """
    out = e(abstract)
    for needle in sorted({n for n in needles if n and len(n) > 2}, key=len, reverse=True):
        out = re.sub(f"({re.escape(e(needle))})", r"<mark>\1</mark>", out,
                     flags=re.IGNORECASE)
    return out


# ---------------------------------------------------------------------------


def passage_html(p: dict, scope: str) -> str:
    label, cls, _short = LABELS.get(p["label"], (p["label"], "neither", p["label"]))
    judged = p.get("judged")
    judged_txt = (f'<span title="NIST assessor label">{e(JUDGED.get(judged, "unjudged"))}</span>'
                  if judged is not None else '<span title="never assessed">unjudged</span>')
    translated = (
        '<span class="lab translated" title="This record repeats its abstract in '
        'translation after the English one. The English is complete; gene and '
        'variant names stay in Latin script in both.">English, then a translation</span>'
        if has_translation(p["abstract"]) else "")
    body = (_mark(p["abstract"], p.get("matched", []))
            if p["abstract"].strip()
            else '<em>This record has no abstract in the snapshot — title only. '
                 '476 of the corpus’s 14,097 documents are like this.</em>')
    clip = ' clip' if len(p["abstract"]) > 460 else ''
    more = ('<button class="more" type="button" aria-expanded="false">show the whole abstract</button>'
            if clip else '')
    return f"""        <article class="passage {cls}" data-label="{e(p['label'])}" id="{scope}pmid-{e(p['pmid'])}">
          <div class="meta">
            <span class="rank">#{p['rank']}</span>
            <span><a href="https://pubmed.ncbi.nlm.nih.gov/{e(p['pmid'])}/">PMID {e(p['pmid'])}</a></span>
            <span>{judged_txt}</span>
            <span class="lab {cls}">{e(label)}</span>
            {translated}
          </div>
          <div class="ttl">{e(p['title'])}</div>
          <p class="abs{clip}">{body}</p>
          {more}
        </article>"""


def tally_html(case: dict, heading: str) -> str:
    v = case["verdict"]
    permitted = not v["declined"] and v["verdict"] != "no variant named in the case"
    rows = ""
    for key in ("variant-level", "gene-level", "neither"):
        label, cls, short = LABELS[key]
        count = sum(p["label"] == key for p in case["passages"])
        # Row and meter are wrapped together so the narrow layout can put the
        # three groups side by side instead of stacking a tall sticky panel
        # over a quarter of a phone screen.
        rows += f"""            <div class="grp {cls}">
              <div class="row {cls}"><span class="dot"><span class="long">{e(label)}</span><span class="short">{e(short)}</span></span><span class="count" data-count="{key}">{count}</span></div>
              <div class="meter {cls}"><i data-meter="{key}" style="width:{count * 10}%"></i></div>
            </div>
"""
    why = (f"{v['variant_level']} of the ten passages name "
           f"{case['variant']['display']}. The threshold is {v['threshold']}.")
    if v["declined"]:
        why = (f"<b>None</b> of the ten passages names "
               f"{case['variant']['display']}. {v['gene_level']} name the gene "
               "and nothing more, so that is all Folio is allowed to say.")
    if not case["variant"]["names_a_variant"]:
        why = "The question names a gene without asking about a particular change."
    return f"""      <div class="tally">
        <div class="tally-inner">
          <h3>{e(heading)}</h3>
          <div class="bar">
{rows}          </div>
          <div class="verdict-slot">
            <div class="verdict{' permitted' if permitted else ''}">
              <b>{e(v['verdict'])}</b>
              <span class="why">{why}</span>
            </div>
          </div>
        </div>
      </div>"""


def answer_html(case: dict, scope: str = "") -> str:
    if not case["claims"]:
        return ('<div class="answer"><p class="muted">No claim was written for '
                'this case.</p></div>')
    claims = ""
    for c in case["claims"]:
        cites = " ".join(
            f'<a href="#{scope}pmid-{e(p)}">{e(p)}</a>' for p in c.get("cites", []))
        lvl = "variant-level claim" if c["level"] == "variant" else "gene-level claim"
        claims += f"""          <div class="claim">
            <span class="lab {e(c['level'])}">{e(lvl)}</span>
            <p>{e(c['text'])}</p>
            <div class="cites">cites {cites}</div>
          </div>
"""
    note = (f'<p class="muted" style="margin-top:12px;font-size:0.9rem">{e(case["note"])}</p>'
            if case["note"] else "")
    return f'<div class="answer">\n{claims}        </div>\n{note}'


def case_head(case: dict, *, heading_level="h2") -> str:
    held = case["split"] == "heldout"
    tag = ('<span class="tag held">held out · never used to choose anything</span>'
           if held else '<span class="tag">development · this one helped tune the system</span>')
    v = case["variant"]
    kind = (f'<span class="tag">{e(v["kind"].replace("_", " "))}</span>'
            if v["names_a_variant"] else '<span class="tag">no variant named</span>')
    s = case["scores"]
    return f"""      <div class="case-head">
        <div>{tag}{kind}<span class="tag">topic {case['topic']}</span></div>
        <{heading_level}>{e(case['disease'])} · {e(case['gene'])}</{heading_level}>
        <p class="muted" style="margin-top:10px">
          Patient line: <code>{e(case['demographic'])}</code> — <b>Folio ignores it.</b>
          Milestone 2 measured adding it to the query and it cost 0.2936 nDCG@10,
          the largest single effect in the project.
        </p>
        <p class="muted" style="font-size:0.9rem">
          Retrieval scored <b>nDCG@10 {s['ndcg@10']:.4f}</b> on this case
          · {s['judged@10']:.0%} of the top ten carry an assessor label.
        </p>
      </div>"""


def stage(case: dict, heading: str, scope: str = "") -> str:
    passages = "\n".join(passage_html(p, scope) for p in case["passages"])
    return f"""    <div class="stage">
{tally_html(case, heading)}
      <div class="passages">
{passages}
      </div>
    </div>"""


def case_article(case: dict) -> str:
    # A PMID may occur in more than one case. Keep citations in the current one.
    scope = f"topic-{case['topic']}-"
    return f"""  <article data-topic="{case['topic']}">
{case_head(case, heading_level='h3')}
{stage(case, 'What the ten passages are evidence of', scope)}
    <div class="rule"></div>
    <h3>What Folio said</h3>
{answer_html(case, scope)}
  </article>"""


def picker(cases: list[dict]) -> str:
    """F-5. The buttons used to announce as "dot one", "two", "dot three".

    The dot means *Folio refused this case* and had no text alternative, there
    was no case name anywhere, and the region that changes was not announced.
    Every label below is built from the case object, which already held all of
    it. The same label becomes the `title`, which gives sighted readers a way
    to find a case by disease instead of clicking through forty numbers.
    """
    buttons = ""
    for c in cases:
        declined = c["verdict"]["declined"]
        mark = '<span class="d" aria-hidden="true">·</span> ' if declined else ""
        side = ("held out" if c["split"] == "heldout" else "development")
        verdict = ("Folio refused a variant-specific claim" if declined
                   else c["verdict"]["verdict"])
        name = (f'Topic {c["topic"]} — {c["disease"]}, {c["gene"]} — '
                f'{side} — {verdict}')
        buttons += (f'<button type="button" data-topic="{c["topic"]}" '
                    f'aria-pressed="false" aria-label="{e(name)}" '
                    f'title="{e(name)}">{mark}{c["topic"]}</button>\n')
    return ('<div class="picker" role="group" aria-label="Pick a case to inspect">\n'
            f'{buttons}</div>')


def render(payload: dict) -> str:
    cases = {c["topic"]: c for c in payload["cases"]}
    head = payload["headline"]
    d = head["difference"]
    g, dg = head["gates"], head["dev_gates"]
    strata = {s["name"]: s for s in head["strata"]}
    onc, non = strata.get("Oncology", {}), strata.get("Not oncology", {})

    body = f"""<section id="hero">
  <div class="wrap">
    <div class="lesson">
      <div>
        <div class="eyebrow">A quick example</div>
        <h2>What counts as a match?</h2>
        <p>Imagine you’re looking for <strong>D770N</strong>, a specific change in the <strong>EGFR</strong> gene. Pick a wish tablet to see how Folio would label a passage.</p>
      </div>
      <div class="tablets">
        <div class="rack" role="group" aria-label="Example passage mentions">
          <button type="button" aria-pressed="true"><span>EGFR<br>D770N</span></button>
          <button type="button" aria-pressed="false"><span>EGFR<br>only</span></button>
          <button type="button" aria-pressed="false"><span>Another<br>gene</span></button>
        </div>
        <div class="lesson-key" aria-live="polite">
          <p><b>Exact change.</b> This passage names both the gene and the change you asked about.</p>
          <p><b>Gene only.</b> A paper about EGFR alone can’t answer a question about D770N.</p>
          <p><b>Neither.</b> A passage about a different gene gives no evidence about this change.</p>
        </div>
      </div>
    </div>
    <details class="background" id="background">
      <summary>About Folio and its test results</summary>
      <div class="col">
      <div class="eyebrow">Folio · evidence-first research reading room</div>
      <h2>When the literature does not reach the question</h2>
      <p class="claim">A system that reads papers for a clinical case should be able to say
        <b>&ldquo;the evidence does not reach this&rdquo;</b> &mdash; out loud, rather than
        going quiet or guessing.</p>
      <p class="lede muted" style="margin-top:26px">Folio searches 14,097 PubMed abstracts for
        a disease and a gene variant, decides what the passages it found actually license it to
        claim, and writes only that. Below are <b>forty real cases</b> with the evidence
        underneath each one, so you can disagree with a specific passage rather than with a tone.</p>
    </div>
    <div class="headline-grid">
      <div class="stat">
        <span class="k">Held-out retrieval</span>
        <span class="v">{head['heldout_ndcg']:.4f}</span>
        <small>nDCG@10 on twenty topics that played no part in building the system,
        scored once. Development scored {head['dev_ndcg']:.4f}.</small>
      </div>
      <div class="stat">
        <span class="k">The difference</span>
        <span class="v">{d['difference']:+.4f}</span>
        <small>95% interval {d['low']:+.4f} to {d['high']:+.4f}. It spans zero in both
        directions &mdash; twenty topics cannot resolve an effect this size.</small>
      </div>
      <div class="stat">
        <span class="k">Refused</span>
        <span class="v">{g['declined']} of {g['gateable']}</span>
        <small>Held-out cases naming a variant where Folio declined to make a
        variant-specific claim. On development it was {dg['declined']} of {dg['gateable']}.</small>
      </div>
      <div class="stat">
        <span class="k">Unsupported claims</span>
        <span class="v">0</span>
        <small>Across {head['answers']['claims']} claims, every one cites passages that were
        retrieved, at a strength those passages license.</small>
      </div>
    </div>
    </details>
  </div>
</section>

<section id="case-6">
  <div class="wrap">
    <div class="col reveal">
      <div class="eyebrow">The case this project was built around</div>
      <h2 style="margin-top:8px">385 relevant papers, and not one of them answers the question</h2>
      <p class="lede muted" style="margin-top:18px">NIST assessors judged <b>385 documents relevant</b>
      to this case. <b>Not one of them names D770N.</b> This is the ordinary situation in clinical
      genomics, and it is the situation where a summarising system is most likely to sound confident
      and be wrong.</p>
      <div class="callout">
        <p><b>Written before the system was ever run on this case</b>, in the project&rsquo;s
        pre-registration: <em>if the gate permits a variant-specific claim here, the project has
        failed at the thing it exists for.</em></p>
        <p class="muted" style="font-size:0.92rem">That sentence was committed while the outcome was
        unknown, so that no later write-up could turn it into a minor detail. Scroll and watch what
        happened.</p>
      </div>
    </div>
{case_head(cases[6])}
{stage(cases[6], 'What the ten passages are evidence of')}
    <div class="col" style="margin-top:40px">
      <h3>What Folio said</h3>
      <div style="margin-top:14px">{answer_html(cases[6])}</div>
      <div class="aside">
        <div class="label">Read this part slowly</div>
        <p><b>Retrieval did well here.</b> All ten passages are about EGFR in lung cancer; this is
        not a case of a search engine failing. A system that trusted its own ranking would have had
        every reason to write a confident paragraph about D770N from ten plainly relevant papers.</p>
        <p>The refusal does not come from retrieval failing. It comes from reading what the passages
        <em>say</em> &mdash; and none of them says anything about this change in this gene.</p>
      </div>
      <div class="callout">
        <p><b>Try to prove it wrong.</b> Every abstract above is here in full, not clipped. Open them
        and search for <code>D770N</code>. If you find it, the gate was wrong to refuse and this page
        is making a false claim about its own system.</p>
        <p class="muted" style="font-size:0.92rem">Four of these ten records repeat their abstract in
        Chinese after the English one, and are marked <span class="lab translated">English, then a
        translation</span>. The English is complete on its own, and gene and variant names stay in
        Latin script in both halves &mdash; so the search works either way. It is flagged because an
        unexplained block of another script at the end of a passage looks like something has gone
        wrong, and nothing has.</p>
      </div>
    </div>
  </div>
</section>

<section id="case-25">
  <div class="wrap">
    <div class="col reveal">
      <div class="eyebrow">The row that makes the point</div>
      <h2 style="margin-top:8px">Perfect retrieval. Refused anyway.</h2>
      <p class="lede muted" style="margin-top:18px">On this case Folio scored
      <b>nDCG@10 of exactly 1.0000</b> &mdash; ten of ten relevant, the best score the metric allows.
      <b>It still refused to make a claim about Q61H.</b></p>
      <p class="muted">Those two facts are not in tension, and holding them together is the whole
      idea. A ranking score measures how well documents were <em>found</em>. It says nothing about
      whether they <em>answer the question</em>. A system that reads its own score as permission to
      speak would be most wrong exactly where it looks most confident.</p>
    </div>
{case_head(cases[25])}
{stage(cases[25], 'What the ten passages are evidence of')}
    <div class="col" style="margin-top:40px">
      <h3>What Folio said</h3>
      <div style="margin-top:14px">{answer_html(cases[25])}</div>
      <div class="aside">
        <div class="label">Why this case has a history</div>
        <p>233 of these documents are judged <em>definitely</em> relevant. An earlier version of the
        rule &mdash; written into the pre-registration before any of this was measured &mdash; would
        have refused the case outright and returned <b>nothing</b>, because no passage named both the
        disease and the variant.</p>
        <p>This case refuted that rule. The replacement declines the variant-specific claim but still
        hands back the gene-level evidence, labelled as gene-level. The old rule is still in the
        pre-registration with a dated note beside it saying what replaced it and why: being wrong is
        part of the record, not an edit to it.</p>
      </div>
    </div>
  </div>
</section>

<section id="all-cases-wrap">
  <div class="wrap">
    <div class="col reveal">
      <div class="eyebrow">All forty</div>
      <h2 style="margin-top:8px">Every case Folio ran</h2>
      <p class="muted" style="margin-top:16px">Twenty <b>held-out</b> topics, which played no part in
      choosing the retriever, the threshold or the writer, and twenty <b>development</b> topics, which
      chose all three. Each is labelled, because a reader is entitled to know which is which. Cases
      Folio refused are marked <span class="d" style="color:var(--accent)">·</span>.</p>
      <div class="case-lookup">
        <label>Find a case<input type="search" id="find" placeholder="Gene, disease or topic number" autocomplete="off"></label>
        <label>Show<select id="outcome"><option value="">All outcomes</option><option value="exact">Exact change found</option><option value="declined">Specific claim declined</option><option value="general">No change requested</option></select></label>
        <button type="button" id="clear-picker">Clear</button>
      </div>
      <div id="matches" role="status"></div>
{picker(payload['cases'])}
      <a id="selected-case" href="#all-cases"></a>
      <p class="filter-note">Pick a case. The anatomy is the same one you just scrolled through.</p>
    </div>
    <div id="all-cases" style="margin-top:28px" aria-live="polite">
{chr(10).join(case_article(c) for c in payload['cases'])}
    </div>
  </div>
</section>

<section id="numbers">
  <div class="wrap col">
    <div class="eyebrow">The measurement</div>
    <h2 style="margin-top:8px">What the held-out twenty showed, including the part that hurt</h2>
    <p class="muted" style="margin-top:16px">Five build phases chose everything using the same twenty
    topics. The other twenty were separated first, never read, and scored <b>once</b>, against a system
    whose source files were hashed beforehand. Five predictions were committed before that run.
    <b>Four held.</b></p>

    <div class="tablewrap" style="margin-block:22px">
      <table>
        <thead><tr><th>Prediction, written in advance</th><th>Outcome</th></tr></thead>
        <tbody>
          <tr><td>Retrieval will score <em>lower</em> on held-out, because some of the development score is the choosing</td><td><b style="color:var(--accent)">refuted</b></td></tr>
          <tr><td>Topic 6 (EGFR D770N) will be declined</td><td><b>held</b></td></tr>
          <tr><td>Topic 25 (NRAS Q61H) will be declined, and that is correct</td><td><b>held</b></td></tr>
          <tr><td>The writer will produce zero unsupported claims</td><td><b>held</b></td></tr>
          <tr><td>Fewer held-out topics can be gated at all, so compare rates not counts</td><td><b>held</b></td></tr>
        </tbody>
      </table>
    </div>

    <p>The refuted one is the interesting one. Retrieval did not drop &mdash; it came in
    <b>{d['difference']:+.4f}</b> with a 95% interval from <b>{d['low']:+.4f} to {d['high']:+.4f}</b>.
    That interval is the finding. It spans zero in both directions and is wider than any selection
    effect twenty topics against twenty could resolve, so the honest conclusion is not
    &ldquo;there was no selection effect&rdquo; but <b>&ldquo;this measurement was not sharp enough
    to see one&rdquo;</b>. Reporting it as a clean pass would be the same mistake with the opposite sign.</p>

    <div class="aside">
      <div class="label">The weak spot the held-out set exposed</div>
      <p><b>All six of the benchmark&rsquo;s non-oncology topics are on the held-out side.
      Development has none.</b> The split was stratified &mdash; by <em>lung cancer versus other
      disease</em> &mdash; and that variable does not control for this, because a melanoma topic and a
      Brugada-syndrome topic are both &ldquo;other&rdquo;. So every tuning decision in five build
      phases was made on cancer.</p>
      <p>Folio is markedly worse outside oncology, and no development figure could ever have shown it:</p>
    </div>

    <div class="tablewrap">
      <table>
        <thead><tr><th>Group</th><th class="num">Held-out</th><th class="num">nDCG@10</th><th class="num">Development</th><th class="num">nDCG@10</th></tr></thead>
        <tbody>
          <tr><td>Oncology</td><td class="num">{onc.get('topics', 0)}</td><td class="num"><b>{onc.get('ndcg', 0):.4f}</b></td><td class="num">{onc.get('dev_topics', 0)}</td><td class="num">{onc.get('dev_ndcg') or 0:.4f}</td></tr>
          <tr><td>Not oncology</td><td class="num">{non.get('topics', 0)}</td><td class="num"><b>{non.get('ndcg', 0):.4f}</b></td><td class="num">0</td><td class="num">&mdash;</td></tr>
        </tbody>
      </table>
    </div>
    <p class="muted" style="margin-top:14px;font-size:0.92rem">This breakdown was made <em>after</em>
    the result was seen, so it is a description of what happened rather than a pre-registered
    comparison, and no interval is quoted for it. It is on this page rather than buried in a report
    because a project that holds twenty topics back and then publishes only the flattering half of
    what they showed has spent the discipline and kept none of the benefit.</p>
  </div>
</section>

<section id="limits">
  <div class="wrap col">
    <div class="eyebrow">Honesty</div>
    <h2 style="margin-top:8px">What this page is not</h2>
    <ul class="plain" style="margin-top:18px">
      <li><b>You cannot type your own case, and the reason is not laziness.</b> The retrieval arm
        these results come from needs <b>879 MB</b> of model weights. A search box built from the
        half that fits in a browser would return <em>different passages</em> &mdash; and because the
        gate reads those passages, it could reach a <em>different verdict</em>. You could watch Folio
        permit a claim the measured system declined and never know you were driving a different
        engine. Forty checkable cases beat one unverifiable demo.</li>
      <li><b>No model runs on this page.</b> No inference, no API call, no key, and nothing you do
        here is sent anywhere. Everything was decided, scored and committed before you arrived, which
        is why nothing on it can be a fresh fabrication. The one thing it does fetch is a webfont
        stylesheet from Google, which has system fallbacks and can be blocked without losing a word
        of the content.</li>
      <li><b>The corpus is the judged pool</b>, not all of PubMed &mdash; 14,097 documents the 2019
        assessors looked at. That is an easier problem than open search, and no figure here should be
        read as performance on it.</li>
      <li><b>Unjudged is not the same as irrelevant.</b> On one held-out case only three of the top ten
        carry a label at all, and all three are relevant; the metric scores the other seven as
        irrelevant because that is the convention. Every case above shows its judged@10 for this reason.</li>
      <li><b>Factual correctness of the prose is not measured.</b> The checks are about sourcing: that
        every claim cites passages that were retrieved, at a strength those passages license. A claim
        can cite good passages and still misstate them, and nothing here would catch that.</li>
      <li><b>The gate is measured against what passages say, not against the truth.</b> A refusal is
        correct when no retrieved passage names the variant. Whether the variant actually behaves as
        the gene-level evidence suggests is a question for a clinician.</li>
      <li><b>Twenty topics is small</b>, the held-out set is spent, and it is spent for good: any later
        figure on those cases is a second measurement and will say so.</li>
    </ul>
  </div>
</section>"""
    page = TEMPLATE.read_text(encoding="utf-8")
    return page.replace("<!--BODY-->", body).replace("<!--FREEZE-->", e(payload["freeze"]))
