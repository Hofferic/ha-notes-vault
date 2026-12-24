"""The language of Obsidian Bases: filters and formulas over the properties of notes.

A parser and an evaluator of its own, so nothing a note or an assistant writes is ever
run as code. Covers what https://obsidian.md/help/bases/syntax and /functions describe,
apart from what only makes sense inside Obsidian. Imports nothing from Home Assistant.
"""

from __future__ import annotations

import calendar
import math
import random
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date as Date
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Any, Protocol

from .vault import VaultError

#: Evaluated parts one view may take. A house with thousands of notes takes about a
#: hundred thousand; more than this is a mistake, or meant to keep the machine busy.
MAX_STEPS = 4_000_000
_MAX_TEXT = 100_000
_MAX_DEPTH = 60


class ExpressionError(VaultError):
    """An expression that can't be read or worked out. The text says why."""


# -- Values ------------------------------------------------------------------------


@dataclass(slots=True, frozen=True)
class Link:
    """A link to a note, whether there is one or not."""

    target: str
    #: Where the note is, or None if there's none.
    path: str | None = None
    display: Any = None


@dataclass(slots=True, frozen=True)
class Url:
    """An address."""

    href: str
    display: Any = None


@dataclass(slots=True, frozen=True)
class Image:
    """Something shown as a picture."""

    source: Any


@dataclass(slots=True, frozen=True)
class Duration:
    """A time span. Months are apart, as they aren't all as long."""

    months: float = 0
    time: timedelta = timedelta()

    @property
    def days(self) -> float:
        """The length in days, a month counting as 30."""
        return self.months * 30 + self.time / timedelta(days=1)


class File(Protocol):
    """What a file has to offer. See `queries.VaultFile`."""

    path: str

    def attribute(self, name: str) -> Any:
        """Return one of the fields Obsidian gives a file."""

    def property(self, name: str) -> Any:
        """Return a property from the frontmatter."""

    def links_to(self, path: str) -> bool:
        """Return whether it links to the file at `path`."""

    def has_tag(self, tag: str) -> bool:
        """Return whether it has a tag, or one nested in it."""


@dataclass(slots=True)
class Scope:
    """What an expression can refer to."""

    file: File
    #: The note a view is shown in, which `this` means.
    this: File | None = None
    formulas: Mapping[str, Node] = field(default_factory=dict)
    find: Callable[[str], File | None] = lambda _path: None
    resolve: Callable[[str], str | None] = lambda _target: None
    now: datetime = field(default_factory=datetime.now)
    language: str = "en"
    names: dict[str, Any] = field(default_factory=dict)
    budget: list[int] = field(default_factory=lambda: [MAX_STEPS])
    cache: dict[str, Any] = field(default_factory=dict)
    running: set[str] = field(default_factory=set)

    def formula(self, name: str) -> Any:
        """Work out a formula of the base, once per file."""
        if name in self.cache:
            return self.cache[name]
        if name not in self.formulas:
            return None
        if name in self.running:
            raise ExpressionError(f"The formula {name!r} refers to itself.")
        self.running.add(name)
        try:
            names, self.names = self.names, {}
            result = self.cache[name] = evaluate(self.formulas[name], self)
            self.names = names
        finally:
            self.running.discard(name)
        return result

    def link(self, target: str, display: Any = None) -> Link:
        """Return a link, resolved as Obsidian does."""
        name = target.strip().removeprefix("[[").removesuffix("]]")
        name, _, label = name.partition("|")
        bare = re.split(r"[#^]", name, maxsplit=1)[0].strip()
        return Link(bare or name, self.resolve(bare), display or label or None)


# -- Reading -----------------------------------------------------------------------

#: An operation and its operands: other nodes, or plain values.
type Node = tuple[Any, ...]

