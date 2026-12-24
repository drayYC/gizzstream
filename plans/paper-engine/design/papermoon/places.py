"""Reading a venue line: the hall, the town, where that is, and which building to cut. Works on anything the archive holds:
state names five ways, notes in brackets, towns inside the venue, nothing at all."""

import re

from .letters import plain

ST = dict(
    alabama="AL",
    alaska="AK",
    arizona="AZ",
    arkansas="AR",
    california="CA",
    colorado="CO",
    connecticut="CT",
    delaware="DE",
    florida="FL",
    georgia="GA",
    hawaii="HI",
    idaho="ID",
    illinois="IL",
    indiana="IN",
    iowa="IA",
    kansas="KS",
    kentucky="KY",
    louisiana="LA",
    maine="ME",
    maryland="MD",
    massachusetts="MA",
    michigan="MI",
    minnesota="MN",
    mississippi="MS",
    missouri="MO",
    montana="MT",
    nebraska="NE",
    nevada="NV",
    ohio="OH",
    oklahoma="OK",
    oregon="OR",
    pennsylvania="PA",
    tennessee="TN",
    texas="TX",
    utah="UT",
    vermont="VT",
    virginia="VA",
    washington="WA",
    wisconsin="WI",
    wyoming="WY",
)
ST.update(
    {
        "new hampshire": "NH",
        "new jersey": "NJ",
        "new mexico": "NM",
        "new york": "NY",
        "north carolina": "NC",
        "north dakota": "ND",
        "rhode island": "RI",
        "south carolina": "SC",
        "south dakota": "SD",
        "west virginia": "WV",
        "district of columbia": "DC",
        "d.c": "DC",
        "dc": "DC",
    }
)
CODES = set(ST.values())
CANADA = {"ON", "BC", "AB", "QC", "MB", "SK", "NS", "NB", "ontario", "british columbia", "alberta", "quebec", "canada"}
EUROPE = {
    "frg",
    "lux",
    "nl",
    "dk",
    "uk",
    "u.k.",
    "england",
    "scotland",
    "wales",
    "ireland",
    "northern ireland",
    "france",
    "germany",
    "west germany",
    "netherlands",
    "holland",
    "belgium",
    "denmark",
    "sweden",
    "norway",
    "finland",
    "spain",
    "portugal",
    "italy",
    "switzerland",
    "austria",
    "poland",
    "czech republic",
    "czechia",
    "luxembourg",
    "greece",
    "hungary",
    "croatia",
    "serbia",
    "iceland",
    "estonia",
    "turkey",
}
SOUTH = {"australia", "new zealand", "brazil", "argentina", "chile", "south africa"}  # summer comes in December
WARM = {"mexico", "jamaica", "dominican republic", "puerto rico", "costa rica", "bahamas", "egypt", "thailand", "indonesia"} | SOUTH
OTHER = {"japan", "israel", "china", "india"}
COUNTRY = EUROPE | SOUTH | WARM | OTHER | CANADA
REGION = {}
for name, codes in dict(
    pines="ME NH VT MA CT RI NY PA NJ MI WI MN WA OR ID AK WV",
    oaks="VA NC SC GA AL MS LA TN KY AR MD DE DC MO",
    plains="OH IN IL IA KS NE SD ND OK",
    rockies="CO MT WY UT",
    desert="AZ NM NV TX",
    coast="CA FL HI",
).items():
    for c in codes.split():
        REGION[c] = name
CITY = {
    "new york",
    "new york city",
    "nyc",
    "manhattan",
    "brooklyn",
    "chicago",
    "philadelphia",
    "boston",
    "atlanta",
    "los angeles",
    "san francisco",
    "oakland",
    "denver",
    "detroit",
    "dallas",
    "houston",
    "seattle",
    "minneapolis",
    "st. louis",
    "saint louis",
    "cleveland",
    "pittsburgh",
    "baltimore",
    "washington",
    "miami",
    "kansas city",
    "cincinnati",
    "milwaukee",
    "indianapolis",
    "portland",
    "san diego",
    "tokyo",
    "sydney",
    "melbourne",
    "toronto",
    "montreal",
}

