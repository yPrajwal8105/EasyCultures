import re
from typing import Any, Optional

from rag_sources import EXPLANT_SYNONYMS, HORMONE_SYNONYMS, STAGE_TERMS


_CONC_UNIT_RE = r"(?:mg\s*/\s*l|mg\s*l(?:\s*[-−–]\s*1)?|µm|μm|um|micromolar|µg\s*/\s*l|ug\s*/\s*l|ppm|%|g\s*/\s*l|g\s*l(?:\s*[-−–]\s*1)?|mM)"

_HORMONE_PATTERNS: list[tuple[str, re.Pattern]] = []
for canonical, syns in HORMONE_SYNONYMS.items():
    syn_alt = "|".join(re.escape(s) for s in sorted(syns, key=len, reverse=True))
    # Matches patterns like:
    # "2.0 mg/L BAP", "BAP (2.0 mg/L)", "BAP at 2.0 mg/L", "2.0 and 4.0 mg/L BAP", "BAP 2.0 mg L-1"
    pattern = re.compile(
        rf"(?P<val1>\d+(?:\.\d+)?)\s*(?:[-–to]+\s*(?P<val1b>\d+(?:\.\d+)?)\s*)?(?P<unit1>{_CONC_UNIT_RE})\s*(?:of\s+)?\b(?:{syn_alt})\b"
        rf"|\b(?:{syn_alt})\b\s*(?:\(|at|=|:|,|\s)+\s*(?P<val2>\d+(?:\.\d+)?)\s*(?:[-–to]+\s*(?P<val2b>\d+(?:\.\d+)?)\s*)?(?P<unit2>{_CONC_UNIT_RE})",
        re.IGNORECASE,
    )
    _HORMONE_PATTERNS.append((canonical, pattern))


def _infer_sentence_stage(sentence_lower: str, default_stage: str) -> str:
    for st in ("ACCLIMATIZATION", "ROOTING", "MULTIPLICATION", "INITIATION", "REGENERATION"):
        if any(term in sentence_lower for term in STAGE_TERMS[st]):
            return st
    return default_stage


def _split_sentences(text: str) -> list[str]:
    if not text:
        return []
    # Split on sentence boundaries or semicolon-separated table rows
    parts = re.split(r"(?<=[.!?])\s+|\s*;\s*", text)
    return [re.sub(r"\s+", " ", p).strip() for p in parts if len(p.strip()) >= 8]


def _extract_cultivar(text: str, requested_variety: Optional[str]) -> Optional[str]:
    patterns = [
        re.compile(r"\b(?:cv\.|cultivar|var\.|variety)\s+['\"‘“]?([A-Z][A-Za-z0-9-]*(?:\s+[A-Z0-9][A-Za-z0-9-]*){0,2})['\"’”]?"),
        re.compile(r"['‘]([A-Z][A-Za-z0-9-]*(?:\s+[A-Z0-9][A-Za-z0-9-]*){0,2})['’]"),
    ]
    found: list[str] = []
    if requested_variety and requested_variety.casefold() in text.casefold():
        found.append(requested_variety)
    for pat in patterns:
        for match in pat.finditer(text):
            val = match.group(1).strip(" .,;:")
            if 2 <= len(val) <= 35 and val.lower() not in ("in vitro", "et al", "ms"):
                if not any(existing.casefold() == val.casefold() for existing in found):
                    found.append(val)
    return ", ".join(found[:3]) if found else None


def _extract_explant_maturity(text: str) -> Optional[str]:
    m = re.search(
        r"\b(\d+(?:[-–]\d+)?\s*(?:day|week|month|year)[-\s]*old\s+(?:[a-z]+\s+){0,2}(?:explant|sucker|shoot|plant|seedling|leaf|node|meristem)s?)\b",
        text,
        re.IGNORECASE,
    )
    return m.group(1).strip() if m else None


