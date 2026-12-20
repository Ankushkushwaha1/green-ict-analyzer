"""Finds the values of the app in the rows of a file.

Every number is judged by its unit and by the words around it:
    "Computers stay idle for 3 hours"  ->  3 + hours + idle  ->  idle_hours = 3

There is no AI model in here, only rules, so it also works without internet.
The words for each language are in the "words" part of the files in locales.
"""
import re
import unicodedata
from collections import defaultdict, namedtuple
from functools import lru_cache

from energy import FIELDS, PLAN_FIELDS
from i18n import LANGUAGES

Number = namedtuple("Number", "value unit factor start end")
Reading = namedtuple("Reading", "value line in_plan")  # line: the text where the number was found
Plan = namedtuple("Plan", "found targets repeated unused has_actions")
# found       {field: Reading}
# targets     {"all", "wifi", "mobile", "lab" or "sleep": Reading}, wanted saving in %
# repeated    fields for which the file has more than one number
# unused      lines with numbers that the app has no place for
# has_actions True if the file says something like "use sleep mode", even without a number


# ================= 1. One form for all text =================
# Accents on Latin letters, the dot under Hindi and Bengali letters, invisible joiners
IGNORED = {*map(chr, range(0x300, 0x370)), "\u093c", "\u09bc", "\u200b", "\u200c", "\u200d", "\ufeff"}

REPLACE = [
    (r"[’‘`´]", "'"),
    (r"co\s?2(?!\d)", "carbon"),  # so that the 2, 4 and 5 in CO2, 4G and 5G are not read as numbers
    (r"\b4\s?-?(?:g(?![a-z])|जी|জি)", "fourg "),
    (r"\b5\s?-?(?:g(?![a-z])|जी|জি)", "fiveg "),
    (r"\b24\s?[x×*/]\s?7\b", "24 hours"),
    (r"\bwi[\s-]?fi\b", "wifi"),
    (r"\bwifi [4-7]e? (?=router|access)", "wifi "),
    (r"\bwindows \d+", "windows"),
    (r"([ap])\.\s?m\b\.?", r"\1m"),
    (r"(?:₹|\$|€|£|\brs\.?|\binr|\bnpr|(?<!\S)रु\.?)\s?\d[\d,.]*", " "),  # money
    (r"(?<=\d)\s?[x×*]\s?(?=\d)", " x "),
]


@lru_cache(maxsize=5000)
def clean(text):
    """Small letters, digits 0-9, no accents: "Réduire à १२ H" -> "reduire a 12 h"."""
    text = re.sub(r"(?:(\d+)\s?)?([½¼¾])", lambda m: str(int(m[1] or 0) + unicodedata.numeric(m[2])), text)
    text = unicodedata.normalize("NFD", unicodedata.normalize("NFKC", text).lower())
    text = unicodedata.normalize("NFC", "".join(c for c in text if c not in IGNORED)).replace("ँ", "ं")
    text = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)
    for old, new in REPLACE:
        text = re.sub(old, new, text)
    return text


@lru_cache(maxsize=None)
def words(concept, whole=False):
    """One search pattern for a concept, such as "idle", in all languages.

    In the language files, router* also finds routers. Words in Hindi, Nepali and
    Bengali letters are found inside longer words too, unless whole is True.
    """
    all_words = {clean(w) for lang in LANGUAGES.values() for w in lang["words"].get(concept, [])}
    patterns = []
    for word in sorted(all_words, key=len, reverse=True):
        pattern = r"\s+".join(re.escape(w) for w in word.rstrip("*").split())
        if word.isascii():
            pattern = r"(?<![a-z])" + pattern + (r"\w*" if word.endswith("*") else r"(?![a-z])")
        elif whole:
            pattern = r"(?<!\S)" + pattern + r"(?!\S)"
        patterns.append(pattern)
    return "(?:" + "|".join(patterns) + ")"


def has(concept, text):
    return re.search(words(concept), text) is not None