_TOKEN = re.compile(
    r"""\s*(?:
      (?P<number>\d+(?:\.\d+)?|\.\d+)
    | (?P<text>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')
    | (?P<name>[^\W\d][\w$-]*(?<!-))
    | (?P<op>==|!=|<=|>=|&&|\|\||[-+*/%<>!()\[\]{},.:])
    )""",
    re.VERBOSE,
)
_REGEX = re.compile(r"/((?:[^/\\\[\n]|\\.|\[(?:[^\]\\\n]|\\.)*\])+)/([gimsuy]*)")
#: A repeated group with a repetition in it can take forever on the wrong text.
_RUNAWAY = re.compile(r"\((?:[^()\\]|\\.)*[+*}](?:[^()\\]|\\.)*\)\s*[+*{]")
_BINDING = {
    "||": 1,
    "&&": 2,
    "==": 3,
    "!=": 3,
    "<": 4,
    ">": 4,
    "<=": 4,
    ">=": 4,
    "+": 5,
    "-": 5,
    "*": 6,
    "/": 6,
    "%": 6,
}
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r"}


class _Parser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.at = 0
        self.depth = 0
        self.kind, self.value = "", ""
        self._advance()

    def _advance(self) -> None:
        match = _TOKEN.match(self.text, self.at)
        if match and match.lastgroup:
            self.kind, self.value = match.lastgroup, match[match.lastgroup]
            self.start, self.at = match.start(match.lastgroup), match.end()
        elif self.text[self.at :].strip():
            raise ExpressionError(f"Can't read {self.text[self.at :].strip()[:30]!r}.")
        else:
            self.kind, self.value, self.start = "end", "", len(self.text)

    def _take(self, value: str) -> bool:
        if self.kind == "op" and self.value == value:
            self._advance()
            return True
        return False

    def _expect(self, value: str) -> None:
        if not self._take(value):
            found = repr(self.value) if self.kind != "end" else "the end"
            raise ExpressionError(f"Expected {value!r} instead of {found}.")

    def whole(self) -> Node:
        """Read all of the text."""
        node = self.expression()
        if self.kind != "end":
            raise ExpressionError(f"Didn't expect {self.value!r}.")
        return node

    def expression(self, binding: int = 0) -> Node:
        """Read as far as operators bind at least this strongly."""
        self.depth += 1
        if self.depth > _MAX_DEPTH:
            raise ExpressionError("The expression is nested too deeply.")
        left = self._unary()
        while self.kind == "op" and (power := _BINDING.get(self.value, 0)) > binding:
            operator = self.value
            self._advance()
            left = ("binary", operator, left, self.expression(power))
        self.depth -= 1
        return left

    def _unary(self) -> Node:
        for operator in ("!", "-"):
            if self._take(operator):
                self.depth += 1
                if self.depth > _MAX_DEPTH:
                    raise ExpressionError("The expression is nested too deeply.")
                node = ("unary", operator, self._unary())
                self.depth -= 1
                return node
        return self._postfix(self._primary())

    def _items(self, end: str) -> list[Node]:
        items: list[Node] = []
        while not self._take(end):
            items.append(self.expression())
            if self.kind == "op" and self.value == end:
                continue
            self._expect(",")
        return items

    def _primary(self) -> Node:
        kind, value = self.kind, self.value
        if kind == "op" and value == "/":
            return self._regex()
        self._advance()
        if kind == "number":
            number = float(value)
            return ("value", int(number) if number.is_integer() else number)
        if kind == "text":
            plain = re.sub(
                r"\\(.)",
                lambda m: _ESCAPES.get(m[1], m[1]),
                value[1:-1],
                flags=re.DOTALL,
            )
            return ("value", plain)
        if kind == "name":
            constants = {"true": True, "false": False, "null": None}
            if value in constants:
                return ("value", constants[value])
            if self._take("("):
                return ("call", value, self._items(")"))
            return ("name", value)
        if kind == "op" and value == "(":
            node = self.expression()
            self._expect(")")
            return node
        if kind == "op" and value == "[":
            return ("list", self._items("]"))
        found = repr(value) if kind != "end" else "the end"
        raise ExpressionError(f"Didn't expect {found}.")

    def _regex(self) -> Node:
        match = _REGEX.match(self.text, self.start)
        if not match:
            raise ExpressionError("Can't read the regular expression.")
        if len(match[1]) > 200 or _RUNAWAY.search(match[1]):
            raise ExpressionError("That regular expression could take forever.")
        flags = re.NOFLAG
        for letter, flag in (
            ("i", re.IGNORECASE),
            ("m", re.MULTILINE),
            ("s", re.DOTALL),
        ):
            if letter in match[2]:
                flags |= flag
        try:
            pattern = re.compile(match[1], flags)
        except re.error as err:
            raise ExpressionError(f"Not a regular expression: {err}.") from err
        self.at = match.end()
        self._advance()
        return ("value", (pattern, "g" in match[2]))

    def _postfix(self, node: Node) -> Node:
        while True:
            if self._take("."):
                if self.kind != "name":
                    raise ExpressionError("Expected a name after the dot.")
                name = self.value
                self._advance()
                if self._take("("):
                    node = ("method", node, name, self._items(")"))
                else:
                    node = ("attribute", node, ("value", name))
            elif self._take("["):
                node = ("attribute", node, self.expression())
                self._expect("]")
            else:
                return node