def _extract_medium_details(passages: list[dict], paper_id: str) -> dict[str, Any]:
    basal_media: list[str] = []
    ms_strengths: list[str] = []
    carbon_sources: list[str] = []
    gelling_agents: list[str] = []
    ph_values: list[str] = []
    vitamins_supps: list[str] = []
    additives: list[str] = []
    supporting: list[dict] = []

    basal_checks = [
        (r"\bMurashige\s+and\s+Skoog\b|\bMS\s+medium\b|\bMS\s+basal\b|\bMS\s+salts\b", "Murashige and Skoog (MS)"),
        (r"\bWoody\s+Plant\s+Medium\b|\bWPM\b", "Woody Plant Medium (WPM)"),
        (r"\bGamborg(?:'s)?\s+B5\b|\bB5\s+medium\b", "Gamborg B5"),
        (r"\bChu\s+N6\b|\bN6\s+medium\b", "Chu N6"),
        (r"\bSchenk\s+and\s+Hildebrandt\b|\bSH\s+medium\b", "Schenk and Hildebrandt (SH)"),
        (r"\bBAP\b|\bliquid\s+MS\b", None),
    ]
    strength_re = re.compile(
        r"\b(half[-\s]*strength\s+MS|1/2\s*MS|1/4\s*MS|quarter[-\s]*strength\s+MS|full[-\s]*strength\s+MS|double[-\s]*strength\s+MS)\b",
        re.IGNORECASE,
    )
    carbon_re = re.compile(
        r"\b(\d+(?:\.\d+)?\s*(?:%|g\s*/\s*l|g\s*l(?:\s*[-−]\s*1)?)\s+(?:sucrose|glucose|maltose|sugar)|(?:sucrose|glucose|maltose)\s*\(?\s*\d+(?:\.\d+)?\s*(?:%|g\s*/\s*l|g\s*l(?:\s*[-−]\s*1)?)\)?)\b",
        re.IGNORECASE,
    )
    gelling_re = re.compile(
        r"\b(\d+(?:\.\d+)?\s*(?:%|g\s*/\s*l|g\s*l(?:\s*[-−]\s*1)?)\s+(?:agar|phytagel|gelrite|gellan\s+gum)|(?:agar|phytagel|gelrite|gellan\s+gum)\s*\(?\s*\d+(?:\.\d+)?\s*(?:%|g\s*/\s*l|g\s*l(?:\s*[-−]\s*1)?)\)?)\b",
        re.IGNORECASE,
    )
    ph_re = re.compile(r"\bpH\s*(?:of|was|adjusted\s+to|=|:)?\s*(\d\.\d{1,2})\b", re.IGNORECASE)
    vitamin_terms = ("b5 vitamins", "ms vitamins", "myo-inositol", "inositol", "thiamine", "nicotinic acid", "pyridoxine", "glycine")
    additive_terms = (
        "activated charcoal", "ascorbic acid", "citric acid", "coconut water",
        "casein hydrolysate", "adenine sulfate", "adenine sulphate", "pvp",
        "polyvinylpyrrolidone", "silver nitrate", "agno3", "glutamine", "yeast extract",
    )

    for p in passages:
        text = p.get("quote") or ""
        section = p.get("section") or "Abstract"
        matched_any = False

        for pat, label in basal_checks:
            if label and re.search(pat, text, re.IGNORECASE):
                basal_media.append(label)
                matched_any = True

        for m in strength_re.finditer(text):
            ms_strengths.append(m.group(1).strip())
            matched_any = True

        for m in carbon_re.finditer(text):
            carbon_sources.append(m.group(1).strip())
            matched_any = True

        for m in gelling_re.finditer(text):
            gelling_agents.append(m.group(1).strip())
            matched_any = True

        for m in ph_re.finditer(text):
            ph_values.append(m.group(1))
            matched_any = True

        low = text.casefold()
        for vt in vitamin_terms:
            if vt in low:
                vitamins_supps.append(vt)
                matched_any = True
        for ad in additive_terms:
            if ad in low:
                additives.append(ad)
                matched_any = True

        if matched_any and len(supporting) < 4:
            supporting.append({
                "paper_id": paper_id,
                "section": section,
                "source_passage": text[:400],
            })

    return {
        "basal_medium": ", ".join(dict.fromkeys(basal_media)) or None,
        "ms_strength": ", ".join(dict.fromkeys(ms_strengths)) or None,
        "vitamins_and_supplements": list(dict.fromkeys(vitamins_supps)),
        "carbon_source": ", ".join(dict.fromkeys(carbon_sources)) or None,
        "gelling_agent": ", ".join(dict.fromkeys(gelling_agents)) or None,
        "ph": ", ".join(dict.fromkeys(ph_values)) or None,
        "other_additives": list(dict.fromkeys(additives)),
        "supporting_passages": supporting,
    }