# ================= 2. Numbers and units =================
NUMBER = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)*")
HOUR = words("hour")
PER = rf"\s*(?:/|{words('per')})\s*"
TO = rf"(?:{words('to', whole=True)}|[-–—])"
DEVICE = f"(?:{words('router')}|{words('computer')})"

UNITS = [  # (unit, factor, pattern) - the first one that fits is used
    ("kwh/gb", 1, rf"kwh{PER}{words('gb')}"),
    ("kg/kwh", 1, rf"kg\s*(?:carbon\w*)?{PER}(?:kwh|units?)"),
    ("kg/kwh", 1, rf"t(?:onnes?|ons?)?\s*(?:carbon\w*)?{PER}mwh"),
    ("kg/kwh", 0.001, rf"g(?:rams?)?\s*(?:carbon\w*)?{PER}(?:kwh|units?)"),
    ("kwh", 1, r"[km]?wh(?![a-z])"),
    ("w", 1000, r"(?:kw(?![a-z])|kilowatts?|kilovatios?|किलोवाट|किलोवॉट|কিলোওয়াট)"),
    ("w", 1, words("watt")),
    ("gb", 0.001, r"mb(?![a-z])"),
    ("gb", 1000, r"tb(?![a-z])"),
    ("gb", 1, words("gb")),
    ("h", 1, HOUR),
    ("h", 1 / 60, words("minute")),
    ("%", 1, "%|" + words("percent")),
]
# If a label has no unit, its words still tell which one is meant: "Idle time: 3"
LABEL_UNITS = UNITS + [
    ("kg/kwh", 1, words("emission")),
    ("w", 1, words("power")),
    ("gb", 1, words("data")),
    ("h", 1, words("time")),
]


def to_float(text):
    if re.fullmatch(r"[1-9]\d{0,2}(,\d{2,3})*,\d{3}(\.\d+)?", text):  # 1,200 or 1,20,000
        text = text.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+,\d+", text):  # 1.200,5
        text = text.replace(".", "").replace(",", ".")
    elif text.count(",") == 1 and "." not in text:  # 0,7
        text = text.replace(",", ".")
    return float(re.match(r"\d+(\.\d+)?", text)[0])


def unit_after(text, position):
    """(unit, factor, end) of the unit right after a number."""
    for unit, factor, pattern in UNITS:
        match = re.compile(rf"\s*-?\s*\(?(?:{pattern})").match(text, position)
        if match:
            return unit, factor, match.end()
    match = re.compile(rf"\s+(?!{DEVICE})[^\s\d,;:.]+\s+{HOUR}").match(text, position)  # "3 idle hours"
    return ("h", 1, match.end()) if match else (None, 1, position)


def counts_device(text, position, device=DEVICE):
    """True for the number in "60 desktop computers", but not for the 2 in "Lab 2 computers: 40"."""
    few_words = r"\S*\s*(?:[^\s\d,;:.]+\s+){0,2}?"
    return re.compile(rf"{few_words}{device}(?!\S*\s*[:=]\s*\d)").match(text, position) is not None


def numbers_in(text):
    numbers, last = [], 0
    for m in NUMBER.finditer(text):
        unit, factor, end = unit_after(text, m.end())
        if unit is None and not counts_device(text, m.end()):
            label = text[last:m.start()]
            unit, factor = next(((u, f) for u, f, p in LABEL_UNITS if re.search(p, label)), (None, 1))
        numbers.append(Number(to_float(m[0]), unit, factor, m.start(), end))
        last = end
    # "from 24 to 16 hours", "2 of the 3 idle hours": both numbers are hours
    for i in range(len(numbers) - 1):
        a, b = numbers[i], numbers[i + 1]
        if re.fullmatch(rf"\s*(?:{TO}|{words('out_of')})\s*", text[a.end:b.start]):
            numbers[i] = a if a.unit else a._replace(unit=b.unit, factor=b.factor)
            numbers[i + 1] = b if b.unit else b._replace(unit=a.unit, factor=a.factor)
    return numbers


