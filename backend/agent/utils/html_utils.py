import re
from pathlib import Path

def extract_html(final_text: str) -> str:
    """Keep only the HTML document; the model sometimes adds a sentence or a ``` fence around it."""
    match = re.search(r"<!DOCTYPE html.*</html>", final_text, re.IGNORECASE | re.DOTALL)
    return match.group(0) if match else re.sub(r"^\s*```(?:html)?\s*|\s*```\s*$", "", final_text)

def inline_charts(html: str) -> str:
    """Replace each chart <iframe> with the chart's own <div>+<script>, loading plotly.js once in <head>."""
    CHART_CSS = ".chart { width: 100%; max-width: 920px; height: 540px; }"
    PROJECT_ROOT = Path(__file__).resolve().parent.parent
    plotly_scripts = set()

    def inline(m: re.Match) -> str:
        chart_file = PROJECT_ROOT / m.group(1)
        body = re.search(r"<body>(.*)</body>", chart_file.read_text(encoding="utf-8"), re.DOTALL).group(1)
        # The plotly.js <script src> goes to <head> once instead of once per chart
        script_tag = r'<script[^>]*\bsrc="[^"]*"[^>]*>\s*</script>'
        plotly_scripts.update(re.findall(script_tag, body))
        return f'<div class="chart">{re.sub(script_tag, "", body).strip()}</div>'

    html = re.sub(r'<iframe[^>]*?src="([^"]+)"[^>]*>\s*</iframe>', inline, html)
    if plotly_scripts:
        head = f"<style>{CHART_CSS}</style>\n" + "\n".join(sorted(plotly_scripts)) + "\n</head>"
        html = re.sub(r"</head>", lambda _: head, html, count=1, flags=re.IGNORECASE)
    return html