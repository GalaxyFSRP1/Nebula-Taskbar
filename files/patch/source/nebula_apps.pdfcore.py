"""Reads PDFs and writes new ones from their pages. Text and pictures are taken over as they are, nothing is drawn again."""

import os
import re
import zlib
from collections.abc import Callable
from typing import Any, NamedTuple


class PdfError(ValueError):
    """With a sentence for people."""


class Name(str):
    __slots__ = ()


class Raw(bytes):
    """Numbers, texts, true, false and null. We never look into them, so they stay the way they were written."""

    __slots__ = ()


class Ref(NamedTuple):
    number: int
    age: int


class Stream:
    def __init__(self, facts: dict[str, Any], data: bytes):
        self.facts, self.data = facts, data


SPACE = b" \t\r\n\f\0"
_token = re.compile(rb"[^\s\0()<>\[\]{}/%]+")
_ref = re.compile(rb"(\d+)[\s\0]+(\d+)[\s\0]+R(?![^\s\0()<>\[\]{}/%])")
_skip = re.compile(rb"(?:[\s\0]+|%[^\r\n]*)*")
_head = re.compile(rb"(\d+)[\s\0]+(\d+)[\s\0]+obj\b")
NULL = Raw(b"null")
DEEP = 90
LARGE = 400_000_000  # unpacked, one part of a file. More than that is a trap or a mistake


def _name(raw: bytes) -> Name:
    return Name(raw.decode("latin-1") if b"#" not in raw else re.sub(rb"#([0-9a-fA-F]{2})", lambda m: bytes([int(m[1], 16)]), raw).decode("latin-1"))


def parse(data: bytes, at: int = 0, deep: int = 0) -> tuple[Any, int]:
    """One thing from the file, and where it ends."""
    if deep > DEEP:
        raise PdfError("This PDF is broken.")
    at = _skip.match(data, at).end()  # type: ignore[union-attr]
    first = data[at : at + 1]
    if first == b"/":
        found = _token.match(data, at + 1)
        return (_name(found[0]), found.end()) if found else (Name(""), at + 1)
    if data[at : at + 2] == b"<<":
        facts: dict[str, Any] = {}
        at += 2
        while True:
            at = _skip.match(data, at).end()  # type: ignore[union-attr]
            if data[at : at + 2] == b">>":
                return facts, at + 2
            if data[at : at + 1] != b"/":
                raise PdfError("This PDF is broken.")
            key, at = parse(data, at, deep + 1)
            spot = _skip.match(data, at).end()  # type: ignore[union-attr]
            if data[spot : spot + 2] == b">>":  # a name without a value
                return facts, spot + 2
            facts[key], at = parse(data, at, deep + 1)
    if first == b"[":
        rows = []
        at += 1
        while True:
            at = _skip.match(data, at).end()  # type: ignore[union-attr]
            if data[at : at + 1] == b"]":
                return rows, at + 1
            one, at = parse(data, at, deep + 1)
            rows.append(one)
    if first == b"(":
        level, spot = 0, at
        while spot < len(data):
            sign = data[spot]
            if sign == 0x5C:
                spot += 1
            elif sign == 0x28:
                level += 1
            elif sign == 0x29:
                level -= 1
                if not level:
                    return Raw(data[at : spot + 1]), spot + 1
            spot += 1
        raise PdfError("This PDF is broken.")
    if first == b"<":
        end = data.find(b">", at)
        if end < 0:
            raise PdfError("This PDF is broken.")
        return Raw(data[at : end + 1]), end + 1
    if found := _ref.match(data, at):
        return Ref(int(found[1]), int(found[2])), found.end()
    if found := _token.match(data, at):
        return Raw(found[0]), found.end()
    raise PdfError("This PDF is broken.")


def number(value: Any, other: float = 0) -> float:
    try:
        return float(value) if isinstance(value, Raw) else other
    except ValueError:
        return other


def whole(value: Any, other: int = 0) -> int:
    return int(number(value, other))


def _unpack(raw: bytes) -> bytes:
    """Some programs write a wrong checksum at the end, or stop one byte too early. What is there is good."""
    job, made, at = zlib.decompressobj(), [], 0
    size = 0
    try:
        while at < len(raw) and not job.eof:
            part = job.decompress(raw[at : at + 65536], 0)
            at += 65536
            size += len(part)
            if size > LARGE:
                raise PdfError("A part of this PDF is too large.")
            made.append(part)
    except zlib.error:
        if not made:
            raise PdfError("This PDF is broken.") from None
    return b"".join(made)