NUMBER_WORDS = {clean(w): n for lang in LANGUAGES.values() for w, n in lang["words"]["numbers"].items()}
UNIT_WORD = f"(?:{HOUR}|{words('minute')}|{words('percent')}|{words('watt')}|{words('gb')}|{words('and_half')})"
NUMBER_WORD = re.compile(
    rf"(?<!\S)({'|'.join(sorted(map(re.escape, NUMBER_WORDS), key=len, reverse=True))})(?:টি|টা)?"
    rf"(?=\s+(?:(?P<unit>{UNIT_WORD})|(?:\S+\s+){{0,2}}?(?:{DEVICE}|{words('lab')})))"
)


def words_to_numbers(text):
    """ "eight hours" becomes "8 hours", "round the clock" becomes "24 hours"."""

    def digits(m):
        value = NUMBER_WORDS[m[1]]
        near = text[:m.start()].split()[-2:] + text[m.end():].split()[:1]
        several_words = any(w in NUMBER_WORDS for w in near)  # "two hundred", "one hundred and twenty"
        half = re.search(rf"{words('and_half')}$", text[:m.end(1)])  # the end of "two and a half"
        unclear = not m["unit"] and (value <= 1 or m[1] in UNCLEAR)  # "one computer needs 150 W"
        return m[0] if several_words or half or unclear else f"{value:g}"

    text = re.sub(words("all_day"), "24 hours", text)
    text = re.sub(words("half_of"), "50% of", text)
    text = NUMBER_WORD.sub(digits, text)
    text = re.sub(rf"{words('half_before')}\s+(\d+)", lambda m: f"{int(m[1]) + 0.5:g}", text)  # साढ़े 3
    return re.sub(  # "2 and a half hours", "2 heures et demie"
        rf"(\d+)\s+({HOUR}\s+)?{words('and_half')}", lambda m: f"{int(m[1]) + 0.5:g} {m[2] or ''}", text
    )


UNCLEAR = {clean(w) for w in ("छ", "নয়")}  # 6 and 9, but also "is" and "not"


# ================= 3. Clock times =================
DAY = f"(?:{words('morning')}|{words('evening')}|{words('night')})"
OF = r"(?:of the|in the|at|de la|del|du|de l')"
CLOCK = re.compile(  # 10 pm, 22:00, रात 10 बजे, 10 de la noche
    rf"(?:(?P<day1>{DAY})\s*)?(?<![\w.,:])(?P<hour>\d{{1,2}})(?::(?P<minutes>\d\d))?(?![\d.,:]\d|\d)\s*"
    rf"(?P<mark>am\b|pm\b|{words('oclock')}|{HOUR}(?=\s*(?:de la|du|de l')\s*{DAY}))?"
    rf"(?:\s*{OF}?\s*(?P<day2>{DAY}))?(?!\s*{HOUR})"
)


def to_24h(clock):
    hour, day = int(clock["hour"]), clock["day1"] or clock["day2"] or ""
    if hour <= 12 and (day or clock["mark"] in ("am", "pm")):
        after_midnight = has("night", day) and (hour < 6 or hour == 12)
        morning = clock["mark"] == "am" or has("morning", day) or after_midnight
        hour = hour % 12 + (0 if morning else 12)
    return hour + int(clock["minutes"] or 0) / 60


def shortest(start, end):
    """Hours between two clock times when it is not clear if they are am or pm."""
    return min((end - start) % 12 or 12, (end - start) % 24 or 24)