@lru_cache(maxsize=512)
def parse(text: str) -> Node:
    """Read an expression."""
    if len(text) > 4000:
        raise ExpressionError("The expression is too long.")
    try:
        return _Parser(text).whole()
    except ExpressionError as err:
        raise ExpressionError(f"{err} In: {text[:120]}") from None


# -- Working out -------------------------------------------------------------------

_DATE = re.compile(
    r"\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:?\d\d)?)?$"
)
_DURATION = re.compile(r"\s*([+-]?\d+(?:\.\d+)?)\s*([A-Za-z]+)")
_UNITS: dict[str, tuple[float, timedelta]] = {}
for _names, _months, _time in (
    (("y", "year", "years"), 12, timedelta()),
    (("M", "month", "months"), 1, timedelta()),
    (("w", "week", "weeks"), 0, timedelta(weeks=1)),
    (("d", "day", "days"), 0, timedelta(days=1)),
    (("h", "hour", "hours"), 0, timedelta(hours=1)),
    (("m", "minute", "minutes"), 0, timedelta(minutes=1)),
    (("s", "second", "seconds"), 0, timedelta(seconds=1)),
):
    _UNITS.update(dict.fromkeys(_names, (_months, _time)))


def to_date(value: Any) -> datetime | None:
    """Return a date as one, or a text that is one. Times are local."""
    if isinstance(value, datetime):
        return value.astimezone().replace(tzinfo=None) if value.tzinfo else value
    if isinstance(value, Date):
        return datetime(value.year, value.month, value.day)
    if isinstance(value, str) and _DATE.match(value.strip()):
        try:
            return to_date(datetime.fromisoformat(value.strip()))
        except ValueError:
            return None
    return None


def to_duration(value: Any) -> Duration | None:
    """Read "1 day" or "2h 30m"."""
    if isinstance(value, Duration):
        return value
    if not isinstance(value, str):
        return None
    months, time, at = 0.0, timedelta(), 0
    while match := _DURATION.match(value, at):
        if match[2] not in _UNITS:
            return None
        amount, (month, span) = float(match[1]), _UNITS[match[2]]
        try:
            months, time = months + amount * month, time + amount * span
        except OverflowError as err:
            raise ExpressionError("That time span is too long.") from err
        at = match.end()
    return Duration(months, time) if at and not value[at:].strip() else None


def _shift(moment: datetime, span: Duration, sign: int) -> datetime:
    try:
        whole = moment.year * 12 + moment.month - 1 + sign * int(span.months)
        year, month = whole // 12, whole % 12 + 1
        day = min(moment.day, calendar.monthrange(year, month)[1])
        return moment.replace(year=year, month=month, day=day) + sign * span.time
    except (OverflowError, ValueError, calendar.IllegalMonthError) as err:
        raise ExpressionError("That date is out of range.") from err


def _is_file(value: Any) -> bool:
    return hasattr(value, "links_to")


def kind_of(value: Any) -> str:
    """Name the type of a value, as `isType` knows it."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, (datetime, Date)):
        return "date"
    names = {str: "string", list: "list", dict: "object"}
    names |= {Link: "link", Url: "url", Duration: "duration", Image: "image"}
    if type(value) in names:
        return names[type(value)]
    return "file" if _is_file(value) else "object"


def truthy(value: Any) -> bool:
    """Return whether a value counts as true."""
    return bool(value) if not _is_file(value) else True


def as_text(value: Any) -> str:
    """Write a value the way a formula does."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    if isinstance(value, datetime):
        plain = value.hour == value.minute == value.second == 0
        return value.strftime("%Y-%m-%d" if plain else "%Y-%m-%d %H:%M:%S")
    if isinstance(value, Link):
        return as_text(value.display) or value.target.rsplit("/", 1)[-1]
    if isinstance(value, Url):
        return as_text(value.display) or value.href
    if isinstance(value, Image):
        return as_text(value.source)
    if isinstance(value, list):
        return ", ".join(map(as_text, value))
    if isinstance(value, Duration):
        return f"{value.days:g} days"
    if _is_file(value):
        return value.path
    return str(value)