def _predicted(data: bytes, facts: dict[str, Any]) -> bytes:
    kind = whole(facts.get("Predictor"), 1)
    if kind < 10:
        if kind == 2:
            raise PdfError("This PDF is packed in a way we can't read.")
        return data
    wide = max(1, whole(facts.get("Colors"), 1) * whole(facts.get("BitsPerComponent"), 8) // 8)
    row = (whole(facts.get("Colors"), 1) * whole(facts.get("BitsPerComponent"), 8) * whole(facts.get("Columns"), 1) + 7) // 8
    before, made = bytearray(row), bytearray()
    for at in range(0, len(data) - row, row + 1):
        how, line = data[at], bytearray(data[at + 1 : at + 1 + row])
        if how == 1:
            for i in range(wide, row):
                line[i] = (line[i] + line[i - wide]) & 255
        elif how == 2:
            for i in range(row):
                line[i] = (line[i] + before[i]) & 255
        elif how == 3:
            for i in range(row):
                line[i] = (line[i] + ((line[i - wide] if i >= wide else 0) + before[i]) // 2) & 255
        elif how == 4:
            for i in range(row):
                a, b, c = line[i - wide] if i >= wide else 0, before[i], before[i - wide] if i >= wide else 0
                p, q, r = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if p <= q and p <= r else b if q <= r else c)) & 255
        made += line
        before = line
    return bytes(made)


