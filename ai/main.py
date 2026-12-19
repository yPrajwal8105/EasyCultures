import asyncio
import hmac
import os
import re
from pathlib import Path
from typing import Any, Literal, Optional

import httpx
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

try:
    from dotenv import load_dotenv
    _ROOT = Path(__file__).resolve().parent
    load_dotenv(_ROOT / ".env", override=False)
    load_dotenv(_ROOT.parent / ".env", override=False)
except ImportError:
    pass

from rag_extraction import extract_structured_data_for_paper
from rag_ranking import is_genuinely_relevant, rank_and_select_top_papers
from rag_sources import (
    CONCENTRATION_PATTERN,
    HORMONE_TERMS,
    STAGE_TERMS,
    build_search_queries,
    deduplicate_papers,
    extract_bioc_passages,
    paper_identifier,
    parse_query_context,
    plain_text_from_markup,
    pubmed_records_from_xml,
    retrieve_open_access_full_text,
    search_crossref,
    search_europe_pmc,
    search_openalex,
    search_pubmed,
    search_semantic_scholar,
)
from rag_synthesis import (
    AssistantBusinessRecommendation,
    AssistantCitation,
    AssistantInsight,
    AssistantProviderConfig,
    AssistantSynthesis,
    assistant_fallback_provider_configs,
    assistant_provider_config,
    assistant_reference,
    generate_assistant_synthesis,
    verified_synthesis,
)