def clock_to_hours(text):
    """ "from 10 pm to 6 am" becomes "from 8 hours". Single clock times are removed."""
    text = re.sub(rf"(?<!\d)(\d{{1,2}})\.(\d\d)(?=\s*(?:am\b|pm\b|{words('oclock')}))", r"\1:\2", text)  # 8.30 pm
    text = re.sub(rf"(\d{{1,2}}):(\d\d)(?=\s*{HOUR})", lambda m: f"{int(m[1]) + int(m[2]) / 60:g}", text)
    text = re.sub(r"(?<!\d)(\d{1,2})\s?h\s?(\d\d)(?!\d)", r"\1:\2", text)  # 22h30
    if not has("save", text):  # "de 22 h à 6 h", "de 22h à 6h30"
        text = re.sub(rf"(?<![\d:])(\d{{1,2}})\s?h(?=\s*{TO}\s*\d{{1,2}}(?:\s?h(?![a-z])|:\d\d))", r"\1:00", text)
        text = re.sub(rf"(:\d\d\s*{TO}\s*\d{{1,2}})\s?h(?![a-z])", r"\1:00", text)

    times = [m for m in CLOCK.finditer(text) if m["minutes"] or m["mark"] or m["day1"] or m["day2"]]
    result, position = "", 0
    while times:
        first = times.pop(0)
        start, end, hours = first.start(), first.end(), None
        bare_before = re.search(rf"(?<![\w.,:])(\d{{1,2}})\s*{TO}\s*$", text[position:start])
        bare_after = re.match(rf"\S{{0,4}}\s*{TO}\s*(\d{{1,2}})(?![\d:.,]|\s*(?:%|{HOUR}))", text[end:])
        if times and re.fullmatch(r"[^\d,;]{1,25}", text[end:times[0].start()]):
            second = times.pop(0)
            end, hours = second.end(), (to_24h(second) - to_24h(first)) % 24 or 24
        elif bare_before:  # "10 to 6 am"
            start, hours = position + bare_before.start(), shortest(int(bare_before[1]), to_24h(first))
        elif bare_after:  # "10 pm to 6"
            end, hours = end + bare_after.end(), shortest(to_24h(first), int(bare_after[1]))
        result += text[position:start] + (f" {hours:g} hours " if hours else " ")
        position = end
    return result + text[position:]


# ================= 4. Which value does a number stand for? =================
STATES = {name: words(name) for name in ("off", "sleep", "idle", "active", "lab")}
AREAS = {
    "wifi": f"(?:{words('router')}|{words('wifi')})",
    "lab": f"(?:{words('computer')}|{words('lab')})",
    "other": words("other"),  # projectors, lights, paper...: not in the app
}
NETS = {"four_g": words("fourg"), "five_g": words("fiveg"), "fibre": words("fibre")}
COUNTED = {
    "routers": words("router"),
    "computers": rf"{words('computer')}(?!\S*\s*{words('lab')})",  # not "2 computer labs"
}
NEAR_PERCENT = r"%\s*(?:\S+\s+){0,3}?\S*?"


def mentions(concepts, text):
    """All words for these concepts in the text: [(name, start, end)]."""
    hits = [(name, m.start(), m.end()) for name, p in concepts.items() for m in re.finditer(p, text)]
    # "not in use" counts as idle and not also as "in use"
    inside = [h for h in hits if any(o[1] <= h[1] and h[2] <= o[2] and o[2] - o[1] > h[2] - h[1] for o in hits)]
    return sorted((h for h in hits if h not in inside), key=lambda h: h[1])


def first_mention(concepts, text):
    return next((name for name, *_ in mentions(concepts, text)), None)


def last_mention(concepts, text):
    hits = mentions(concepts, text)
    return hits[-1][0] if hits else None


def closest(concepts, text, number, numbers):
    """The concept that belongs to this number, judged by the side and the distance of its words."""
    hits, options = mentions(concepts, text), []
    for name, start, end in hits:
        if number.start <= start and end <= number.end:
            return name  # inside, as in "3 idle hours"
        before = end <= number.start
        left, right = (end, number.start) if before else (number.end, start)
        if any(left <= n.start < right and n.unit == number.unit for n in numbers if n is not number):
            continue  # another number of the same kind is closer to this word
        usual_side = before == (hits[0][1] < numbers[0].start)  # "active 6 h idle 2 h" or "6 h active 2 h idle"
        options.append((not usual_side, name == "active", right - left, name))
    return min(options)[3] if options else None