class Reader:
    """One file. Objects are only read when somebody asks for them."""

    def __init__(self, path: str):
        with open(path, "rb") as file:
            self.data = file.read()
        self.path = path
        if b"%PDF-" not in self.data[:2048]:
            raise PdfError("This is not a PDF.")
        self.shift = max(0, self.data.find(b"%PDF-"))  # something was put in front of it
        self.where: dict[int, tuple[int, int]] = {}  # at a place in the file, or (number of the pack, -1 - place in it)
        self.kept: dict[int, Any] = {}
        self.packs: dict[int, tuple[bytes, int, list[tuple[int, int]]]] = {}  # unpacked, where the first one is, and all of them
        self.busy: set[int] = set()
        self.root: dict[str, Any] = {}
        self.trailer: dict[str, Any] = {}
        try:
            self._table()
            good = self._is_good()
        except (PdfError, ValueError, IndexError, KeyError, RecursionError, TypeError):
            good = False
        self.sheets = self._pages() if good and "Encrypt" not in self.trailer else []
        if not good or not self.sheets and "Encrypt" not in self.trailer:
            self._search()
            if not self._is_good():
                raise PdfError("This PDF is broken.")
        if "Encrypt" in self.trailer:
            raise PdfError("This PDF is locked. Open it, print it as a PDF and take that one.")
        self.sheets = self.sheets or self._pages()
        if not self.sheets:
            raise PdfError("There are no pages in this PDF.")

    def _is_good(self) -> bool:
        if "Encrypt" in self.trailer:
            return True
        self.root = self.get(self.trailer.get("Root"))
        return isinstance(self.root, dict) and isinstance(self.get(self.root.get("Pages")), dict)

    # ---- where everything is

    def _table(self) -> None:
        found = self.data.rfind(b"startxref")
        if found < 0:
            raise PdfError("This PDF is broken.")
        at, seen = whole(parse(self.data, found + 9)[0], -1), set()
        line = [at]
        while line:
            at = line.pop(0)
            if at in seen or at < 0:
                continue
            seen.add(at)
            spot = _skip.match(self.data, at + self.shift).end()  # type: ignore[union-attr]
            if self.data[spot : spot + 4] == b"xref":
                facts = self._old_table(spot + 4)
            else:
                facts = self._new_table(spot)
            for key, value in facts.items():
                self.trailer.setdefault(key, value)
            if "XRefStm" in facts:
                line.append(whole(facts["XRefStm"], -1))
            if "Prev" in facts:
                line.append(whole(facts["Prev"], -1))
        if "Root" not in self.trailer:
            raise PdfError("This PDF is broken.")

    def _old_table(self, at: int) -> dict[str, Any]:
        while True:
            at = _skip.match(self.data, at).end()  # type: ignore[union-attr]
            if self.data[at : at + 7] == b"trailer":
                facts, _ = parse(self.data, at + 7)
                if not isinstance(facts, dict):
                    raise PdfError("This PDF is broken.")
                return facts
            first, at = parse(self.data, at)
            many, at = parse(self.data, at)
            for index in range(whole(first), whole(first) + min(whole(many), 5_000_000)):
                place, at = parse(self.data, at)
                _age, at = parse(self.data, at)
                kind, at = parse(self.data, at)
                if kind == b"n" and whole(place):
                    self.where.setdefault(index, (whole(place) + self.shift, 0))
                elif kind == b"f":
                    self.where.setdefault(index, (0, 0))
                elif kind not in (b"n", b"f"):
                    raise PdfError("This PDF is broken.")

    def _new_table(self, at: int) -> dict[str, Any]:
        found = _head.match(self.data, at)
        one = self._read_at(at) if found else None
        if not isinstance(one, Stream):
            raise PdfError("This PDF is broken.")
        data, wide = self.plain(one), [whole(w) for w in self.get(one.facts.get("W"), [])]
        if len(wide) != 3 or not 0 < sum(wide) < 40:
            raise PdfError("This PDF is broken.")
        parts = [whole(n) for n in self.get(one.facts.get("Index"), [])] or [0, whole(self.get(one.facts.get("Size")))]
        spot = 0
        for first, many in zip(parts[::2], parts[1::2]):
            for index in range(first, first + many):
                row = data[spot : spot + sum(wide)]
                spot += sum(wide)
                if len(row) < sum(wide):
                    break
                kind = int.from_bytes(row[: wide[0]], "big") if wide[0] else 1
                a, b = int.from_bytes(row[wide[0] : wide[0] + wide[1]], "big"), int.from_bytes(row[wide[0] + wide[1] :], "big")
                self.where.setdefault(index, (a + self.shift, 0) if kind == 1 else (a, -1 - b) if kind == 2 else (0, 0))
        return one.facts

    def _search(self) -> None:
        """The list of places is wrong or gone, so we look through the whole file. The last one with a number counts."""
        self.where, self.kept, self.packs = {}, {}, {}
        old, self.trailer = self.trailer, {}
        for found in _head.finditer(self.data):
            self.where[int(found[1])] = (found.start(), 0)
        for found in re.finditer(rb"trailer", self.data):
            try:
                facts, _ = parse(self.data, found.end())
                if isinstance(facts, dict):
                    self.trailer |= facts
            except PdfError:
                continue
        packs = []
        for index in list(self.where):
            one = self.get(Ref(index, 0))
            facts = one.facts if isinstance(one, Stream) else one if isinstance(one, dict) else {}
            kind = facts.get("Type")
            if kind == "ObjStm":
                packs.append(index)
            elif kind == "XRef":
                self.trailer |= {k: v for k, v in facts.items() if k in ("Root", "Encrypt")}
            elif kind == "Catalog" and "Root" not in self.trailer:
                self.trailer["Root"] = Ref(index, 0)
        if "Encrypt" in self.trailer or "Encrypt" in old:
            self.trailer.setdefault("Encrypt", NULL)
            return
        for index in packs:
            try:
                for place, (key, _) in enumerate(self._pack(index)[2]):
                    if key not in self.where:
                        self.where[key] = (index, -1 - place)
                        one = self.get(Ref(key, 0))
                        if isinstance(one, dict) and one.get("Type") == "Catalog":
                            self.trailer.setdefault("Root", Ref(key, 0))
            except PdfError:
                continue

    # ---- reading

    def _read_at(self, at: int) -> Any:
        found = _head.match(self.data, _skip.match(self.data, at).end())  # type: ignore[union-attr]
        if not found:
            raise PdfError("This PDF is broken.")
        made, at = parse(self.data, found.end())
        spot = _skip.match(self.data, at).end()  # type: ignore[union-attr]
        if not isinstance(made, dict) or self.data[spot : spot + 6] != b"stream":
            return made
        spot += 6
        spot += 2 if self.data[spot : spot + 2] == b"\r\n" else 1 if self.data[spot : spot + 1] in (b"\n", b"\r") else 0
        size = whole(self.get(made.get("Length")), -1)
        if size < 0 or not self.data[spot + size : spot + size + 24].lstrip(SPACE).startswith(b"endstream"):
            end = self.data.find(b"endstream", spot)
            if end < 0:
                raise PdfError("This PDF is broken.")
            size = end - spot
            if self.data[end - 2 : end] == b"\r\n":
                size -= 2
            elif self.data[end - 1 : end] in (b"\n", b"\r"):
                size -= 1
        return Stream(made, self.data[spot : spot + size])

    def _pack(self, index: int) -> tuple[bytes, int, list[tuple[int, int]]]:
        if index not in self.packs:
            one = self.get(Ref(index, 0))
            if not isinstance(one, Stream):
                raise PdfError("This PDF is broken.")
            data, start = self.plain(one), whole(self.get(one.facts.get("First")))
            heads, at = [], 0
            for _ in range(min(whole(self.get(one.facts.get("N"))), 1_000_000)):
                a, at = parse(data, at)
                b, at = parse(data, at)
                heads.append((whole(a), whole(b)))
            self.packs[index] = (data, start, heads)
        return self.packs[index]

    def get(self, thing: Any, other: Any = None) -> Any:
        """The thing itself, not only where it is."""
        for _ in range(20):
            if not isinstance(thing, Ref):
                return other if thing is None or thing == NULL else thing
            key = thing.number
            if key not in self.kept:
                place, inside = self.where.get(key, (0, 0))
                if key in self.busy:
                    return other
                self.busy.add(key)
                try:
                    if inside < 0:
                        data, start, heads = self._pack(place)
                        spot = heads[-1 - inside][1] if -1 - inside < len(heads) and heads[-1 - inside][0] == key else next((s for k, s in heads if k == key), None)
                        made = None if spot is None else parse(data, start + spot)[0]
                    else:
                        made = self._read_at(place) if place else None
                except (PdfError, RecursionError):
                    made = None  # one broken part, and the rest may be fine
                finally:
                    self.busy.discard(key)
                self.kept[key] = made
            thing = self.kept[key]
        return other

    def plain(self, one: Stream) -> bytes:
        """Unpacked. Only what lists and page texts are packed with."""
        ways = self.get(one.facts.get("Filter"), [])
        ways = ways if isinstance(ways, list) else [ways]
        hints = self.get(one.facts.get("DecodeParms"), [])
        hints = hints if isinstance(hints, list) else [hints]
        data = one.data
        for index, way in enumerate(ways):
            if self.get(way) not in ("FlateDecode", "Fl"):
                raise PdfError("This PDF is packed in a way we can't read.")
            data = _unpack(data)
            hint = self.get(hints[index]) if index < len(hints) else None
            if isinstance(hint, dict):
                data = _predicted(data, {k: self.get(v) for k, v in hint.items()})
        return data

    def _pages(self) -> list[tuple[Ref | None, dict[str, Any]]]:
        """Every page, with what it takes over from the parts above it."""
        found: list[tuple[Ref | None, dict[str, Any]]] = []
        seen: set[int] = set()

        def walk(thing: Any, have: dict[str, Any], deep: int) -> None:
            node = self.get(thing)
            if not isinstance(node, dict) or deep > DEEP or len(found) > 100_000:
                return
            if isinstance(thing, Ref):
                if thing.number in seen:
                    return
                seen.add(thing.number)
            have = have | {k: node[k] for k in ("Resources", "MediaBox", "CropBox", "Rotate") if k in node}
            kids = self.get(node.get("Kids"))
            if isinstance(kids, list) and node.get("Type") != "Page":
                for kid in kids:
                    walk(kid, have, deep + 1)
            elif node.get("Type") in ("Page", None) or "Contents" in node:
                found.append((thing if isinstance(thing, Ref) else None, have | node))

        walk(self.root.get("Pages"), {}, 0)
        return found