def _same_note(left: Any, right: Any) -> bool | None:
    """Compare links and files by the note they mean, or return None for others."""
    sides = []
    for value in (left, right):
        if isinstance(value, Link):
            sides.append(value.path or value.target.casefold())
        elif _is_file(value):
            sides.append(value.path)
        else:
            return None
    return sides[0] == sides[1]


def equal(left: Any, right: Any) -> bool:
    """Compare two values as `==` does."""
    if (same := _same_note(left, right)) is not None:
        return same
    if isinstance(left, Url):
        left = left.href
    if isinstance(right, Url):
        right = right.href
    if isinstance(left, (datetime, Date)) or isinstance(right, (datetime, Date)):
        one, other = to_date(left), to_date(right)
        return one is not None and one == other
    if isinstance(left, bool) is not isinstance(right, bool):
        return False
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(map(equal, left, right))
    return bool(left == right)


def _compare(operator: str, left: Any, right: Any) -> bool:
    if isinstance(left, (datetime, Date)) or isinstance(right, (datetime, Date)):
        left, right = to_date(left), to_date(right)
    elif isinstance(left, Duration) or isinstance(right, Duration):
        one, other = to_duration(left), to_duration(right)
        left, right = one and one.days, other and other.days
    if left is None or right is None:
        return False
    numbers = isinstance(left, (int, float)) and isinstance(right, (int, float))
    if not numbers and type(left) is not type(right):
        return False
    if not numbers and not isinstance(left, (str, datetime)):
        return False
    return {
        "<": lambda: left < right,
        ">": lambda: left > right,
        "<=": lambda: left <= right,
        ">=": lambda: left >= right,
    }[operator]()


def _limited(text: str) -> str:
    if len(text) > _MAX_TEXT:
        raise ExpressionError("The text gets too long.")
    return text


def _arithmetic(operator: str, left: Any, right: Any) -> Any:
    if isinstance(left, (datetime, Date)):
        moment = to_date(left)
        if operator == "-" and (other := to_date(right)):
            return Duration(0, moment - other)
        if operator in "+-" and (span := to_duration(right)):
            return _shift(moment, span, 1 if operator == "+" else -1)
        if operator == "+":
            return as_text(left) + as_text(right)
        return None
    if isinstance(left, Duration):
        if operator in "+-" and (span := to_duration(right)):
            sign = 1 if operator == "+" else -1
            return Duration(
                left.months + sign * span.months, left.time + sign * span.time
            )
        if operator in "*/" and isinstance(right, (int, float)) and right:
            by = right if operator == "*" else 1 / right
            return Duration(left.months * by, left.time * by)
        return None
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        try:
            if operator == "+":
                return left + right
            if operator == "-":
                return left - right
            if operator == "*":
                return float(left) * right if abs(left) > 1e15 else left * right
            if operator == "/":
                return left / right if right else None
            return math.fmod(left, right) if right else None
        except OverflowError as err:
            raise ExpressionError("The number is too large.") from err
    if operator == "+" and left is not None and right is not None:
        if isinstance(left, list) and isinstance(right, list):
            return left + right
        return _limited(as_text(left) + as_text(right))
    if operator == "+":
        return left if right is None else right
    return None


