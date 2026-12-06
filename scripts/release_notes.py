"""Release notes (PDF + Markdown, Russian and English) for one merged pull request.

Run by the CD workflow after a merge into main. Everything that can be measured
(version, date, commits, image tag, chart version, tests) is filled in automatically;
the human part comes from the PR description, written in the template
.github/pull_request_template.md:

    ### summary
    ru: ...
    en: ...
    ### new          (also: changed, fixed, devops, known)
    - ru: Title — description
      en: Title — description

Usage:
    python scripts/release_notes.py --pr pr.json --commits commits.json \
        --version 0.4.0 --image-tag sha-1a2b3c4 --chart 0.1.1 --tests 101 --out dist/
"""
import argparse
import datetime as dt
import json
import re
from pathlib import Path

SECTIONS = ("new", "changed", "fixed", "devops", "known")

TEXT = {
    "ru": {
        "title": "Тропа — Release Notes", "sub": "Версия {v} · {t}",
        "attrs": "Атрибут", "value": "Значение", "product": "Продукт",
        "product_v": "Tropa (Тропа) — планировщик пеших маршрутов по городу",
        "version": "Версия релиза", "date": "Дата релиза", "type": "Тип релиза",
        "pr": "Pull request", "author": "Автор", "branch": "Ветка", "merge": "Merge-коммит",
        "image": "Docker-образ", "chart": "Helm chart", "quality": "Качество",
        "quality_v": "{n} автотестов · CI зелёный (обязателен для merge) · Trivy без CRITICAL",
        "env": "Окружения", "env_v": "Production: Render · Kubernetes: ArgoCD следит за helm/tropa",
        "deploy": "Деплой в Kubernetes", "deploy_v": "PR, меняющий backend.image.tag на {tag}",
        "summary": "Summary", "no_summary": "Описание не заполнено в PR.",
        "new": "Новые функции", "changed": "Изменения", "fixed": "Исправленные ошибки",
        "devops": "DevOps и инфраструктура", "known": "Известные ограничения",
        "commits": "Коммиты", "id": "ID", "kind": "Тип", "desc": "Описание",
        "kinds": {"new": "Новое", "changed": "Изменение", "fixed": "Исправление",
                  "devops": "DevOps", "known": "Ограничение"},
        "types": {"major": "Major: несовместимые изменения", "minor": "Minor: новые функции",
                  "patch": "Patch: исправления"},
        "count": "Количество", "category": "Категория", "footer": "Тропа · Release Notes v{v} · {d}",
    },
    "en": {
        "title": "Tropa — Release Notes", "sub": "Version {v} · {t}",
        "attrs": "Attribute", "value": "Value", "product": "Product",
        "product_v": "Tropa — city walk planner",
        "version": "Release version", "date": "Release date", "type": "Release type",
        "pr": "Pull request", "author": "Author", "branch": "Branch", "merge": "Merge commit",
        "image": "Docker image", "chart": "Helm chart", "quality": "Quality",
        "quality_v": "{n} automated tests · CI green (required to merge) · Trivy: no CRITICAL",
        "env": "Environments", "env_v": "Production: Render · Kubernetes: ArgoCD follows helm/tropa",
        "deploy": "Deploy to Kubernetes", "deploy_v": "PR that sets backend.image.tag to {tag}",
        "summary": "Summary", "no_summary": "No description in the PR.",
        "new": "New features", "changed": "Changes", "fixed": "Bug fixes",
        "devops": "DevOps and infrastructure", "known": "Known limitations",
        "commits": "Commits", "id": "ID", "kind": "Type", "desc": "Description",
        "kinds": {"new": "New", "changed": "Change", "fixed": "Fix", "devops": "DevOps",
                  "known": "Limitation"},
        "types": {"major": "Major: breaking changes", "minor": "Minor: new features",
                  "patch": "Patch: fixes"},
        "count": "Count", "category": "Category", "footer": "Tropa · Release Notes v{v} · {d}",
    },
}
ID_PREFIX = {"new": "NF", "changed": "CH", "fixed": "BUG", "devops": "OPS", "known": "LIM"}
COLORS = {"new": "#2E7D32", "changed": "#1565C0", "fixed": "#C62828", "devops": "#6A1B9A",
          "known": "#8D6E00"}


# --- Parsing the PR description ----------------------------------------------

def parse_body(body: str) -> dict:
    """{"summary": {"ru": str, "en": str}, "new": [{"ru": str, "en": str}, ...], ...}"""
    notes: dict = {"summary": {"ru": "", "en": ""}, **{s: [] for s in SECTIONS}}
    section = None
    for raw in (body or "").splitlines():
        line = raw.strip()
        head = re.match(r"^#{2,4}\s*([A-Za-z]+)", line)
        if head:
            name = head.group(1).lower()
            section = name if name in notes else None
            continue
        if section is None or not line or line.startswith("<!--"):
            continue
        item = re.match(r"^(?:-\s*)?(ru|en)\s*:\s*(.*)$", line, re.IGNORECASE)
        if not item:
            continue
        lang, text = item.group(1).lower(), item.group(2).strip()
        if not text:
            continue
        if section == "summary":
            notes["summary"][lang] = (notes["summary"][lang] + " " + text).strip()
        elif line.startswith("-") or not notes[section] or lang in notes[section][-1]:
            notes[section].append({lang: text})        # "- ru:" starts a new item
        else:
            notes[section][-1][lang] = text           # "en:" completes the last one
    return notes