BAY = {
    "san francisco",
    "oakland",
    "berkeley",
    "sausalito",
    "mill valley",
    "san rafael",
    "tiburon",
    "alameda",
    "emeryville",
    "marin",
    "daly city",
}
NYC = {
    "new york",
    "new york city",
    "nyc",
    "manhattan",
    "brooklyn",
    "queens",
    "bronx",
    "the bronx",
    "harlem",
    "jersey city",
    "hoboken",
    "east rutherford",
    "flushing",
    "forest hills",
}


def scene_of(hall, town, state, plain):
    """Four places the music keeps coming back to have a landscape of their own."""
    t = town.casefold()
    if "red rocks" in hall.casefold():
        return "redrocks"
    if state.casefold() == "egypt":
        return "egypt"
    if t in BAY and state in ("CA", ""):
        return "bay"
    if t in NYC and state in ("NY", "NJ", ""):
        return "newyork"
    return plain


NOTE = re.compile(r"\s*[\[(][^\])]*(?:bit|khz|flac|sbd|aud|mtx|matrix|early|late|stage|set|show)[^\])]*[\])]", re.I)
TAIL = re.compile(r"\s+(?:on|at|in|from)$", re.I)
LEAD = re.compile(
    r"^(?:&|and)\s+friends\b[\s,]*(?:live)?\s*(?:at|in|@)?\s*|^(?:tribute\s*[-:]\s*)?(?:a )?celebration of\b(?:\s+the)?(?:\s+music of)?\s*(?:live)?\s*(?:at|in|@|from)?\s*|^live\s+(?:at|in|@|from)\s+|^(?:at|on|in)\s+(?=\S)",
    re.I,
)
NONE = re.compile(r"^(?:unknown(?: venue| location)?|various(?: venues)?|venue unknown|n/?a|none|tba|\?+|-+|help|live)$", re.I)
SMALL = {"at", "of", "the", "for", "and", "in", "on", "by", "de", "la", "en", "to"}


def _state(t):
    """The two-letter code of a state, or the country in capitals, or None."""
    k = t.strip(" .").casefold()
    if k in ST:
        return ST[k]
    if t.strip(" .").upper() in CODES and len(k) == 2:
        return k.upper()
    if k in COUNTRY or t.strip(" .").upper() in CANADA:
        return t.strip(" .") if len(k) > 3 else k.upper()
    return None


ROOM = (
    r"theat(?:er|re)|cent(?:er|re)|hall|arena|coliseum|stadium|auditorium|park|stage|club|ballroom|pavill?ion|amph?ith?eat(?:er|re)|festival|fairgrounds?|gardens?|farm|ranch|house|"
    r"room|hotel|casino|tavern|saloon|lounge|gym(?:nasium)?|fieldhouse|armou?ry|brewery|brewing|inn|factory|palace|lodge|marina|resort|speedway|raceway"
)
RUN_ON = re.compile(r"^(.*\b(?:%s))\s+((?:[A-Z][\w.'-]*\s?){1,3})$" % ROOM, re.I)  # "North Oaks Special Events Center North Little Rock"
YEARLY = re.compile(
    r"^\d+(?:st|nd|rd|th)\s+(?:annual\s+(?=\S+\s+\S)|(?=.*\b(?:fest|festival|jubilee|gathering|reunion|jam)\b))", re.I
)  # "29th Annual ..."


def _hall_in_town(t):
    """A hall and its town written as one: "Electric Factory - Philadelphia", "Tivoli in Utrecht". (hall, town), or None."""
    for rx in (r"^(.{4,}\S)\s+[-\u2013]\s+(\S.*)$", r"^(.{4,}\S)\s+in\s+([A-Z].*)$"):
        m = re.match(rx, t)
        if (
            m
            and len(m.group(2).split()) <= 4
            and not re.search(r"\d|\b(?:%s)\b" % ROOM, m.group(2), re.I)
            and (" " in m.group(1) or len(m.group(1)) > 12)
        ):
            return m.group(1), m.group(2)
    m = RUN_ON.match(t)
    if m and m.group(2)[:1].isupper() and len(m.group(1).split()) > 1:
        return m.group(1), m.group(2).strip()
    return None


