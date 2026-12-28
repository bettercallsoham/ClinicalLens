"""Versioned, value-only rules used by the PostgreSQL normalization job."""

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import lru_cache

RULE_VERSION = "1"
DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
TIME_SHAPE = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}"
    r"(?::[0-9]{2}(?:\.[0-9]+)?)?(?:Z|[+-][0-9]{2}:[0-5][0-9])?"
)
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
INTEGER = re.compile(r"[0-9]{1,18}")
PACKAGE = re.compile(r"^(?:nda[0-9]+ |[0-9.]+\s*(?:ml|hr|actuat)\s+|abuse-deterrent )+")
STRENGTH = re.compile(
    r"\b[0-9]+(?:\.[0-9]+)?(?:/[0-9]+(?:\.[0-9]+)?)*"
    r"\s*(?:mcg|mg|g|units?|unt|meq)\b(?:/(?:ml|hr|actuat)\b)?"
)
BRANDS = {
    "camila": ("norethindrone",),
    "estrostep fe": ("ethinyl estradiol", "norethindrone acetate"),
    "fortamet": ("metformin",),
    "glucophage": ("metformin",),
    "glucophage xr": ("metformin",),
    "glumetza": ("metformin",),
    "jolivette": ("norethindrone",),
    "kyleena": ("levonorgestrel",),
    "levora": ("ethinyl estradiol", "levonorgestrel"),
    "liletta": ("levonorgestrel",),
    "mirena": ("levonorgestrel",),
    "natazia": ("dienogest", "estradiol valerate"),
    "norinyl 1+50": ("mestranol", "norethindrone"),
    "nuvaring": ("ethinyl estradiol", "etonogestrel"),
    "ortho tri-cyclen": ("ethinyl estradiol", "norgestimate"),
    "riomet": ("metformin",),
    "seasonique": ("ethinyl estradiol", "levonorgestrel"),
    "trinessa": ("ethinyl estradiol", "norgestimate"),
    "verzenio": ("abemaciclib",),
    "yaz": ("drospirenone", "ethinyl estradiol"),
    "errin": ("norethindrone",),
}
INGREDIENT_ALIASES = {"metformin hydrochloride": "metformin"}
CANONICAL_UNITS = {
    "4548-4": "%",
    "10834-0": "g/L",
    "33914-3": "mL/min/{1.73_m2}",
    "6768-6": "U/L",
    "1742-6": "U/L",
    "1920-8": "U/L",
}


@lru_cache(maxsize=1024)
def generic_drug(description: str | None) -> tuple[str, ...] | None:
    if description is None:
        return None
    label = " ".join(description.lower().split())
    label = re.sub(r"\s*\[[^]]+\]", "", PACKAGE.sub("", label)).strip()
    brand = next(
        (
            name
            for name in sorted(BRANDS, key=len, reverse=True)
            if label == name or label.startswith(name + " ")
        ),
        None,
    )
    if brand:
        return BRANDS[brand]
    parenthetical = re.fullmatch(r".+ \(([a-z][a-z -]+)\)", label)
    if parenthetical:
        label = parenthetical[1]
    label = STRENGTH.sub("", label)
    if " pack" in label or re.search(r"\b[0-9]+\b", label.replace("b 12", "b12")):
        return None
    label = re.split(
        r"\s+(?:(?:extended|delayed) release|oral|injectable|injection|"
        r"transdermal|drug implant|topical|inhalant|inhalation|chewable|"
        r"prefilled syringe|pen injector|auto-injector|metered dose|dry powder|"
        r"mucosal)\b",
        label,
        maxsplit=1,
    )[0]
    ingredients = {" ".join(piece.split()) for piece in label.split("/")}
    if "" in ingredients or any(not re.search(r"[a-z]", item) for item in ingredients):
        return None
    return tuple(sorted({INGREDIENT_ALIASES.get(item, item) for item in ingredients}))


def parse_written_day(value: str) -> date | None:
    """Parse an ISO value as its written calendar day, without zone conversion."""
    try:
        if DATE_SHAPE.fullmatch(value):
            return date.fromisoformat(value)
        if TIME_SHAPE.fullmatch(value):
            return datetime.fromisoformat(value).date()
    except ValueError:
        pass
    return None


@dataclass(slots=True)
class Rules:
    changes: list[tuple[str, str]] = field(default_factory=list)

    def text(self, field: str, raw: str | None) -> str | None:
        if raw is None:
            return None
        value = raw.strip()
        if not value:
            self.changes.append((field, "missing_value"))
            return None
        if value != raw:
            self.changes.append((field, "trimmed_value"))
        return value

    def day(self, field: str, raw: str) -> date | None:
        value = self.text(field, raw)
        if value is None:
            return None
        day = parse_written_day(value)
        if day is None:
            self.changes.append((field, "invalid_date"))
        elif len(value) > 10:
            self.changes.append((field, "written_calendar_day"))
        return day

    def end_day(self, field: str, raw: str, start: date | None) -> date | None:
        end = self.day(field, raw)
        if start is not None and end is not None and end < start:
            self.changes.append((field, "reversed_interval"))
            return None
        return end

    def number(self, field: str, raw: str) -> Decimal | None:
        value = self.text(field, raw)
        if value is None:
            return None
        if len(value) <= 100 and NUMBER.fullmatch(value):
            try:
                parsed = Decimal(value)
            except InvalidOperation:
                pass
            else:
                if abs(parsed.as_tuple().exponent) <= 1000:
                    return parsed
        self.changes.append((field, "invalid_number"))
        return None

    def dispenses(self, raw: str) -> int | None:
        value = self.text("dispenses", raw)
        if value is None:
            return None
        if INTEGER.fullmatch(value):
            return int(value)
        self.changes.append(("dispenses", "invalid_integer"))
        return None

    def lab(
        self,
        code: str | None,
        kind: str,
        raw: str,
        raw_unit: str,
        inferred_unit: str | None,
    ) -> tuple[Decimal | None, str | None, str | None]:
        unit = self.text("unit", raw_unit)
        if kind == "text" and code != "4548-4":
            return None, unit, self.text("value", raw)
        if kind != "numeric":
            self.changes.append(("value", "invalid_observation_type"))
            return None, None, None
        value = self.number("value", raw)
        target = CANONICAL_UNITS.get(code, inferred_unit)
        if target is not None and unit == target:
            return value, target, None
        if code == "10834-0" and unit == "g/dL":
            if value is not None:
                parts = value.as_tuple()
                value = Decimal((parts.sign, parts.digits, parts.exponent + 1))
                self.changes.append(("unit", "converted_unit"))
            return value, "g/L", None
        self.changes.append(("unit", "unresolved_unit"))
        return None, None, None