def next_version(last: str, labels: list[str], notes: dict) -> tuple[str, str]:
    """Semver bump: label major/minor/patch wins, else minor if there are new features."""
    major, minor, patch = (int(x) for x in last.lstrip("v").split("."))
    kind = next((k for k in ("major", "minor", "patch") if k in labels), None)
    kind = kind or ("minor" if notes["new"] else "patch")
    if kind == "major":
        return f"{major + 1}.0.0", kind
    if kind == "minor":
        return f"{major}.{minor + 1}.0", kind
    return f"{major}.{minor}.{patch + 1}", kind


def split_title(text: str) -> tuple[str, str]:
    """'Offline maps — saved in the phone' -> ('Offline maps', 'saved in the phone')."""
    for sep in (" — ", " - ", ": "):
        start = 0
        while (i := text.find(sep, start)) >= 0:
            head = text[:i]
            # A dash inside a quoted title («Moscow — a region») is not the separator
            if head.count("«") == head.count("»") and head.count('"') % 2 == 0:
                return head.strip(), text[i + len(sep):].strip()
            start = i + len(sep)
    return text, ""


def pick(item: dict, lang: str) -> str:
    """Text of an item in this language; the other language if only that one is filled."""
    return item.get(lang) or item.get("en" if lang == "ru" else "ru") or ""


# --- Markdown (GitHub Release body) ------------------------------------------

def markdown(info: dict, notes: dict, lang: str) -> str:
    t = TEXT[lang]
    out = [f"## {t['title']} v{info['version']}", "",
           f"**{t['date']}:** {info['date']} · **{t['type']}:** {t['types'][info['kind']]} · "
           f"**{t['pr']}:** #{info['pr']} {info['pr_title']}", "",
           pick(notes["summary"], lang) or t["no_summary"], ""]
    for sec in SECTIONS:
        if notes[sec]:
            out.append(f"### {t[sec]}")
            for i, item in enumerate(notes[sec], 1):
                head, tail = split_title(pick(item, lang))
                out.append(f"- **{ID_PREFIX[sec]}-{i:02d} {head}**" + (f" — {tail}" if tail else ""))
            out.append("")
    out.append(f"**{t['image']}:** `yuraodegov/tropa-backend:{info['image_tag']}` · "
               f"**{t['chart']}:** `{info['chart']}`")
    return "\n".join(out) + "\n"


# --- PDF ---------------------------------------------------------------------