def _extract_sterilization(passages: list[dict], paper_id: str) -> list[dict]:
    steril_terms = (
        "hgcl2", "mercuric chloride", "naocl", "sodium hypochlorite",
        "clorox", "bleach", "ethanol", "bavistin", "tween", "cetrimide",
        "surface steril",
    )
    entries: list[dict] = []
    seen: set[str] = set()
    for p in passages:
        section = p.get("section") or "Abstract"
        for sent in _split_sentences(p.get("quote") or ""):
            low = sent.casefold()
            if any(term in low for term in steril_terms):
                sig = sent[:120].casefold()
                if sig in seen:
                    continue
                seen.add(sig)
                entries.append({
                    "detail": sent[:320],
                    "paper_id": paper_id,
                    "section": section,
                    "source_passage": (p.get("quote") or "")[:450],
                })
                if len(entries) >= 4:
                    return entries
    return entries


def _extract_environment(passages: list[dict], paper_id: str) -> dict[str, Any]:
    temp = None
    photoperiod = None
    light_intensity = None
    duration = None
    subculture = None
    sources: list[dict] = []

    temp_re = re.compile(r"(\d{2}(?:\s*±\s*\d+(?:\.\d+)?)?\s*°\s*C)", re.IGNORECASE)
    photo_re = re.compile(r"(\d{1,2}\s*/\s*\d{1,2}\s*h|\d{1,2}\s*h\s*(?:light|photoperiod))", re.IGNORECASE)
    light_re = re.compile(r"(\d+(?:\.\d+)?\s*(?:[-–]\s*\d+(?:\.\d+)?)?\s*(?:µmol\s*m[-−]2\s*s[-−]1|μmol\s*m[-−]2\s*s[-−]1|µmol/m2/s|lux))", re.IGNORECASE)
    sub_re = re.compile(r"(subcultur(?:e|ed)\s+(?:every|at|after)?\s*\d+(?:[-–]\s*\d+)?\s*(?:days|weeks))", re.IGNORECASE)
    dur_re = re.compile(r"(\d+(?:[-–]\s*\d+)?\s*(?:days|weeks)\s+(?:of\s+culture|after\s+inoculation|for\s+rooting|for\s+multiplication|incubation))", re.IGNORECASE)

    for p in passages:
        text = p.get("quote") or ""
        section = p.get("section") or "Abstract"
        hit = False
        if not temp:
            m = temp_re.search(text)
            if m:
                temp = m.group(1)
                hit = True
        if not photoperiod:
            m = photo_re.search(text)
            if m:
                photoperiod = m.group(1)
                hit = True
        if not light_intensity:
            m = light_re.search(text)
            if m:
                light_intensity = m.group(1)
                hit = True
        if not subculture:
            m = sub_re.search(text)
            if m:
                subculture = m.group(1)
                hit = True
        if not duration:
            m = dur_re.search(text)
            if m:
                duration = m.group(1)
                hit = True
        if hit and len(sources) < 3:
            sources.append({
                "paper_id": paper_id,
                "section": section,
                "source_passage": text[:350],
            })

    return {
        "temperature": temp,
        "photoperiod": photoperiod,
        "light_intensity": light_intensity,
        "culture_duration": duration,
        "subculture_interval": subculture,
        "supporting_passages": sources,
    }


