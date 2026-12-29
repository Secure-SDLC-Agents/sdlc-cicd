"""Read the YAML of GitHub workflows without a package. Fails closed.

The standard library has no YAML parser. This reader knows the part of YAML that workflow files use.
Everything else raises WorkflowError with a line number: it never guesses. What it accepts, PyYAML's
BaseLoader reads the same way (scripts/compare_with_pyyaml.py checks that with random documents).

  * Every scalar stays text: `true` is "true", an empty value is "". So `on:` needs no special case.
  * Supported: block and flow collections, plain, quoted and block scalars, comments.
  * Refused: anchors, aliases, tags, `<<`, directives, several documents, tabs outside of text, quoted
    text over several lines, duplicate keys, and nesting deeper than MAX_DEPTH.

Python 3.9+, standard library only.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

MAX_DEPTH = 40
NOT_TEXT = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\ufeff\ufffe\uffff\ud800-\udfff]")
BLOCK_HEADER = re.compile(r"([|>])(?:([+-])([1-9])?|([1-9])([+-])?)?(?: +#.*| *)$")
ESCAPES = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "n": "\n", "v": "\v", "f": "\f", "r": "\r", "e": "\x1b", " ": " ", '"': '"', "/": "/", "\\": "\\"}
WIDTH = {"x": 2, "u": 4, "U": 8}


class WorkflowError(Exception):
    def __init__(self, line: int, message: str) -> None:
        super().__init__(f"line {line}: {message}")
        self.line = line


class Map(Dict[str, Any]):
    """A mapping that knows the line of each key."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: Dict[str, int] = {}