def pdf(info: dict, notes: dict, lang: str, path: Path) -> None:
    # Imported here: the Markdown part and the tests need no reportlab
    # pylint: disable=import-outside-toplevel
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    font_dir = Path("/usr/share/fonts/truetype/dejavu")
    pdfmetrics.registerFont(TTFont("DV", str(font_dir / "DejaVuSans.ttf")))   # Cyrillic + Hebrew
    pdfmetrics.registerFont(TTFont("DVB", str(font_dir / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFontFamily("DV", normal="DV", bold="DVB", italic="DV", boldItalic="DVB")

    green, muted, light, border = (colors.HexColor(c) for c in ("#2E7D32", "#5f6b5e", "#eef5ec", "#c9d3c7"))
    st = {
        "title": ParagraphStyle("t", fontName="DVB", fontSize=22, leading=27, textColor=green),
        "sub": ParagraphStyle("s", fontName="DV", fontSize=11, leading=15, textColor=muted, spaceAfter=8),
        "h": ParagraphStyle("h", fontName="DVB", fontSize=14, leading=19, textColor=green,
                            spaceBefore=12, spaceAfter=5, keepWithNext=1),
        "b": ParagraphStyle("b", fontName="DV", fontSize=9.6, leading=13.2),
        "bb": ParagraphStyle("bb", fontName="DVB", fontSize=9.6, leading=13.2),
        "sm": ParagraphStyle("sm", fontName="DV", fontSize=8.3, leading=11, textColor=muted),
        "tag": ParagraphStyle("tag", fontName="DVB", fontSize=7.4, leading=10,
                              textColor=colors.white, alignment=1),
    }
    t = TEXT[lang]
    width = 17 * cm

    def esc(text: str) -> str:
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def para(text: str, style: str = "b") -> Paragraph:
        return Paragraph(text, st[style])

    def grid(rows, widths):
        table = Table(rows, colWidths=widths, repeatRows=1)
        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, border), ("BACKGROUND", (0, 0), (-1, 0), light),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        return table

    def tag(sec: str):
        cell = Table([[para(t["kinds"][sec], "tag")]], colWidths=[2.5 * cm])
        cell.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(COLORS[sec])),
                                  ("TOPPADDING", (0, 0), (-1, -1), 2),
                                  ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        return cell

    attrs = [
        (t["product"], t["product_v"]),
        (t["version"], f"<b>{info['version']}</b>"),
        (t["date"], info["date"]),
        (t["type"], t["types"][info["kind"]]),
        (t["pr"], f"#{info['pr']} — {esc(info['pr_title'])}"),
        (t["author"], esc(info["author"])),
        (t["branch"], f"{esc(info['branch'])} → main"),
        (t["merge"], info["sha"][:7]),
        (t["image"], f"yuraodegov/tropa-backend:{info['image_tag']}"),
        (t["chart"], f"oci://registry-1.docker.io/yuraodegov/tropa · {info['chart']}"),
        (t["quality"], t["quality_v"].format(n=info["tests"])),
        (t["env"], t["env_v"]),
        (t["deploy"], t["deploy_v"].format(tag=info["image_tag"])),
    ]
    story = [para(t["title"], "title"),
             para(t["sub"].format(v=info["version"], t=t["types"][info["kind"]]), "sub"),
             grid([[para(t["attrs"], "bb"), para(t["value"], "bb")]]
                  + [[para(k), para(v)] for k, v in attrs], [4.2 * cm, 12.8 * cm])]

    story.append(para(f"1. {t['summary']}", "h"))
    summary = Table([[para(esc(pick(notes["summary"], lang)) or t["no_summary"])]], colWidths=[width])
    summary.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), light),
                                 ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                                 ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    story += [summary, Spacer(1, 4)]
    counts = [[para(t["category"], "bb"), para(t["count"], "bb")]]
    counts += [[para(t[sec]), para(str(len(notes[sec])))] for sec in SECTIONS if notes[sec]]
    if len(counts) > 1:
        story.append(grid(counts, [8.5 * cm, 8.5 * cm]))

    number = 2
    for sec in SECTIONS:
        if not notes[sec]:
            continue
        story.append(para(f"{number}. {t[sec]}", "h"))
        number += 1
        rows = [[para(t["id"], "bb"), para(t["kind"], "bb"), para(t["desc"], "bb")]]
        for i, item in enumerate(notes[sec], 1):
            head, tail = split_title(esc(pick(item, lang)))
            rows.append([para(f"{ID_PREFIX[sec]}-{i:02d}", "bb"), tag(sec),
                         para(f"<b>{head}</b>" + (f"<br/>{tail}" if tail else ""))])
        story.append(grid(rows, [1.9 * cm, 2.75 * cm, 12.35 * cm]))

    if info["commits"]:
        story.append(para(f"{number}. {t['commits']}", "h"))
        story.append(grid([[para("SHA", "bb"), para(t["desc"], "bb")]]
                          + [[para(c["sha"][:7], "sm"), para(esc(c["message"]))] for c in info["commits"]],
                          [2.2 * cm, 14.8 * cm]))

    footer = t["footer"].format(v=info["version"], d=info["date"])

    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFont("DV", 8)
        canvas.setFillColor(muted)
        canvas.drawString(2 * cm, 1.2 * cm, footer)
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, str(doc.page))
        canvas.restoreState()

    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                      topMargin=1.6 * cm, bottomMargin=1.8 * cm,
                      title=f"{t['title']} v{info['version']}").build(
                          story, onFirstPage=on_page, onLaterPages=on_page)


# --- CLI -----------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pr", required=True, help="PR JSON from the GitHub API")
    ap.add_argument("--commits", required=True, help="PR commits JSON from the GitHub API")
    ap.add_argument("--last-version", default="0.3.0", help="latest release tag, e.g. v0.3.0")
    ap.add_argument("--image-tag", required=True)
    ap.add_argument("--chart", required=True)
    ap.add_argument("--tests", default="?")
    ap.add_argument("--out", default="dist")
    args = ap.parse_args()

    pr = json.loads(Path(args.pr).read_text(encoding="utf-8"))
    commits = json.loads(Path(args.commits).read_text(encoding="utf-8"))
    notes = parse_body(pr.get("body") or "")
    labels = [lb["name"].lower() for lb in pr.get("labels", [])]
    version, kind = next_version(args.last_version, labels, notes)
    info = {
        "version": version, "kind": kind,
        "date": dt.datetime.now(dt.timezone.utc).strftime("%d.%m.%Y"),
        "pr": pr["number"], "pr_title": pr["title"], "author": pr["user"]["login"],
        "branch": pr["head"]["ref"], "sha": pr.get("merge_commit_sha") or "",
        "image_tag": args.image_tag, "chart": args.chart, "tests": args.tests,
        "commits": [{"sha": c["sha"], "message": c["commit"]["message"].splitlines()[0]}
                    for c in commits],
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for lang in ("ru", "en"):
        pdf(info, notes, lang, out / f"Tropa_release_notes_v{version}_{lang}.pdf")
        (out / f"RELEASE_NOTES_{lang}.md").write_text(markdown(info, notes, lang), encoding="utf-8")
    print(version)   # the workflow reads the new version from stdout


if __name__ == "__main__":
    main()