def _extract_pgrs(passages: list[dict], paper_id: str, default_stage: str) -> list[dict]:
    records: list[dict] = []
    seen: set[tuple[str, str, str, str]] = set()

    for p in passages:
        section = p.get("section") or "Abstract"
        full_quote = p.get("quote") or ""
        for sent in _split_sentences(full_quote):
            sent_low = sent.casefold()
            # Find all hormones present in this sentence (to record combinations)
            all_hormones_in_sent: list[str] = []
            for canonical, _ in _HORMONE_PATTERNS:
                syns = HORMONE_SYNONYMS[canonical]
                if any(re.search(rf"\b{re.escape(s)}\b", sent_low) for s in syns):
                    all_hormones_in_sent.append(canonical)

            if not all_hormones_in_sent:
                continue

            stage = _infer_sentence_stage(sent_low, default_stage)
            # Extract quantitative result snippet if present in the same sentence
            outcome_snippet = None
            out_m = re.search(
                r"(\d+(?:\.\d+)?\s*(?:shoots?\s*(?:/|per)\s*explant|%|roots?\s*(?:/|per)\s*shoot|cm|mm)[^.;]*)",
                sent,
                re.IGNORECASE,
            )
            if out_m:
                outcome_snippet = sent[:260]

            for canonical, pattern in _HORMONE_PATTERNS:
                for m in pattern.finditer(sent):
                    val = m.group("val1") or m.group("val2")
                    val_b = m.group("val1b") or m.group("val2b")
                    unit = (m.group("unit1") or m.group("unit2") or "").strip()
                    if not val or not unit:
                        continue
                    conc = f"{val}-{val_b}" if val_b else val
                    others = [h for h in all_hormones_in_sent if h != canonical]
                    key = (canonical, conc, unit.lower(), stage)
                    if key in seen:
                        continue
                    seen.add(key)
                    records.append({
                        "name": canonical,
                        "concentration": conc,
                        "unit": unit,
                        "combination": ", ".join(others) if others else "Alone",
                        "culture_stage": stage,
                        "experimental_result": outcome_snippet,
                        "paper_id": paper_id,
                        "section": section,
                        "source_passage": sent[:400],
                    })
                    if len(records) >= 24:
                        return records
    return records


def _extract_outcomes(passages: list[dict], paper_id: str) -> dict[str, Any]:
    outcomes: dict[str, list[dict]] = {
        "explant_response_pct": [],
        "shoot_number_per_explant": [],
        "shoot_length": [],
        "rooting_pct": [],
        "root_number": [],
        "root_length": [],
        "contamination_pct": [],
        "survival_pct": [],
        "other": [],
    }
    patterns: list[tuple[str, re.Pattern]] = [
        ("explant_response_pct", re.compile(r"(\d+(?:\.\d+)?\s*%)\s*(?:of\s+)?(?:explants?|response|bud\s+break|initiation|regeneration|shoot\s+induction)", re.IGNORECASE)),
        ("shoot_number_per_explant", re.compile(r"(\d+(?:\.\d+)?(?:\s*±\s*\d+(?:\.\d+)?)?\s*shoots?\s*(?:per\s+explant|/\s*explant|explant[-−]1))", re.IGNORECASE)),
        ("shoot_length", re.compile(r"((?:shoot\s+length|height)[^.;]{0,30}\d+(?:\.\d+)?\s*(?:cm|mm)|\d+(?:\.\d+)?\s*(?:cm|mm)\s*(?:shoot\s+length|tall|long))", re.IGNORECASE)),
        ("rooting_pct", re.compile(r"(\d+(?:\.\d+)?\s*%)\s*(?:rooting|rooted|root\s+induction|root\s+formation)", re.IGNORECASE)),
        ("root_number", re.compile(r"(\d+(?:\.\d+)?(?:\s*±\s*\d+(?:\.\d+)?)?\s*roots?\s*(?:per\s+shoot|/\s*shoot|per\s+plantlet|shoot[-−]1))", re.IGNORECASE)),
        ("root_length", re.compile(r"((?:root\s+length)[^.;]{0,30}\d+(?:\.\d+)?\s*(?:cm|mm)|\d+(?:\.\d+)?\s*(?:cm|mm)\s*root\s+length)", re.IGNORECASE)),
        ("contamination_pct", re.compile(r"(\d+(?:\.\d+)?\s*%)\s*(?:contamination|aseptic|clean\s+cultures|microbial)", re.IGNORECASE)),
        ("survival_pct", re.compile(r"(\d+(?:\.\d+)?\s*%)\s*(?:survival|survived|acclimatiz|hardening)", re.IGNORECASE)),
    ]

    seen_vals: set[tuple[str, str]] = set()
    for p in passages:
        section = p.get("section") or "Abstract"
        for sent in _split_sentences(p.get("quote") or ""):
            for key, pat in patterns:
                for m in pat.finditer(sent):
                    val = re.sub(r"\s+", " ", m.group(1)).strip()
                    if (key, val) in seen_vals:
                        continue
                    seen_vals.add((key, val))
                    outcomes[key].append({
                        "value": val,
                        "paper_id": paper_id,
                        "section": section,
                        "source_passage": sent[:360],
                    })
    return {k: v[:4] for k, v in outcomes.items() if v}


