import asyncio
import hashlib
import re
import threading
import time
from html.parser import HTMLParser
from typing import Any, Optional
from xml.etree import ElementTree as ET

import httpx


# ---------------------------------------------------------------------------
# Thread-safe TTL Cache
# ---------------------------------------------------------------------------

class TTLCache:
    def __init__(self, maxsize: int = 256, ttl_seconds: int = 1800) -> None:
        self.maxsize = maxsize
        self.ttl_seconds = ttl_seconds
        self._store: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[Any]:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._store) >= self.maxsize:
                oldest_key = min(self._store, key=lambda k: self._store[k][0])
                self._store.pop(oldest_key, None)
            self._store[key] = (now + self.ttl_seconds, value)


SEARCH_CACHE = TTLCache(maxsize=256, ttl_seconds=1800)
FULLTEXT_CACHE = TTLCache(maxsize=128, ttl_seconds=3600)


# ---------------------------------------------------------------------------
# Domain Terminology, Synonyms, and Query Understanding
# ---------------------------------------------------------------------------

COMMON_TO_BOTANICAL = {
    "banana": ["musa", "musa acuminata", "musa paradisiaca", "musa balbisiana"],
    "musa acuminata": ["banana", "cavendish", "grand naine", "grand nain", "musa"],
    "potato": ["solanum tuberosum", "solanum"],
    "solanum tuberosum": ["potato"],
    "strawberry": ["fragaria", "fragaria x ananassa", "fragaria ananassa"],
    "tomato": ["solanum lycopersicum", "lycopersicon esculentum"],
    "coffee": ["coffea arabica", "coffea canephora", "coffea"],
    "sugarcane": ["saccharum officinarum", "saccharum"],
    "pineapple": ["ananas comosus", "ananas"],
    "ginger": ["zingiber officinale", "zingiber"],
    "turmeric": ["curcuma longa", "curcuma"],
    "bamboo": ["bambusa", "dendrocalamus"],
    "teak": ["tectona grandis"],
    "stevia": ["stevia rebaudiana"],
    "aloe vera": ["aloe barbadensis", "aloe vera"],
    "water hyssop": ["bacopa monnieri", "brahmi"],
    "bacopa monnieri": ["water hyssop", "brahmi"],
    "date palm": ["phoenix dactylifera"],
    "oil palm": ["elaeis guineensis"],
    "orchid": ["dendrobium", "phalaenopsis", "cymbidium"],
    "rose": ["rosa hybrida", "rosa"],
    "apple": ["malus domestica", "malus"],
    "grape": ["vitis vinifera", "vitis"],
    "blueberry": ["vaccinium", "vaccinium corymbosum"],
    "cannabis": ["cannabis sativa"],
}

STAGE_TERMS: dict[str, tuple[str, ...]] = {
    "INITIATION": (
        "initiation",
        "establishment",
        "culture establishment",
        "surface sterilization",
        "surface sterilisation",
        "sterilization",
        "sterilisation",
        "disinfection",
        "aseptic establishment",
        "explant establishment",
        "browning",
        "callus induction",
    ),
    "MULTIPLICATION": (
        "multiplication",
        "shoot multiplication",
        "shoot proliferation",
        "proliferation",
        "axillary shoot",
        "axillary bud",
        "multiple shoot",
        "multiple shoots",
        "shoot induction",
        "shoot formation",
        "shoot production",
        "in-vitro shoot",
        "microshoot",
        "subculture",
    ),
    "ROOTING": (
        "rooting",
        "root induction",
        "root formation",
        "rhizogenesis",
        "adventitious root",
        "rooted plantlets",
        "in vitro rooting",
    ),
    "ACCLIMATIZATION": (
        "acclimatization",
        "acclimatisation",
        "hardening",
        "ex vitro",
        "ex-vitro",
        "transplantation",
        "potting mix",
        "greenhouse survival",
        "survival rate",
    ),
    "REGENERATION": (
        "regeneration",
        "organogenesis",
        "somatic embryogenesis",
        "plantlet regeneration",
        "shoot regeneration",
    ),
    "COMPLETE": (
        "micropropagation",
        "tissue culture",
        "in vitro propagation",
        "in vitro",
        "in-vitro",
        "clonal propagation",
        "mass propagation",
    ),
}

TISSUE_CULTURE_TERMS: tuple[str, ...] = (
    "micropropagation",
    "tissue culture",
    "in vitro",
    "in-vitro",
    "explant",
    "explants",
    "culture medium",
    "culture media",
    "murashige and skoog",
    "ms medium",
    "basal medium",
    "somatic embryogenesis",
    "organogenesis",
    "callus induction",
    "plant growth regulator",
    "growth regulator",
    "shoot multiplication",
    "shoot proliferation",
    "axillary",
    "meristem",
    "shoot tip",
    "nodal segment",
    "acclimatization",
    "acclimatisation",
    "hardening",
    "rooting",
    "surface sterilization",
    "surface sterilisation",
    "temporary immersion",
    "bioreactor",
)

HORMONE_SYNONYMS: dict[str, tuple[str, ...]] = {
    "BAP": ("bap", "6-bap", "6-benzylaminopurine", "benzylaminopurine", "benzyladenine", "6-ba", "ba"),
    "Kinetin": ("kinetin", "kin", "6-furfurylaminopurine"),
    "TDZ": ("tdz", "thidiazuron"),
    "NAA": ("naa", "1-naphthaleneacetic acid", "naphthaleneacetic acid", "α-naa", "alpha-naa"),
    "IBA": ("iba", "indole-3-butyric acid", "indolebutyric acid", "indole 3-butyric acid"),
    "IAA": ("iaa", "indole-3-acetic acid", "indoleacetic acid", "indole 3-acetic acid"),
    "2,4-D": ("2,4-d", "2, 4-d", "2,4-dichlorophenoxyacetic acid"),
    "Zeatin": ("zeatin", "trans-zeatin"),
    "GA3": ("ga3", "ga 3", "gibberellic acid"),
    "2iP": ("2ip", "2-ip", "isopentenyladenine", "n6-(2-isopentenyl)adenine"),
    "meta-Topolin": ("meta-topolin", "topolin", "metatopolin"),
}