class Writer:
    """A new file. What two pages share goes in only once."""

    def __init__(self, smaller: Callable[[bytes], bytes | None] | None = None) -> None:
        self.parts: list[bytes | None] = [None, None]  # the first two are the start of the file and the list of pages
        self.pages: list[int] = []
        self.marks: list[tuple[str, int]] = []
        self.smaller = smaller
        self.fields: list[Ref] = []
        self.form: dict[str, Any] = {}
        self.names: set[bytes] = set()
        self.renamed: dict[int, bytes] = {}
        self.layers: list[tuple[list[bytes], dict[str, list[bytes]]]] = []

    def _new(self) -> int:
        self.parts.append(None)
        return len(self.parts)

    @staticmethod
    def write(thing: Any) -> bytes:
        """Something without references of another file in it."""
        if isinstance(thing, Name):
            return b"/" + re.sub(rb"[^!-~]|[#()<>\[\]{}/%]", lambda m: b"#%02X" % m[0][0], thing.encode("latin-1", "replace"))
        if isinstance(thing, bytes):
            return thing
        if isinstance(thing, Ref):
            return b"%d 0 R" % thing.number
        if isinstance(thing, dict):
            return b"<<" + b" ".join(Writer.write(Name(k)) + b" " + Writer.write(v) for k, v in thing.items()) + b">>"
        if isinstance(thing, list):
            return b"[" + b" ".join(Writer.write(v) for v in thing) + b"]"
        return str(thing).encode("ascii")

    def stream(self, facts: dict[str, Any], data: bytes) -> bytes:
        return self.write({**facts, "Length": len(data)}) + b"\nstream\n" + data + b"\nendstream"

    def take(self, reader: Reader, picks: list[int], turn: int = 0, name: str = "") -> int:
        """Pages of a file, the first is 0. Gives back how many went in."""
        map_: dict[int, int] = {}
        line: list[int] = []
        rows = [reader.sheets[p] for p in picks if 0 <= p < len(reader.sheets)]
        own = {ref.number for ref, _ in reader.sheets if ref}
        for ref, _ in rows:  # a link to a page goes to where that page is now
            key = self._new()
            if ref:
                map_.setdefault(ref.number, key)
            self.pages.append(key)

        def copy(thing: Any, deep: int = 0) -> Any:
            if deep > DEEP:
                return NULL
            if isinstance(thing, Ref):
                if thing.number in map_:
                    return Ref(map_[thing.number], 0)
                if thing.number in own:
                    return NULL  # a page that does not come along
                there = reader.get(thing)
                if there is None or isinstance(there, dict) and there.get("Type") in ("Pages", "Catalog"):
                    return NULL
                map_[thing.number] = self._new()
                line.append(thing.number)
                return Ref(map_[thing.number], 0)
            if isinstance(thing, dict):
                return {k: copy(v, deep + 1) for k, v in thing.items()}
            if isinstance(thing, list):
                return [copy(v, deep + 1) for v in thing]
            return thing

        start = len(self.pages) - len(rows)
        for index, (_, page) in enumerate(rows):
            page = {k: v for k, v in page.items() if k not in ("Parent", "B", "StructParents", "Tabs", "Metadata", "PieceInfo", "LastModified")}
            page["Type"] = Name("Page")
            page["Rotate"] = Raw(b"%d" % ((whole(reader.get(page.get("Rotate"))) // 90 * 90 + turn) % 360))
            if not isinstance(reader.get(page.get("MediaBox")), list):
                page["MediaBox"] = [Raw(b"0"), Raw(b"0"), Raw(b"612"), Raw(b"792")]
            made = copy(page)
            made["Parent"] = Ref(2, 0)
            self.parts[self.pages[start + index] - 1] = self.write(made)
        self._layers(reader, copy)
        self._form(reader, rows, copy)
        while line:
            key = line.pop()
            there = reader.get(Ref(key, 0))
            if isinstance(there, Stream):
                facts, data = {k: v for k, v in there.facts.items() if k != "Length"}, there.data
                if self.smaller and (less := self._less(reader, facts, data)):
                    facts, data = less
                self.parts[map_[key] - 1] = self.stream(copy(facts), data)
            else:
                if isinstance(there, dict):
                    there = {k: v for k, v in there.items() if k not in ("StructParent", "StructParents")}
                    if fresh := self.renamed.get(map_[key]):
                        there["T"] = Raw(fresh)
                self.parts[map_[key] - 1] = self.write(copy(there))
        if name and rows:
            self.marks.append((name, self.pages[start]))
        return len(rows)

    def _form(self, reader: Reader, rows: list[Any], copy: Callable[[Any], Any]) -> None:
        """What you can fill in stays that way."""
        have = reader.get(reader.root.get("AcroForm"))
        if not isinstance(have, dict):
            return
        for _, page in rows:
            for one in reader.get(page.get("Annots"), []) if isinstance(reader.get(page.get("Annots"), []), list) else []:
                field, steps = reader.get(one), 0
                if not isinstance(one, Ref) or not isinstance(field, dict) or field.get("Subtype") != "Widget":
                    continue
                while isinstance(field.get("Parent"), Ref) and isinstance(above := reader.get(field["Parent"]), dict) and steps < DEEP:
                    one, field, steps = field["Parent"], above, steps + 1
                if (new := copy(one)) not in self.fields:
                    self.fields.append(new)
                    # The same form twice: with one name both would always say the same
                    if isinstance(title := reader.get(field.get("T")), Raw) and title:
                        count, fresh = 2, bytes(title)
                        while fresh in self.names:
                            fresh, count = title[:-1] + (b"_%d" % count if title[:1] == b"(" and b"\xfe\xff" not in title[:3] else "".join(f"{ord(c):04X}" for c in f"_{count}").encode() if title[:5].upper() == b"<FEFF" else (f"_{count}").encode("utf-16-be") if title[:1] == b"(" else (f"_{count}").encode().hex().encode()) + title[-1:], count + 1
                        self.names.add(fresh)
                        if fresh != title:
                            self.renamed[new.number] = fresh
        for key in ("DA", "DR", "NeedAppearances", "Q"):
            if key in have and key not in self.form:
                self.form[key] = copy(have[key])

    def _layers(self, reader: Reader, copy: Callable[[Any], Any]) -> None:
        """Plans and maps have layers. What was hidden stays hidden."""
        have = reader.get(reader.root.get("OCProperties"))
        if not isinstance(have, dict) or not isinstance(groups := reader.get(have.get("OCGs")), list):
            return
        first = reader.get(have.get("D"))
        first = first if isinstance(first, dict) else {}
        lists = {k: v for k in ("ON", "OFF", "Order") if isinstance(v := reader.get(first.get(k)), list)}
        if first.get("BaseState") == "OFF":  # all others are off
            on = [g for g in lists.get("ON", [])]
            lists["OFF"] = [g for g in groups if g not in on]
        self.layers.append(([self.write(copy(g)) for g in groups], {k: [self.write(copy(v)) for v in rows] for k, rows in lists.items()}))

    def _less(self, reader: Reader, facts: dict[str, Any], data: bytes) -> tuple[dict[str, Any], bytes] | None:
        way = reader.get(facts.get("Filter"))
        way = reader.get(way[0]) if isinstance(way, list) and len(way) == 1 else way
        space = reader.get(facts.get("ColorSpace"))
        if isinstance(space, list) and len(space) == 2 and space[0] == "ICCBased":
            base = reader.get(space[1])
            space = {1: "DeviceGray", 3: "DeviceRGB"}.get(whole(reader.get(base.facts.get("N"))) if isinstance(base, Stream) else 0)
        if way != "DCTDecode" or facts.get("Subtype") != "Image" or space not in ("DeviceRGB", "DeviceGray") or "Decode" in facts or isinstance(reader.get(facts.get("Mask")), list) or len(data) < 30_000 or not self.smaller:
            return None
        made = self.smaller(data)
        if not made or len(made) > len(data) * 0.9:
            return None
        size = jpeg(made)
        if not size or (size[2] == 1) != (space == "DeviceGray"):
            return None
        return {**facts, "Width": Raw(b"%d" % size[0]), "Height": Raw(b"%d" % size[1]), "Filter": Name("DCTDecode"), "BitsPerComponent": Raw(b"8")} | ({"DecodeParms": NULL} if "DecodeParms" in facts else {}), made

    def picture(self, data: bytes, wide: int, high: int, kind: str, turn: int = 0, paper: tuple[float, float] = (595, 842), name: str = "") -> None:
        """One picture on a page. kind is DCTDecode with a whole JPG, or FlateDecode with the packed points."""
        image, text, page = self._new(), self._new(), self._new()
        gray = kind == "DCTDecode" and (jpeg(data) or (0, 0, 3))[2] == 1
        self.parts[image - 1] = self.stream({"Type": Name("XObject"), "Subtype": Name("Image"), "Width": wide, "Height": high, "ColorSpace": Name("DeviceGray" if gray else "DeviceRGB"), "BitsPerComponent": 8, "Filter": Name(kind)}, data)
        across = paper if (wide <= high) else paper[::-1]
        room = min((across[0] - 36) / wide, (across[1] - 36) / high)
        w, h = wide * room, high * room
        self.parts[text - 1] = self.stream({}, b"q %.2f 0 0 %.2f %.2f %.2f cm /P Do Q" % (w, h, (across[0] - w) / 2, (across[1] - h) / 2))
        self.parts[page - 1] = self.write({"Type": Name("Page"), "Parent": Ref(2, 0), "MediaBox": [0, 0, round(across[0], 2), round(across[1], 2)], "Rotate": turn % 360, "Resources": {"XObject": {"P": Ref(image, 0)}}, "Contents": Ref(text, 0)})
        self.pages.append(page)
        if name:
            self.marks.append((name, page))

    def save(self, target: str) -> None:
        if not self.pages:
            raise PdfError("There are no pages to save.")
        start: dict[str, Any] = {"Type": Name("Catalog"), "Pages": Ref(2, 0)}
        if len(self.marks) > 1:  # where each file begins
            top = self._new()
            keys = [self._new() for _ in self.marks]
            for index, (name, page) in enumerate(self.marks):
                one = {"Title": Raw(b"<FEFF" + name.encode("utf-16-be", "replace").hex().upper().encode() + b">"), "Parent": Ref(top, 0), "Dest": [Ref(page, 0), Name("Fit")]}
                if index:
                    one["Prev"] = Ref(keys[index - 1], 0)
                if index + 1 < len(keys):
                    one["Next"] = Ref(keys[index + 1], 0)
                self.parts[keys[index] - 1] = self.write(one)
            self.parts[top - 1] = self.write({"Type": Name("Outlines"), "First": Ref(keys[0], 0), "Last": Ref(keys[-1], 0), "Count": len(keys)})
            start["Outlines"] = Ref(top, 0)
        if self.layers:
            start["OCProperties"] = {"OCGs": [Raw(g) for groups, _ in self.layers for g in dict.fromkeys(groups)], "D": {k: [Raw(g) for _, lists in self.layers for g in lists.get(k, [])] for k in ("ON", "OFF", "Order")}}
        if self.fields:
            start["AcroForm"] = {**self.form, "Fields": self.fields}
        self.parts[0] = self.write(start)
        self.parts[1] = self.write({"Type": Name("Pages"), "Kids": [Ref(p, 0) for p in self.pages], "Count": len(self.pages)})
        new = f"{target}.{os.getpid()}.new"
        try:
            with open(new, "wb") as file:
                file.write(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
                places = []
                for index, part in enumerate(self.parts):
                    places.append(file.tell())
                    file.write(b"%d 0 obj\n" % (index + 1) + (part or b"null") + b"\nendobj\n")
                table = file.tell()
                file.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(self.parts) + 1) + b"".join(b"%010d 00000 n \n" % p for p in places))
                file.write(b"trailer\n" + self.write({"Size": len(self.parts) + 1, "Root": Ref(1, 0)}) + b"\nstartxref\n%d\n%%%%EOF\n" % table)
            os.replace(new, target)
        finally:
            if os.path.exists(new):
                os.remove(new)


def jpeg(data: bytes) -> tuple[int, int, int] | None:
    """How wide and high a JPG is, and how many colors it has."""
    at = 2
    while data[:2] == b"\xff\xd8" and at + 9 < len(data):
        if data[at] != 0xFF:
            return None
        kind = data[at + 1]
        if kind == 0xFF:
            at += 1
        elif kind in (0x01, *range(0xD0, 0xD9)):
            at += 2
        elif 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(data[at + 7 : at + 9], "big"), int.from_bytes(data[at + 5 : at + 7], "big"), data[at + 9]
        else:
            at += 2 + int.from_bytes(data[at + 2 : at + 4], "big")
    return None


def picks(text: str, many: int) -> list[int]:
    """ "1-3, 7, last" becomes [0, 1, 2, 6, many - 1]. Nothing is all of them, "9-7" goes backwards. ValueError when it makes no sense."""
    text = text.strip().lower().replace("\u2013", "-")
    if text in ("", "all"):
        return list(range(many))
    found: list[int] = []
    for part in filter(None, re.split(r"[,;\s]+", re.sub(r"\s*-\s*", "-", text))):
        if part in ("odd", "even"):
            found += range(int(part == "even"), many, 2)
            continue
        got = re.fullmatch(r"(\d+|last)?(-)?(\d+|last)?", part)
        if not got or not (got[1] or got[3]):
            raise ValueError(part)
        a, b = (many if g == "last" else int(g) if g else None for g in (got[1], got[3]))
        first, last = (a, a) if not got[2] else (a or 1, b or many)
        if not first or not last or max(first, last) > many:
            raise ValueError(part)
        found += range(first - 1, last) if first <= last else range(first - 1, last - 2, -1)
    return found
