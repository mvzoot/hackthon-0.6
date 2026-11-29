"""Turns REPORT.md into REPORT.html, an A4 page ready to print or save as PDF (Ctrl+P). Stdlib only.

    py make_report.py"""
import html
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))


def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)
    return re.sub(r"\*([^*]+)\*", r"<i>\1</i>", t)


def convert(md):
    out, rows, in_list = [], [], False

    def flush():
        nonlocal rows, in_list
        if rows:
            head, body = rows[0], rows[2:]
            out.append("<table><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr>"
                       + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body) + "</table>")
            rows = []
        if in_list:
            out.append(f"</{in_list}>")
            in_list = False

    for line in md.splitlines():
        s = line.strip()
        if s.startswith("|"):
            if in_list:
                out.append(f"</{in_list}>")
                in_list = False
            rows.append([c.strip() for c in s.strip("|").split("|")])
            continue
        m = re.match(r"(-|\d+\.) (.*)", s)
        if m:
            if rows:
                flush()
            tag = "ul" if m.group(1) == "-" else "ol"
            if in_list != tag:
                if in_list:
                    out.append(f"</{in_list}>")
                out.append(f"<{tag}>")
                in_list = tag
            out.append(f"<li>{inline(m.group(2))}</li>")
            continue
        flush()
        if s.startswith("## "):
            out.append(f"<h2>{inline(s[3:])}</h2>")
        elif s.startswith("# "):
            out.append(f"<h1>{inline(s[2:])}</h1>")
        elif s:
            out.append(f"<p>{inline(s)}</p>")
    flush()
    return "\n".join(out)


CSS = """@page{size:A4;margin:12mm 14mm}
body{font:9.1pt/1.32 'Segoe UI',Arial,sans-serif;color:#111;max-width:182mm;margin:0 auto}
h1{font-size:15pt;margin:0 0 4px}h2{font-size:11pt;margin:8px 0 3px;border-bottom:1px solid #ccc;padding-bottom:1px}
p{margin:3px 0}ul,ol{margin:2px 0;padding-left:16px}li{margin:1px 0}
table{border-collapse:collapse;margin:3px 0 4px;width:100%}th,td{border:1px solid #bbb;padding:1.5px 6px;text-align:left}
th{background:#f0f0f0}code{font-size:8.8pt;background:#f3f3f3;padding:0 2px}"""


def main():
    md = open(os.path.join(ROOT, "REPORT.md"), encoding="utf-8").read()
    page = f"<!doctype html><html><head><meta charset='utf-8'><title>AutoCorp report</title><style>{CSS}</style></head><body>{convert(md)}</body></html>"
    open(os.path.join(ROOT, "REPORT.html"), "w", encoding="utf-8").write(page)
    print("wrote REPORT.html (open it, Ctrl+P, Save as PDF, one A4 page)")


if __name__ == "__main__":
    main()