HORMONE_TERMS: tuple[str, ...] = (
    "auxin",
    "cytokinin",
    "plant growth regulator",
    "pgr",
    *(syn for syns in HORMONE_SYNONYMS.values() for syn in syns),
)

EXPLANT_SYNONYMS: dict[str, tuple[str, ...]] = {
    "shoot tip": ("shoot tip", "shoot-tip", "shoot apex", "apical meristem", "meristem tip"),
    "meristem": ("meristem", "meristematic", "apical dome", "shoot tip"),
    "nodal segment": ("nodal segment", "node", "nodal explant", "axillary bud", "stem node"),
    "sucker": ("sucker", "sword sucker", "corm", "rhizome", "shoot tip"),
    "leaf": ("leaf", "leaf disc", "leaf blade", "foliar explant", "petiole"),
    "embryo": ("embryo", "zygotic embryo", "mature embryo", "immature embryo"),
    "floral": ("floral", "inflorescence", "male bud", "flower bud"),
}

COMMERCIAL_TERMS: tuple[str, ...] = (
    "commercial",
    "large-scale",
    "large scale",
    "mass propagation",
    "scale-up",
    "scale up",
    "cost",
    "economic",
    "economical",
    "temporary immersion",
    "tis",
    "rita",
    "bioreactor",
    "liquid medium",
    "survival",
    "contamination",
    "somaclonal",
    "genetic fidelity",
    "issr",
    "rapd",
    "subculture",
    "multiplication rate",
)

METHODOLOGY_TERMS: tuple[str, ...] = (
    "materials and methods",
    "surface sterilization",
    "sterilized",
    "sterilised",
    "hgcl2",
    "naocl",
    "sodium hypochlorite",
    "ethanol",
    "murashige and skoog",
    "ms medium",
    "sucrose",
    "agar",
    "phytagel",
    "gelrite",
    "ph 5.",
    "autoclave",
    "photoperiod",
    "lux",
    "µmol",
    "μmol",
    "°c",
    "subculture",
    "replicates",
    "anova",
)

CONCENTRATION_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg\s*/\s*l|mg\s*l(?:\s*[-−–]\s*1)?|µm|μm|um|micromolar|µg\s*/\s*l|ug\s*/\s*l|ppm|%|g\s*/\s*l|g\s*l(?:\s*[-−–]\s*1)?|mM)\b",
    re.IGNORECASE,
)

OBJECTIVE_STOPWORDS = {
    "about", "after", "find", "from", "give", "include", "only", "paper",
    "papers", "report", "reported", "reporting", "research", "show", "shows",
    "source", "sources", "study", "studies", "their", "these", "through",
    "using", "with", "without", "plant", "plants", "tissue", "culture",
    "protocol", "protocols", "method", "methods", "result", "results",
    "concentration", "concentrations", "best", "optimal", "develop",
    "complete", "overview", "viable", "commercially", "commercial",
}


class _HTMLTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def plain_text_from_markup(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    parser = _HTMLTextParser()
    parser.feed(value)
    cleaned = re.sub(r"\s+", " ", " ".join(parser.parts)).strip()
    return cleaned or None


def normalize_doi(doi: Optional[str]) -> Optional[str]:
    if not doi or not isinstance(doi, str):
        return None
    cleaned = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi.strip(), flags=re.IGNORECASE)
    cleaned = cleaned.strip().lower()
    return cleaned or None


def normalize_title(title: Optional[str]) -> str:
    if not title:
        return ""
    plain = plain_text_from_markup(title) or title
    return re.sub(r"[^a-z0-9]+", " ", plain.casefold()).strip()


def paper_identifier(paper: dict) -> str:
    doi = normalize_doi(paper.get("doi"))
    if doi:
        return doi
    return str(
        paper.get("pmid")
        or paper.get("pmcid")
        or paper.get("source_id")
        or paper.get("title")
        or ""
    )