def percent_field(number, part, numbers, text, heading):
    """A percentage can be a network share, a part of the idle hours, or a saving target."""
    goal = has("goal", f"{heading} {text}")
    if has("fact", text) and not goal:
        return None  # "sleep mode can save up to 90%" is general knowledge, not a plan

    nets = {name for name, *_ in mentions(NETS, part)}
    if nets and not re.search(NEAR_PERCENT + words("energy"), part):  # not "5G needs 90% less energy"
        # "move 40% from 4G to fibre" is about fibre
        moved = len(nets) == 2 and "four_g" in nets and sum(n.unit == "%" for n in numbers) == 1
        net = (nets - {"four_g"}).pop() if moved else closest(NETS, part, number, numbers)
        return net and f"{net}_share"

    saves, states = has("save", text), {name for name, *_ in mentions(STATES, text)}
    of_idle_time = re.search(f"{NEAR_PERCENT}(?:{words('idle')}|{words('computer')}|{words('time')})", part)
    less_idle_time = "idle" in states and saves and re.search(f"{words('time')}|{HOUR}", part)
    if "sleep" in states and of_idle_time or less_idle_time:
        return "target_sleep"
    if goal or saves and not nets and not states & {"sleep", "idle"}:
        area = closest({**AREAS, "mobile": words("data")}, part, number, numbers)
        return None if area == "other" else f"target_{area or 'all'}"
    return None


def field_of(number, part, numbers, before, after, earlier, heading):
    """The name of the value that this number stands for, or None.

    part is the piece of the sentence with the number, before and after are the words around
    that piece, earlier is the text before it and heading the last heading.
    """
    unit, label = number.unit, part[max([0, *(n.end for n in numbers if n.end <= number.start)]):number.start]

    def state(text=part):
        found = closest(STATES, text, number, numbers) or last_mention(STATES, before) or first_mention(STATES, after)
        from_heading = last_mention(STATES, heading)
        return from_heading if found in (None, "lab") and from_heading in ("sleep", "idle") else found

    area = (
        closest(AREAS, part, number, numbers)
        or last_mention(AREAS, before)
        or last_mention({"wifi": AREAS["wifi"], "lab": AREAS["lab"]}, earlier)
        or first_mention(AREAS, after)
        or first_mention(AREAS, heading)
    )

    if unit == "%":
        return percent_field(number, part, numbers, f"{before} {part} {after}", heading)
    if unit == "kwh/gb":
        net = closest(NETS, part, number, numbers) or last_mention(NETS, f"{heading} {earlier}")
        return net and f"{net}_intensity"
    if unit == "kg/kwh":
        return "emission_factor"
    if unit == "gb":
        return None if has("storage", part) or has("per_person", part) else "mobile_data"

    if unit == "w":
        # "120 W computers idle for 2 hours": here idle is about the hours, not about the 120 W
        device = re.compile(DEVICE).search(part, number.end)
        mode = state(part[:device.start()] if device else part)
        whole_lab = has("lab", part) and not re.search(COUNTED["computers"], part)
        if mode == "idle" or has("total", label) or area == "lab" and whole_lab:
            return None  # the app has no place for idle power or for the power of all computers together
        return "sleep_power" if mode == "sleep" else {"wifi": "wifi_power", "lab": "computer_power"}.get(area)

    if unit == "h":
        mode = state()
        if mode in ("sleep", "idle") and number.factor < 1 and number.value < 60:
            return None  # "sleep after 10 minutes" is a timer
        if area == "other" or mode == "off" and area == "lab":
            return None
        if mode in ("sleep", "idle") and closest(AREAS, part, number, numbers) == "wifi":
            return None  # the app has no idle hours for routers
        if mode in ("off", "sleep", "idle"):
            return {"off": "wifi_off_hours", "sleep": "sleep_hours", "idle": "idle_hours"}[mode]
        if area == "wifi":
            return "wifi_hours"
        return "active_hours" if area == "lab" or mode == "active" else None

    if unit is None:
        is_year = 1990 <= number.value <= 2100  # "In 2026 the computers..."
        for field, device in COUNTED.items():
            if counts_device(part, number.end, device) and not is_year:
                return field  # "60 desktop computers"
            if re.search(device, label) and (has("count", label) or re.search(r"[:=–—-]\s*$", label)):
                return field  # "Number of computers: 60"
        if has("count", label) and not re.sub(rf"{words('count')}|\W", "", label):
            return {"wifi": "routers", "lab": "computers"}.get(area)  # "Quantity: 60" under a heading
    return None