def evaluate(node: Node, scope: Scope) -> Any:
    """Work out an expression for the file of a scope."""
    scope.budget[0] -= 1
    if scope.budget[0] < 0:
        raise ExpressionError("This takes too long. Narrow it down with a filter.")
    what = node[0]
    if what == "value":
        return node[1]
    if what == "name":
        return _name(node[1], scope)
    if what == "binary":
        _, operator, left, right = node
        one = evaluate(left, scope)
        if operator == "&&":
            return evaluate(right, scope) if truthy(one) else one
        if operator == "||":
            return one if truthy(one) else evaluate(right, scope)
        other = evaluate(right, scope)
        if operator == "==":
            return equal(one, other)
        if operator == "!=":
            return not equal(one, other)
        if operator in ("<", ">", "<=", ">="):
            return _compare(operator, one, other)
        return _arithmetic(operator, one, other)
    if what == "unary":
        value = evaluate(node[2], scope)
        if node[1] == "!":
            return not truthy(value)
        return -value if isinstance(value, (int, float)) else None
    if what == "attribute":
        base = node[1]
        key = evaluate(node[2], scope)
        # `note.x`, `formula.x` and `this.x` aren't values of their own.
        if base[0] == "name" and base[1] not in scope.names:
            if base[1] == "note":
                return wrap(scope.file.property(str(key)), scope)
            if base[1] == "formula":
                return scope.formula(str(key))
            if base[1] == "this" and scope.this is not None:
                if key == "file":
                    return scope.this
                return wrap(scope.this.property(str(key)), scope)
        return _attribute(evaluate(base, scope), key, scope)
    if what == "list":
        return [evaluate(item, scope) for item in node[1]]
    if what == "call":
        return _call(node[1], node[2], scope)
    return _method(evaluate(node[1], scope), node[2], node[3], scope)


def wrap(value: Any, scope: Scope) -> Any:
    """Turn a property from the frontmatter into what a formula works with."""
    if isinstance(value, str):
        if value.startswith("[[") and value.endswith("]]") and "\n" not in value:
            return scope.link(value)
        if value.startswith(("https://", "http://")) and " " not in value:
            return Url(value)
        return value
    if isinstance(value, list):
        return [wrap(item, scope) for item in value]
    if isinstance(value, Date):
        return to_date(value)
    return value


def _name(name: str, scope: Scope) -> Any:
    if name in scope.names:
        return scope.names[name]
    if name == "file":
        return scope.file
    if name == "this":
        return scope.this
    if name == "note":
        return wrap(scope.file.attribute("properties"), scope)
    return wrap(scope.file.property(name), scope)


def _attribute(value: Any, key: Any, scope: Scope) -> Any:
    if value is None:
        return None
    if _is_file(value):
        return value if key == "file" else wrap(value.attribute(str(key)), scope)
    if isinstance(value, dict):
        return wrap(value.get(key), scope)
    if isinstance(value, (list, str)):
        if key == "length":
            return len(value)
        if isinstance(key, int) and 0 <= key < len(value):
            return value[key]
        return None
    if isinstance(value, datetime):
        if key == "millisecond":
            return value.microsecond // 1000
        if key in ("year", "month", "day", "hour", "minute", "second"):
            return getattr(value, key)
        return None
    if isinstance(value, Duration):
        per = {"days": 86400, "hours": 3600, "minutes": 60, "seconds": 1}
        if key == "milliseconds":
            return value.days * 86_400_000
        return value.days * 86400 / per[key] if key in per else None
    return None


# -- Functions ---------------------------------------------------------------------


def _number(value: Any) -> float | int | None:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, datetime):
        return value.timestamp() * 1000
    try:
        number = float(as_text(value))
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    return int(number) if number.is_integer() else number


def _call(name: str, args: list[Node], scope: Scope) -> Any:
    if name == "if":
        if not args:
            raise ExpressionError("if() needs a condition.")
        chosen = 1 if truthy(evaluate(args[0], scope)) else 2
        return evaluate(args[chosen], scope) if chosen < len(args) else None
    values = [evaluate(arg, scope) for arg in args]
    first = values[0] if values else None
    if name in ("min", "max"):
        numbers = [v for v in values if isinstance(v, (int, float))]
        return (min if name == "min" else max)(numbers) if numbers else None
    if name == "now":
        return scope.now
    if name == "today":
        return scope.now.replace(hour=0, minute=0, second=0, microsecond=0)
    if name == "random":
        return random.random()
    if name == "date":
        return to_date(first)
    if name == "duration":
        return to_duration(first)
    if name == "number":
        return _number(first)
    if name == "list":
        return first if isinstance(first, list) else [first]
    if name == "link":
        display = values[1] if len(values) > 1 else None
        if _is_file(first):
            return Link(first.path, first.path, display)
        if isinstance(first, Link):
            return Link(first.target, first.path, display or first.display)
        text = first.href if isinstance(first, Url) else as_text(first)
        if text.startswith(("https://", "http://")):
            return Url(text, display)
        return scope.link(text, display) if text else None
    if name == "file":
        return _as_file(first, scope)
    if name == "image":
        return Image(first) if first else None
    if name in ("escapeHTML", "html"):
        # Shown as text: nothing a note says ends up as HTML in Home Assistant.
        return as_text(first)
    if name == "icon":
        return None
    raise ExpressionError(f"There is no function {name}().")