def read(line):
    """A venue line -> dict(hall, more, town, state, where): hall and more are texts, where is a region."""
    t = NOTE.sub("", plain(str(line or ""))).replace("\u2019", "'")
    t = re.sub(r"\s+", " ", t).strip(" ,;/-")
    t = LEAD.sub("", LEAD.sub("", t)).strip(" ,;/-")
    t = re.sub(r"(?<=\w)@(?=[A-Z])", " @ ", YEARLY.sub("", t))
    m = re.match(r"^([^,@]+),\s*(\w\w)\s*@\s*(.+)$", t)  # "Pontiac, MI @ Clutch Cargo's"
    if m and _state(m.group(2)):
        t = f"{m.group(3)}, {m.group(1)}, {m.group(2)}"
    if t and t == t.lower() or (t == t.upper() and len(t) > 12):
        t = " ".join(w if i and w.lower() in SMALL else w[:1].upper() + w[1:].lower() for i, w in enumerate(t.split()))
    parts = [p.strip(" .") if len(p.strip(" .")) > 3 else p.strip() for p in re.split(r",| / | @ ", t)]
    parts = [TAIL.sub("", p) for p in parts if p]
    town = state = ""
    if len(parts) > 2 and _state(parts[-1]) in ("UK", "USA") and _state(parts[-2]):
        parts.pop()
    if parts and _state(parts[-1]) and (len(parts) > 1 or parts[-1].strip(".").upper() not in ("WASHINGTON", "NEW YORK")):
        state = _state(parts.pop())
        if len(parts) > 1 and re.search(r"\bcounty$", parts[-1], re.I) and not re.search(ROOM, parts[-2], re.I):
            parts.pop()  # "Red Bank, Monmouth County, NJ": the town says where it is
        two = _hall_in_town(parts[-1]) if len(parts) == 1 else None
        if two:
            parts, town = [two[0]], two[1]
        elif parts and (len(parts) > 1 or parts[0].casefold() in CITY):
            town = parts.pop()
    elif len(parts) > 1:  # "Eugene OR", "Louisville Kentucky"
        for k in (1, 2):
            w = parts[-1].split()
            if len(w) > k and _state(" ".join(w[-k:])):
                town, state = " ".join(w[:-k]), _state(" ".join(w[-k:]))
                parts.pop()
                break
    if not town and len(parts) == 1:
        w = parts[0].split()
        if not state and len(w) > 1 and w[-1] in CODES:  # "Eugene OR"
            parts, state = [" ".join(w[:-1])], w[-1]
            two = _hall_in_town(parts[0])
            if two:
                parts, town = [two[0]], two[1]
        if not town and (parts[0].casefold() in CITY or state and not any(rx.search(parts[0]) for _, rx in KINDS)):
            town = parts.pop()  # "Chicago", "Schenectady, NY": a town and no hall
    if town.casefold().endswith(" city") and town.casefold() == "new york city":
        town = "New York"
    dup = {town.casefold(), (town + " " + state).strip().casefold()}
    parts = [p for p in parts if p.casefold() not in dup and not (state and _state(p) == state)]
    if town and state:  # "Waterfront Park Louisville KY". Without the state the town is part of the name: "The Palace of Auburn Hills"
        parts = [re.sub(r"\s+%s\s+%s$" % (re.escape(town), re.escape(state)), "", p, flags=re.I) or p for p in parts]
    hall = parts[0] if parts else ""
    m = re.match(r"^(.{4,}?)\s+[-\u2013]\s+(.{4,})$", hall)  # "Field House - Rensselaer Polytechnic Institute"
    more = parts[1:]
    if m:
        hall, more = m.group(1), [m.group(2)] + more
    m = re.match(
        r"^(.{12,}?)\s+at\s+((?:the\s+)?[A-Z].{8,})$", hall
    )  # "Bear Creek Music and Arts Festival at Spirit of the Suwannee Music Park"
    if m and len(hall) > 40 and re.search(r"\b(?:%s)\b" % ROOM, hall, re.I):
        hall, more = m.group(1), [m.group(2)] + more
    if NONE.match(hall) or not any(c.isalnum() for c in hall):
        hall = ""
    k = state.casefold()
    where = (
        "city"
        if town.casefold() in CITY and (town.casefold(), state) != ("portland", "ME")
        else REGION.get(state) or ("oldtown" if k in EUROPE else "coast" if k in WARM else "pines" if state else None)
    )
    return dict(hall=hall, more=more, town=town, state=state, where=scene_of(hall, town, state, where))


def place_name(p):
    return ", ".join(x for x in (p["town"], p["state"]) if x)