# ================= 5. Sentences =================
PART = re.compile(rf"[,;]\s+|\s{words('and', whole=True)}\s|\s&\s")


def split_parts(text):
    """Cut a sentence into [words before, part with a number, words after]."""
    parts, waiting = [], ""
    for piece in PART.split(text):
        if NUMBER.search(piece):
            parts.append([waiting, piece, ""])
            waiting = ""
        else:
            waiting += f" {piece} ,"
    if parts:
        parts[-1][2] = waiting
    return parts


def lab_count(text):
    """2 in "2 computer labs", 0 if the text does not say how many labs there are."""
    found = re.search(
        rf"(?<![\w.,])(\d+)\S*\s+(?:[^\s\d]+\s+){{0,2}}?{words('lab')}(?!\S*\s+{words('computer')})", text
    )
    return int(found[1]) if found else 0


def join_pairs(numbers, fields, values, part, saves):
    """Two numbers for one value: "from 24 to 16 hours", "10 to 6", "6-8 hours"."""
    for i in range(len(numbers) - 1, 0, -1):
        a, b = numbers[i - 1], numbers[i]
        if not a.unit or a.unit != b.unit:
            continue
        pair = fields[i - 1:i + 1]
        if saves and a.unit == "h" and {"wifi_hours", "wifi_off_hours", "idle_hours"} & set(pair):
            today = "idle_hours" if "idle_hours" in pair else "wifi_hours"
            fields[i - 1:i + 1] = [today, today + "_planned"]
        elif re.fullmatch(rf"\s*{TO}\s*", part[a.end:b.start]):
            is_clock = a.unit == "h" and a.value > b.value
            values[i - 1] = shortest(a.value, b.value) if is_clock else (values[i - 1] + values[i]) / 2
            fields[i - 1] = fields[i - 1] or fields[i]
            del numbers[i], fields[i], values[i]


def read_sentence(sentence, heading="", labs=1, earlier=""):
    """[(field, value, unit)] for each number. The field is None if the app has no use for it.

    labs is the number of labs in the whole file. earlier is the text before this sentence
    in the same paragraph, as in "We have 12 routers. They run 24 hours."
    """
    text = clock_to_hours(words_to_numbers(clean(sentence)))
    text = re.sub(rf"{STATES['active']}\s+{words('but', whole=True)}\s+(?={STATES['idle']})", "", text)  # "on but idle"
    heading, earlier = clean(heading), clean(earlier)

    results = []
    for before, part, after in split_parts(text):
        earlier += before
        numbers = numbers_in(part)
        fields = [field_of(n, part, numbers, before, after, earlier, heading) for n in numbers]
        values = [n.value * n.factor for n in numbers]
        join_pairs(numbers, fields, values, part, has("save", before + part + after))

        for number, field, value in zip(numbers, fields, values):
            if number.unit in ("h", "gb"):
                value /= 7 if has("per_week", part) else 30 if has("per_month", part) else 1
            # "2 labs with 30 computers each", but not "60 computers of 150 W each"
            if field == "computers" and has("each", re.sub(rf"{words('watt')}\s*{words('each')}", "", part)):
                value *= lab_count(text) or labs
            results.append((field, value, number.unit))
        earlier += f" {part} ,"
    return results


# ================= 6. Rows =================
def label_key(text):
    """A label without its unit and signs, to compare it with the labels of the app."""
    text = re.sub(r"\(.*?\)", " ", clean(text))
    return " ".join("".join(" " if unicodedata.category(c)[0] in "PS" else c for c in text).split())


LABELS = {label_key(field): field for field in FIELDS}
for language in LANGUAGES.values():
    LABELS.update({label_key(language["ui"][f]): f for f in [*FIELDS, "fibre_share"]})
    LABELS[label_key(language["ui"]["target"])] = "target_all"