def _as_file(value: Any, scope: Scope) -> File | None:
    if _is_file(value):
        return value
    link = value if isinstance(value, Link) else scope.link(as_text(value))
    return scope.find(link.path) if link.path else None


def _method(value: Any, name: str, args: list[Node], scope: Scope) -> Any:
    if isinstance(value, list) and name in ("filter", "map", "reduce"):
        return _each(value, name, args, scope)
    given = [evaluate(arg, scope) for arg in args]
    if name == "isTruthy":
        return truthy(value)
    if name == "isType":
        return bool(given) and kind_of(value) == given[0]
    if name == "toString":
        return as_text(value)
    if name == "isEmpty":
        return value is None or value in ("", [], {})
    # A property that isn't there has nothing to work with, which isn't a mistake.
    if value is None:
        return None
    if isinstance(value, Url) or (isinstance(value, Link) and name in _TEXT):
        value = as_text(value) if isinstance(value, Link) else value.href
    if isinstance(value, str) and name in _TEXT:
        return _TEXT[name](value, *_padded(given, name))
    if isinstance(value, (int, float)) and name in _NUMBERS:
        return _NUMBERS[name](value, *_padded(given, name))
    if isinstance(value, list) and name in _LISTS:
        return _LISTS[name](value, *_padded(given, name))
    if isinstance(value, datetime):
        return _date_method(value, name, given, scope)
    if isinstance(value, dict) and name in ("keys", "values"):
        return wrap(list(getattr(value, name)()), scope)
    if isinstance(value, Link):
        if name == "asFile":
            return _as_file(value, scope)
        if name == "linksTo":
            other = _as_file(given[0], scope) if given else None
            found = _as_file(value, scope)
            return bool(found and other and found.links_to(other.path))
    if _is_file(value):
        if name == "asLink":
            return Link(value.path, value.path, given[0] if given else None)
        if name == "asFile":
            return value
        if name == "hasLink":
            other = _as_file(given[0], scope) if given and given[0] else None
            return bool(other and value.links_to(other.path))
        if name == "hasProperty":
            return (
                as_text(given[0]) in value.attribute("properties") if given else False
            )
        if name == "hasTag":
            tags = given[0] if given and isinstance(given[0], list) else given
            return any(value.has_tag(as_text(tag)) for tag in tags)
        if name == "inFolder":
            folder = as_text(given[0]).strip("/") if given else ""
            return not folder or value.path.startswith(f"{folder}/")
    raise ExpressionError(f"There is no function {name}() for a {kind_of(value)}.")


def _each(values: list[Any], name: str, args: list[Node], scope: Scope) -> Any:
    if not args:
        raise ExpressionError(f"{name}() needs an expression.")
    before = scope.names
    result: Any = [] if name != "reduce" else None
    if name == "reduce" and len(args) > 1:
        result = evaluate(args[1], scope)
    try:
        for index, value in enumerate(values):
            scope.names = {**before, "value": value, "index": index}
            if name == "reduce":
                scope.names["acc"] = result
                result = evaluate(args[0], scope)
                continue
            found = evaluate(args[0], scope)
            if name == "map":
                result.append(found)
            elif truthy(found):
                result.append(value)
    finally:
        scope.names = before
    return result


def _has(value: Any, wanted: Any) -> bool:
    if isinstance(value, list):
        return any(equal(item, wanted) for item in value)
    return as_text(wanted) in value


def _replace(text: str, pattern: Any, replacement: Any) -> str:
    new = as_text(replacement)
    if isinstance(pattern, tuple):
        expression, everywhere = pattern
        new = re.sub(r"\$(\d)", r"\\g<\1>", new.replace("\\", "\\\\"))
        try:
            return _limited(
                expression.sub(new, text[:_MAX_TEXT], count=0 if everywhere else 1)
            )
        except (re.error, IndexError) as err:
            raise ExpressionError(f"Can't replace that: {err}.") from err
    return _limited(text.replace(as_text(pattern), new)) if pattern else text