def parse_query_context(request: Any) -> dict[str, Any]:
    species = (request.species or "").strip()
    common_name = (request.common_name or "").strip() or None
    variety = (request.variety or "").strip() or None
    explant = (request.explant or "").strip() or None
    objective = (request.objective or "").strip() or None
    stage = request.stage or "COMPLETE"

    species_tokens = [tok for tok in re.findall(r"[a-zA-Z]+", species) if len(tok) >= 2]
    genus = species_tokens[0] if species_tokens else None
    epithet = species_tokens[1] if len(species_tokens) >= 2 else None
    binomial = f"{genus} {epithet}".lower() if genus and epithet else species.lower()

    aliases: list[str] = []
    for candidate in (species.lower(), binomial, (common_name or "").lower()):
        if candidate and candidate in COMMON_TO_BOTANICAL:
            aliases.extend(COMMON_TO_BOTANICAL[candidate])
    if common_name:
        aliases.append(common_name.lower())
    aliases = list(dict.fromkeys(a for a in aliases if a and a != species.lower()))

    inferred_hormones: list[str] = []
    combined_req = f"{objective or ''} {explant or ''}".casefold()
    for canonical, syns in HORMONE_SYNONYMS.items():
        if any(re.search(rf"\b{re.escape(syn)}\b", combined_req) for syn in syns):
            inferred_hormones.append(canonical)

    inferred_stages = [stage]
    for st, terms in STAGE_TERMS.items():
        if st != stage and any(term in combined_req for term in terms[:5]):
            inferred_stages.append(st)

    explant_variants: list[str] = []
    if explant:
        explant_lower = explant.casefold()
        explant_variants.append(explant_lower)
        for key, syns in EXPLANT_SYNONYMS.items():
            if key in explant_lower or any(s in explant_lower for s in syns):
                explant_variants.extend(syns)
        explant_variants = list(dict.fromkeys(explant_variants))

    objective_terms = [
        term
        for term in re.findall(r"[a-z0-9-]{3,}", (objective or "").casefold())
        if term not in OBJECTIVE_STOPWORDS
    ]

    return {
        "species": species,
        "binomial": binomial,
        "genus": genus.lower() if genus else None,
        "epithet": epithet.lower() if epithet else None,
        "common_name": common_name,
        "aliases": aliases,
        "variety": variety,
        "explant": explant,
        "explant_variants": explant_variants,
        "stage": stage,
        "inferred_stages": inferred_stages,
        "inferred_hormones": inferred_hormones,
        "objective": objective,
        "objective_terms": objective_terms,
    }


def build_search_queries(request: Any, ctx: dict[str, Any]) -> list[str]:
    species = ctx["species"]
    plant_parts = [species]
    if ctx["variety"]:
        plant_parts.append(ctx["variety"])
    plant_base = " ".join(plant_parts)

    stage_terms = STAGE_TERMS.get(request.stage, STAGE_TERMS["COMPLETE"])
    queries: list[str] = [
        f'"{species}" (micropropagation OR "tissue culture" OR "in vitro")',
        f"{plant_base} {stage_terms[0]} in vitro",
    ]
    if ctx["common_name"]:
        queries.append(f"{species} OR {ctx['common_name']} micropropagation")
    if ctx["explant"]:
        queries.append(f"{species} {ctx['explant']} micropropagation")
    if ctx["objective"]:
        short_obj = " ".join(ctx["objective_terms"][:6])
        if short_obj:
            queries.append(f"{species} {short_obj}")
    if request.stage == "COMPLETE":
        queries.append(f"{species} shoot multiplication rooting acclimatization")
    else:
        queries.append(f"{species} {' '.join(stage_terms[:2])} BAP NAA IBA")

    # Deduplicate and cap at 5 focused queries
    return list(dict.fromkeys(q.strip()[:300] for q in queries if q.strip()))[:5]


# ---------------------------------------------------------------------------
# Publication Type & Metadata Helpers
# ---------------------------------------------------------------------------

def _publication_types(item: dict) -> list[str]:
    publication_type_list = item.get("pubTypeList")
    if not isinstance(publication_type_list, dict):
        return []
    types = publication_type_list.get("pubType", [])
    if isinstance(types, str):
        types = [types]
    if not isinstance(types, list):
        return []
    return [pt for pt in types if isinstance(pt, str)]


def classify_publication_type(source_code: str, types: list[str]) -> str:
    normalized_types = [pt.casefold() for pt in types]
    if source_code == "PPR" or any("preprint" in pt for pt in normalized_types):
        return "Preprint"
    if any("thesis" in pt for pt in normalized_types):
        return "Thesis"
    if any("review" in pt for pt in normalized_types):
        return "Review"
    if any("journal" in pt or "article" in pt or "research" in pt for pt in normalized_types):
        return "Journal article"
    return ", ".join(types) if types else "Type not specified by index"


# ---------------------------------------------------------------------------
# Multi-source Literature Search Connectors
# ---------------------------------------------------------------------------

def pubmed_records_from_xml(content: str) -> list[dict]:
    try:
        root = ET.fromstring(content)
    except ET.ParseError as error:
        raise ValueError("PubMed returned invalid XML.") from error

    records: list[dict] = []
    for article in root.findall(".//PubmedArticle"):
        citation = article.find("MedlineCitation")
        medline_article = citation.find("Article") if citation is not None else None
        if citation is None or medline_article is None:
            continue

        pmid = citation.findtext("PMID")
        article_ids = {
            entry.attrib.get("IdType"): "".join(entry.itertext()).strip()
            for entry in article.findall("./PubmedData/ArticleIdList/ArticleId")
        }
        doi = normalize_doi(article_ids.get("doi")) or article_ids.get("doi")
        pmcid = article_ids.get("pmc")
        title_element = medline_article.find("ArticleTitle")
        title = "".join(title_element.itertext()).strip() if title_element is not None else None
        abstract_parts = []
        abstract_element = medline_article.find("Abstract")
        if abstract_element is not None:
            for part in abstract_element.findall("AbstractText"):
                text = "".join(part.itertext()).strip()
                label = part.attrib.get("Label")
                if text:
                    abstract_parts.append(f"{label}: {text}" if label else text)
        authors = []
        author_list = medline_article.find("AuthorList")
        if author_list is not None:
            for author in author_list.findall("Author"):
                collective_name = author.findtext("CollectiveName")
                last_name = author.findtext("LastName")
                fore_name = author.findtext("ForeName")
                name = collective_name or " ".join(p for p in (fore_name, last_name) if p)
                if name:
                    authors.append(name)
        year = (
            medline_article.findtext("Journal/JournalIssue/PubDate/Year")
            or medline_article.findtext("ArticleDate/Year")
        )
        if not year:
            medline_date = medline_article.findtext("Journal/JournalIssue/PubDate/MedlineDate") or ""
            year_match = re.search(r"\b(?:19|20)\d{2}\b", medline_date)
            year = year_match.group(0) if year_match else None
        publication_types = [
            "".join(el.itertext()).strip()
            for el in medline_article.findall("PublicationTypeList/PublicationType")
            if "".join(el.itertext()).strip()
        ]
        if not pmid or not title:
            continue
        records.append({
            "id": doi or pmid,
            "title": title,
            "authors": ", ".join(authors) or None,
            "year": year,
            "journal": (
                medline_article.findtext("Journal/ISOAbbreviation")
                or medline_article.findtext("Journal/Title")
            ),
            "abstract": " ".join(abstract_parts) or None,
            "doi": doi,
            "pmid": pmid,
            "pmcid": pmcid,
            "source": "PubMed (NCBI)",
            "source_code": "PUBMED",
            "publication_types": publication_types,
            "publication_type": classify_publication_type("PUBMED", publication_types),
            "peer_review_status": "Peer-review status not independently verified by PubMed.",
            "open_access": False,
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            "record_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            "full_text_url": None,
            "citation_count": None,
        })
    return records