app = FastAPI(title="Cultures Made Easy Research Service", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _provider_is_configured(provider: AssistantProviderConfig) -> bool:
    return provider["provider"] == "ollama" or bool(provider["api_key"])


class Extraction(BaseModel):
    species: Optional[str] = None
    variety: Optional[str] = None
    explant: Optional[str] = None
    stage: Optional[str] = None
    basal_medium: Optional[str] = None
    hormones: list[dict] = Field(default_factory=list)
    vitamins: list[str] = Field(default_factory=list)
    outcome: Optional[dict] = None
    evidence_label: str = "LITERATURE_SUPPORTED"
    citation: dict = Field(default_factory=dict)
    uncertainty: str = "Requires source verification"


class ResearchAssistantRequest(BaseModel):
    species: str = Field(min_length=2, max_length=120)
    common_name: Optional[str] = Field(default=None, max_length=120)
    variety: Optional[str] = Field(default=None, max_length=120)
    explant: Optional[str] = Field(default=None, max_length=120)
    stage: Literal[
        "COMPLETE",
        "INITIATION",
        "MULTIPLICATION",
        "ROOTING",
        "ACCLIMATIZATION",
        "REGENERATION",
    ] = "COMPLETE"
    objective: Optional[str] = Field(default=None, max_length=500)


# Compatibility aliases for existing tests and callers
_plain_abstract = plain_text_from_markup
_assistant_provider_config = assistant_provider_config
_assistant_fallback_provider_configs = assistant_fallback_provider_configs
_paper_identifier = paper_identifier
_verified_synthesis = verified_synthesis
_generate_assistant_synthesis = generate_assistant_synthesis
_assistant_reference = assistant_reference
_pubmed_records_from_xml = pubmed_records_from_xml


def _assistant_is_relevant(paper: dict, request: ResearchAssistantRequest) -> bool:
    ctx = parse_query_context(request)
    return is_genuinely_relevant(paper, ctx)


def _full_text_evidence(payload: object, request: ResearchAssistantRequest) -> list[dict]:
    ctx = parse_query_context(request)
    return extract_bioc_passages(payload, ctx)


async def _retrieve_open_access_full_text(
    paper: dict,
    request: ResearchAssistantRequest,
) -> dict:
    ctx = parse_query_context(request)
    return await retrieve_open_access_full_text(paper, ctx)


def _abstract_evidence(paper: dict, request: ResearchAssistantRequest) -> list[dict]:
    abstract = paper.get("abstract")
    if not abstract:
        return []
    sentences = re.split(r"(?<=[.!?])\s+", abstract)
    stage_terms = STAGE_TERMS[request.stage]
    selected = [
        sentence.strip()
        for sentence in sentences
        if sentence.strip()
        and (
            any(term in sentence.casefold() for term in stage_terms)
            or any(term in sentence.casefold() for term in HORMONE_TERMS)
            or CONCENTRATION_PATTERN.search(sentence)
        )
    ][:6]
    if not selected:
        selected = [sentence.strip() for sentence in sentences[:3] if sentence.strip()]
    return [
        {
            "section": "Abstract",
            "quote": sentence[:1200],
            "contains_pgr_term_and_measurement": (
                bool(CONCENTRATION_PATTERN.search(sentence))
                and any(term in sentence.casefold() for term in HORMONE_TERMS)
            ),
        }
        for sentence in selected
    ]


async def _search_pubmed(q: str, page_size: int) -> dict:
    try:
        return await search_pubmed(q, page_size, fallback_label="PubMed (NCBI fallback)")
    except httpx.HTTPStatusError as error:
        raise HTTPException(
            status_code=503,
            detail="Europe PMC and PubMed are temporarily unavailable. Please try again later.",
        ) from error
    except httpx.RequestError as error:
        raise HTTPException(
            status_code=503,
            detail="Could not connect to Europe PMC or PubMed. Please try again later.",
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=502, detail="PubMed returned invalid XML or JSON.") from error


async def _search_secondary_sources(
    queries: list[str],
) -> tuple[list[dict], list[str]]:
    primary_query = queries[0]
    secondary_query = queries[1] if len(queries) > 1 else primary_query

    tasks = [
        search_pubmed(primary_query, page_size=12, fallback_label="PubMed (NCBI)"),
        search_openalex(primary_query, page_size=15),
        search_crossref(primary_query, page_size=12),
        search_semantic_scholar(secondary_query, page_size=10),
    ]
    responses = await asyncio.gather(*tasks, return_exceptions=True)
    papers: list[dict] = []
    sources: list[str] = []
    for res in responses:
        if isinstance(res, dict) and isinstance(res.get("results"), list):
            if res["results"]:
                sources.append(res.get("source", "External Index"))
                papers.extend(res["results"])
    return papers, sources


def _build_hormone_comparison_rows(papers: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for paper in papers:
        ext = paper.get("structured_extraction") or {}
        plant_info = ext.get("plant_information") or {}
        medium = ext.get("culture_medium") or {}
        env = ext.get("environmental_conditions") or {}
        outcomes = ext.get("experimental_outcomes") or {}
        pgrs = ext.get("plant_growth_regulators") or []

        outcome_parts = []
        for key, label in (
            ("explant_response_pct", "Response"),
            ("shoot_number_per_explant", "Shoots"),
            ("shoot_length", "Shoot length"),
            ("rooting_pct", "Rooting"),
            ("root_number", "Roots"),
            ("survival_pct", "Survival"),
            ("contamination_pct", "Contamination"),
        ):
            if key in outcomes and outcomes[key]:
                outcome_parts.append(f"{label}: {outcomes[key][0]['value']}")

        if pgrs:
            for pgr in pgrs:
                rows.append({
                    "paper_id": paper.get("id"),
                    "paper_rank": paper.get("rank"),
                    "paper_title": paper.get("title"),
                    "year": paper.get("year"),
                    "species": plant_info.get("scientific_name") or paper.get("scientific_plant_studied"),
                    "cultivar": plant_info.get("cultivar") or "Not specified",
                    "explant": plant_info.get("explant") or paper.get("explant_used"),
                    "stage": pgr.get("culture_stage") or paper.get("relevant_stage"),
                    "basal_medium": medium.get("basal_medium") or "Not reported in retrieved text",
                    "hormone": pgr.get("name"),
                    "concentration": f"{pgr.get('concentration')} {pgr.get('unit')}".strip(),
                    "combination": pgr.get("combination") or "Alone",
                    "conditions": ", ".join(
                        p for p in (env.get("temperature"), env.get("photoperiod"), env.get("light_intensity")) if p
                    ) or "Not reported in retrieved text",
                    "outcome": pgr.get("experimental_result") or ("; ".join(outcome_parts) if outcome_parts else "Not quantified in excerpt"),
                    "section": pgr.get("section"),
                    "source_passage": pgr.get("source_passage"),
                })
        else:
            rows.append({
                "paper_id": paper.get("id"),
                "paper_rank": paper.get("rank"),
                "paper_title": paper.get("title"),
                "year": paper.get("year"),
                "species": plant_info.get("scientific_name") or paper.get("scientific_plant_studied"),
                "cultivar": plant_info.get("cultivar") or "Not specified",
                "explant": plant_info.get("explant") or paper.get("explant_used"),
                "stage": paper.get("relevant_stage"),
                "basal_medium": medium.get("basal_medium") or "Not reported in retrieved text",
                "hormone": "Not specified in retrieved text",
                "concentration": "Not established",
                "combination": "—",
                "conditions": ", ".join(
                    p for p in (env.get("temperature"), env.get("photoperiod"), env.get("light_intensity")) if p
                ) or "Not reported in retrieved text",
                "outcome": "; ".join(outcome_parts) if outcome_parts else "See original paper for full experimental details",
                "section": "Abstract" if not paper.get("full_text_examined") else "Full text",
                "source_passage": (paper.get("abstract") or "")[:280],
            })
    return rows


@app.get("/health")
async def health():
    provider = _assistant_provider_config()
    fallback_providers = _assistant_fallback_provider_configs(provider["provider"])
    provider_configured = _provider_is_configured(provider) or any(
        _provider_is_configured(fallback) for fallback in fallback_providers
    )
    return {
        "status": "ok",
        "llm_configured": bool(
            provider_configured and os.getenv("EASYCULTURES_AI_SERVICE_TOKEN")
        ),
        "provider": provider["provider"],
        "provider_model": provider["model"] if _provider_is_configured(provider) else None,
        "rag_pipeline": "hybrid-v2",
    }


@app.get("/literature/search")
async def search_literature(
    q: str = Query(..., min_length=2),
    page_size: int = Query(25, ge=1, le=25),
):
    try:
        return await search_europe_pmc(q, page_size)
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 429 or error.response.status_code >= 500:
            return await _search_pubmed(q, page_size)
        raise HTTPException(
            status_code=503,
            detail="Europe PMC is temporarily unavailable. Please try the search again later.",
        ) from error
    except httpx.RequestError:
        return await _search_pubmed(q, page_size)
    except ValueError as error:
        raise HTTPException(status_code=502, detail="Europe PMC returned an unexpected response.") from error


@app.post("/research-assistant/analyze")
async def analyze_plant_research(
    request: ResearchAssistantRequest,
    service_token_header: Optional[str] = Header(default=None, alias="X-EasyCultures-Service-Token"),
):
    provider = _assistant_provider_config()
    fallback_providers = _assistant_fallback_provider_configs(provider["provider"])
    service_token = os.getenv("EASYCULTURES_AI_SERVICE_TOKEN")
    provider_configured = _provider_is_configured(provider) or any(
        _provider_is_configured(fallback) for fallback in fallback_providers
    )
    if provider_configured and not service_token:
        raise HTTPException(
            status_code=503,
            detail="Configure EASYCULTURES_AI_SERVICE_TOKEN before enabling the AI provider.",
        )
    if service_token and not hmac.compare_digest(
        service_token,
        service_token_header or "",
    ):
        raise HTTPException(status_code=401, detail="Invalid AI service token.")

    # Step 1: Query understanding & botanical/stage expansion
    query_context = parse_query_context(request)
    queries = build_search_queries(request, query_context)

    # Step 2: Broad multi-source candidate retrieval (aiming for 20-30+ candidates)
    epmc_tasks = [search_literature(q=query, page_size=15) for query in queries]
    epmc_results, secondary_tuple = await asyncio.gather(
        asyncio.gather(*epmc_tasks, return_exceptions=True),
        _search_secondary_sources(queries),
    )
    secondary_papers, secondary_sources = secondary_tuple

    raw_candidates: list[dict] = []
    search_sources: list[str] = []
    for res in epmc_results:
        if isinstance(res, dict) and isinstance(res.get("results"), list):
            if res.get("source"):
                search_sources.append(res["source"])
            raw_candidates.extend(res["results"])

    raw_candidates.extend(secondary_papers)
    search_sources.extend(secondary_sources)
    search_sources = sorted(set(search_sources or ["Europe PMC"]))

    # Step 3: Deduplication by DOI, PMID, PMCID, and normalized title
    deduplicated_candidates = deduplicate_papers(raw_candidates)

    # Step 4: Hybrid retrieval (BM25 + dense semantic + 10-criteria reranking) & Top 5 selection
    top_papers, selection_summary = await rank_and_select_top_papers(
        deduplicated_candidates,
        query_context,
        top_k=5,
        embedding_api_key=provider["api_key"],
        embedding_base_url=provider["base_url"],
    )

    # Initialize evidence metadata on selected papers
    for paper in top_papers:
        paper["id"] = _paper_identifier(paper)
        paper["full_text_examined"] = False
        paper["full_text_status"] = "not_attempted"
        paper["full_text_evidence"] = []
        paper["sections_examined"] = []

    # Step 5: Open-access full-text retrieval (BioC JSON + Europe PMC fullTextXML) for all Top 5 candidates
    if top_papers:
        full_text_results = await asyncio.gather(
            *(_retrieve_open_access_full_text(paper, request) for paper in top_papers),
            return_exceptions=True,
        )
        for paper, ft_res in zip(top_papers, full_text_results):
            if isinstance(ft_res, dict):
                paper.update(ft_res)

    # Step 6: Build combined passages & run structured scientific extraction on each Top 5 paper
    for paper in top_papers:
        paper["evidence_passages"] = [
            *_abstract_evidence(paper, request),
            *paper.get("full_text_evidence", []),
        ]
        extraction = extract_structured_data_for_paper(paper, query_context)
        paper["structured_extraction"] = extraction
        paper["methodology_availability"] = extraction["methodology_availability"]
        paper["relevant_findings"] = extraction["relevant_findings_summary"]

    hormone_comparison = _build_hormone_comparison_rows(top_papers)

    # Step 7: Cross-paper LLM synthesis across all Top 5 papers
    synthesis: Optional[dict] = None
    provider_error_detail: Optional[str] = None
    if top_papers and provider_configured:
        try:
            synthesis = await _generate_assistant_synthesis(request, top_papers)
        except HTTPException as exc:
            provider_error_detail = str(exc.detail)

    if synthesis is not None:
        analysis_status = "generated"
        analysis_message = (
            "Synthesized across all selected top relevant publications using structured extractions, "
            "abstracts, and available open-access full-text Methods/Results passages. Citations are "
            "verified against retrieved text; laboratory validation is still required before commercial scaling."
        )
        if synthesis.get("_provider_fallback"):
            analysis_message += (
                f" The configured {synthesis['_provider_fallback']} provider was unavailable; "
                f"verified synthesis was generated with the {synthesis['_provider']} model "
                f"{synthesis.get('_model', 'unknown')}."
            )
    elif not top_papers:
        analysis_status = "no_evidence"
        analysis_message = (
            selection_summary.get("limitation")
            or "No records passed the species, tissue-culture, and stage relevance checks; no protocol was fabricated."
        )
    elif provider_error_detail:
        analysis_status = "provider_error"
        analysis_message = (
            f"AI synthesis failed ({provider_error_detail}). Literature retrieval and deterministic "
            "scientific extraction succeeded and are shown below without AI-generated synthesis."
        )
    else:
        analysis_status = "model_not_configured"
        analysis_message = (
            "The AI provider is not configured, so these top papers have not been synthesized into "
            "a practical cross-paper plan or business recommendations. Configure OLLAMA_API_KEY for "
            "Ollama Cloud, SATQUERY_OLLAMA_URL for a reachable Ollama server, CLOUDFLARE_ACCOUNT_ID "
            "and CLOUDFLARE_API_TOKEN for Cloudflare Workers AI, MISTRAL_API_KEY for Mistral, or "
            "HF_TOKEN with available Hugging Face Inference Providers credits."
        )

    return {
        "plant": request.model_dump(),
        "query_context": {
            "scientific_name": query_context["species"],
            "common_name": query_context["common_name"],
            "variety": query_context["variety"],
            "explant": query_context["explant"],
            "stage": query_context["stage"],
            "objective": query_context["objective"],
            "inferred_hormones": query_context["inferred_hormones"],
            "aliases_used": query_context["aliases"],
        },
        "queries": queries,
        "selection_summary": selection_summary,
        "retrieval_method": (
            f"Hybrid retrieval (BM25 + semantic similarity + 10-criteria scientific reranking) across "
            f"{', '.join(search_sources)} ({selection_summary['total_candidates_retrieved']} candidates -> "
            f"Top {len(top_papers)} selected)"
        ),
        "reference_note": (
            "Listed publications are references for traceability and independent reading only. "
            "AI-generated protocols are research synthesis recommendations, not laboratory-validated SOPs."
        ),
        "full_text_note": (
            "Open-access full text (Methods, Results, Tables, Discussion) is retrieved via NCBI BioC "
            "and Europe PMC fullTextXML when PMCID is available; subscription-gated papers are analyzed "
            "from indexed metadata and abstracts only."
        ),
        "hormone_comparison": hormone_comparison,
        "analysis": {
            "status": analysis_status,
            "error": provider_error_detail,
            "model": synthesis.get("_model", provider["model"]) if synthesis is not None else None,
            "provider": synthesis.get("_provider", provider["provider"]) if synthesis is not None else None,
            "fallback_from": synthesis.get("_provider_fallback") if synthesis is not None else None,
            "message": analysis_message,
            "summary": synthesis["summary"] if synthesis is not None else None,
            "summary_citations": synthesis["summary_citations"] if synthesis is not None else [],
            "insights": synthesis["insights"] if synthesis is not None else [],
            "next_steps": synthesis["next_steps"] if synthesis is not None else [],
            "business_recommendations": (
                synthesis["business_recommendations"] if synthesis is not None else []
            ),
            "cross_paper_analysis": synthesis.get("cross_paper_analysis") if synthesis is not None else None,
            "evidence_classification": synthesis.get("evidence_classification") if synthesis is not None else None,
            "protocol": synthesis.get("protocol") if synthesis is not None else None,
            "commercial_strategy": synthesis.get("commercial_strategy") if synthesis is not None else None,
            "validation_plan": synthesis.get("validation_plan") if synthesis is not None else None,
            "research_gaps": synthesis.get("research_gaps") if synthesis is not None else None,
        },
        "count": len(top_papers),
        "references": [
            _assistant_reference(paper)
            for paper in top_papers
            if _paper_identifier(paper)
        ],
        "results": top_papers,
    }


@app.post("/extract")
async def extract(payload: dict):
    """Extract structured tissue-culture data from supplied publication text without fabricating missing values."""
    text = (payload.get("text") or payload.get("abstract") or "").strip()
    if not text:
        return {
            "status": "requires_document_content",
            "evidence_label": "LITERATURE_SUPPORTED",
            "record": Extraction(
                citation={
                    "doi": payload.get("doi"),
                    "pmid": payload.get("pmid"),
                    "title": payload.get("title"),
                },
            ).model_dump(),
        }

    species = payload.get("species") or "Unknown plant"
    pseudo_req = ResearchAssistantRequest(
        species=species if len(species) >= 2 else "Unknown plant",
        variety=payload.get("variety"),
        explant=payload.get("explant"),
        stage=payload.get("stage") if payload.get("stage") in STAGE_TERMS else "COMPLETE",
    )
    ctx = parse_query_context(pseudo_req)
    pseudo_paper = {
        "id": payload.get("doi") or payload.get("pmid") or payload.get("title") or "supplied-document",
        "title": payload.get("title"),
        "abstract": text,
        "evidence_passages": [{"section": payload.get("section") or "Supplied text", "quote": text}],
        "full_text_examined": bool(payload.get("full_text")),
        "sections_examined": [payload.get("section") or "Supplied text"],
    }
    extracted = extract_structured_data_for_paper(pseudo_paper, ctx)
    return {
        "status": "extracted",
        "evidence_label": "LITERATURE_SUPPORTED",
        "record": extracted,
    }