class Seq(List[Any]):
    """A sequence that knows the line of each item."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: List[int] = []


def loads(text: str) -> Any:
    text = text[1:] if text.startswith("\ufeff") else text
    text = text.replace("\r\n", "\n")
    bad = NOT_TEXT.search(text)
    if bad:
        raise WorkflowError(text.count("\n", 0, bad.start()) + 1, "a character that YAML does not allow")
    return _Reader(text.split("\n")).document()


class _Reader:
    def __init__(self, lines: List[str]) -> None:
        self.lines = lines
        self.at = 0
        self.depth = 0

    def fail(self, message: str, line: Optional[int] = None) -> WorkflowError:
        return WorkflowError((self.at if line is None else line) + 1, message)

    def document(self) -> Any:
        self.skip()
        if self.at < len(self.lines) and re.match(r"---(?: +#.*| *)$", self.lines[self.at]):
            self.at += 1
            self.skip()
        if self.at >= len(self.lines):
            return ""
        if not self.is_item(self.text()) and self.key(self.text()) is None:
            raise self.fail("the file does not start with a key")
        value = self.block(self.indent())
        self.skip()
        if self.at < len(self.lines):
            raise self.fail("this line does not fit the lines above it")
        return value

    # --- lines ---------------------------------------------------------------------------------

    def skip(self) -> None:
        """Go to the next line with content."""
        while self.at < len(self.lines):
            text = self.lines[self.at].lstrip(" ")
            if text and not text.startswith("#"):
                if text.startswith("\t"):
                    if not text.strip():
                        raise self.fail("a tab")
                    raise self.fail("a tab in the indentation")
                return
            self.at += 1

    def indent(self) -> int:
        line = self.lines[self.at]
        return len(line) - len(line.lstrip(" "))

    def text(self) -> str:
        """The current line without indentation. Text of a document that has markers is refused."""
        line = self.lines[self.at]
        if re.match(r"(?:---|\.\.\.)(?:\s|$)|%", line):
            raise self.fail("several documents or a directive")
        return line.strip(" ")

    # --- blocks --------------------------------------------------------------------------------

    def block(self, indent: int) -> Any:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise self.fail("too many levels")
        text = self.text()
        if self.is_item(text):
            value: Any = self.sequence(indent)
        elif self.key(text) is not None:
            value = self.mapping(indent)
        else:
            value = self.value(text, indent - 1, False)
        self.depth -= 1
        return value

    @staticmethod
    def is_item(text: str) -> bool:
        return text == "-" or text.startswith("- ")

    def key(self, text: str) -> Optional[Tuple[str, str]]:
        """(key, rest of the line) when the text starts with a key."""
        if text[0] in "\"'":
            key, end = self.quoted(text, 0)
            rest = re.match(r" *:(?= |$)", text[end:])
            return (key, text[end + rest.end():].strip(" ")) if rest else None
        if text[0] in "[{":
            return None
        colon = re.search(r":(?= |$)", text)
        key = text[:colon.start()].rstrip(" ") if colon else ""
        if not colon or " #" in key:
            return None
        self.check_plain(key)
        if key == "<<":
            raise self.fail("a merge key")
        return key, text[colon.end():].strip(" ")

    def mapping(self, indent: int) -> Map:
        result = Map()
        while True:
            self.skip()
            if self.at >= len(self.lines) or self.indent() < indent:
                return result
            text = self.text()
            if self.indent() > indent:
                raise self.fail("unexpected indentation")
            found = None if self.is_item(text) else self.key(text)
            if found is None:
                if self.is_item(text):
                    raise self.fail("a list item between keys")
                raise self.fail("a key with `:` was expected")
            key, rest = found
            if key in result:
                raise self.fail(f"the key {key!r:.60} is there twice")
            result.lines[key] = self.at + 1
            result[key] = self.value(rest, indent, True)

    def sequence(self, indent: int) -> Seq:
        result = Seq()
        while True:
            self.skip()
            if self.at >= len(self.lines) or self.indent() < indent:
                return result
            text = self.text()
            if self.indent() > indent:
                raise self.fail("unexpected indentation")
            if not self.is_item(text):
                return result  # the parent mapping goes on, or reports the line
            result.lines.append(self.at + 1)
            rest = text[1:].lstrip(" ")
            if rest and not rest.startswith("#") and (self.is_item(rest) or self.key(rest) is not None):
                column = self.indent() + len(text) - len(rest)
                self.lines[self.at] = " " * column + rest
                result.append(self.block(column))
            else:
                result.append(self.value(rest, indent, False))

    # --- values --------------------------------------------------------------------------------

    def value(self, text: str, indent: int, in_mapping: bool) -> Any:
        """The value that starts with `text` on the current line and belongs to a parent at `indent`."""
        start = self.at
        if not text or text.startswith("#"):
            self.at += 1
            self.skip()
            if self.at < len(self.lines):
                here = self.indent()
                if here > indent or (in_mapping and here == indent and self.is_item(self.text())):
                    return self.block(here)
            return ""
        if text[0] in "|>":
            return self.block_scalar(text, indent)
        if text[0] in "[{":
            value, end = self.flow(text, 0, indent)
            self.end_of_line(self.lines[self.at].strip(" ")[end:] if self.at > start else text[end:])
            return value
        if text[0] in "\"'":
            value, end = self.quoted(text, 0)
            self.end_of_line(text[end:])
            return value
        return self.plain(text, indent)

    def end_of_line(self, rest: str) -> None:
        if rest.strip(" ") and not re.match(r" +#", rest):
            raise self.fail("text after the end of a value")
        self.at += 1

    def check_plain(self, text: str) -> None:
        if not text or text[0] in ",[]{}#&*!|>'\"%@`" or re.match(r"[-?:](?: |$)", text):
            raise self.fail("an anchor, a tag or another special character at the start of a value")
        if "\t" in text:
            raise self.fail("a tab")

    def plain(self, text: str, indent: int) -> str:
        parts = []
        while True:
            comment = re.search(r" #", text)
            text = (text[:comment.start()] if comment else text).strip(" ")
            if parts or text:
                if not parts:
                    self.check_plain(text)
                if re.search(r":(?: |$)", text) or "\t" in text:
                    raise self.fail("`: ` inside a value; put the value in quotes")
            parts.append(text)
            self.at += 1
            if self.at >= len(self.lines) or not self.lines[self.at].strip(" "):
                following = self.at
                while following < len(self.lines) and not self.lines[following].strip(" "):
                    following += 1
                if following < len(self.lines) and self.inside(following, indent):
                    raise self.fail("an empty line inside a value", following)
                break
            if not self.inside(self.at, indent):
                break
            if comment:
                raise self.fail("a value that goes on after a comment")
            text = self.text()
        return " ".join(parts)

    def inside(self, at: int, indent: int) -> bool:
        line = self.lines[at]
        return len(line) - len(line.lstrip(" ")) > indent and not line.lstrip(" ").startswith("#")

    def block_scalar(self, header: str, indent: int) -> str:
        match = BLOCK_HEADER.match(header)
        if not match:
            raise self.fail("the header of a text block")
        folded = match.group(1) == ">"
        chomp = match.group(2) or match.group(5) or ""
        explicit = match.group(3) or match.group(4)
        self.at += 1
        rows: List[str] = []
        while self.at < len(self.lines):
            line = self.lines[self.at]
            if line.strip(" ") and len(line) - len(line.lstrip(" ")) <= indent:
                break
            rows.append(line)
            self.at += 1
        ended = self.at < len(self.lines)
        first = next((number for number, row in enumerate(rows) if row.strip(" ")), len(rows))
        if explicit:
            width = indent + int(explicit)
        elif first < len(rows):
            width = len(rows[first]) - len(rows[first].lstrip(" "))
        else:
            width = max([len(row) for row in rows] + [0])
        for row in rows:
            if row.strip(" ") and len(row) - len(row.lstrip(" ")) < width:
                raise self.fail("a line of a text block with too little indentation", self.at - 1)
        if not explicit and any(len(row) > width for row in rows[:first]):
            raise self.fail("an empty line with too much indentation at the start of a text block", self.at - 1)
        body = [row[width:] for row in rows]
        if not ended and body and not body[-1]:
            body.pop()  # the file ends with a line break, so this is no line of its own
            ended = True
        end = len(body)
        while end and not body[end - 1]:
            end -= 1
        if not end:
            return "\n" * len(body) if chomp == "+" else ""
        text = self.join(body[:end], folded)
        if chomp == "-":
            return text
        return text + ("\n" if end < len(body) or ended else "") + ("\n" * (len(body) - end) if chomp == "+" else "")

    @staticmethod
    def join(body: List[str], folded: bool) -> str:
        """`|` keeps line breaks. `>` makes a space of a single one between two lines that are not indented."""
        at = 0
        while not body[at]:
            at += 1
        parts = ["\n" * at]
        while True:
            parts.append(body[at])
            following = at + 1
            while following < len(body) and not body[following]:
                following += 1
            if following >= len(body):
                return "".join(parts)
            blanks = following - at - 1
            if folded and body[at][0] not in " \t" and body[following][0] not in " \t":
                parts.append("\n" * blanks or " ")
            else:
                parts.append("\n" * (blanks + 1))
            at = following

    def quoted(self, text: str, at: int) -> Tuple[str, int]:
        """The text in quotes at this place, and the place after it."""
        quote, at, result = text[at], at + 1, []
        while at < len(text):
            sign = text[at]
            if sign == quote:
                if quote == "'" and text[at + 1:at + 2] == "'":
                    result.append("'")
                    at += 2
                    continue
                return "".join(result), at + 1
            if sign == "\\" and quote == '"':
                code = text[at + 1:at + 2]
                if code in WIDTH:
                    digits = text[at + 2:at + 2 + WIDTH[code]]
                    if not re.fullmatch(r"[0-9a-fA-F]{%d}" % WIDTH[code], digits) or int(digits, 16) > 0x10FFFF:
                        raise self.fail("an unknown escape")
                    result.append(chr(int(digits, 16)))
                    at += 2 + WIDTH[code]
                    continue
                if code not in ESCAPES or not code:
                    raise self.fail("an unknown escape")
                result.append(ESCAPES[code])
                at += 2
                continue
            result.append(sign)
            at += 1
        raise self.fail("text in quotes that does not end on its line")

    # --- flow collections ----------------------------------------------------------------------

    def flow(self, text: str, at: int, indent: int) -> Tuple[Any, int]:
        """`[...]` or `{...}`, also over several lines."""
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise self.fail("too many levels")
        is_map = text[at] == "{"
        close = "}" if is_map else "]"
        result: Any = Map() if is_map else Seq()
        text, at = self.flow_next(text, at + 1, indent)
        while text[at] != close:
            line = self.at + 1
            if is_map:
                key, at = self.flow_scalar(text, at)
                if at >= len(text) or text[at] != ":":
                    raise self.fail("a key with `:` was expected")
                if key in result or key == "<<":
                    raise self.fail("a key that is there twice, or a merge key")
                result.lines[key] = line
                text, at = self.flow_next(text, at + 1, indent)
                if text[at] in ",}":
                    result[key] = ""
                else:
                    result[key], text, at = self.flow_value(text, at, indent)
            else:
                value, text, at = self.flow_value(text, at, indent)
                if at < len(text) and text[at] == ":":
                    raise self.fail("a key inside a list")
                result.append(value)
                result.lines.append(line)
            text, at = self.flow_next(text, at, indent)
            if text[at] == ",":
                text, at = self.flow_next(text, at + 1, indent)
                if text[at] == ",":
                    raise self.fail("two commas")
            elif text[at] != close:
                raise self.fail("a comma was expected")
        self.depth -= 1
        return result, at + 1

    def flow_value(self, text: str, at: int, indent: int) -> Tuple[Any, str, int]:
        if text[at] in "[{":
            start = self.at
            value, at = self.flow(text, at, indent)
            if self.at > start:
                text = self.lines[self.at].strip(" ")
            return value, text, at
        value, at = self.flow_scalar(text, at)
        return value, text, at

    def flow_scalar(self, text: str, at: int) -> Tuple[str, int]:
        if text[at] in "\"'":
            value, at = self.quoted(text, at)
        else:
            match = re.compile(r"(?:[^,\[\]{}:?# \t]|:(?![ ,\[\]{}]|$)| +(?![#, \]}:])|(?<! )#)*").match(text, at)
            end = match.end() if match else at
            value = text[at:end].rstrip(" ")
            self.check_plain(value)
            if value[0] == ":":
                raise self.fail("a value that starts with a colon")
            at = end
        while at < len(text) and text[at] == " ":
            at += 1
        return value, at

    def flow_next(self, text: str, at: int, indent: int) -> Tuple[str, int]:
        """The next sign that counts, if needed on a later line."""
        while True:
            while at < len(text) and text[at] == " ":
                at += 1
            if at < len(text) and not (text[at] == "#" and (at == 0 or text[at - 1] == " ")):
                if text[at] == "\t":
                    raise self.fail("a tab")
                return text, at
            self.at += 1
            self.skip()
            if self.at >= len(self.lines):
                raise self.fail("a list or mapping that does not end", len(self.lines) - 1)
            if self.indent() < indent:  # the closing bracket often stands below the key
                raise self.fail("a list or mapping over several lines with too little indentation")
            text, at = self.text(), 0
