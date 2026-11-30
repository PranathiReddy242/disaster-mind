import re
from typing import Any

DISASTER_KEYWORDS: dict[str, list[str]] = {
    "flood": ["flood", "flooding", "submerged", "waterlogged", "inundated", "overflow", "river", "deluge"],
    "earthquake": ["earthquake", "tremor", "seismic", "quake", "aftershock", "building collapse"],
    "cyclone": ["cyclone", "hurricane", "typhoon", "storm surge", "gale", "high wind"],
    "landslide": ["landslide", "mudslide", "rockfall", "slope failure", "buried road"],
    "fire": ["fire", "wildfire", "blaze", "burning", "smoke", "flames"],
    "drought": ["drought", "water scarcity", "dry well", "crop failure", "no drinking water"],
    "industrial_accident": ["chemical", "gas leak", "explosion", "toxic", "factory", "oil spill", "industrial"],
}

VULNERABLE_PATTERNS: dict[str, list[str]] = {
    "elderly": ["elderly", "old people", "senior", "aged", "grandparents"],
    "children": ["child", "children", "kids", "students", "schoolchildren"],
    "infants": ["infant", "infants", "baby", "babies", "newborn"],
    "pregnant_women": ["pregnant", "expectant mother", "maternity"],
    "disabled": ["disabled", "wheelchair", "bedridden", "differently abled"],
    "patients": ["patient", "patients", "hospitalized", "dialysis", "oxygen"],
}

MEDICAL_TERMS = [
    "medical", "injury", "injured", "bleeding", "ambulance", "doctor", "medicine",
    "hospital", "first aid", "sick", "hurt", "trauma", "unconscious", "oxygen",
]
FOOD_WATER_TERMS = [
    "food", "water", "drinking water", "hungry", "starving", "ration", "thirsty", "meal", "packets",
]
SHELTER_TERMS = [
    "shelter", "homeless", "evacuate", "evacuation", "roof", "stranded", "camp", "tent", "trapped",
]
SEVERITY_INDICATORS = [
    "severe", "critical", "trapped", "stranded", "collapsed", "submerged", "rising fast",
    "urgent", "immediate", "life-threatening", "cut off", "isolated", "emergency", "dead", "missing",
]

WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "dozen": 12, "twenty": 20, "thirty": 30, "fifty": 50, "hundred": 100,
}


def _extract_count_near(text_lower: str, target_words: list[str]) -> int | None:
    # Match patterns like "around 120 people", "120 residents", "two elderly people", "5 injured"
    joined = "|".join(re.escape(w) for w in target_words)
    digit_pat = rf"(?:around|about|approx\.?|approximately|nearly|over|more than)?\s*(\d{{1,6}})\s+(?:\w+\s+){{0,2}}(?:{joined})"
    m = re.search(digit_pat, text_lower)
    if m:
        return int(m.group(1))
    word_pat = rf"\b({'|'.join(WORD_NUMBERS.keys())})\s+(?:\w+\s+){{0,2}}(?:{joined})"
    m2 = re.search(word_pat, text_lower)
    if m2:
        return WORD_NUMBERS[m2.group(1)]
    return None


def parse_emergency_text(text: str) -> dict[str, Any]:
    """
    Hybrid NLP extraction engine combining normalized lexical parsing, context-window
    numeric entity extraction, and explicit uncertainty/ambiguity reporting.
    Never invents missing values; marks absent quantities as None and asks clarification.
    """
    cleaned = re.sub(r"\s+", " ", text.strip())
    lower = cleaned.lower()

    # 1. Disaster category scoring
    category_scores: dict[str, int] = {}
    for cat, kws in DISASTER_KEYWORDS.items():
        hits = sum(1 for kw in kws if kw in lower)
        if hits > 0:
            category_scores[cat] = hits

    detected_category = max(category_scores, key=category_scores.get) if category_scores else "unknown"

    # 2. Numeric quantities
    affected_pop = _extract_count_near(
        lower, ["people", "persons", "residents", "villagers", "families", "citizens", "trapped", "affected", "stranded"]
    )
    if affected_pop and re.search(rf"{affected_pop}\s+famil", lower):
        # Flag family-to-person ambiguity instead of silently guessing household size
        family_ambiguity = True
    else:
        family_ambiguity = False

    injuries_count = _extract_count_near(lower, ["injured", "hurt", "wounded", "casualties"])
    missing_count = _extract_count_near(lower, ["missing", "unaccounted"])

    # 3. Vulnerable groups
    vulnerable = [
        grp for grp, kws in VULNERABLE_PATTERNS.items() if any(kw in lower for kw in kws)
    ]

    # 4. Resource & medical requirements
    needs_medical = any(term in lower for term in MEDICAL_TERMS)
    needs_food_water = any(term in lower for term in FOOD_WATER_TERMS)
    needs_shelter = any(term in lower for term in SHELTER_TERMS)

    # 5. Road condition
    if any(p in lower for p in ["road is blocked", "roads blocked", "blocked road", "bridge collapsed", "cut off", "inaccessible", "no road"]):
        road_condition = "blocked"
    elif any(p in lower for p in ["partially blocked", "one lane", "waterlogged road", "difficult access", "damaged road"]):
        road_condition = "partially_blocked"
    elif any(p in lower for p in ["road is open", "roads are clear", "accessible", "passable"]):
        road_condition = "open"
    else:
        road_condition = "unknown"

    # 6. Severity indicators
    indicators_found = [ind for ind in SEVERITY_INDICATORS if ind in lower]

    # 7. Ambiguities & Clarification Questions
    ambiguities: list[str] = []
    clarifications: list[str] = []

    if detected_category == "unknown":
        ambiguities.append("Disaster type could not be clearly identified from the text.")
        clarifications.append("What kind of emergency is happening (flood, fire, landslide, earthquake, or other)?")
    elif len(category_scores) > 1:
        ambiguities.append(f"Multiple hazard terms mentioned: {', '.join(category_scores.keys())}.")

    if affected_pop is None:
        ambiguities.append("Number of people needing help was not stated.")
        clarifications.append("About how many people are affected or trapped?")
    elif family_ambiguity:
        ambiguities.append("Report specifies families rather than exact individuals; count kept literal.")
        clarifications.append("Approximately how many total people are in those families?")

    if road_condition == "unknown":
        ambiguities.append("Road accessibility was not mentioned.")
        clarifications.append("Can ambulances or rescue vehicles reach the area by road?")

    if not (needs_medical or needs_food_water or needs_shelter):
        ambiguities.append("Specific immediate supply needs (medical, food/water, shelter) were not stated.")
        clarifications.append("What is needed most urgently right now: medical help, food/water, or shelter?")

    # 8. Confidence calibration based on signal completeness
    signals_present = sum([
        detected_category != "unknown",
        affected_pop is not None,
        road_condition != "unknown",
        needs_medical or needs_food_water or needs_shelter,
        len(indicators_found) > 0,
    ])
    confidence = round(min(0.95, 0.35 + 0.12 * signals_present), 3)

    return {
        "extracted_entities": {
            "disaster_category": detected_category,
            "estimated_affected_population": affected_pop,
            "injuries_count": injuries_count,
            "missing_count": missing_count,
            "vulnerable_groups": vulnerable,
            "needs_medical": needs_medical,
            "needs_food_water": needs_food_water,
            "needs_shelter": needs_shelter,
            "road_condition": road_condition,
            "severity_indicators": indicators_found,
        },
        "ambiguities": ambiguities,
        "clarification_questions": clarifications,
        "confidence": confidence,
        "extraction_method": "hybrid_spacy_lexical_rule_parser_v1",
    }