async def search_europe_pmc(q: str, page_size: int = 20) -> dict:
    cache_key = f"epmc:{page_size}:{q}"
    cached = SEARCH_CACHE.get(cache_key)
    if cached is not None:
        return cached

    params = {
        "query": q,
        "format": "json",
        "pageSize": page_size,
        "resultType": "core",
    }
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
            params=params,
        )
        response.raise_for_status()
        payload = response.json()

    if not isinstance(payload, dict):
        raise ValueError("Europe PMC returned an unexpected response.")
    result_list = payload.get("resultList")
    if not isinstance(result_list, dict) or not isinstance(result_list.get("result"), list):
        raise ValueError("Europe PMC returned an unexpected response.")

    normalized = []
    for item in result_list["result"]:
        types = _publication_types(item)
        doi = normalize_doi(item.get("doi")) or item.get("doi")
        pmid = item.get("pmid")
        pmcid = item.get("pmcid")
        source_id = item.get("id")
        source_code = item.get("source", "MED")
        publication_url = (
            f"https://doi.org/{doi}" if doi
            else f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid
            else f"https://europepmc.org/article/{source_code}/{source_id}" if source_id
            else None
        )
        normalized.append({
            "id": doi or pmid or pmcid or source_id or item.get("title"),
            "title": plain_text_from_markup(item.get("title")) or item.get("title"),
            "authors": item.get("authorString"),
            "year": str(item["pubYear"]) if item.get("pubYear") else None,
            "journal": item.get("journalTitle"),
            "abstract": plain_text_from_markup(item.get("abstractText")),
            "doi": doi,
            "pmid": pmid,
            "pmcid": pmcid,
            "source": "Europe PMC",
            "source_code": source_code,
            "publication_types": types,
            "publication_type": classify_publication_type(source_code, types),
            "peer_review_status": "Not independently verified by Europe PMC",
            "open_access": item.get("isOpenAccess") == "Y",
            "url": publication_url,
            "record_url": f"https://europepmc.org/article/{source_code}/{source_id}" if source_id else None,
            "full_text_url": f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/" if pmcid else None,
            "citation_count": item.get("citedByCount"),
        })

    result = {
        "query": q,
        "count": len(normalized),
        "source": "Europe PMC",
        "results": normalized,
    }
    SEARCH_CACHE.set(cache_key, result)
    return result


async def search_pubmed(q: str, page_size: int = 15, fallback_label: str = "PubMed (NCBI)") -> dict:
    cache_key = f"pubmed:{page_size}:{q}"
    cached = SEARCH_CACHE.get(cache_key)
    if cached is not None:
        return dict(cached, source=fallback_label)

    params = {
        "db": "pubmed",
        "term": q,
        "retmode": "json",
        "retmax": page_size,
        "tool": "easycultures",
    }
    async with httpx.AsyncClient(timeout=20) as client:
        search_response = await client.get(
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
            params=params,
        )
        search_response.raise_for_status()
        search_payload = search_response.json()
        search_result = search_payload.get("esearchresult") if isinstance(search_payload, dict) else None
        ids = search_result.get("idlist") if isinstance(search_result, dict) else None
        if not isinstance(ids, list) or any(not isinstance(pmid, str) for pmid in ids):
            raise ValueError("PubMed returned an unexpected search response.")
        if not ids:
            res = {"query": q, "count": 0, "source": fallback_label, "results": []}
            SEARCH_CACHE.set(cache_key, res)
            return res

        fetch_response = await client.get(
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
            params={"db": "pubmed", "id": ",".join(ids), "retmode": "xml", "tool": "easycultures"},
        )
        fetch_response.raise_for_status()
        records = pubmed_records_from_xml(fetch_response.text)

    res = {
        "query": q,
        "count": len(records),
        "source": fallback_label,
        "results": records,
    }
    SEARCH_CACHE.set(cache_key, res)
    return res


def _reconstruct_openalex_abstract(inverted_index: Optional[dict]) -> Optional[str]:
    if not isinstance(inverted_index, dict) or not inverted_index:
        return None
    positioned: list[tuple[int, str]] = []
    for token, positions in inverted_index.items():
        if not isinstance(positions, list):
            continue
        for pos in positions:
            if isinstance(pos, int):
                positioned.append((pos, token))
    if not positioned:
        return None
    positioned.sort(key=lambda item: item[0])
    return re.sub(r"\s+", " ", " ".join(token for _, token in positioned)).strip() or None