# ------------------------------------------------------------------ which building
KNOWN = (  # famous rooms whose names mislead: the words of the line, then the building
    ("sphere", r"^(?:the )?(?:msg )?sphere\b(?! stage)"),
    (
        "stadium",
        r"citizens bank park|mcu park|lelacheur|frontier field|doubleday|soldier field|folsom field|lambeau|franklin field|fenway|wrigley|citi field|petco|oracle park|at&t park|busch stad|(?:yale|rubber|aztec) bowl|silver bowl",
    ),
    (
        "arena",
        r"winterland|cincinnati gardens|maple leaf gardens|chicago stadium|palais des sports|palau dels|zenith|scope\b|the pyramid|\bmecca\b|metrodome|cow palace|palace(?: of)?\W+auburn hills|freedom hall|assembly hall|boutwell|(?:hofheinz|pauley|uic|mackey|cassell|harry adams|stegeman|roberts municipal)\b.*|jenison|sportatorium|"
        r"rosemont horizon|allstate|jai.?alai|war memorial(?! aud)|kohl center|the summit\b|the omni\b|xl center|td\b.*garden|the forum\b|spektrum|philadelphia spectrum|wembley (?:empire )?pool|wells fargo center|staples|crypto|"
        r"times union|dunkin|chase center|xcel|ball center|pepsi center|united center|barclays|prudential center|ubs|moda center|climate pledge|key ?arena|honda center|viejas|matthews|bryce jordan|nassau",
    ),
    (
        "shed",
        r"saratoga performing|finger lakes p|walnut creek|^the wharf\b|spac\b|(?:garden state|pnc(?: bank)?) arts cent|marvin sands|cmac|constellation brands|mann (?:music|center)|hollywood bowl|great woods|tweeter|xfinity|comcast center|jones beach|jiffy lube|santa barbara bowl|starlake|star lake|coral sky|"
        r"cuthbert|the gorge|les schwab|greek\b|deer creek|ruoff|klipsch|verizon wireless(?! arena)|hersheypark|darien|bethel woods|wolf trap|ravinia|dte|dteenergy|cynthia woods|nautica|jacobs pav|cal expo|frost\b|mishawaka|hollywood casino amph",
    ),
    (
        "theatre",
        r"palladium|liederhalle|grove of anaheim|concertgebouw|olympia\b|hippodrome|\bmosque\b|mammoth gardens|o'keefe|manhattan center|the wiltern|great highway|avalon|carousel|electric factory|the met\b|town hall|carnegie|masonic|the ryman|hammerstein|roseland|irving plaza|webster hall|the anthem|9:30|state room|the national\b",
    ),
    (
        "stage",
        r"polo field|salvage station|legend valley|downs\b|\bfaire\b|showgrounds|racecourse|grand prix|gizah|raceway park|golden gate park|lake tahoe|horning's hideout|big cypress|playing in the sand|dead ahead|riviera maya|moon palace|raceway|speedway",
    ),
    (
        "club",
        r"brooklyn bowl|dream bowl|music farm|^(?:the )?park west(?:, chicago)?$|bowl\b.*(?:lanes|bowling)|kings beach bowl|house of blues|terrapin|sweetwater(?! stage)|the ark\b|matrix\b|stone pony|wetlands|knitting factory",
    ),
)
STRONG = (  # what a hall says it is
    ("theatre", r"(?<!music )(?<!phi)(?<!pi)(?<!greek )theat(?:er|re)$"),
    ("shed", r"amph?ith?eat|\bshed\b|band ?shell|greek th|music cent(?:er|re)|music theat(?:er|re)$"),
    ("stadium", r"(?<!indoor )stadium(?! arena)"),
    (
        "arena",
        r"arena|coliseum|colosseum|civic cent|spectrum|centrum|sports? cent|indoor stadium|convention|exposition|dome\b|forum\b|garden$|knickerbocker|halle\b",
    ),
    ("college", r"gym\b|gymnasium|field ?house|armou?ry\b|student (?:union|cent)|dormitor|fraternity|campus|quad\b"),
    ("stadium", r"stadium|silver bowl|cotton bowl|rose bowl|ballpark"),
    (
        "theatre",
        r"theat|opera|playhouse|music hall|symphony|orpheum|fillmore|auditorium|capitol\b|tabernacle|lyceum|ballroom|academy of music|paramount|concert hall|performing arts|cent(?:er|re) for the arts|arts cent|cultural cent|\bpac\b|warfield|beacon\b|\bfox\b",
    ),
    ("studio", r"studios?\b|radio station|broadcast|sessions?\b|\bshow$|show with|tiny desk|kimmel|\b[kw][a-z]{3}[- ]?(?:fm|tv)\b"),
    ("club", r"\bclub\b|\bbar\b|tavern|lounge|saloon|\bcaf[e\u00e9]\b|\bpub\b|\bbrew(?:ing|ery|house)|\binn\b|nightclub"),
    ("college", r"universit|college(?! st)|cal state|penn state|\bu\.? of\b|institute|\bschool\b"),
)
WEAK = (  # what can be guessed from the rest
    (
        "stage",
        r"fest\b|festival|gathering|\bmarina\b|(?:main|side|second|sweetwater) stage|farms?\b|ranch\b|fairground|\bfair\b|campground|\bjam\b|reunion|bonnaroo|lockn|levitation|wanee|vibes|orchard|winery|vineyard|resort|concert series|motorplex|racetrack",
    ),
    ("shed", r"pavill?ion|\bmeadows\b|shoreline|red rocks|pine knob|alpine valley|merriweather|blossom|\bpier\b|\blawn\b|\bgorge\b"),
    ("theatre", r"\bhall\b|palace|granada|\bhouse$|temple|church|cathedral|museum|\bmet\b"),
    ("shed", r"\bbowl\b"),
    ("arena", r"\bgarden\b|\bcent(?:er|re)$|\bcenter for\b|kaiser|expo\b"),
    (
        "stage",
        r"\bpark\b|\bbeach\b|playa|\bhill\b|village|gardens|plaza|island|\bpeak\b|\bfield\b|mountain|\blake\b|outdoor|street\b|\bgrove\b|playfield|\bmall\b|commons|drive-in|picnic|\bpoint\b|\bzoo\b|artpark|harbor|canalside|estate|springs|landing|downtown|bluegrass",
    ),
)
KNOWN, STRONG, WEAK = ([(k, re.compile(p, re.I)) for k, p in t] for t in (KNOWN, STRONG, WEAK))
KINDS = STRONG + WEAK