def _extract_acclimatization(passages: list[dict], paper_id: str) -> list[dict]:
    substrates = (
        "cocopeat", "coco peat", "coir", "vermiculite", "perlite", "peat moss",
        "soilrite", "sand", "compost", "garden soil", "potting mix", "red soil", "sphagnum",
    )
    entries: list[dict] = []
    seen: set[str] = set()
    for p in passages:
        section = p.get("section") or "Abstract"
        for sent in _split_sentences(p.get("quote") or ""):
            low = sent.casefold()
            if any(s in low for s in substrates) or any(t in low for t in STAGE_TERMS["ACCLIMATIZATION"]):
                sig = sent[:120].casefold()
                if sig in seen:
                    continue
                seen.add(sig)
                entries.append({
                    "detail": sent[:340],
                    "paper_id": paper_id,
                    "section": section,
                    "source_passage": (p.get("quote") or "")[:400],
                })
                if len(entries) >= 3:
                    return entries
    return entries


def extract_structured_data_for_paper(paper: dict, ctx: dict[str, Any]) -> dict[str, Any]:
    paper_id = str(paper.get("id") or "")
    passages = list(paper.get("evidence_passages") or [])
    # Ensure full abstract is included for extraction even if excerpted
    abstract = paper.get("abstract") or ""
    if abstract and not any(p.get("section") == "Abstract" and abstract[:150] in p.get("quote", "") for p in passages):
        passages.insert(0, {"section": "Abstract", "quote": abstract})

    full_text_blob = " ".join(p.get("quote") or "" for p in passages)
    cultivar = _extract_cultivar(f"{paper.get('title') or ''} {full_text_blob}", ctx.get("variety"))
    maturity = _extract_explant_maturity(full_text_blob)

    pgrs = _extract_pgrs(passages, paper_id, ctx.get("stage", "COMPLETE"))
    medium = _extract_medium_details(passages, paper_id)
    sterilization = _extract_sterilization(passages, paper_id)
    environment = _extract_environment(passages, paper_id)
    outcomes = _extract_outcomes(passages, paper_id)
    acclimatization = _extract_acclimatization(passages, paper_id)

    has_methods = bool(
        paper.get("full_text_examined")
        or any(
            k in (paper.get("sections_examined") or [])
            for k in ("METHODS", "Materials and Methods", "RESULTS")
        )
        or sterilization
        or medium.get("basal_medium")
        or pgrs
    )
    if paper.get("full_text_examined"):
        methodology_status = (
            f"Full text examined ({', '.join(paper.get('sections_examined') or ['PMC OA'])})"
        )
    elif medium.get("basal_medium") or pgrs or sterilization:
        methodology_status = "Abstract-only (contains partial medium/hormone details)"
    else:
        methodology_status = "Abstract-only (detailed methods require opening original article)"

    # Build concise relevant findings summary from extracted data
    finding_bits: list[str] = []
    if medium.get("basal_medium"):
        finding_bits.append(f"Basal medium: {medium['basal_medium']}")
    if pgrs:
        pgr_summary = ", ".join(
            f"{p['name']} {p['concentration']} {p['unit']}"
            + (f" (+ {p['combination']})" if p["combination"] != "Alone" else "")
            for p in pgrs[:5]
        )
        finding_bits.append(f"Hormones: {pgr_summary}")
    for key, label in (
        ("shoot_number_per_explant", "Shoots"),
        ("rooting_pct", "Rooting"),
        ("survival_pct", "Survival"),
        ("explant_response_pct", "Response"),
    ):
        if key in outcomes:
            finding_bits.append(f"{label}: {outcomes[key][0]['value']}")

    return {
        "paper_id": paper_id,
        "plant_information": {
            "scientific_name": paper.get("scientific_plant_studied") or ctx["species"],
            "cultivar": cultivar,
            "explant": paper.get("explant_used"),
            "explant_maturity": maturity,
        },
        "culture_medium": medium,
        "sterilization": sterilization,
        "plant_growth_regulators": pgrs,
        "environmental_conditions": environment,
        "experimental_outcomes": outcomes,
        "acclimatization": acclimatization,
        "methodology_availability": methodology_status,
        "relevant_findings_summary": "; ".join(finding_bits) if finding_bits else "General tissue-culture observations reported in abstract.",
    }