def _split(text: str, separator: Any, count: Any) -> list[str]:
    if isinstance(separator, tuple):
        parts = separator[0].split(text[:_MAX_TEXT])
    else:
        parts = text.split(as_text(separator)) if separator else list(text)
    return parts[: int(count)] if isinstance(count, (int, float)) else parts


def _cut(value: Any, start: Any, end: Any) -> Any:
    first = int(start) if isinstance(start, (int, float)) else 0
    last = int(end) if isinstance(end, (int, float)) else None
    return value[first:last]


def _repeat(text: str, count: Any) -> str:
    times = int(count) if isinstance(count, (int, float)) else 0
    if times * len(text) > _MAX_TEXT:
        raise ExpressionError("The text gets too long.")
    return text * max(times, 0)


def _unique(values: list[Any]) -> list[Any]:
    found: list[Any] = []
    for value in values:
        if not any(equal(value, other) for other in found):
            found.append(value)
        if len(found) > 5000:
            raise ExpressionError("The list is too long for unique().")
    return found


def _flat(values: list[Any]) -> list[Any]:
    found: list[Any] = []
    for value in values:
        found += _flat(value) if isinstance(value, list) else [value]
    return found


def _round(value: float, digits: Any) -> float | int:
    # Halves go up, as in JavaScript, not to the even neighbour.
    factor = 10 ** min(max(int(digits or 0), 0), 15)
    rounded = math.floor(value * factor + 0.5) / factor
    return rounded if digits else int(rounded)


def _mean(values: list[Any]) -> float | None:
    numbers = [v for v in values if isinstance(v, (int, float))]
    return sum(numbers) / len(numbers) if numbers else None


#: Functions by type. Every one takes the value and as many arguments as given in
#: `_ARGUMENTS`, the ones that weren't passed being None; None there takes them all.
_TEXT: dict[str, Callable[..., Any]] = {
    "contains": _has,
    "containsAll": lambda t, *all_: all(_has(t, v) for v in all_),
    "containsAny": lambda t, *any_: any(_has(t, v) for v in any_),
    "startsWith": lambda t, v: t.startswith(as_text(v)),
    "endsWith": lambda t, v: t.endswith(as_text(v)),
    "lower": lambda t: t.lower(),
    "upper": lambda t: t.upper(),
    "title": lambda t: re.sub(r"\b\w", lambda m: m[0].upper(), t.lower()),
    "trim": lambda t: t.strip(),
    "reverse": lambda t: t[::-1],
    "repeat": _repeat,
    "replace": _replace,
    "split": _split,
    "slice": _cut,
    "matches": lambda t, p: bool(isinstance(p, tuple) and p[0].search(t[:_MAX_TEXT])),
}
_NUMBERS: dict[str, Callable[..., Any]] = {
    "abs": abs,
    "ceil": math.ceil,
    "floor": math.floor,
    "round": _round,
    "toFixed": lambda n, d: f"{_round(n, d or 0):.{min(max(int(d or 0), 0), 15)}f}",
}
_LISTS: dict[str, Callable[..., Any]] = {
    "contains": _has,
    "containsAll": _TEXT["containsAll"],
    "containsAny": _TEXT["containsAny"],
    "join": lambda v, s: _limited(
        (", " if s is None else as_text(s)).join(map(as_text, v))
    ),
    "flat": _flat,
    "reverse": lambda v: v[::-1],
    "slice": _cut,
    "sort": lambda v: sorted(v, key=sort_key),
    "unique": _unique,
    "mean": _mean,
    "sum": lambda v: sum(n for n in v if isinstance(n, (int, float))),
}
_ARGUMENTS: dict[str, int | None] = {
    **dict.fromkeys(("containsAll", "containsAny")),
    **dict.fromkeys(("replace", "split", "slice"), 2),
    **dict.fromkeys(
        (
            "contains",
            "startsWith",
            "endsWith",
            "repeat",
            "matches",
            "round",
            "toFixed",
            "join",
        ),
        1,
    ),
}


def _padded(given: list[Any], name: str) -> list[Any]:
    wanted = _ARGUMENTS.get(name, 0)
    return given if wanted is None else (given + [None] * wanted)[:wanted]


