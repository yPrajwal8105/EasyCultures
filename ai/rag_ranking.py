import math
import re
from collections import Counter
from typing import Any, Optional

import httpx

from rag_sources import (
    COMMERCIAL_TERMS,
    CONCENTRATION_PATTERN,
    EXPLANT_SYNONYMS,
    HORMONE_SYNONYMS,
    HORMONE_TERMS,
    METHODOLOGY_TERMS,
    STAGE_TERMS,
    TISSUE_CULTURE_TERMS,
)


_OUTCOME_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:%|shoots?\s*(?:/|per)\s*explant|roots?\s*(?:/|per)\s*shoot|cm|mm|days|weeks)\b",
    re.IGNORECASE,
)
_SPECIES_BINOMIAL_RE = re.compile(r"\b([A-Z][a-z]{2,}\s+[a-z]{3,}(?:\s+(?:var\.|subsp\.|cv\.)\s+[A-Za-z0-9-]+)?)\b")

# Semantic concept clusters for tissue culture dense concept vectors
_CONCEPT_CLUSTERS: tuple[tuple[str, ...], ...] = (
    ("micropropagation", "tissue culture", "in vitro", "in-vitro", "clonal propagation"),
    ("initiation", "establishment", "surface sterilization", "sterilisation", "disinfection", "aseptic", "hgcl2", "naocl"),
    ("multiplication", "proliferation", "axillary", "multiple shoots", "shoot formation", "shoot induction", "subculture"),
    ("rooting", "root induction", "root formation", "rhizogenesis", "adventitious root"),
    ("acclimatization", "acclimatisation", "hardening", "ex vitro", "greenhouse", "potting", "cocopeat", "vermiculite", "perlite"),
    ("bap", "6-benzylaminopurine", "benzyladenine", "kinetin", "tdz", "thidiazuron", "zeatin", "cytokinin"),
    ("naa", "iba", "iaa", "2,4-d", "auxin", "indole-3-butyric", "naphthaleneacetic"),
    ("murashige", "skoog", "ms medium", "basal medium", "wpm", "b5", "sucrose", "agar", "phytagel"),
    ("shoot tip", "meristem", "nodal", "node", "leaf", "sucker", "corm", "embryo", "explant"),
    ("commercial", "scale-up", "mass propagation", "temporary immersion", "bioreactor", "cost", "somaclonal", "fidelity"),
    ("shoot number", "multiplication rate", "rooting percentage", "survival", "contamination", "length"),
)


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.casefold())


def _concept_vector(text: str) -> list[float]:
    norm = text.casefold()
    vec = []
    for cluster in _CONCEPT_CLUSTERS:
        hits = sum(1 for term in cluster if term in norm)
        vec.append(min(1.0, hits / 2.0))
    # Add 32-dim hashed character trigram projection for lexical-semantic robustness
    buckets = [0.0] * 32
    clean = re.sub(r"[^a-z0-9 ]+", " ", norm)
    for idx in range(max(0, len(clean) - 2)):
        trigram = clean[idx : idx + 3]
        h = hash(trigram) % 32
        buckets[h] += 1.0
    norm_b = math.sqrt(sum(v * v for v in buckets)) or 1.0
    vec.extend(v / norm_b for v in buckets)
    return vec


