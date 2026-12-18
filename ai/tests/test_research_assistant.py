import asyncio
import json
import os
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

import main


PAPER = {
    "id": "10.1234/banana",
    "title": "In vitro multiplication of Musa acuminata",
    "authors": "Researcher A",
    "year": "2024",
    "journal": "Plant Studies",
    "abstract": "Musa acuminata shoots multiplied on MS medium with BAP at 1.0 mg/L.",
    "doi": "10.1234/banana",
    "pmid": None,
    "pmcid": None,
    "source": "Europe PMC",
    "source_code": "MED",
    "publication_types": ["Journal Article"],
    "publication_type": "Journal article",
    "peer_review_status": "Not independently verified by Europe PMC",
    "open_access": False,
    "url": "https://doi.org/10.1234/banana",
    "record_url": "https://europepmc.org/article/MED/123",
    "full_text_url": None,
}


def _business_recommendation(citation):
    return {
        "title": "Pilot a stage-specific workflow comparison",
        "action": "Compare the study's approach with the current production workflow.",
        "business_rationale": "Reported tissue-culture outcomes may affect usable plantlet output.",
        "pilot": "Test the comparison in a small controlled batch before changing routine production.",
        "metrics_to_track": ["saleable plantlets per explant", "cost per saleable plantlet"],
        "citations": [citation],
    }