SHORT_FORM = re.compile(r"\b(approx|aprox|env|nos?|rs|qty|avg|max|min|fig|ref|i\.e|e\.g|[ap]\.\s?m)\.(?=\s)", re.I)
SENTENCE_END = re.compile(r"(?<=[.!?।])\s+(?=[^a-z\s])")
LIST_NUMBER = re.compile(  # "1. ", "2.1 WiFi", "Step 3: "
    rf"^\s*(?:\(?\d{{1,2}}[.)]\s+|[1-9](?:\.\d{{1,2}})+\.?\s+(?![a-z])(?!(?i:{'|'.join(p for _, _, p in UNITS)}))"
    rf"|(?i:{words('numbered')})\.?\s*\d{{1,2}}\s*[:.)–—-]*\s+)"
)


def without_row_number(cells, header, last):
    """Drop the first cell when it only counts the rows: 1, 2, 3..."""
    first = re.fullmatch(r"\(?(\d{1,3})[.)]?", clean(cells[0]).strip()) if len(cells) > 1 else None
    if first and int(first[1]) in (1, last + 1) and any(re.search(r"[^\W\d]", c) for c in cells[1:]):
        return cells[1:], header[1:], int(first[1])
    return cells, header, last


def only_number(text):
    """True for "60", "150 W" or "~ 24 hours", False for "Lab 2" or "10 pm to 6 am"."""
    number = NUMBER.search(text)
    if not number:
        return False
    rest = text[unit_after(text, number.end())[2]:]
    return not re.search(r"\w", text[:number.start()]) and (not re.search(r"\w", rest) or bool(re.match(PER, rest)))


def statements(cells, header):
    """Split a row into (text to read, name of the column, field if the label is one of the app)."""
    if len([c for c in cells if c]) == 1:  # a paragraph
        for sentence in SENTENCE_END.split(SHORT_FORM.sub(r"\1", "".join(cells))):
            label = re.split(r"[:=]|\s[-–—]\s", sentence)[0]
            yield sentence, "", LABELS.get(label_key(label))
        return

    cleaned = [clean(c) for c in cells]
    numeric = [only_number(c) for c in cleaned]
    for i, cell in enumerate(cells):
        column = header[i] if i < len(header) else ""
        labels = [c for c, n in zip(cells[:i], numeric) if c and not n]
        if numeric[i]:
            units = [c for c in cleaned[i + 1:] if c and not NUMBER.search(c) and unit_after(c, 0)[0]]
            known = next((LABELS[label_key(c)] for c in [*labels, column] if label_key(c) in LABELS), None)
            label = NUMBER.sub("", clean(" ".join([*labels, column])))  # without the 2 of "Lab 2"
            yield f"{label}: {cell} {units[0] if units else ''}", column, known
        elif NUMBER.search(cleaned[i]) and (
            not any(numeric[i + 1:]) or any(n.unit for n in numbers_in(cleaned[i]))
        ):  # a sentence, and not a label such as "Lab 2 computers"
            labels = [c for c in labels if not NUMBER.search(clean(c))]
            yield f"{' '.join(labels)}: {cell}" if labels else cell, column, None


# Numbers above these are surely something else, such as the power of the whole lab.
HIGHEST = {"wifi_power": 100, "computer_power": 1500, "sleep_power": 100, "emission_factor": 3,
           "four_g_intensity": 10, "five_g_intensity": 10, "fibre_intensity": 10}


def allowed(field, value):
    _, low, high = FIELDS.get(field, (0, 0, 100))
    if field in COUNTED and value != int(value):
        return False  # there are no 1.2 computers
    return low <= value <= min(high or float("inf"), HIGHEST.get(field, float("inf")))


