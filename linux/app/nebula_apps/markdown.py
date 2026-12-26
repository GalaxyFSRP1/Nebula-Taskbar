"""Markdown lab: write Markdown on the left and see the page on the right, with a word count and copyable HTML."""

import html
import os
import re
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QPlainTextEdit, QSplitter, QTextBrowser, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import NebulaWindow, art, button, label, look, read_json, toast, write_json

DATA = "markdown.json"
MOST = 2_000_000  # letters

SAMPLE = """# Markdown lab

Write on the left, read on the right. Everything updates as you type.

## What it understands

- **Bold**, *italic*, ~~strikethrough~~ and `inline code`
- [Links](https://example.com) that open in your browser
- Lists, quotes, tables and code blocks
- Task lists like this one:
  - [x] Write a README
  - [ ] Share it with a friend

> Good writing is clear thinking made visible.

| Shortcut | What it does |
| --- | --- |
| `#` | A heading |
| `**text**` | Bold text |
| `- item` | A list |

```python
def hello(name: str) -> str:
    return f"Hello, {name}!"
```

1. Write it down
2. Preview it
3. Copy the HTML
"""

FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})\s*([\w+#.-]*)\s*$")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
RULE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
ITEM = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
QUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")
TABLE_GAP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")
TASK = re.compile(r"^\[([ xX])\]\s+(.*)$")
INLINE_CODE = re.compile(r"`([^`\n]+)`")
LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
BOLD_STAR = re.compile(r"\*\*([^*\n]+)\*\*")
BOLD_LINE = re.compile(r"__([^_\n]+)__")
ITALIC_STAR = re.compile(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])")
ITALIC_LINE = re.compile(r"(?<![\w_])_([^_\n]+)_(?![\w_])")
STRIKE = re.compile(r"~~([^~\n]+)~~")


def escape_html(text: str) -> str:
    return html.escape(text, quote=True)


def _safe_url(url: str) -> str:
    clean = url.strip()
    low = clean.lower()
    if low.startswith(("http://", "https://", "mailto:", "#", "/", "./", "../")):
        return clean
    return ""


def _split_row(line: str) -> list[str]:
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|") and not text.endswith("\\|"):
        text = text[:-1]
    cells: list[str] = []
    buf: list[str] = []
    escaped = False
    for ch in text:
        if escaped:
            buf.append(ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == "|":
            cells.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    cells.append("".join(buf))
    return cells


def inline(text: str) -> str:
    """One line or paragraph of Markdown as safe HTML. Raw HTML is always shown as text."""
    codes: list[str] = []
    links: list[tuple[str, str]] = []

    def keep_code(match: re.Match[str]) -> str:
        codes.append(match.group(1))
        return f"\x00{len(codes) - 1}\x00"

    def keep_link(match: re.Match[str]) -> str:
        links.append((match.group(1), _safe_url(match.group(2))))
        return f"\x01{len(links) - 1}\x01"

    text = INLINE_CODE.sub(keep_code, text)
    text = LINK.sub(keep_link, text)
    out = escape_html(text)
    out = BOLD_STAR.sub(r"<strong>\1</strong>", out)
    out = BOLD_LINE.sub(r"<strong>\1</strong>", out)
    out = ITALIC_STAR.sub(r"<em>\1</em>", out)
    out = ITALIC_LINE.sub(r"<em>\1</em>", out)
    out = STRIKE.sub(r"<del>\1</del>", out)
    out = out.replace("\\\n", "<br>\n").replace("  \n", "<br>\n")

    for index, (text_, href) in enumerate(links):
        inside = escape_html(text_)
        inside = BOLD_STAR.sub(r"<strong>\1</strong>", inside)
        inside = ITALIC_STAR.sub(r"<em>\1</em>", inside)
        token = f"\x01{index}\x01"
        if href:
            out = out.replace(token, f'<a href="{escape_html(href)}">{inside}</a>')
        else:
            out = out.replace(token, inside)
    for index, code in enumerate(codes):
        out = out.replace(f"\x00{index}\x00", f"<code>{escape_html(code)}</code>")
    return out


def _starts_block(lines: list[str], at: int) -> bool:
    line = lines[at]
    if FENCE.match(line) or HEADING.match(line) or RULE.match(line) or QUOTE.match(line) or ITEM.match(line):
        return True
    if "|" in line and at + 1 < len(lines) and TABLE_GAP.match(lines[at + 1]) and "|" in lines[at + 1]:
        return True
    return False


def _align(aligns: list[str], index: int) -> str:
    if index >= len(aligns) or not aligns[index]:
        return ""
    return f' style="text-align: {aligns[index]}"'


def render_markdown(text: str) -> str:
    """Markdown to an HTML fragment: headings, lists, tasks, quotes, tables, code blocks and inline styles."""
    clean = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = clean.split("\n")
    out: list[str] = []
    at = 0
    total = len(lines)
    while at < total:
        line = lines[at]
        if not line.strip():
            at += 1
            continue
        fence = FENCE.match(line)
        if fence:
            marker = fence.group(1)
            language = fence.group(2)
            at += 1
            body: list[str] = []
            close = re.compile(r"^\s{0,3}" + re.escape(marker[0]) + "{" + str(len(marker)) + r",}\s*$")
            while at < total and not close.match(lines[at]):
                body.append(lines[at])
                at += 1
            if at < total:
                at += 1
            cls = f' class="lang-{escape_html(language)}"' if language else ""
            out.append(f"<pre><code{cls}>{escape_html(chr(10).join(body))}</code></pre>")
            continue
        heading = HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
            at += 1
            continue
        if RULE.match(line):
            out.append("<hr>")
            at += 1
            continue
        if "|" in line and at + 1 < total and TABLE_GAP.match(lines[at + 1]) and "|" in lines[at + 1]:
            header = [cell.strip() for cell in _split_row(line)]
            aligns: list[str] = []
            for cell in _split_row(lines[at + 1]):
                mark = cell.strip()
                if mark.startswith(":") and mark.endswith(":"):
                    aligns.append("center")
                elif mark.endswith(":"):
                    aligns.append("right")
                elif mark.startswith(":"):
                    aligns.append("left")
                else:
                    aligns.append("")
            at += 2
            rows: list[list[str]] = []
            while at < total and lines[at].strip() and "|" in lines[at]:
                rows.append([cell.strip() for cell in _split_row(lines[at])])
                at += 1
            table = ["<table><thead><tr>"]
            for index, cell in enumerate(header):
                table.append(f"<th{_align(aligns, index)}>{inline(cell)}</th>")
            table.append("</tr></thead><tbody>")
            for row in rows:
                table.append("<tr>")
                for index in range(len(header)):
                    cell = row[index] if index < len(row) else ""
                    table.append(f"<td{_align(aligns, index)}>{inline(cell)}</td>")
                table.append("</tr>")
            table.append("</tbody></table>")
            out.append("".join(table))
            continue
        if QUOTE.match(line):
            quoted: list[str] = []
            while at < total and QUOTE.match(lines[at]):
                quoted.append(QUOTE.match(lines[at]).group(1))  # type: ignore[union-attr]
                at += 1
            out.append("<blockquote>" + render_markdown("\n".join(quoted)) + "</blockquote>")
            continue
        item = ITEM.match(line)
        if item:
            base = len(item.group(1))
            ordered = item.group(2)[0].isdigit()
            items: list[str] = []
            while at < total:
                one = ITEM.match(lines[at])
                if not one or len(one.group(1)) > base + 1 or one.group(2)[0].isdigit() != ordered:
                    break
                items.append(one.group(3))
                at += 1
            tag = "ol" if ordered else "ul"
            tasks = not ordered and all(TASK.match(one) for one in items)
            rows_html: list[str] = []
            for one in items:
                done = TASK.match(one)
                if done:
                    checked = " checked" if done.group(1).lower() == "x" else ""
                    rows_html.append(f'<li><input type="checkbox" disabled{checked}> {inline(done.group(2))}</li>')
                else:
                    rows_html.append(f"<li>{inline(one)}</li>")
            cls = ' class="tasks"' if tasks else ""
            out.append(f"<{tag}{cls}>" + "".join(rows_html) + f"</{tag}>")
            continue
        para = [line]
        at += 1
        while at < total and lines[at].strip() and not _starts_block(lines, at):
            para.append(lines[at])
            at += 1
        out.append("<p>" + inline("\n".join(para)) + "</p>")
    return "\n".join(out)


def stats(text: str) -> dict[str, int]:
    """Words, characters, lines, headings and a rough reading time in minutes."""
    words = len(text.split())
    heads = sum(1 for line in text.splitlines() if HEADING.match(line))
    return {
        "words": words,
        "characters": len(text),
        "lines": len(text.splitlines()),
        "headings": heads,
        "minutes": max(1, round(words / 200)) if words else 0,
    }


def page(body: str) -> str:
    """The preview around a rendered fragment, in the colors of the current theme."""
    a, b, _ = look.colors
    return (
        "<html><head><style>"
        "body { color: #eef4ff; font-family: 'Segoe UI', sans-serif; font-size: 15px; line-height: 1.55; }"
        f"h1, h2, h3, h4, h5, h6 {{ color: {a}; margin: 12px 0 6px; }}"
        "p { margin: 0 0 10px; }"
        "code { background: #0d1530; color: #dbe7ff; padding: 1px 4px; border-radius: 4px; }"
        "pre { background: #0d1530; padding: 10px; border-radius: 8px; }"
        f"blockquote {{ margin: 8px 0; padding-left: 12px; border-left: 3px solid {b}; color: #b9c4dc; }}"
        f"a {{ color: {a}; }}"
        "table { border-collapse: collapse; margin: 8px 0; }"
        "th, td { border: 1px solid #263257; padding: 5px 9px; }"
        "th { background: #101a38; }"
        "hr { border: 0; border-top: 1px solid #263257; }"
        "li { margin: 2px 0; }"
        "</style></head><body>" + body + "</body></html>"
    )


class Editor(QPlainTextEdit):
    """The Markdown side. A text file can be dropped on it."""

    def __init__(self) -> None:
        super().__init__()
        self.setPlaceholderText("Write Markdown here, or drop a .md file on the window. # Heading, **bold**, *italic*, - list, | table |, ``` code ```")
        self.setStyleSheet("QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 13px; }")


class MarkdownLab(NebulaWindow):
    app_name, app_code = "Markdown lab", "\ue8a5"

    def __init__(self, rest: str = ""):
        super().__init__("Markdown lab", (1060, 740), (700, 500))
        self.setAcceptDrops(True)
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        saved_text = str(saved.get("text") or "")
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(9)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Markdown lab", "h2"))
        top.addStretch(1)
        top.addWidget(label("Write on the left, see it on the right", "dim"))
        room.addLayout(top)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(button("Open .md", self._open, "", "Open a Markdown or text file"))
        actions.addWidget(button("Save .md", self._save_file, "", "Save the Markdown as a file"))
        actions.addWidget(button("Sample", self._sample, "", "Fill the page with a Markdown example"))
        actions.addWidget(button("Copy HTML", self._copy_html, "main", "Copy the rendered HTML"))
        actions.addWidget(button("Copy text", self._copy_text, "", "Copy the plain text of the preview"))
        actions.addWidget(button("Clear", self._clear, "", "Clear the editor"))
        actions.addStretch(1)
        room.addLayout(actions)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        left = QWidget()
        left_box = QVBoxLayout(left)
        left_box.setContentsMargins(0, 0, 0, 0)
        left_box.setSpacing(6)
        left_box.addWidget(label("Markdown", "dim"))
        self.box = Editor()
        self.box.setPlainText(saved_text if saved_text else SAMPLE)
        left_box.addWidget(self.box, 1)
        split.addWidget(left)
        right = QWidget()
        right_box = QVBoxLayout(right)
        right_box.setContentsMargins(0, 0, 0, 0)
        right_box.setSpacing(6)
        right_box.addWidget(label("Preview", "dim"))
        self.preview = QTextBrowser()
        self.preview.setOpenExternalLinks(True)
        self.preview.setPlaceholderText("The page appears here as you type.")
        right_box.addWidget(self.preview, 1)
        split.addWidget(right)
        split.setSizes([520, 520])
        room.addWidget(split, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.said = label("", "dim", True)
        foot.addWidget(self.said, 1)
        room.addLayout(foot)
        self.body.addLayout(room, 1)

        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(120)
        self.wait.timeout.connect(self._update)
        self.box.textChanged.connect(self._soon)
        self._update()
        if rest and os.path.isfile(rest.strip()):
            self._load_file(rest.strip())

    def _soon(self) -> None:
        self.wait.start()

    def _update(self) -> None:
        text = self.box.toPlainText()
        rendered = render_markdown(text)
        self.preview.setHtml(page(rendered))
        info = stats(text)
        if not text.strip():
            self.said.setText("Start typing, or press Sample to see what Markdown can do.")
        else:
            self.said.setText(
                f"{info['words']} word{'s' if info['words'] != 1 else ''} · {info['characters']} characters · "
                f"{info['headings']} heading{'s' if info['headings'] != 1 else ''} · about {info['minutes']} min to read"
            )

    def _sample(self) -> None:
        self.box.setPlainText(SAMPLE)
        toast(self, "Filled the page with a Markdown example.")

    def _copy_html(self) -> None:
        QApplication.clipboard().setText(render_markdown(self.box.toPlainText()))
        toast(self, "Copied the HTML.")

    def _copy_text(self) -> None:
        QApplication.clipboard().setText(self.preview.toPlainText())
        toast(self, "Copied the preview as plain text.")

    def _clear(self) -> None:
        self.box.clear()
        self.box.setFocus()
        toast(self, "Cleared.")

    def _open(self) -> None:
        file, _ = QFileDialog.getOpenFileName(self, "A Markdown file", win.known_folder("Documents"), "Markdown and text (*.md *.markdown *.txt);;All files (*)")
        if file:
            self._load_file(file)

    def _load_file(self, path: str) -> None:
        try:
            with open(path, "rb") as opened:
                raw = opened.read(MOST + 1)
        except OSError as error:
            toast(self, f"Could not open it: {error.strerror or error}")
            return
        if len(raw) > MOST:
            toast(self, "That file is too big for Markdown lab.")
            return
        if b"\0" in raw[:8000]:
            toast(self, "That is not a text file.")
            return
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", "replace")
        self.box.setPlainText(text)
        toast(self, f"Opened {os.path.basename(path)}.")

    def _save_file(self) -> None:
        text = self.box.toPlainText()
        if not text.strip():
            toast(self, "There is nothing to save yet.")
            return
        file, _ = QFileDialog.getSaveFileName(self, "Save the Markdown", os.path.join(win.known_folder("Documents"), "notes.md"), "Markdown (*.md);;Text files (*.txt);;All files (*)")
        if not file:
            return
        try:
            with open(file, "w", encoding="utf-8", newline="") as opened:
                opened.write(text)
        except OSError as error:
            toast(self, f"Could not save it: {error.strerror or error}")
            return
        toast(self, f"Saved {os.path.basename(file)}.")

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()
        else:
            super().dragEnterEvent(a0)

    def dropEvent(self, a0: Any) -> None:
        files = [one.toLocalFile() for one in a0.mimeData().urls() if one.isLocalFile()] if a0.mimeData().hasUrls() else []
        if files:
            a0.acceptProposedAction()
            self._load_file(files[0])
        else:
            super().dropEvent(a0)

    def _save(self) -> None:
        write_json(art(DATA), {"text": self.box.toPlainText()[:200_000]})

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._save()
        super().closeEvent(a0)