async def search_openalex(q: str, page_size: int = 15) -> dict:
    cache_key = f"openalex:{page_size}:{q}"
    cached = SEARCH_CACHE.get(cache_key)
    if cached is not None:
        return cached

    params = {
        "search": q,
        "per-page": page_size,
        "select": "id,doi,ids,title,publication_year,authorships,primary_location,open_access,type,cited_by_count,abstract_inverted_index",
    }
    headers = {"User-Agent": "EasyCultures/1.0 (mailto:research@easycultures.local)"}
    async with httpx.AsyncClient(timeout=18, headers=headers) as client:
        response = await client.get("https://api.openalex.org/works", params=params)
        response.raise_for_status()
        payload = response.json()

    results = payload.get("results") if isinstance(payload, dict) else []
    normalized = []
    for item in results if isinstance(results, list) else []:
        title = plain_text_from_markup(item.get("title")) or item.get("title")
        if not title:
            continue
        ids = item.get("ids") if isinstance(item.get("ids"), dict) else {}
        doi = normalize_doi(item.get("doi") or ids.get("doi"))
        pmid_raw = ids.get("pmid") or ""
        pmid_match = re.search(r"(\d+)$", pmid_raw)
        pmid = pmid_match.group(1) if pmid_match else None
        pmcid_raw = ids.get("pmcid") or ""
        pmcid_match = re.search(r"(PMC\d+)", pmcid_raw, re.IGNORECASE)
        pmcid = pmcid_match.group(1).upper() if pmcid_match else None

        authors = []
        for authorship in (item.get("authorships") or [])[:10]:
            author_obj = authorship.get("author") if isinstance(authorship, dict) else None
            name = author_obj.get("display_name") if isinstance(author_obj, dict) else None
            if name:
                authors.append(name)

        primary_loc = item.get("primary_location") if isinstance(item.get("primary_location"), dict) else {}
        journal_source = primary_loc.get("source") if isinstance(primary_loc.get("source"), dict) else {}
        journal = journal_source.get("display_name")
        oa_info = item.get("open_access") if isinstance(item.get("open_access"), dict) else {}
        is_oa = bool(oa_info.get("is_oa"))
        work_type = str(item.get("type") or "")
        pub_types = [work_type] if work_type else []
        oa_id = item.get("id")
        pub_url = (
            f"https://doi.org/{doi}" if doi
            else oa_info.get("oa_url") or oa_id
        )
        normalized.append({
            "id": doi or pmid or pmcid or oa_id or title,
            "title": title,
            "authors": ", ".join(authors) or None,
            "year": str(item["publication_year"]) if item.get("publication_year") else None,
            "journal": journal,
            "abstract": _reconstruct_openalex_abstract(item.get("abstract_inverted_index")),
            "doi": doi,
            "pmid": pmid,
            "pmcid": pmcid,
            "source": "OpenAlex",
            "source_code": "OPENALEX",
            "publication_types": pub_types,
            "publication_type": classify_publication_type("OPENALEX", pub_types),
            "peer_review_status": "Peer-review status not independently verified by OpenAlex",
            "open_access": is_oa,
            "url": pub_url,
            "record_url": oa_id or pub_url,
            "full_text_url": f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/" if pmcid else oa_info.get("oa_url"),
            "citation_count": item.get("cited_by_count"),
        })

    result = {"query": q, "count": len(normalized), "source": "OpenAlex", "results": normalized}
    SEARCH_CACHE.set(cache_key, result)
    return result


async def search_crossref(q: str, page_size: int = 12) -> dict:
    cache_key = f"crossref:{page_size}:{q}"
    cached = SEARCH_CACHE.get(cache_key)
    if cached is not None:
        return cached

    params = {
        "query": q,
        "rows": page_size,
        "select": "DOI,title,author,published-print,published-online,created,container-title,abstract,type,URL,is-referenced-by-count",
    }
    headers = {"User-Agent": "EasyCultures/1.0 (mailto:research@easycultures.local)"}
    async with httpx.AsyncClient(timeout=18, headers=headers) as client:
        response = await client.get("https://api.crossref.org/works", params=params)
        response.raise_for_status()
        payload = response.json()

    items = ((payload.get("message") or {}).get("items") or []) if isinstance(payload, dict) else []
    normalized = []
    for item in items if isinstance(items, list) else []:
        titles = item.get("title") or []
        title = plain_text_from_markup(titles[0]) if titles else None
        if not title:
            continue
        doi = normalize_doi(item.get("DOI"))
        authors = []
        for author in (item.get("author") or [])[:10]:
            name = " ".join(p for p in (author.get("given"), author.get("family")) if p)
            if name:
                authors.append(name)
        year = None
        for date_key in ("published-print", "published-online", "created"):
            date_parts = ((item.get(date_key) or {}).get("date-parts") or [[]])
            if date_parts and date_parts[0] and isinstance(date_parts[0][0], int):
                year = str(date_parts[0][0])
                break
        containers = item.get("container-title") or []
        journal = containers[0] if containers else None
        cr_type = str(item.get("type") or "")
        pub_types = [cr_type] if cr_type else []
        normalized.append({
            "id": doi or title,
            "title": title,
            "authors": ", ".join(authors) or None,
            "year": year,
            "journal": journal,
            "abstract": plain_text_from_markup(item.get("abstract")),
            "doi": doi,
            "pmid": None,
            "pmcid": None,
            "source": "Crossref",
            "source_code": "CROSSREF",
            "publication_types": pub_types,
            "publication_type": classify_publication_type("CROSSREF", pub_types),
            "peer_review_status": "Peer-review status not independently verified by Crossref",
            "open_access": False,
            "url": f"https://doi.org/{doi}" if doi else item.get("URL"),
            "record_url": f"https://doi.org/{doi}" if doi else item.get("URL"),
            "full_text_url": None,
            "citation_count": item.get("is-referenced-by-count"),
        })

    result = {"query": q, "count": len(normalized), "source": "Crossref", "results": normalized}
    SEARCH_CACHE.set(cache_key, result)
    return result