class ResearchAssistantTests(unittest.TestCase):
    def test_pubmed_xml_normalizes_real_record_metadata(self):
        xml = """<?xml version="1.0"?>
        <PubmedArticleSet>
          <PubmedArticle>
            <MedlineCitation>
              <PMID>12345678</PMID>
              <Article>
                <Journal>
                  <ISOAbbreviation>Plant J</ISOAbbreviation>
                  <JournalIssue><PubDate><Year>2024</Year></PubDate></JournalIssue>
                </Journal>
                <ArticleTitle>In <i>vitro</i> banana propagation</ArticleTitle>
                <Abstract><AbstractText Label="RESULTS">Shoots formed on MS medium.</AbstractText></Abstract>
                <AuthorList><Author><ForeName>Jane</ForeName><LastName>Smith</LastName></Author></AuthorList>
                <PublicationTypeList><PublicationType>Journal Article</PublicationType></PublicationTypeList>
              </Article>
            </MedlineCitation>
            <PubmedData>
              <ArticleIdList>
                <ArticleId IdType="doi">10.1234/banana</ArticleId>
                <ArticleId IdType="pmc">PMC1234567</ArticleId>
              </ArticleIdList>
            </PubmedData>
          </PubmedArticle>
        </PubmedArticleSet>"""

        [paper] = main._pubmed_records_from_xml(xml)

        self.assertEqual(paper["id"], "10.1234/banana")
        self.assertEqual(paper["title"], "In vitro banana propagation")
        self.assertEqual(paper["authors"], "Jane Smith")
        self.assertEqual(paper["year"], "2024")
        self.assertEqual(paper["journal"], "Plant J")
        self.assertEqual(paper["abstract"], "RESULTS: Shoots formed on MS medium.")
        self.assertEqual(paper["source"], "PubMed (NCBI)")
        self.assertEqual(paper["publication_type"], "Journal article")
        self.assertFalse(paper["open_access"])
        self.assertIsNone(paper["full_text_url"])
        self.assertEqual(paper["record_url"], "https://pubmed.ncbi.nlm.nih.gov/12345678/")

    def test_literature_search_falls_back_to_pubmed_on_europe_pmc_outage(self):
        class UnavailableResponse:
            def raise_for_status(self):
                request = main.httpx.Request("GET", "https://www.ebi.ac.uk/europepmc/search")
                response = main.httpx.Response(503, request=request)
                response.raise_for_status()

        class UnavailableEuropePmcClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_value, traceback):
                return None

            async def get(self, url, params):
                return UnavailableResponse()

        fallback_result = {
            "query": "banana micropropagation",
            "count": 1,
            "source": "PubMed (NCBI fallback)",
            "results": [dict(PAPER, source="PubMed (NCBI)", source_code="PUBMED")],
        }
        fallback_search = AsyncMock(return_value=fallback_result)
        with patch("main.httpx.AsyncClient", return_value=UnavailableEuropePmcClient()), patch(
            "main._search_pubmed",
            new=fallback_search,
        ):
            response = TestClient(main.app).get(
                "/literature/search",
                params={"q": "banana micropropagation", "page_size": 1},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["source"], "PubMed (NCBI fallback)")
        self.assertEqual(response.json()["results"][0]["source"], "PubMed (NCBI)")
        fallback_search.assert_awaited_once_with("banana micropropagation", 1)

    def test_analysis_returns_source_excerpts_without_unconfigured_synthesis(self):
        async def fake_search(q, page_size):
            return {
                "query": q,
                "count": 1,
                "source": "PubMed (NCBI fallback)",
                "results": [dict(PAPER, source="PubMed (NCBI)", source_code="PUBMED")],
            }

        with patch.dict(os.environ, {"MISTRAL_API_KEY": "", "OPENAI_API_KEY": "", "EASYCULTURES_AI_SERVICE_TOKEN": ""}), patch(
            "main.search_literature",
            new=AsyncMock(side_effect=fake_search),
        ), patch(
            "main._search_secondary_sources",
            new=AsyncMock(return_value=([], [])),
        ):
            response = TestClient(main.app).post(
                "/research-assistant/analyze",
                json={
                    "species": "Musa acuminata",
                    "explant": "shoot",
                    "stage": "MULTIPLICATION",
                },
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["analysis"]["status"], "model_not_configured")
        self.assertEqual(payload["analysis"]["insights"], [])
        self.assertIn("MISTRAL_API_KEY", payload["analysis"]["message"])
        self.assertIn("business recommendations", payload["analysis"]["message"])
        self.assertEqual(payload["analysis"]["business_recommendations"], [])
        self.assertIn("PubMed", payload["retrieval_method"])
        self.assertEqual(payload["references"][0]["paper_id"], PAPER["id"])
        self.assertEqual(payload["references"][0]["source"], "PubMed (NCBI)")
        self.assertIn("Exact scientific species match", payload["results"][0]["species_match"])
        self.assertFalse(payload["results"][0]["full_text_examined"])
        self.assertIn("BAP at 1.0 mg/L", payload["results"][0]["evidence_passages"][0]["quote"])

    def test_configured_model_requires_the_backend_service_token(self):
        with patch.dict(
            os.environ,
            {"OPENAI_API_KEY": "server-only-key", "EASYCULTURES_AI_SERVICE_TOKEN": "backend-token"},
        ):
            response = TestClient(main.app).post(
                "/research-assistant/analyze",
                json={"species": "Musa acuminata"},
            )

        self.assertEqual(response.status_code, 401)

    def test_mistral_configuration_uses_provider_defaults_and_requires_service_token(self):
        provider_env = {
            "MISTRAL_API_KEY": "test-key",
            "OPENAI_API_KEY": "",
            "OPENAI_MODEL": "",
            "OPENAI_BASE_URL": "",
            "EASYCULTURES_AI_SERVICE_TOKEN": "",
        }
        with patch.dict(os.environ, provider_env):
            provider = main._assistant_provider_config()
            response = TestClient(main.app).post(
                "/research-assistant/analyze",
                json={"species": "Musa acuminata"},
            )

        self.assertEqual(provider["model"], "mistral-small-latest")
        self.assertEqual(provider["base_url"], "https://api.mistral.ai/v1")
        self.assertEqual(response.status_code, 503)

    def test_synthesis_rejects_unquoted_or_unsupported_numeric_claims(self):
        papers = [dict(PAPER)]
        valid_citation = {
            "paper_id": PAPER["id"],
            "section": "Abstract",
            "quote": PAPER["abstract"],
        }
        valid_insight = {
            "stage": "MULTIPLICATION",
            "category": "reported_finding",
            "claim": "The abstract reports BAP at 1.0 mg/L.",
            "citations": [valid_citation],
        }
        valid_payload = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "summary": "One abstract reports BAP at 1.0 mg/L.",
                        "summary_citations": [valid_citation],
                        "insights": [valid_insight],
                        "business_recommendations": [_business_recommendation(valid_citation)],
                    })
                }
            }]
        }
        self.assertEqual(len(main._verified_synthesis(valid_payload, papers)["insights"]), 1)

        unsupported = dict(valid_insight, claim="The protocol used BAP at 2.0 mg/L.")
        invalid_payload = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "summary": "One abstract reports BAP at 1.0 mg/L.",
                        "summary_citations": [valid_citation],
                        "insights": [unsupported],
                        "business_recommendations": [_business_recommendation(valid_citation)],
                    })
                }
            }]
        }
        with self.assertRaises(HTTPException) as error:
            main._verified_synthesis(invalid_payload, papers)
        self.assertEqual(error.exception.status_code, 502)

    def test_synthesis_rejects_unsupported_business_targets(self):
        citation = {
            "paper_id": PAPER["id"],
            "section": "Abstract",
            "quote": PAPER["abstract"],
        }
        recommendation = _business_recommendation(citation)
        recommendation["action"] = "Increase production by 25% using this study."
        payload = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "summary": "One abstract reports BAP at 1.0 mg/L.",
                        "summary_citations": [citation],
                        "insights": [{
                            "stage": "MULTIPLICATION",
                            "category": "reported_finding",
                            "claim": "The abstract reports BAP at 1.0 mg/L.",
                            "citations": [citation],
                        }],
                        "business_recommendations": [recommendation],
                    })
                }
            }]
        }

        with self.assertRaises(HTTPException) as error:
            main._verified_synthesis(payload, [PAPER])
        self.assertIn("numeric business claim", error.exception.detail)

    def test_irrelevant_papers_are_excluded_from_stage_results(self):
        irrelevant = dict(
            PAPER,
            doi="10.1234/banana-genetics",
            title="Genetic mapping of Fusarium wilt resistance in banana",
            abstract="Banana disease resistance was studied using genetic markers and field phenotyping.",
        )
        request = main.ResearchAssistantRequest(
            species="Musa acuminata",
            common_name="banana",
            stage="MULTIPLICATION",
        )

        self.assertTrue(main._assistant_is_relevant(PAPER, request))
        self.assertFalse(main._assistant_is_relevant(irrelevant, request))

    def test_synthesis_receives_every_selected_relevant_paper(self):
        papers = [
            dict(
                PAPER,
                id=f"10.1234/banana-{index}",
                doi=f"10.1234/banana-{index}",
                evidence_passages=[{"section": "Abstract", "quote": PAPER["abstract"]}],
                full_text_evidence=[],
            )
            for index in range(12)
        ]
        insights = [
            {
                "stage": "MULTIPLICATION",
                "category": "reported_finding",
                "claim": "This source reports shoot multiplication on MS medium with BAP.",
                "citations": [{
                    "paper_id": paper["id"],
                    "section": "Abstract",
                    "quote": PAPER["abstract"],
                }],
            }
            for paper in papers
        ]
        provider_output = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "summary": "The sources report BAP at 1.0 mg/L.",
                        "summary_citations": [{
                            "paper_id": papers[0]["doi"],
                            "section": "Abstract",
                            "quote": PAPER["abstract"],
                        }],
                        "insights": insights,
                        "business_recommendations": [_business_recommendation({
                            "paper_id": papers[0]["id"],
                            "section": "Abstract",
                            "quote": PAPER["abstract"],
                        })],
                    })
                }
            }]
        }

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return provider_output

        class FakeClient:
            request_payload = None

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_value, traceback):
                return None

            async def post(self, url, headers, json):
                self.request_payload = json
                return FakeResponse()

        fake_client = FakeClient()
        with patch.dict(
            os.environ,
            {
                "MISTRAL_API_KEY": "",
                "OPENAI_API_KEY": "test-key",
                "OPENAI_MODEL": "test-model",
                "OPENAI_BASE_URL": "https://provider.test/v1",
            },
        ), patch("main.httpx.AsyncClient", return_value=fake_client):
            output = asyncio.run(
                main._generate_assistant_synthesis(
                    main.ResearchAssistantRequest(species="Musa acuminata"),
                    papers,
                )
            )

        request_context = json.loads(fake_client.request_payload["messages"][1]["content"])
        sent_evidence = request_context["retrieved_evidence"]
        sent_references = request_context["references"]
        self.assertEqual(len(sent_evidence), len(papers))
        self.assertEqual([paper["id"] for paper in sent_evidence], [paper["doi"] for paper in papers])
        self.assertEqual(len(sent_references), len(papers))
        self.assertEqual([reference["paper_id"] for reference in sent_references], [paper["id"] for paper in papers])
        self.assertTrue(all(reference["url"] for reference in sent_references))
        self.assertEqual(len(output["summary_citations"]), 1)
        self.assertEqual(len(output["insights"]), len(papers))

        incomplete_output = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "summary": "The sources report BAP at 1.0 mg/L.",
                        "summary_citations": [{
                            "paper_id": papers[0]["id"],
                            "section": "Abstract",
                            "quote": PAPER["abstract"],
                        }],
                        "insights": insights[:-1],
                        "business_recommendations": [_business_recommendation({
                            "paper_id": papers[0]["id"],
                            "section": "Abstract",
                            "quote": PAPER["abstract"],
                        })],
                    })
                }
            }]
        }
        with self.assertRaises(HTTPException) as error:
            main._verified_synthesis(incomplete_output, papers)
        self.assertEqual(error.exception.status_code, 502)

    def test_analysis_retrieves_pmc_open_access_passages(self):
        open_access_paper = dict(
            PAPER,
            pmcid="PMC1234567",
            open_access=True,
            full_text_url="https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/",
        )

        async def fake_search(q, page_size):
            return {"query": q, "count": 1, "results": [open_access_paper]}

        async def fake_full_text(paper, request):
            return {
                "full_text_examined": True,
                "full_text_status": "examined",
                "full_text_evidence": [{
                    "section": "METHODS",
                    "quote": "Shoots were cultured with BAP at 2.0 mg/L.",
                    "contains_pgr_term_and_measurement": True,
                }],
            }

        with patch.dict(os.environ, {"MISTRAL_API_KEY": "", "OPENAI_API_KEY": "", "EASYCULTURES_AI_SERVICE_TOKEN": ""}), patch(
            "main.search_literature",
            new=AsyncMock(side_effect=fake_search),
        ), patch(
            "main._search_secondary_sources",
            new=AsyncMock(return_value=([], [])),
        ), patch("main._retrieve_open_access_full_text", new=AsyncMock(side_effect=fake_full_text)):
            response = TestClient(main.app).post(
                "/research-assistant/analyze",
                json={
                    "species": "Musa acuminata",
                    "explant": "shoot",
                    "stage": "MULTIPLICATION",
                },
            )

        self.assertEqual(response.status_code, 200)
        paper = response.json()["results"][0]
        self.assertTrue(paper["full_text_examined"])
        self.assertEqual(paper["full_text_evidence"][0]["section"], "METHODS")
        self.assertIn("BAP at 2.0 mg/L", paper["evidence_passages"][-1]["quote"])

    def test_synthesis_verifies_quotes_from_open_access_sections(self):
        request = main.ResearchAssistantRequest(
            species="Musa acuminata",
            stage="MULTIPLICATION",
        )
        bio_c_payload = [{
            "bioctype": "BioCCollection",
            "documents": [{
                "id": "PMC1234567",
                "passages": [{
                    "infons": {"section_type": "METHODS"},
                    "text": "Shoots were cultured with BAP at 2.0 mg/L.",
                }],
            }],
        }]
        paper = dict(PAPER, full_text_evidence=main._full_text_evidence(bio_c_payload, request))
        quote = paper["full_text_evidence"][0]["quote"]
        insight = {
            "stage": "MULTIPLICATION",
            "category": "reported_finding",
            "claim": "The Methods passage reports BAP at 2.0 mg/L.",
            "citations": [{
                "paper_id": PAPER["id"],
                "section": "METHODS",
                "quote": quote,
            }],
        }
        payload = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "summary": "A Methods passage reports BAP at 2.0 mg/L.",
                        "summary_citations": [{
                            "paper_id": PAPER["id"],
                            "section": "METHODS",
                            "quote": quote,
                        }],
                        "insights": [insight],
                        "business_recommendations": [_business_recommendation({
                            "paper_id": PAPER["id"],
                            "section": "METHODS",
                            "quote": quote,
                        })],
                    })
                }
            }]
        }

        self.assertEqual(len(main._verified_synthesis(payload, [paper])["insights"]), 1)

        insight["citations"][0]["quote"] = "BAP at 9.0 mg/L"
        invalid_payload = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "summary": "A Methods passage reports BAP at 2.0 mg/L.",
                        "summary_citations": [{
                            "paper_id": PAPER["id"],
                            "section": "METHODS",
                            "quote": quote,
                        }],
                        "insights": [insight],
                        "business_recommendations": [_business_recommendation({
                            "paper_id": PAPER["id"],
                            "section": "METHODS",
                            "quote": quote,
                        })],
                    })
                }
            }]
        }
        with self.assertRaises(HTTPException):
            main._verified_synthesis(invalid_payload, [paper])