_FORMAT = re.compile(
    r"\[([^\]]*)\]|YYYY|YY|MMMM|MMM|MM|M|DD|D|dddd|ddd|HH|H|hh|h|mm|m|ss|s|SSS|A|a|Q|WW|W"
)
_WORDS = {
    "de": (
        "Januar Februar März April Mai Juni Juli August September Oktober November "
        "Dezember",
        "Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag",
        2,
    ),
    "en": (
        "January February March April May June July August September October November "
        "December",
        "Monday Tuesday Wednesday Thursday Friday Saturday Sunday",
        3,
    ),
}
_RELATIVE = (
    (365 * 86400, "year", "Jahr", "Jahren"),
    (30 * 86400, "month", "Monat", "Monaten"),
    (86400, "day", "Tag", "Tagen"),
    (3600, "hour", "Stunde", "Stunden"),
    (60, "minute", "Minute", "Minuten"),
)


def format_date(moment: datetime, pattern: str, language: str = "en") -> str:
    """Write a date in a pattern of Moment.js."""
    months, days, short = _WORDS.get(language.split("-", 1)[0], _WORDS["en"])
    month, day = months.split()[moment.month - 1], days.split()[moment.weekday()]
    hour = moment.hour % 12 or 12
    known = {
        "YYYY": f"{moment.year:04}",
        "YY": f"{moment.year % 100:02}",
        "MMMM": month,
        "MMM": month[:3],
        "MM": f"{moment.month:02}",
        "M": str(moment.month),
        "DD": f"{moment.day:02}",
        "D": str(moment.day),
        "dddd": day,
        "ddd": day[:short],
        "HH": f"{moment.hour:02}",
        "H": str(moment.hour),
        "hh": f"{hour:02}",
        "h": str(hour),
        "mm": f"{moment.minute:02}",
        "m": str(moment.minute),
        "ss": f"{moment.second:02}",
        "s": str(moment.second),
        "SSS": f"{moment.microsecond // 1000:03}",
        "A": "AM" if moment.hour < 12 else "PM",
        "a": "am" if moment.hour < 12 else "pm",
        "Q": str((moment.month + 2) // 3),
        "WW": f"{moment.isocalendar().week:02}",
        "W": str(moment.isocalendar().week),
    }
    return _FORMAT.sub(lambda m: m[1] if m[1] is not None else known[m[0]], pattern)


def relative(moment: datetime, now: datetime, language: str = "en") -> str:
    """Say how long ago or ahead a moment is."""
    seconds = (now - moment).total_seconds()
    german = language.startswith("de")
    for size, name, one, many in _RELATIVE:
        if abs(seconds) >= size:
            count = int(abs(seconds) // size)
            if german:
                text = f"{count} {one if count == 1 else many}"
                return f"vor {text}" if seconds > 0 else f"in {text}"
            text = f"{count} {name}{'' if count == 1 else 's'}"
            return f"{text} ago" if seconds > 0 else f"in {text}"
    return "gerade eben" if german else "just now"


def _date_method(moment: datetime, name: str, given: list[Any], scope: Scope) -> Any:
    if name == "date":
        return moment.replace(hour=0, minute=0, second=0, microsecond=0)
    if name == "time":
        return moment.strftime("%H:%M:%S")
    if name == "format":
        pattern = as_text(given[0]) if given else "YYYY-MM-DD"
        return format_date(moment, pattern, scope.language)
    if name == "relative":
        return relative(moment, scope.now, scope.language)
    raise ExpressionError(f"There is no function {name}() for a date.")


def sort_key(value: Any) -> tuple[Any, ...]:
    """Order values of any kind: numbers in names by size, and nothing at the end."""
    if value is None or value in ("", []):
        return (9,)
    if isinstance(value, (bool, int, float)):
        return (0, float(value))
    if isinstance(value, datetime):
        return (1, value)
    if isinstance(value, Duration):
        return (2, value.days)
    text = as_text(value).casefold()
    parts = re.split(r"(\d+)", text)
    # Every other part is what was split at: a number.
    keys = ((0, int(p), "") if i % 2 else (1, 0, p) for i, p in enumerate(parts))
    return (3, tuple(key for key in keys if key != (1, 0, "")))