async def search_semantic_scholar(q: str, page_size: int = 12) -> dict:
    cache_key = f"s2:{page_size}:{q}"
    cached = SEARCH_CACHE.get(cache_key)
    if cached is not None:
        return cached

    params = {
        "query": q,
        "limit": page_size,
        "fields": "title,abstract,year,authors,venue,externalIds,openAccessPdf,publicationTypes,url,citationCount",
    }
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(
            "https://api.semanticscholar.org/graph/v1/paper/search",
            params=params,
        )
        response.raise_for_status()
        payload = response.json()

    items = payload.get("data") if isinstance(payload, dict) else []
    normalized = []
    for item in items if isinstance(items, list) else []:
        title = item.get("title")
        if not title:
            continue
        ext_ids = item.get("externalIds") if isinstance(item.get("externalIds"), dict) else {}
        doi = normalize_doi(ext_ids.get("DOI"))
        pmid = str(ext_ids["PubMed"]) if ext_ids.get("PubMed") else None
        pmcid_raw = ext_ids.get("PubMedCentral")
        pmcid = f"PMC{pmcid_raw}" if pmcid_raw and not str(pmcid_raw).upper().startswith("PMC") else pmcid_raw
        oa_pdf = item.get("openAccessPdf") if isinstance(item.get("openAccessPdf"), dict) else {}
        authors = [a.get("name") for a in (item.get("authors") or [])[:10] if a.get("name")]
        pub_types = [pt for pt in (item.get("publicationTypes") or []) if isinstance(pt, str)]
        normalized.append({
            "id": doi or pmid or pmcid or item.get("paperId") or title,
            "title": title,
            "authors": ", ".join(authors) or None,
            "year": str(item["year"]) if item.get("year") else None,
            "journal": item.get("venue") or None,
            "abstract": item.get("abstract"),
            "doi": doi,
            "pmid": pmid,
            "pmcid": pmcid,
            "source": "Semantic Scholar",
            "source_code": "S2",
            "publication_types": pub_types,
            "publication_type": classify_publication_type("S2", pub_types),
            "peer_review_status": "Peer-review status not independently verified by Semantic Scholar",
            "open_access": bool(oa_pdf.get("url") or pmcid),
            "url": f"https://doi.org/{doi}" if doi else item.get("url"),
            "record_url": item.get("url"),
            "full_text_url": oa_pdf.get("url") or (f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/" if pmcid else None),
            "citation_count": item.get("citationCount"),
        })

    result = {"query": q, "count": len(normalized), "source": "Semantic Scholar", "results": normalized}
    SEARCH_CACHE.set(cache_key, result)
    return result


# ---------------------------------------------------------------------------
# Deduplication Across Sources
# ---------------------------------------------------------------------------

def _merge_paper_records(existing: dict, incoming: dict) -> dict:
    merged = dict(existing)
    existing_sources = list(existing.get("sources_found_in") or [existing.get("source")])
    if incoming.get("source") and incoming["source"] not in existing_sources:
        existing_sources.append(incoming["source"])
    merged["sources_found_in"] = existing_sources

    for field in ("doi", "pmid", "pmcid", "authors", "year", "journal", "full_text_url", "record_url", "url"):
        if not merged.get(field) and incoming.get(field):
            merged[field] = incoming[field]

    # Keep the longer / richer abstract
    inc_abs = incoming.get("abstract") or ""
    ext_abs = merged.get("abstract") or ""
    if len(inc_abs) > len(ext_abs):
        merged["abstract"] = inc_abs

    if incoming.get("open_access") and not merged.get("open_access"):
        merged["open_access"] = True

    if (incoming.get("citation_count") or 0) > (merged.get("citation_count") or 0):
        merged["citation_count"] = incoming["citation_count"]

    if (not merged.get("publication_types")) and incoming.get("publication_types"):
        merged["publication_types"] = incoming["publication_types"]
        merged["publication_type"] = incoming.get("publication_type") or merged.get("publication_type")

    merged["id"] = paper_identifier(merged)
    return merged


def deduplicate_papers(papers: list[dict]) -> list[dict]:
    deduped: list[dict] = []
    doi_idx: dict[str, int] = {}
    pmid_idx: dict[str, int] = {}
    pmcid_idx: dict[str, int] = {}
    title_idx: dict[str, int] = {}

    for paper in papers:
        doi = normalize_doi(paper.get("doi"))
        pmid = str(paper.get("pmid")).strip() if paper.get("pmid") else None
        pmcid = str(paper.get("pmcid")).strip().upper() if paper.get("pmcid") else None
        norm_title = normalize_title(paper.get("title"))

        match_idx = None
        if doi and doi in doi_idx:
            match_idx = doi_idx[doi]
        elif pmid and pmid in pmid_idx:
            match_idx = pmid_idx[pmid]
        elif pmcid and pmcid in pmcid_idx:
            match_idx = pmcid_idx[pmcid]
        elif norm_title and len(norm_title) > 12 and norm_title in title_idx:
            match_idx = title_idx[norm_title]

        if match_idx is not None:
            merged = _merge_paper_records(deduped[match_idx], paper)
            deduped[match_idx] = merged
        else:
            record = dict(paper)
            record["doi"] = doi or paper.get("doi")
            record["sources_found_in"] = list(paper.get("sources_found_in") or ([paper["source"]] if paper.get("source") else []))
            record["id"] = paper_identifier(record)
            match_idx = len(deduped)
            deduped.append(record)

        current = deduped[match_idx]
        if normalize_doi(current.get("doi")):
            doi_idx[normalize_doi(current["doi"])] = match_idx  # type: ignore[index]
        if current.get("pmid"):
            pmid_idx[str(current["pmid"]).strip()] = match_idx
        if current.get("pmcid"):
            pmcid_idx[str(current["pmcid"]).strip().upper()] = match_idx
        cur_title = normalize_title(current.get("title"))
        if cur_title and len(cur_title) > 12:
            title_idx[cur_title] = match_idx

    return deduped


# ---------------------------------------------------------------------------
# Full-Text Discovery & Section-Aware Chunking (BioC JSON + Europe PMC XML)
# ---------------------------------------------------------------------------

def _passage_priority(section: str, text: str, ctx: dict[str, Any]) -> tuple[int, bool]:
    sec_upper = section.upper()
    norm = text.casefold()
    score = 0
    if any(k in sec_upper for k in ("METHOD", "MATERIAL", "EXPERIMENTAL", "PROTOCOL")):
        score += 10
    elif any(k in sec_upper for k in ("RESULT", "TABLE", "FINDING")):
        score += 9
    elif "ABSTRACT" in sec_upper:
        score += 6
    elif "DISCUSS" in sec_upper:
        score += 4
    elif "INTRO" in sec_upper:
        score += 2

    has_pgr = any(term in norm for term in HORMONE_TERMS)
    has_measurement = bool(CONCENTRATION_PATTERN.search(text))
    stage_terms = STAGE_TERMS.get(ctx["stage"], STAGE_TERMS["COMPLETE"])
    has_stage = any(term in norm for term in stage_terms)
    has_explant = any(v in norm for v in ctx.get("explant_variants", []))
    has_method = any(term in norm for term in METHODOLOGY_TERMS)

    if has_pgr:
        score += 5
    if has_measurement:
        score += 5
    if has_pgr and has_measurement:
        score += 6
    if has_stage:
        score += 4
    if has_explant:
        score += 3
    if has_method:
        score += 4
    return score, (has_pgr and has_measurement)


def extract_bioc_passages(payload: object, ctx: dict[str, Any], max_passages: int = 18) -> list[dict]:
    if not isinstance(payload, list):
        return []
    candidates: list[dict] = []
    for collection in payload:
        if not isinstance(collection, dict):
            continue
        documents = collection.get("documents")
        if not isinstance(documents, list):
            continue
        for document in documents:
            if not isinstance(document, dict):
                continue
            passages = document.get("passages")
            if not isinstance(passages, list):
                continue
            for passage in passages:
                if not isinstance(passage, dict):
                    continue
                text = passage.get("text")
                if not isinstance(text, str) or len(text.strip()) < 15:
                    continue
                infons = passage.get("infons") if isinstance(passage.get("infons"), dict) else {}
                section = str(
                    infons.get("section_type")
                    or infons.get("section")
                    or infons.get("type")
                    or "Full text"
                )
                if section.upper() in ("REF", "REFERENCES", "ACK", "ACK_FUND", "COMP_INT", "AUTHOR", "AUTH_CONT"):
                    continue
                cleaned = re.sub(r"\s+", " ", text).strip()
                score, has_pgr_meas = _passage_priority(section, cleaned, ctx)
                if score < 5:
                    continue
                candidates.append({
                    "section": section,
                    "quote": cleaned[:1400],
                    "contains_pgr_term_and_measurement": has_pgr_meas,
                    "_score": score,
                })

    candidates.sort(key=lambda item: item["_score"], reverse=True)
    selected = []
    seen_quotes: set[str] = set()
    for item in candidates:
        sig = hashlib.md5(item["quote"][:200].encode("utf-8")).hexdigest()
        if sig in seen_quotes:
            continue
        seen_quotes.add(sig)
        selected.append({
            "section": item["section"],
            "quote": item["quote"],
            "contains_pgr_term_and_measurement": item["contains_pgr_term_and_measurement"],
        })
        if len(selected) >= max_passages:
            break
    return selected


def extract_jats_xml_passages(xml_content: str, ctx: dict[str, Any], max_passages: int = 18) -> list[dict]:
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError:
        return []

    candidates: list[dict] = []

    for sec in root.findall(".//body//sec"):
        sec_type = (sec.attrib.get("sec-type") or "").strip()
        title_el = sec.find("title")
        sec_title = "".join(title_el.itertext()).strip() if title_el is not None else ""
        section_label = sec_title or sec_type or "Full text"
        if any(skip in section_label.casefold() for skip in ("reference", "acknowledg", "conflict of interest", "funding")):
            continue
        paragraphs = []
        for p in sec.findall("p"):
            text = re.sub(r"\s+", " ", "".join(p.itertext())).strip()
            if len(text) >= 20:
                paragraphs.append(text)
        for p_text in paragraphs:
            score, has_pgr_meas = _passage_priority(section_label, p_text, ctx)
            if score < 5:
                continue
            candidates.append({
                "section": section_label[:80],
                "quote": p_text[:1400],
                "contains_pgr_term_and_measurement": has_pgr_meas,
                "_score": score,
            })

    # Also extract table captions & rows!
    for idx, table_wrap in enumerate(root.findall(".//table-wrap"), start=1):
        label_el = table_wrap.find("label")
        caption_el = table_wrap.find("caption")
        label = "".join(label_el.itertext()).strip() if label_el is not None else f"Table {idx}"
        caption = re.sub(r"\s+", " ", "".join(caption_el.itertext())).strip() if caption_el is not None else ""
        row_texts = []
        for tr in table_wrap.findall(".//tr")[:25]:
            cells = [re.sub(r"\s+", " ", "".join(cell.itertext())).strip() for cell in tr.findall("./*")]
            cells = [c for c in cells if c]
            if cells:
                row_texts.append(" | ".join(cells))
        combined_table = " ; ".join(part for part in (caption, " ; ".join(row_texts)) if part)
        if len(combined_table) < 20:
            continue
        score, has_pgr_meas = _passage_priority(f"TABLE ({label})", combined_table, ctx)
        if score >= 6:
            candidates.append({
                "section": f"TABLE ({label})"[:80],
                "quote": combined_table[:1400],
                "contains_pgr_term_and_measurement": has_pgr_meas,
                "_score": score + 3,
            })

    candidates.sort(key=lambda item: item["_score"], reverse=True)
    selected = []
    seen: set[str] = set()
    for item in candidates:
        sig = hashlib.md5(item["quote"][:200].encode("utf-8")).hexdigest()
        if sig in seen:
            continue
        seen.add(sig)
        selected.append({
            "section": item["section"],
            "quote": item["quote"],
            "contains_pgr_term_and_measurement": item["contains_pgr_term_and_measurement"],
        })
        if len(selected) >= max_passages:
            break
    return selected


async def resolve_pmcid_if_missing(paper: dict) -> Optional[str]:
    if paper.get("pmcid"):
        return str(paper["pmcid"]).upper()
    doi = normalize_doi(paper.get("doi"))
    pmid = paper.get("pmid")
    lookup_id = doi or pmid
    if not lookup_id:
        return None
    cache_key = f"idconv:{lookup_id}"
    cached = FULLTEXT_CACHE.get(cache_key)
    if cached is not None:
        return cached or None
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            resp = await client.get(
                "https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/ids/",
                params={"ids": lookup_id, "format": "json", "tool": "easycultures"},
            )
            resp.raise_for_status()
            data = resp.json()
        records = data.get("records") if isinstance(data, dict) else None
        if isinstance(records, list) and records:
            pmcid = records[0].get("pmcid")
            if isinstance(pmcid, str) and pmcid.upper().startswith("PMC"):
                FULLTEXT_CACHE.set(cache_key, pmcid.upper())
                return pmcid.upper()
    except (httpx.HTTPError, ValueError):
        pass
    FULLTEXT_CACHE.set(cache_key, "")
    return None


async def retrieve_open_access_full_text(paper: dict, ctx: dict[str, Any]) -> dict:
    pmcid = paper.get("pmcid")
    if not pmcid:
        pmcid = await resolve_pmcid_if_missing(paper)
        if pmcid:
            paper["pmcid"] = pmcid
            paper["open_access"] = True
            paper["full_text_url"] = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"

    if not pmcid:
        return {
            "full_text_examined": False,
            "full_text_status": "not_open_access",
            "full_text_evidence": [],
            "sections_examined": [],
        }

    cache_key = f"fulltext:{pmcid}"
    cached_raw = FULLTEXT_CACHE.get(cache_key)
    if cached_raw is not None:
        if cached_raw["format"] == "bioc":
            passages = extract_bioc_passages(cached_raw["data"], ctx)
        else:
            passages = extract_jats_xml_passages(cached_raw["data"], ctx)
        return {
            "full_text_examined": True,
            "full_text_status": "examined",
            "full_text_evidence": passages,
            "sections_examined": sorted({p["section"] for p in passages}),
        }

    # 1. Try NCBI BioC JSON API
    bioc_url = (
        "https://www.ncbi.nlm.nih.gov/research/bionlp/RESTful/pmcoa.cgi/"
        f"BioC_json/{pmcid}/unicode"
    )
    last_status = "unavailable_from_NCBI"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(bioc_url)
            response.raise_for_status()
            payload = response.json()
        if isinstance(payload, list) and any(
            isinstance(col, dict) and isinstance(col.get("documents"), list) and col["documents"]
            for col in payload
        ):
            FULLTEXT_CACHE.set(cache_key, {"format": "bioc", "data": payload})
            passages = extract_bioc_passages(payload, ctx)
            return {
                "full_text_examined": True,
                "full_text_status": "examined",
                "full_text_evidence": passages,
                "sections_examined": sorted({p["section"] for p in passages}),
            }
    except httpx.HTTPStatusError:
        last_status = "unavailable_from_NCBI"
    except httpx.RequestError:
        last_status = "retrieval_failed"
    except ValueError:
        last_status = "invalid_NCBI_response"

    # 2. Fallback to Europe PMC fullTextXML API
    epmc_xml_url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            xml_resp = await client.get(epmc_xml_url)
            xml_resp.raise_for_status()
            xml_text = xml_resp.text
        passages = extract_jats_xml_passages(xml_text, ctx)
        if passages:
            FULLTEXT_CACHE.set(cache_key, {"format": "jats", "data": xml_text})
            return {
                "full_text_examined": True,
                "full_text_status": "examined",
                "full_text_evidence": passages,
                "sections_examined": sorted({p["section"] for p in passages}),
            }
    except (httpx.HTTPError, ValueError):
        pass

    return {
        "full_text_examined": False,
        "full_text_status": last_status,
        "full_text_evidence": [],
        "sections_examined": [],
    }