if __name__ == "__main__":
    unittest.main()


class RagPipelineV2Tests(unittest.TestCase):
    def test_deduplication_merges_by_doi_pmid_and_normalized_title(self):
        from rag_sources import deduplicate_papers

        p1 = {
            "title": "Micropropagation of <i>Musa acuminata</i>",
            "doi": "https://doi.org/10.1000/MUSA.1",
            "pmid": None,
            "pmcid": None,
            "abstract": "Short abstract.",
            "source": "Crossref",
            "open_access": False,
        }
        p2 = {
            "title": "Micropropagation of Musa acuminata!",
            "doi": "10.1000/musa.1",
            "pmid": "998877",
            "pmcid": "PMC7654321",
            "abstract": "Longer detailed abstract reporting MS medium with 2.0 mg/L BAP.",
            "source": "Europe PMC",
            "open_access": True,
        }
        p3 = {
            "title": "Micropropagation of Musa acuminata",
            "doi": None,
            "pmid": "998877",
            "pmcid": None,
            "abstract": None,
            "source": "PubMed (NCBI)",
            "open_access": False,
        }

        deduped = deduplicate_papers([p1, p2, p3])
        self.assertEqual(len(deduped), 1)
        self.assertEqual(deduped[0]["pmcid"], "PMC7654321")
        self.assertTrue(deduped[0]["open_access"])
        self.assertIn("2.0 mg/L BAP", deduped[0]["abstract"])
        self.assertEqual(len(deduped[0]["sources_found_in"]), 3)

    def test_hybrid_ranking_selects_top_five_and_prefers_experimental_over_reviews(self):
        from rag_ranking import rank_and_select_top_papers
        from rag_sources import parse_query_context

        req = main.ResearchAssistantRequest(
            species="Musa acuminata",
            common_name="banana",
            explant="shoot tip",
            stage="MULTIPLICATION",
            objective="Optimal BAP and NAA concentrations for commercial shoot multiplication",
        )
        ctx = parse_query_context(req)

        candidates = [
            dict(
                PAPER,
                id=f"10.1000/exp-{i}",
                doi=f"10.1000/exp-{i}",
                title=f"Shoot multiplication of Musa acuminata shoot tip explants study {i}",
                abstract=f"Musa acuminata shoot tips cultured on MS medium with {i + 1}.0 mg/L BAP and 0.5 mg/L NAA yielded {i + 5} shoots per explant for commercial micropropagation.",
                publication_type="Journal article",
                open_access=(i % 2 == 0),
                pmcid=f"PMC1000{i}" if i % 2 == 0 else None,
            )
            for i in range(8)
        ]
        # Add a review paper and an unrelated species paper
        candidates.append(dict(
            PAPER,
            id="10.1000/review",
            doi="10.1000/review",
            title="A review of banana tissue culture",
            abstract="This review summarizes Musa acuminata tissue culture.",
            publication_type="Review",
        ))
        candidates.append(dict(
            PAPER,
            id="10.1000/other-plant",
            doi="10.1000/other-plant",
            title="Micropropagation of Solanum tuberosum",
            abstract="Potato shoots multiplied on MS medium with 2.0 mg/L BAP.",
            publication_type="Journal article",
        ))

        selected, summary = asyncio.run(rank_and_select_top_papers(candidates, ctx, top_k=5))
        self.assertEqual(len(selected), 5)
        self.assertEqual(summary["selected_count"], 5)
        self.assertTrue(all("10.1000/other-plant" != p["id"] for p in selected))
        self.assertTrue(all(not p["is_review_article"] for p in selected))
        self.assertEqual([p["rank"] for p in selected], [1, 2, 3, 4, 5])

    def test_limited_literature_does_not_pad_to_five(self):
        from rag_ranking import rank_and_select_top_papers
        from rag_sources import parse_query_context

        req = main.ResearchAssistantRequest(species="Rareplantus obscura")
        ctx = parse_query_context(req)
        candidates = [
            dict(
                PAPER,
                id="10.1000/rare-1",
                doi="10.1000/rare-1",
                title="In vitro propagation of Rareplantus obscura",
                abstract="Rareplantus obscura nodal explants cultured on MS medium with 1.0 mg/L BAP.",
            ),
            dict(
                PAPER,
                id="10.1000/unrelated",
                doi="10.1000/unrelated",
                title="In vitro propagation of Musa acuminata",
                abstract="Banana shoot tips cultured on MS medium with 2.0 mg/L BAP.",
            ),
        ]

        selected, summary = asyncio.run(rank_and_select_top_papers(candidates, ctx, top_k=5))
        self.assertEqual(len(selected), 1)
        self.assertIsNotNone(summary["limitation"])
        self.assertIn("Only 1 genuinely relevant", summary["limitation"])

    def test_scientific_extraction_captures_hormones_medium_env_and_outcomes(self):
        from rag_extraction import extract_structured_data_for_paper
        from rag_sources import parse_query_context

        req = main.ResearchAssistantRequest(
            species="Musa acuminata",
            variety="Grand Nain",
            explant="shoot tip",
            stage="MULTIPLICATION",
        )
        ctx = parse_query_context(req)
        paper = dict(
            PAPER,
            full_text_examined=True,
            sections_examined=["METHODS", "RESULTS"],
            evidence_passages=[
                {
                    "section": "METHODS",
                    "quote": (
                        "Shoot tips of Musa acuminata cv. Grand Nain were sterilized with 0.1% HgCl2 for 5 min "
                        "and cultured on half-strength MS medium containing 3% sucrose, 0.8% agar, pH 5.8, "
                        "supplemented with 2.5 mg/L BAP and 0.5 mg/L NAA at 25 ± 2 °C under 16/8 h photoperiod."
                    ),
                },
                {
                    "section": "RESULTS",
                    "quote": (
                        "Multiple shoot induction reached 92% with 8.4 shoots per explant. "
                        "Rooting on 1.0 mg/L IBA produced 95% rooting and 90% survival in cocopeat."
                    ),
                },
            ],
        )

        extracted = extract_structured_data_for_paper(paper, ctx)
        self.assertEqual(extracted["plant_information"]["cultivar"], "Grand Nain")
        self.assertIn("MS", extracted["culture_medium"]["basal_medium"])
        self.assertIn("half-strength MS", extracted["culture_medium"]["ms_strength"])
        self.assertEqual(extracted["culture_medium"]["ph"], "5.8")
        self.assertEqual(extracted["environmental_conditions"]["temperature"], "25 ± 2 °C")
        self.assertTrue(len(extracted["sterilization"]) >= 1)
        self.assertTrue(len(extracted["acclimatization"]) >= 1)
        pgr_names = {p["name"]: p["concentration"] for p in extracted["plant_growth_regulators"]}
        self.assertEqual(pgr_names.get("BAP"), "2.5")
        self.assertEqual(pgr_names.get("NAA"), "0.5")
        self.assertEqual(pgr_names.get("IBA"), "1.0")
        self.assertIn("shoot_number_per_explant", extracted["experimental_outcomes"])
        self.assertIn("rooting_pct", extracted["experimental_outcomes"])
        self.assertIn("survival_pct", extracted["experimental_outcomes"])

    def test_provider_failure_returns_clear_error_status_without_misleading_success(self):
        async def fake_search(q, page_size):
            return {"query": q, "count": 1, "source": "Europe PMC", "results": [dict(PAPER)]}

        with patch.dict(
            os.environ,
            {
                "MISTRAL_API_KEY": "test-key",
                "EASYCULTURES_AI_SERVICE_TOKEN": "token-123",
            },
        ), patch("main.search_literature", new=AsyncMock(side_effect=fake_search)), patch(
            "main._search_secondary_sources",
            new=AsyncMock(return_value=([], [])),
        ), patch(
            "main._generate_assistant_synthesis",
            new=AsyncMock(side_effect=HTTPException(status_code=503, detail="Mistral rate limit")),
        ), patch(
            "rag_ranking._optional_mistral_embeddings",
            new=AsyncMock(return_value=None),
        ):
            response = TestClient(main.app).post(
                "/research-assistant/analyze",
                headers={"X-EasyCultures-Service-Token": "token-123"},
                json={"species": "Musa acuminata", "stage": "MULTIPLICATION"},
            )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["analysis"]["status"], "provider_error")
        self.assertIn("Mistral rate limit", body["analysis"]["message"])
        self.assertIsNone(body["analysis"]["summary"])
        self.assertEqual(len(body["results"]), 1)