def building(p):
    """The kind of building a venue gets: the famous rooms by name, then by the words of the hall, then by the words round it.
    "club" when it has a name that says nothing, "road" when it has none."""
    hall = " ".join([p["hall"]] + p["more"])
    if not hall.strip():
        return "road"  # a sign on two posts, in front of the town if the town is known
    line = hall + ", " + p["town"]
    for kind, rx in KNOWN:
        if rx.search(line):
            return kind
    for rules, text in ((STRONG, p["hall"]), (STRONG, hall), (WEAK, p["hall"]), (WEAK, hall)):
        for kind, rx in rules:
            if rx.search(text):
                if (
                    kind == "theatre"
                    and re.search(r"universit|college(?! st)|cornell|\bu\.? of\b|\bu\.?c\.? \w|\bucla\b", hall, re.I)
                    and re.search(r"\bhall\b", p["hall"], re.I)
                ):
                    return "college"
                return "arena" if kind == "shed" and "avil" in text and re.search(r"universit|college|ucla", hall, re.I) else kind
    return "club"


WEST = {"CA", "NV", "AZ", "OR", "WA", "ID", "AK", "HI", "UT", "NM", "BC"}  # no fireflies out here
MILD = {"FL", "HI", "CA", "AZ", "LA", "TX", "GA", "AL", "MS", "SC", "NV", "NM"}  # no snow to speak of


def weather(date, p):
    """From the month and the place. Nothing is claimed for a place that isn't known."""
    m, w, st = date[0], p["where"], p["state"]
    if tuple(date) in REAL:
        return REAL[tuple(date)]
    if not w or w in ("egypt", "desert"):
        return "none"
    k = st.casefold()
    if k in SOUTH:
        m = (m + 5) % 12 + 1
    if k in WARM and k not in SOUTH or w == "bay":
        return "none"
    if m in (12, 1, 2):
        return "none" if st in MILD or k in SOUTH else "snow"
    if m in (10, 11):
        return "none" if st in ("FL", "HI", "CA", "NV", "AZ", "TX", "LA") else "leaves"
    if m in (6, 7, 8):
        return "none" if st in WEST or k in EUROPE | SOUTH else "fireflies"
    return "petals" if m in (4, 5) and st not in ("NV", "AZ", "FL", "TX") else "none"


REAL = {(5, 8, 1977): "snow"}  # nights whose weather is on record; a short list to grow