# ================= 7. The whole file =================
def find_values(rows):
    """Everything the app can use from the rows of a file, as a Plan."""
    found, unused = defaultdict(list), []
    heading, plan_section, header, row_number = "", False, [], 0
    labs = next(filter(None, (lab_count(clean(c)) for row in rows for c in row)), 1)

    def is_plan(text, otherwise):
        """Does the text talk about the plan (True) or about today (False)?"""
        return False if has("current", clean(text)) else True if has("plan", clean(text)) else otherwise

    for row in rows:
        cells = [" ".join(c.split()) for c in row]
        if len([c for c in cells if c]) == 1:
            cells = [LIST_NUMBER.sub("", c) for c in cells]
        filled = [c for c in cells if c]
        if not filled:
            header, row_number = [], 0  # an empty row ends a table
            continue
        if not any(NUMBER.search(clean(c)) for c in filled):
            if len(filled) > 1:
                header = header or cells  # the first row of a table
            elif len(filled[0].split()) <= 8 and filled[0][-1] not in ".!?।":
                heading, plan_section = filled[0], is_plan(filled[0], plan_section)
            continue

        cells, columns, row_number = without_row_number(cells, header, row_number)
        filled = [c for c in cells if c]
        paragraph, used, not_used = "", set(), []
        for text, column, known in statements(cells, columns):
            line = text if len(filled) == 1 else (": " if len(filled) == 2 else " | ").join(filled)
            results = read_sentence(text, heading, labs, paragraph)
            if known and len(results) == 1:
                results = [(known, *results[0][1:])]
            paragraph += f" {text}" if len(filled) == 1 else ""

            in_plan = is_plan(column or text, plan_section)
            for field, value, unit in results:
                if field and allowed(field.replace("_planned", ""), value):
                    found[field].append(Reading(value, line, in_plan))
                    used.add(line)
                elif field or unit or len(filled) > 1 or last_mention(STATES, clean(text)) in ("off", "sleep", "idle"):
                    not_used.append(line)
        unused += [line for line in dict.fromkeys(not_used) if line not in used and line not in unused]

    has_actions = any(has(a, clean(c)) for a in ("off", "sleep", "fibre") for row in rows for c in row)
    return choose(found, unused, has_actions)


def choose(found, unused, has_actions):
    """Keep one number for each value."""
    # "Routers run 24 hours" today and 16 hours in the plan: they are off for 8 hours.
    for field, saved in (("wifi_hours", "wifi_off_hours"), ("idle_hours", "sleep_hours")):
        today = next((r for r in found[field] if not r.in_plan), (found[field] or [None])[0])
        if today:
            planned = found.pop(field + "_planned", [])
            planned += [r for r in found[field] if r.in_plan and r.value < today.value]
            found[field] = [r for r in found[field] if r not in planned]
            # "8 hours" alone does not say if they are on or off. A label or a word like "run" does.
            unclear = [r for r in planned if not (re.search(r"[:|]", r.line) or has("active", clean(r.line)))]
            unused += [r.line for r in unclear if r.line not in unused]
            planned = [r for r in planned if r not in unclear]
            if planned and not found[saved]:
                found[saved].append(Reading(today.value - planned[0].value, planned[0].line, True))

    # WiFi cannot be off for as long as it runs. Such a number was surely about something else.
    if found["wifi_hours"]:
        too_long = [r for r in found["wifi_off_hours"] if r.value >= found["wifi_hours"][0].value]
        found["wifi_off_hours"] = [r for r in found["wifi_off_hours"] if r not in too_long]
        unused += [r.line for r in too_long if r.line not in unused]

    plan_fields = {"fibre_share", *(f for fields in PLAN_FIELDS.values() for f in fields)}
    chosen, targets, repeated = {}, {}, set()
    for field, readings in found.items():
        if not readings or field.endswith("_planned"):
            continue
        if field.startswith("target_"):  # a line with "target" or "goal" comes first, then the plan
            best = max(readings, key=lambda r: (has("goal", clean(r.line)), r.in_plan))
            targets[field.removeprefix("target_")] = best
            continue
        readings = sorted(readings, key=lambda r: r.in_plan != (field in plan_fields))
        best = readings[0]
        if any(r.value != best.value and r.in_plan == best.in_plan for r in readings):
            repeated.add(field)
        elif field not in plan_fields:
            # The plan changes a value that the app can only count as it is today.
            unused += [r.line for r in readings if r.value != best.value and r.line not in unused]
        whole = field == "fibre_share" or isinstance(FIELDS[field][0], int)
        chosen[field] = best._replace(value=round(best.value) if whole else round(float(best.value), 4))
    return Plan(chosen, targets, repeated, unused, has_actions)
