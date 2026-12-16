"""Tests on small synthetic pages. They copy the markup real sites use (MathJax 2,
MathJax 3, KaTeX, MathML) without copying any course content."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import html2md.pipeline as pipeline
from html2md import Profile, convert_html
from html2md.cli import run
from html2md.latex import latex_issues

FIXTURES = Path(__file__).parent / "fixtures"
BASE = "https://courses.example.edu/prob/lecture-2/"


def page(body: str, title: str = "T") -> str:
    return f"<html><head><title>{title}</title></head><body><main>{body}</main></body></html>"


def checks(result, severity="error"):
    return {i.check for i in result.issues if i.severity == severity}


# ---------------------------------------------------------------- full sample page

@pytest.fixture(scope="module")
def lecture():
    return convert_html((FIXTURES / "lecture.html").read_text(), base_url=BASE)


def test_lecture_passes_all_checks(lecture):
    assert lecture.status == "pass", [i.to_dict() for i in lecture.issues]


def test_lecture_drops_page_furniture(lecture):
    md = lecture.markdown
    for junk in ("Skip to content", "cookies", "Privacy", "Lecture 3", "Courses", "Home"):
        assert junk not in md


def test_lecture_math_sources(lecture):
    md = lecture.markdown
    assert "The conditional probability of $A$ given $B$ is" in md  # MathJax 2 inline
    assert "$$\nP(A \\mid B) = \\frac{P(A \\cap B)}{P(B)}\n$$" in md  # MathJax 2 display
    assert "$P(A \\cap B) = P(B)\\,P(A \\mid B)$" in md  # KaTeX inline
    assert "\\bigcap_{j<i} A_j" in md  # KaTeX display, entity decoded
    assert "$A_{1},\\ldots,A_{n}$" in md  # bare MathML through pandoc
    assert "for any event $B$" in md  # \( \) in text
    assert "P(A∣B)" not in md and "junk" not in md  # rendered output gone


def test_lecture_tables(lecture):
    md = lecture.markdown
    assert "| Event | Probability |" in md
    assert "Airplane present \\| detected" in md  # pipe in a cell escaped
    assert '<th rowspan="2">Hypothesis</th>' in md  # merged cells kept as HTML
    assert 'class="grid"' not in md  # attributes trimmed
    assert "<table>\n<tr>" in md and "\n\n<tr>" not in md  # no blank lines in the HTML block
    assert "This layout table only wraps" in md and md.count("<table") == 1


def test_lecture_code_figure_footnote(lecture):
    md = lecture.markdown
    assert "```python\nimport random\nhits = sum(random.random() < 0.05" in md
    assert "![Sequential tree diagram](https://courses.example.edu/images/tree.png)" in md
    assert "*Figure 1. The radar example as a tree.*" in md
    assert "any two events.[^1]" in md
    assert "[^1]: This holds even when $P(B)=0$ if both sides are read as zero." in md
    assert "↩" not in md


def test_lecture_misc(lecture):
    md = lecture.markdown
    assert "[previous lecture](https://courses.example.edu/prob/lecture-1/)" in md
    assert "MIT (Massachusetts Institute of Technology)" in md
    assert "[Embedded iframe: Lecture 2 video](https://www.youtube.com/embed/abc123)" in md
    assert "H<sub>2</sub>O and 2<sup>10</sup>" in md
    assert md.startswith("# Conditioning and Bayes' rule")


def test_deterministic():
    html = (FIXTURES / "lecture.html").read_text()
    assert convert_html(html, BASE).markdown == convert_html(html, BASE).markdown


# ---------------------------------------------------------------- math variants

def test_mathjax3_with_assistive_mathml():
    html = page('<p>Mean <mjx-container class="MathJax" jax="CHTML"><mjx-math>x̄</mjx-math>'
                '<mjx-assistive-mml><math><mover><mi>x</mi><mo>¯</mo></mover></math>'
                '</mjx-assistive-mml></mjx-container> here.</p>')
    r = convert_html(html)
    assert "$\\bar{x}$" in r.markdown or "$\\overline{x}$" in r.markdown, r.markdown
    assert r.status != "flagged"


def test_mathjax3_without_source_is_flagged():
    r = convert_html(page('<p>Value <mjx-container><mjx-math>x</mjx-math></mjx-container>.</p>'))
    assert r.status == "flagged"
    assert "latex" in checks(r)


def test_mathml_kept_as_html_without_pandoc(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _: None)
    r = convert_html(page("<p>Let <math><mi>x</mi></math> be real.</p>"))
    assert "<math><mi>x</mi></math>" in r.markdown


def test_dollar_math_only_when_enabled():
    html = page("<p>It costs $5 and $10, but $x_1 + x_2$ is math when enabled.</p>")
    assert "$x_1 + x_2$" not in convert_html(html).markdown  # escaped as prose
    md = convert_html(html, profile=Profile(dollar_math=True)).markdown
    assert "$x_1 + x_2$" in md and "$5 and $10" in md


def test_math_image_alt_text():
    r = convert_html(page('<p>See <img src="https://latex.codecogs.com/svg?x" alt="\\sqrt{2}"> now.</p>'))
    assert "See $\\sqrt{2}$ now." in r.markdown


def test_display_math_inside_list_item_keeps_indent():
    r = convert_html(page('<ul><li>First <script type="math/tex; mode=display">a^2+b^2</script> done</li>'
                          "<li>Second</li></ul>"))
    assert "- First\n\n  $$\n  a^2+b^2\n  $$\n\n  done" in r.markdown, r.markdown


def test_invalid_latex_is_flagged():
    r = convert_html(page('<p>Bad <script type="math/tex">\\frac{a}{b</script>.</p>'))
    assert r.status == "flagged" and "latex" in checks(r)


@pytest.mark.parametrize("tex,ok", [
    ("\\frac{a}{b}", True),
    ("\\left( x \\right)", True),
    ("\\leftarrow x \\rightarrow", True),
    ("\\{ a \\}", True),
    ("\\begin{aligned} a &= b \\end{aligned}", True),
    ("\\frac{a}{b", False),
    ("\\left( x", False),
    ("\\begin{cases} a", False),
    ("", False),
])
def test_latex_checks(tex, ok):
    assert (latex_issues(tex) == []) is ok


# ---------------------------------------------------------------- checks catch problems

def test_flattened_math_is_flagged():
    # What a page looks like when math was rendered to text with no source kept.
    r = convert_html(page("<p>We have P(A∣B)⁡ = P(A∩B)/P(B) here.</p>"))
    assert r.status == "flagged" and "math" in checks(r)


def test_coverage_failure_falls_back_to_raw_html(monkeypatch):
    real = pipeline.to_markdown

    def lossy(html: str) -> str:  # a converter bug that drops one sentence
        return real(html).replace("Fragile sentence survives.", "")

    monkeypatch.setattr(pipeline, "to_markdown", lossy)
    html = page("<h1>Notes</h1><p>Intro text that converts fine and has many ordinary words.</p>"
                "<p>Fragile sentence survives.</p>"
                "<p>Closing text that also converts fine with plenty of words.</p>")
    r = convert_html(html)
    assert r.forced_raw, r.issues
    assert "<p>Fragile sentence survives.</p>" in r.markdown
    assert "coverage" not in checks(r)
    assert r.status == "warnings"  # passed, with a note that a fallback happened


def test_missing_heading_is_flagged(monkeypatch):
    real = pipeline.to_markdown
    monkeypatch.setattr(pipeline, "to_markdown", lambda h: real(h).replace("## Two", "Two"))
    r = convert_html(page("<h1>One</h1><p>Text one.</p><h2>Two</h2><p>Text two.</p>"))
    assert "structure" in checks(r)


def test_bot_challenge_page_is_flagged():
    html = ("<html><head><title>Just a moment...</title></head><body>"
            "<p>Checking your browser before accessing the site.</p></body></html>")
    r = convert_html(html)
    assert r.status == "flagged" and "page" in checks(r)


def test_error_page_in_title_is_flagged():
    html = ("<html><head><title>404 Not Found</title></head><body>"
            "<h1>Not Found</h1><p>The requested URL was not found on this server.</p></body></html>")
    r = convert_html(html)
    assert r.status == "flagged" and "page" in checks(r)


def test_status_code_in_api_doc_is_not_an_error_page():
    body = ("<h1>Get machine by ID API</h1>" + "<p>" + "Retrieves a device by its ID. " * 40 + "</p>"
            "<h2>Response</h2><p>If the device exists - 200 OK. If not found - 404 Not Found.</p>")
    r = convert_html(page(body))
    assert "page" not in checks(r)


def test_error_words_in_long_article_title_are_not_an_error_page():
    html = ("<html><head><title>Troubleshoot resource access denied in Privileged Identity "
            "Management - Microsoft Entra ID</title></head><body><h1>Troubleshoot access</h1>"
            "<p>" + "Assign the role to the service principal. " * 20 + "</p></body></html>")
    r = convert_html(html)
    assert "page" not in checks(r, "error")


def test_short_page_gets_warning_only():
    r = convert_html(page("<p>Short but real.</p>"))
    assert r.status == "warnings" and "page" in checks(r, "warning")


# ---------------------------------------------------------------- extraction

def test_main_content_chosen_over_chrome():
    html = ("<html><body><nav>Menu Menu Menu</nav>"
            "<div id='content'><h1>Real</h1><p>" + "word " * 50 + "</p></div>"
            "<footer>Footer text</footer></body></html>")
    md = convert_html(html).markdown
    assert md.startswith("# Real") and "Menu" not in md and "Footer" not in md


def test_profile_selector_and_removal():
    html = page("<div class='body'><p>Keep me.</p><p class='promo-box x'>Buy now.</p></div>"
                "<div class='other'><p>" + "other " * 80 + "</p></div>")
    md = convert_html(html, profile=Profile(main_selector=".body", remove_selectors=[".x"])).markdown
    assert md.strip() == "Keep me."


def test_code_with_backticks_and_language():
    r = convert_html(page('<pre><code class="lang-js">const s = `a ``` b`;</code></pre>'))
    assert r.markdown.startswith("````js\nconst s = `a ``` b`;\n````")


def test_cell_with_list_makes_table_complex():
    r = convert_html(page("<table><tr><th>A</th><th>B</th></tr>"
                          "<tr><td><ul><li>x</li></ul></td><td>y</td></tr></table>"))
    assert "<table>" in r.markdown and r.status != "flagged"


# ---------------------------------------------------------------- command line

def test_cli_writes_files_and_skips_unchanged(tmp_path, capsys):
    src = FIXTURES / "lecture.html"
    out = tmp_path / "web"
    assert run([str(src), "--base-url", BASE, "--out", str(out)]) == 0
    folder = out / "courses.example.edu-prob-lecture-2"
    md = (folder / "page.md").read_text()
    assert md.startswith("---\ntitle: ") and 'status: "pass"' in md
    assert (folder / "source.html").read_text() == src.read_text()
    report = json.loads((folder / "report.json").read_text())
    assert report["status"] == "pass" and report["stats"]["fragments"]["math"] >= 7

    assert run([str(src), "--base-url", BASE, "--out", str(out)]) == 0
    assert "skip" in capsys.readouterr().out


# ---------------------------------------------------------------- pandoc pages (found in stress testing)

@pytest.mark.parametrize("name", ["pandoc_mathjax.html", "pandoc_mathml.html"])
def test_pandoc_page(name):
    r = convert_html((FIXTURES / name).read_text())
    md = r.markdown
    assert r.status != "flagged", [i.to_dict() for i in r.issues]
    assert "```python\nimport numpy as np" in md  # class="sourceCode python"
    assert "$\\mathbf{E}[aX+b] = a\\mathbf{E}[X]+b$" in md
    assert "| Binomial($n,p$) | $\\binom{n}{k}p^k(1-p)^{n-k}$ | $np$ |" in md
    assert "[^1]: This is sometimes called the *expected value rule*." in md  # footnotes in <aside>
    assert "\n---\n" not in md  # footnote separator removed with its section


def test_mathjax_and_mathml_versions_agree():
    a = convert_html((FIXTURES / "pandoc_mathjax.html").read_text()).markdown
    b = convert_html((FIXTURES / "pandoc_mathml.html").read_text()).markdown
    norm = lambda s: " ".join(s.split())  # noqa: E731  (pandoc wraps TeX source lines differently)
    assert norm(a) == norm(b)


def test_layout_table_with_colspan_is_unwrapped():
    r = convert_html(page('<table><tr><td colspan="2"><strong>Functions</strong></td></tr>'
                          "<tr><td>&nbsp;</td><td><p>dump(obj) writes JSON.</p></td></tr></table>"))
    assert "<table" not in r.markdown and "dump(obj) writes JSON." in r.markdown


def test_cleaning_that_removes_link_targets_is_flagged():
    html = page('<p>Claim.<a href="#n1">1</a></p><p>' + "words " * 90 + "</p>"
                '<div class="sidebar"><p id="n1">The note text.</p></div>')
    r = convert_html(html)
    assert "cleaning" in checks(r)


# ---------------------------------------------------------------- doc-site patterns (found on Microsoft Learn)

def test_callouts_become_alert_blockquotes():
    r = convert_html(page('<div class="IMPORTANT"><p>Important</p><p>Back up first.</p></div>'
                          '<div class="admonition warning"><p class="admonition-title">Warning</p>'
                          "<p>Hot surface.</p></div>"
                          '<div class="alert"><p class="alert-title">Heads up</p><p>Custom title.</p></div>'))
    md = r.markdown
    assert "> [!IMPORTANT]\n>\n> Back up first." in md
    assert "> [!WARNING]\n>\n> Hot surface." in md
    assert "> **Heads up**\n>\n> Custom title." in md
    assert "\nImportant\n" not in md


def test_feedback_widgets_and_empty_menus_removed():
    html = page('<details><summary title="More actions"> </summary><div><hr></div></details>'
                "<h1>Title</h1><p>Body text.</p>"
                '<section id="site-user-feedback-footer"><h2>Feedback</h2><p>Was this page helpful?</p></section>'
                "<details><summary>Show more</summary><p>Hidden detail.</p></details>")
    md = convert_html(html).markdown
    assert "Feedback" not in md and "helpful" not in md and "More actions" not in md
    assert "Hidden detail." in md  # a details block with real content stays


def test_headings_named_like_furniture_are_kept():
    # Heading ids are anchors made from the heading text, so they can look like furniture words.
    body = "words " * 90
    html = page(f"<h1>Title</h1><p>{body}</p>"
                '<h3 id="feedback-for-alerts-triaged">Feedback for alerts triaged</h3><p>Give feedback.</p>'
                '<h2 id="related-content">Related content</h2><ul><li><a href="https://x.org/a">A</a></li></ul>'
                '<section id="sharing"><h2>Sharing</h2><p>Share a file.</p></section>'
                '<section id="site-feedback"><h2>Feedback</h2><p>Was this page helpful?</p></section>')
    md = convert_html(html).markdown
    for kept in ("### Feedback for alerts triaged", "## Related content", "[A](https://x.org/a)",
                 "## Sharing", "Share a file."):
        assert kept in md
    assert "helpful" not in md


def test_backslash_before_pipe_keeps_table_cell():
    r = convert_html(page("<table><tr><th>A</th><th>B</th></tr>"
                          "<tr><td>code</td><td><code>&lt;MDEP\\|EXO&gt;</code></td></tr>"
                          "<tr><td>plain</td><td>left \\| right</td></tr></table>"))
    assert "| code | `<MDEP\\|EXO>` |" in r.markdown
    assert "| plain | left \\\\\\| right |" in r.markdown


def test_table_inside_callout_is_counted():
    r = convert_html(page('<div class="IMPORTANT"><p>Important</p><p>Compare:</p>'
                          "<table><tr><th>Query</th><th>Behavior</th></tr>"
                          "<tr><td>a b</td><td>a OR b</td></tr></table></div>"))
    assert "> | a b | a OR b |" in r.markdown
    assert "counts" not in checks(r)


def test_line_breaks_in_cells_keep_markdown_table():
    r = convert_html(page("<table><tr><th>Role</th><th>Groups</th></tr>"
                          "<tr><td>Admin</td><td>One<br><br>Two</td></tr>"
                          "<tr><td>Reader</td><td><p>Three</p><p>Four</p></td></tr></table>"))
    assert "| Admin | One<br><br>Two |" in r.markdown
    assert "| Reader | Three<br>Four |" in r.markdown
    assert r.status != "flagged"


def test_learn_profile_strips_page_chrome():
    from html2md.profiles import profile_for
    html = ("<html><body><main id='main'><div data-main-column>"
            "<div id='article-header'><a href='/'>Breadcrumb</a></div>"
            "<h1>Topic</h1><p>" + "Real body text. " * 20 + "</p>"
            "<div id='article-metadata-footer'>Last updated on 2026-05-15</div>"
            "</div></main></body></html>")
    url = "https://learn.microsoft.com/en-us/purview/topic"
    md = convert_html(html, base_url=url, profile=profile_for(url)).markdown
    assert md.startswith("# Topic") and "Breadcrumb" not in md and "Last updated" not in md


def test_hidden_tab_panels_are_kept_and_labelled():
    html = page('<div class="tabGroup"><ul role="tablist">'
                '<li><a role="tab" href="#p1" aria-controls="p1">Windows</a></li>'
                '<li><a role="tab" href="#p2" aria-controls="p2">macOS</a></li></ul>'
                '<section id="p1" role="tabpanel"><p>Run setup.exe.</p></section>'
                '<section id="p2" role="tabpanel" hidden="hidden" aria-hidden="true"><p>Run setup.pkg.</p></section></div>')
    r = convert_html(html)
    md = r.markdown
    assert "**Tab: Windows**\n\nRun setup.exe." in md
    assert "**Tab: macOS**\n\nRun setup.pkg." in md
    assert "cleaning" not in checks(r)


def test_angle_bracket_placeholders_are_escaped():
    r = convert_html(page("<p>Run Get-User -Identity &lt;upn&gt; for &lt;duration&gt; days.</p>"
                          "<pre><code>Get-User &lt;upn&gt;</code></pre>"))
    assert "Get-User -Identity \\<upn> for \\<duration> days." in r.markdown
    assert "```\nGet-User <upn>\n```" in r.markdown  # code stays literal
    assert "leftovers" not in checks(r)


def test_zero_width_space_is_noise_not_math():
    r = convert_html(page("<p>Risk level​ is set.</p>"))
    assert "​" not in r.markdown and "math" not in checks(r)


def test_word_count_includes_code():
    r = convert_html(page("<h1>Sites</h1><pre><code>" + "\n".join(f"*.site{i}.com" for i in range(200)) + "</code></pre>"))
    assert "page" not in checks(r, "warning")


def test_headings_made_of_inline_code_are_counted():
    r = convert_html(page("<h1>CLI reference</h1><p>Intro text for the command.</p>"
                          "<h2><code>cleanup blueprint</code></h2><p>Removes a blueprint.</p>"
                          "<h3><code>blueprint</code> options</h3><p>Options follow.</p>"))
    assert "## `cleanup blueprint`" in r.markdown
    assert "structure" not in checks(r) and "structure" not in checks(r, "warning")


def test_image_only_heading_becomes_paragraph():
    r = convert_html(page("<h1>Search jobs</h1><p>How to start a search job in the portal.</p>"
                          "<ol><li><p>Open the search page.</p>"
                          "<h2 id='section'><a href='/a.png'><img src='/a.png' alt='Search page'></a></h2></li>"
                          "<li><p>Select Start.</p></li></ol>"
                          "<h2>Related content</h2><p>More links.</p>"))
    assert "## [![Search page]" not in r.markdown
    assert "![Search page](" in r.markdown
    assert "structure" not in checks(r)


def test_headings_inside_list_items_are_counted():
    r = convert_html(page("<h1>Hub</h1><p>Links to related services for admins.</p>"
                          "<ul><li><h3><a href='/a'>Work IQ</a></h3><p>Context for agents.</p></li>"
                          "<li><h3><a href='/b'>Plugins hub</a></h3><p>Find plugins.</p></li></ul>"))
    assert "structure" not in checks(r)