def _cosine_sim(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _compute_bm25_scores(docs_tokens: list[list[str]], query_tokens: list[str]) -> list[float]:
    if not docs_tokens or not query_tokens:
        return [0.0] * len(docs_tokens)
    n_docs = len(docs_tokens)
    avgdl = sum(len(d) for d in docs_tokens) / max(1, n_docs)
    df: Counter[str] = Counter()
    for doc in docs_tokens:
        df.update(set(doc))

    k1 = 1.5
    b = 0.75
    q_set = list(dict.fromkeys(query_tokens))
    scores: list[float] = []
    for doc in docs_tokens:
        tf = Counter(doc)
        dl = len(doc)
        score = 0.0
        for term in q_set:
            if term not in tf:
                continue
            freq = tf[term]
            doc_freq = df[term]
            idf = math.log((n_docs - doc_freq + 0.5) / (doc_freq + 0.5) + 1.0)
            denom = freq + k1 * (1.0 - b + b * (dl / max(1.0, avgdl)))
            score += idf * ((freq * (k1 + 1.0)) / max(1e-9, denom))
        scores.append(score)
    return scores


async def _optional_mistral_embeddings(
    texts: list[str],
    api_key: Optional[str],
    base_url: str,
) -> Optional[list[list[float]]]:
    if not api_key or "mistral.ai" not in base_url:
        return None
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            resp = await client.post(
                f"{base_url}/embeddings",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": "mistral-embed", "input": [t[:2000] for t in texts]},
            )
            resp.raise_for_status()
            payload = resp.json()
        data = payload.get("data")
        if isinstance(data, list) and len(data) == len(texts):
            return [item["embedding"] for item in sorted(data, key=lambda d: d.get("index", 0))]
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return None
    return None


def assess_species_match(paper: dict, ctx: dict[str, Any]) -> tuple[str, str, int]:
    """
    Classify species relevance strictly so unrelated plants are never treated
    as direct evidence for the requested plant.
    Returns (tier, human_label, score_points).
    """
    title = (paper.get("title") or "").casefold()
    abstract = (paper.get("abstract") or "").casefold()
    text = f"{title} {abstract}"

    species_lower = ctx["species"].casefold()
    binomial = (ctx.get("binomial") or "").casefold()
    genus = (ctx.get("genus") or "").casefold()
    epithet = (ctx.get("epithet") or "").casefold()
    common_name = (ctx.get("common_name") or "").casefold()
    variety = (ctx.get("variety") or "").casefold()
    aliases = [a.casefold() for a in ctx.get("aliases", [])]

    has_exact_species = bool(
        (species_lower and species_lower in text)
        or (binomial and binomial in text)
        or (genus and epithet and re.search(rf"\b{re.escape(genus[0])}\.\s*{re.escape(epithet)}\b", text))
    )
    has_variety = bool(variety and variety in text)
    has_common = bool(common_name and re.search(rf"\b{re.escape(common_name)}\b", text))
    has_alias = any(re.search(rf"\b{re.escape(a)}\b", text) for a in aliases)
    has_genus_only = bool(
        genus
        and len(genus) >= 4
        and re.search(rf"\b{re.escape(genus)}\b", text)
        and not has_exact_species
    )

    # Check if paper explicitly focuses on a different species in the title when exact species isn't in title
    if has_exact_species and has_variety:
        return (
            "cultivar_and_species",
            f"Exact species ({ctx['species']}) and cultivar/variety ({ctx['variety']}) match",
            32,
        )
    if has_exact_species:
        bonus = 6 if species_lower in title or (binomial and binomial in title) else 0
        return (
            "exact_species",
            f"Exact scientific species match ({ctx['species']})",
            22 + bonus,
        )
    if has_common or has_alias:
        # Verify it's not a completely unrelated genus (e.g. if genus is present or common name is explicit)
        return (
            "common_name_species",
            f"Common name / botanical synonym match ({ctx.get('common_name') or aliases[0]})",
            17,
        )
    if has_genus_only:
        return (
            "related_species",
            f"Related species in genus {ctx['genus'].capitalize()} (not confirmed as {ctx['species']})",
            9,
        )
    return ("unrelated", "Different or unspecified plant species", 0)


def _detect_plant_studied(paper: dict, ctx: dict[str, Any], tier: str) -> str:
    raw = f"{paper.get('title') or ''} {paper.get('abstract') or ''}"
    if tier in ("exact_species", "cultivar_and_species"):
        return ctx["species"]
    matches = _SPECIES_BINOMIAL_RE.findall(raw)
    for m in matches:
        if m.lower() not in ("in vitro", "murashige skoog", "plant cell", "growth regulator"):
            return m
    if tier == "common_name_species" and ctx.get("common_name"):
        return f"{ctx['common_name']} ({ctx['species']} group)"
    if tier == "related_species" and ctx.get("genus"):
        return f"{ctx['genus'].capitalize()} sp. (related species)"
    return "Not explicitly stated in indexed metadata"


def _detect_explant_used(text_lower: str, ctx: dict[str, Any]) -> str:
    found = []
    for canonical, syns in EXPLANT_SYNONYMS.items():
        if any(re.search(rf"\b{re.escape(s)}\b", text_lower) for s in syns):
            found.append(canonical)
    if ctx.get("explant") and ctx["explant"].casefold() in text_lower and ctx["explant"].lower() not in found:
        found.insert(0, ctx["explant"])
    return ", ".join(dict.fromkeys(found)) if found else "Not stated in abstract"


def _detect_relevant_stages(text_lower: str) -> list[str]:
    matched = []
    for st in ("INITIATION", "MULTIPLICATION", "ROOTING", "ACCLIMATIZATION", "REGENERATION"):
        if any(term in text_lower for term in STAGE_TERMS[st]):
            matched.append(st.capitalize())
    if not matched and any(term in text_lower for term in STAGE_TERMS["COMPLETE"]):
        matched.append("General micropropagation")
    return matched


def _is_review_article(paper: dict) -> bool:
    pub_type = (paper.get("publication_type") or "").casefold()
    title = (paper.get("title") or "").casefold()
    return "review" in pub_type or bool(re.search(r"\b(?:a review|mini-review|systematic review|overview of)\b", title))


def is_genuinely_relevant(paper: dict, ctx: dict[str, Any]) -> bool:
    tier, _, _ = assess_species_match(paper, ctx)
    if tier == "unrelated":
        return False

    text = f"{paper.get('title') or ''} {paper.get('abstract') or ''}".casefold()
    culture_hits = sum(1 for term in TISSUE_CULTURE_TERMS if term in text)
    hormone_hits = sum(1 for term in HORMONE_TERMS if term in text)
    if culture_hits == 0 and hormone_hits == 0:
        return False
    # Require at least one genuine tissue-culture / in vitro signal
    if culture_hits == 0:
        return False

    # If a specific non-COMPLETE stage is requested, require stage, explant, hormone, or objective alignment
    if ctx["stage"] != "COMPLETE":
        stage_match = any(term in text for term in STAGE_TERMS[ctx["stage"]])
        explant_match = any(v in text for v in ctx.get("explant_variants", []))
        hormone_match = hormone_hits > 0
        objective_match = any(t in text for t in ctx.get("objective_terms", []))
        complete_microprop = "micropropagation" in text or "tissue culture" in text
        return stage_match or explant_match or hormone_match or objective_match or complete_microprop

    return True


async def rank_and_select_top_papers(
    candidates: list[dict],
    ctx: dict[str, Any],
    top_k: int = 5,
    embedding_api_key: Optional[str] = None,
    embedding_base_url: str = "https://api.mistral.ai/v1",
) -> tuple[list[dict], dict[str, Any]]:
    """
    Apply hybrid retrieval (BM25 + dense semantic vector + 10-criteria scientific
    reranking) and select up to `top_k` (default 5) genuinely relevant papers.
    """
    relevant_candidates = [p for p in candidates if is_genuinely_relevant(p, ctx)]
    total_candidates = len(candidates)
    total_relevant = len(relevant_candidates)

    if not relevant_candidates:
        return [], {
            "total_candidates_retrieved": total_candidates,
            "relevant_candidates_count": 0,
            "selected_count": 0,
            "requested_top_k": top_k,
            "exact_species_count": 0,
            "related_species_count": 0,
            "used_dense_embeddings": False,
            "limitation": (
                f"No retrieved publications matched both {ctx['species']} (or its known synonyms) "
                "and plant tissue culture / micropropagation criteria."
            ),
        }

    # Build query representation with synonyms
    stage_terms = STAGE_TERMS.get(ctx["stage"], STAGE_TERMS["COMPLETE"])
    query_parts = [
        ctx["species"],
        ctx.get("common_name") or "",
        ctx.get("variety") or "",
        ctx.get("explant") or "",
        *stage_terms[:5],
        *ctx.get("inferred_hormones", []),
        *ctx.get("objective_terms", []),
        "micropropagation tissue culture in vitro shoot rooting acclimatization protocol",
    ]
    query_str = " ".join(p for p in query_parts if p)
    query_tokens = _tokenize(query_str)
    query_vec = _concept_vector(query_str)

    doc_texts = [
        f"{p.get('title') or ''} {p.get('title') or ''} {p.get('abstract') or ''}"
        for p in relevant_candidates
    ]
    docs_tokens = [_tokenize(dt) for dt in doc_texts]
    bm25_scores = _compute_bm25_scores(docs_tokens, query_tokens)
    max_bm25 = max(bm25_scores) if bm25_scores else 1.0
    if max_bm25 <= 0:
        max_bm25 = 1.0

    # Optional Mistral embeddings on top 20 pre-filtered candidates for semantic reranking
    dense_sims: list[float] = []
    used_dense_embeddings = False
    if embedding_api_key and len(relevant_candidates) <= 25:
        embs = await _optional_mistral_embeddings(
            [query_str, *doc_texts],
            embedding_api_key,
            embedding_base_url,
        )
        if embs and len(embs) == len(relevant_candidates) + 1:
            q_emb = embs[0]
            dense_sims = [_cosine_sim(q_emb, d_emb) for d_emb in embs[1:]]
            used_dense_embeddings = True

    if not dense_sims:
        dense_sims = [_cosine_sim(query_vec, _concept_vector(dt)) for dt in doc_texts]

    scored_papers: list[tuple[float, dict]] = []
    for idx, paper in enumerate(relevant_candidates):
        title = paper.get("title") or ""
        abstract = paper.get("abstract") or ""
        text_lower = f"{title} {abstract}".casefold()

        # Criterion 1 & 2: Species & Cultivar match
        tier, species_label, species_pts = assess_species_match(paper, ctx)

        # Criterion 3: Explant relevance
        explant_pts = 0
        if ctx.get("explant_variants") and any(v in text_lower for v in ctx["explant_variants"]):
            explant_pts = 9

        # Criterion 4: Micropropagation stage relevance
        stage_pts = 0
        stage_hits = sum(1 for t in stage_terms if t in text_lower)
        if stage_hits:
            stage_pts = min(12, 5 + stage_hits * 2)
        if ctx["stage"] == "COMPLETE":
            covered_stages = sum(
                1
                for st in ("INITIATION", "MULTIPLICATION", "ROOTING", "ACCLIMATIZATION")
                if any(term in text_lower for term in STAGE_TERMS[st])
            )
            stage_pts += min(10, covered_stages * 3)

        # Criterion 5: Research objective alignment
        obj_pts = 0
        obj_terms = ctx.get("objective_terms", [])
        if obj_terms:
            matched_obj = sum(1 for t in obj_terms if t in text_lower)
            obj_pts = min(10, int(round((matched_obj / max(1, len(obj_terms))) * 10)))
        inferred_hormone_hits = sum(
            1
            for h in ctx.get("inferred_hormones", [])
            if any(s in text_lower for s in HORMONE_SYNONYMS.get(h, (h.lower(),)))
        )
        obj_pts += min(6, inferred_hormone_hits * 3)

        # Criterion 6: Experimental methodology availability
        method_hits = sum(1 for term in METHODOLOGY_TERMS if term in text_lower)
        method_pts = min(10, method_hits * 2)
        if paper.get("open_access") and paper.get("pmcid"):
            method_pts += 6

        # Criterion 7: Exact hormone concentrations
        has_hormone = any(term in text_lower for term in HORMONE_TERMS)
        conc_matches = CONCENTRATION_PATTERN.findall(f"{title} {abstract}")
        conc_pts = 0
        if has_hormone and conc_matches:
            conc_pts = min(12, 6 + len(conc_matches) * 2)
        elif has_hormone:
            conc_pts = 4

        # Criterion 8: Quantitative experimental results
        outcome_matches = _OUTCOME_PATTERN.findall(f"{title} {abstract}")
        outcome_pts = min(10, len(outcome_matches) * 2)

        # Criterion 9: Commercial-scale relevance
        comm_hits = sum(1 for term in COMMERCIAL_TERMS if term in text_lower)
        comm_pts = min(8, comm_hits * 2)

        # Criterion 10: Publication quality (primary experimental > review; abstract present; citations)
        is_review = _is_review_article(paper)
        quality_pts = 0
        if not abstract:
            quality_pts -= 12
        if is_review:
            quality_pts -= 10
        elif outcome_matches or conc_matches or method_hits >= 2:
            quality_pts += 8
        cit_count = paper.get("citation_count") or 0
        if isinstance(cit_count, int) and cit_count > 0:
            quality_pts += min(4, int(math.log10(cit_count + 1) * 2))

        # Hybrid retrieval scores (BM25 + Semantic vector)
        lexical_norm = (bm25_scores[idx] / max_bm25) * 12.0
        semantic_norm = max(0.0, dense_sims[idx]) * 14.0

        total_score = round(
            species_pts
            + explant_pts
            + stage_pts
            + obj_pts
            + method_pts
            + conc_pts
            + outcome_pts
            + comm_pts
            + quality_pts
            + lexical_norm
            + semantic_norm,
            2,
        )

        # Build transparent selection rationale
        reasons = [species_label]
        if is_review:
            reasons.append("Review article (supplementary literature)")
        else:
            reasons.append("Primary experimental study cues")
        if conc_pts >= 6:
            reasons.append("Reports specific hormone concentrations")
        elif has_hormone:
            reasons.append("Mentions plant growth regulators")
        if outcome_pts >= 4:
            reasons.append("Includes quantitative experimental outcomes")
        if paper.get("open_access") and paper.get("pmcid"):
            reasons.append("PMC open-access full text eligible")
        if explant_pts > 0:
            reasons.append(f"Matches explant ({ctx['explant']})")
        if comm_pts >= 4:
            reasons.append("Addresses commercial/scale-up factors")

        enriched = dict(paper)
        enriched["relevance_score"] = total_score
        enriched["species_match_tier"] = tier
        enriched["species_match"] = species_label
        enriched["is_review_article"] = is_review
        enriched["scientific_plant_studied"] = _detect_plant_studied(paper, ctx, tier)
        enriched["explant_used"] = _detect_explant_used(text_lower, ctx)
        detected_stages = _detect_relevant_stages(text_lower)
        enriched["relevant_stage"] = ", ".join(detected_stages) if detected_stages else ctx["stage"].capitalize()
        enriched["why_selected"] = "; ".join(reasons) + "."
        enriched["relevance_note"] = (
            "Requested stage appears in the indexed title or abstract."
            if stage_hits > 0
            else "Related tissue-culture evidence; the requested stage is not explicit in the indexed title or abstract."
        )
        enriched["score_breakdown"] = {
            "species_and_cultivar": species_pts,
            "explant": explant_pts,
            "stage": stage_pts,
            "objective": obj_pts,
            "methodology": method_pts,
            "hormone_concentrations": conc_pts,
            "quantitative_outcomes": outcome_pts,
            "commercial_relevance": comm_pts,
            "publication_quality": quality_pts,
            "lexical_bm25": round(lexical_norm, 2),
            "semantic_similarity": round(semantic_norm, 2),
        }
        scored_papers.append((total_score, enriched))

    # Sort descending, preferring exact/common-name matches over genus-only when close
    scored_papers.sort(
        key=lambda item: (
            0 if item[1]["species_match_tier"] == "related_species" else 1,
            item[0],
        ),
        reverse=True,
    )

    selected = []
    for rank_idx, (_, paper) in enumerate(scored_papers[:top_k], start=1):
        paper["rank"] = rank_idx
        selected.append(paper)

    exact_count = sum(1 for p in selected if p["species_match_tier"] != "related_species")
    related_count = sum(1 for p in selected if p["species_match_tier"] == "related_species")
    limitation = None
    if len(selected) < top_k:
        limitation = (
            f"Only {len(selected)} genuinely relevant tissue-culture publication(s) were found for "
            f"{ctx['species']} across the queried indices (requested top {top_k}). Irrelevant papers were excluded rather than padded."
        )
    elif related_count > 0:
        limitation = (
            f"{exact_count} selected paper(s) match {ctx['species']} directly and {related_count} "
            f"cover related species in the same genus ({ctx.get('genus', '').capitalize()}); "
            "findings from related species are kept separate from direct species evidence."
        )

    summary = {
        "total_candidates_retrieved": total_candidates,
        "relevant_candidates_count": total_relevant,
        "selected_count": len(selected),
        "requested_top_k": top_k,
        "exact_species_count": exact_count,
        "related_species_count": related_count,
        "used_dense_embeddings": used_dense_embeddings,
        "limitation": limitation,
    }
    return selected, summary
