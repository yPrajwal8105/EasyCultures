import asyncio
import json
import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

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


class ProviderEnvironmentTestCase(unittest.TestCase):
    def setUp(self):
        provider_env = {
            "EASYCULTURES_LLM_PROVIDER": "",
            "MISTRAL_API_KEY": "",
            "MISTRAL_MODEL": "",
            "MISTRAL_BASE_URL": "",
            "CLOUDFLARE_ACCOUNT_ID": "",
            "CLOUDFLARE_API_TOKEN": "",
            "CLOUDFLARE_MODEL": "",
            "HF_TOKEN": "",
            "HF_MODELS": "",
            "HF_BASE_URL": "",
            "OPENAI_API_KEY": "",
            "OPENAI_MODEL": "",
            "OPENAI_BASE_URL": "",
            "EASYCULTURES_OLLAMA_FALLBACK": "false",
            "OLLAMA_API_KEY": "",
            "OLLAMA_BASE_URL": "",
            "OLLAMA_MODEL": "",
            "SATQUERY_OLLAMA_MODEL": "",
            "SATQUERY_OLLAMA_URL": "",
            "EASYCULTURES_AI_SERVICE_TOKEN": "",
        }
        environment = patch.dict(os.environ, provider_env)
        environment.start()
        self.addCleanup(environment.stop)


class ResearchAssistantTests(ProviderEnvironmentTestCase):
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

        with patch.dict(os.environ, {
            "EASYCULTURES_LLM_PROVIDER": "mistral",
            "MISTRAL_API_KEY": "",
            "HF_TOKEN": "",
            "OPENAI_API_KEY": "",
            "EASYCULTURES_AI_SERVICE_TOKEN": "",
        }), patch(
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
        self.assertIn("CLOUDFLARE_ACCOUNT_ID", payload["analysis"]["message"])
        self.assertIn("MISTRAL_API_KEY", payload["analysis"]["message"])
        self.assertIn("HF_TOKEN", payload["analysis"]["message"])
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
            {
                "MISTRAL_API_KEY": "server-only-key",
                "HF_TOKEN": "",
                "EASYCULTURES_AI_SERVICE_TOKEN": "backend-token",
            },
        ):
            response = TestClient(main.app).post(
                "/research-assistant/analyze",
                json={"species": "Musa acuminata"},
            )

        self.assertEqual(response.status_code, 401)

    def test_cloudflare_fallback_requires_the_backend_service_token(self):
        with patch.dict(
            os.environ,
            {
                "EASYCULTURES_LLM_PROVIDER": "mistral",
                "MISTRAL_API_KEY": "",
                "HF_TOKEN": "",
                "CLOUDFLARE_ACCOUNT_ID": "account-123",
                "CLOUDFLARE_API_TOKEN": "server-only-token",
                "EASYCULTURES_AI_SERVICE_TOKEN": "",
            },
        ):
            response = TestClient(main.app).post(
                "/research-assistant/analyze",
                json={"species": "Musa acuminata"},
            )

        self.assertEqual(response.status_code, 503)
        self.assertIn("EASYCULTURES_AI_SERVICE_TOKEN", response.json()["detail"])

    def test_cloudflare_fallback_runs_without_a_primary_provider_key(self):
        async def fake_search(q, page_size):
            return {"query": q, "count": 1, "source": "Europe PMC", "results": [dict(PAPER)]}

        synthesis = {
            "summary": "Evidence-linked summary.",
            "summary_citations": [],
            "insights": [],
            "next_steps": [],
            "business_recommendations": [],
        }
        with patch.dict(os.environ, {
            "EASYCULTURES_LLM_PROVIDER": "mistral",
            "MISTRAL_API_KEY": "",
            "HF_TOKEN": "",
            "CLOUDFLARE_ACCOUNT_ID": "account-123",
            "CLOUDFLARE_API_TOKEN": "server-only-token",
            "EASYCULTURES_AI_SERVICE_TOKEN": "backend-token",
        }), patch(
            "main.search_literature",
            new=AsyncMock(side_effect=fake_search),
        ), patch(
            "main._search_secondary_sources",
            new=AsyncMock(return_value=([], [])),
        ), patch(
            "main._generate_assistant_synthesis",
            new=AsyncMock(return_value=synthesis),
        ) as generate_synthesis:
            response = TestClient(main.app).post(
                "/research-assistant/analyze",
                headers={"X-EasyCultures-Service-Token": "backend-token"},
                json={"species": "Musa acuminata", "stage": "MULTIPLICATION"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["analysis"]["status"], "generated")
        generate_synthesis.assert_awaited_once()

    def test_mistral_configuration_uses_provider_defaults_and_requires_service_token(self):
        provider_env = {
            "EASYCULTURES_LLM_PROVIDER": "mistral",
            "MISTRAL_API_KEY": "test-key",
            "MISTRAL_MODEL": "",
            "MISTRAL_BASE_URL": "",
            "OPENAI_API_KEY": "",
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

    def test_mistral_is_default_even_when_huggingface_fallback_is_configured(self):
        provider_env = {
            "EASYCULTURES_LLM_PROVIDER": "",
            "MISTRAL_API_KEY": "primary-mistral-key",
            "HF_TOKEN": "fallback-huggingface-token",
            "HF_MODELS": "Qwen/Qwen3-14B:deepinfra",
        }
        with patch.dict(os.environ, provider_env):
            provider = main._assistant_provider_config()

        self.assertEqual(provider["provider"], "mistral")
        self.assertEqual(provider["model"], "mistral-small-latest")

    def test_huggingface_configuration_uses_hosted_open_weight_model_route(self):
        provider_env = {
            "EASYCULTURES_LLM_PROVIDER": "huggingface",
            "HF_TOKEN": "hf-test-token",
            "HF_MODELS": (
                "Qwen/Qwen4-35B-A3B:deepinfra,"
                "deepseek-ai/DeepSeek-V4.1-Flash-1214:deepinfra,"
                "mistralai/NemoChonk-Nano-95B-A7B-Preview:mistral"
            ),
            "HF_BASE_URL": "",
        }
        with patch.dict(os.environ, provider_env):
            provider = main._assistant_provider_config()
            providers = main._assistant_fallback_provider_configs("mistral")

        self.assertEqual(provider["provider"], "huggingface")
        self.assertEqual(provider["api_key"], "hf-test-token")
        self.assertEqual(provider["model"], "Qwen/Qwen4-35B-A3B:deepinfra")
        self.assertEqual(provider["base_url"], "https://router.huggingface.co/v1")
        hf_models = [item["model"] for item in providers if item["provider"] == "huggingface"]
        self.assertEqual(hf_models, [
            "Qwen/Qwen4-35B-A3B:deepinfra",
            "deepseek-ai/DeepSeek-V4.1-Flash-1214:deepinfra",
            "mistralai/NemoChonk-Nano-95B-A7B-Preview:mistral",
        ])

    def test_cloudflare_configuration_uses_free_qwen_model_and_account_endpoint(self):
        provider_env = {
            "EASYCULTURES_LLM_PROVIDER": "cloudflare",
            "CLOUDFLARE_ACCOUNT_ID": "account-123",
            "CLOUDFLARE_API_TOKEN": "cf-test-token",
            "CLOUDFLARE_MODEL": "",
        }
        with patch.dict(os.environ, provider_env):
            provider = main._assistant_provider_config()

        self.assertEqual(provider["provider"], "cloudflare")
        self.assertEqual(provider["api_key"], "cf-test-token")
        self.assertEqual(provider["model"], "@cf/qwen/qwen3.8-27b")
        self.assertEqual(
            provider["base_url"],
            "https://api.cloudflare.com/client/v4/accounts/account-123/ai/v1",
        )

    def test_ollama_configuration_uses_project_specific_model_and_url(self):
        provider_env = {
            "EASYCULTURES_LLM_PROVIDER": "ollama",
            "SATQUERY_OLLAMA_MODEL": "qwen2.5vl:3b",
            "SATQUERY_OLLAMA_URL": "http://127.0.0.1:11434/",
        }
        with patch.dict(os.environ, provider_env):
            provider = main._assistant_provider_config()

        self.assertEqual(provider["provider"], "ollama")
        self.assertIsNone(provider["api_key"])
        self.assertEqual(provider["model"], "qwen2.5vl:3b")
        self.assertEqual(provider["base_url"], "http://127.0.0.1:11434")

    def test_ollama_cloud_configuration_uses_secret_and_cloud_model_defaults(self):
        provider_env = {
            "EASYCULTURES_LLM_PROVIDER": "ollama",
            "OLLAMA_API_KEY": "test-ollama-key",
            "OLLAMA_BASE_URL": "",
            "OLLAMA_MODEL": "",
        }
        with patch.dict(os.environ, provider_env):
            provider = main._assistant_provider_config()

        self.assertEqual(provider["provider"], "ollama")
        self.assertEqual(provider["api_key"], "test-ollama-key")
        self.assertEqual(provider["model"], "gpt-oss:20b")
        self.assertEqual(provider["base_url"], "https://ollama.com/api")

    def test_ollama_is_first_fallback_when_enabled(self):
        from rag_synthesis import assistant_fallback_provider_configs

        with patch.dict(os.environ, {
            "EASYCULTURES_OLLAMA_FALLBACK": "true",
            "OLLAMA_API_KEY": "",
            "CLOUDFLARE_ACCOUNT_ID": "account-123",
            "CLOUDFLARE_API_TOKEN": "cf-test-token",
            "CLOUDFLARE_FALLBACK_MODELS": "",
            "HF_TOKEN": "hf-test-token",
            "HF_MODELS": "Qwen/Qwen3-14B:deepinfra,Qwen/Qwen3-30B-A3B:deepinfra",
        }):
            providers = assistant_fallback_provider_configs("mistral")

        self.assertEqual(
            [provider["provider"] for provider in providers],
            ["ollama", "cloudflare", "huggingface", "huggingface"],
        )
        self.assertIsNone(providers[0]["api_key"])
        self.assertEqual(providers[0]["base_url"], "http://127.0.0.1:11434")

    def test_local_ollama_precedes_hosted_fallbacks_even_with_cloud_key(self):
        from rag_synthesis import assistant_fallback_provider_configs

        with patch.dict(os.environ, {
            "EASYCULTURES_OLLAMA_FALLBACK": "true",
            "OLLAMA_API_KEY": "test-cloud-key",
            "OLLAMA_BASE_URL": "https://ollama.com/api",
            "CLOUDFLARE_ACCOUNT_ID": "",
            "CLOUDFLARE_API_TOKEN": "",
            "HF_TOKEN": "",
        }):
            providers = assistant_fallback_provider_configs("cloudflare")

        self.assertEqual([provider["provider"] for provider in providers], ["ollama", "ollama"])
        self.assertIsNone(providers[0]["api_key"])
        self.assertEqual(providers[0]["base_url"], "http://127.0.0.1:11434")
        self.assertEqual(providers[1]["api_key"], "test-cloud-key")
        self.assertEqual(providers[1]["base_url"], "https://ollama.com/api")

    def test_cloud_ollama_primary_falls_back_to_local_model(self):
        from rag_synthesis import assistant_fallback_provider_configs

        with patch.dict(os.environ, {
            "EASYCULTURES_OLLAMA_FALLBACK": "true",
            "OLLAMA_API_KEY": "test-cloud-key",
            "SATQUERY_OLLAMA_URL": "http://ollama.local:11434",
            "CLOUDFLARE_ACCOUNT_ID": "",
            "CLOUDFLARE_API_TOKEN": "",
            "HF_TOKEN": "",
        }):
            providers = assistant_fallback_provider_configs("ollama")

        self.assertEqual([provider["provider"] for provider in providers], ["ollama"])
        self.assertIsNone(providers[0]["api_key"])
        self.assertEqual(providers[0]["base_url"], "http://ollama.local:11434")

    def test_cloudflare_quota_error_uses_local_ollama_before_hosted_fallbacks(self):
        from rag_synthesis import generate_assistant_synthesis

        cloudflare = {
            "api_key": "cf-test-token",
            "model": "@cf/qwen/qwen3.8-27b",
            "base_url": "https://api.cloudflare.com/client/v4/accounts/account-123/ai/v1",
            "provider": "cloudflare",
        }
        local_ollama = {
            "api_key": None,
            "model": "qwen2.5vl:3b",
            "base_url": "http://127.0.0.1:11434",
            "provider": "ollama",
        }
        with patch("rag_synthesis.assistant_provider_config", return_value=cloudflare), patch(
            "rag_synthesis._local_ollama_provider_config",
            return_value=local_ollama,
        ), patch("rag_synthesis._ollama_fallback_enabled", return_value=True), patch(
            "rag_synthesis._cloudflare_provider_configs",
            return_value=[],
        ), patch(
            "rag_synthesis._huggingface_provider_configs",
            return_value=[],
        ), patch(
            "rag_synthesis._generate_synthesis_with_provider",
            new=AsyncMock(side_effect=[
                HTTPException(status_code=503, detail="The configured AI provider returned HTTP 429."),
                {"summary": "Locally synthesized from retrieved evidence."},
            ]),
        ) as generate:
            result = asyncio.run(
                generate_assistant_synthesis(
                    main.ResearchAssistantRequest(species="Musa acuminata"),
                    [dict(PAPER)],
                )
            )

        self.assertEqual(generate.await_count, 2)
        self.assertEqual(generate.await_args_list[1].args[2], local_ollama)
        self.assertEqual(result["_provider"], "ollama")
        self.assertEqual(result["_provider_fallback"], "cloudflare")

    def test_cloudflare_workers_ai_uses_openai_compatible_chat_request(self):
        from rag_synthesis import _generate_synthesis_with_provider

        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_value, traceback):
                return None

        response = Mock()
        response.raise_for_status = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": '{"summary":"Verified."}'}}],
        }
        client = FakeClient()
        client.post = AsyncMock(return_value=response)
        provider = {
            "api_key": "cf-test-token",
            "model": "@cf/qwen/qwen3.8-27b",
            "base_url": "https://api.cloudflare.com/client/v4/accounts/account-123/ai/v1",
            "provider": "cloudflare",
        }
        with patch("rag_synthesis.httpx.AsyncClient", return_value=client) as async_client, patch(
            "rag_synthesis.verified_synthesis",
            return_value={"summary": "Verified."},
        ):
            result = asyncio.run(
                _generate_synthesis_with_provider(
                    main.ResearchAssistantRequest(species="Musa acuminata"),
                    [dict(PAPER)],
                    provider,
                )
            )

        self.assertEqual(result["summary"], "Verified.")
        call = client.post.await_args
        self.assertEqual(
            call.args[0],
            "https://api.cloudflare.com/client/v4/accounts/account-123/ai/v1/chat/completions",
        )
        self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer cf-test-token")
        self.assertEqual(call.kwargs["json"]["model"], "@cf/qwen/qwen3.8-27b")
        self.assertEqual(call.kwargs["json"]["response_format"], {"type": "json_object"})
        self.assertEqual(call.kwargs["json"]["max_completion_tokens"], 6500)
        self.assertEqual(call.kwargs["json"]["reasoning_effort"], "medium")
        self.assertNotIn("max_tokens", call.kwargs["json"])
        async_client.assert_called_once_with(timeout=150)

    def test_ollama_cloud_uses_bearer_auth_without_local_json_schema_mode(self):
        from rag_synthesis import _generate_synthesis_with_provider

        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_value, traceback):
                return None

        response = Mock()
        response.raise_for_status = Mock()
        response.json.return_value = {
            "message": {"content": '{"summary":"Verified."}'},
            "done_reason": "stop",
        }
        client = FakeClient()
        client.post = AsyncMock(return_value=response)
        provider = {
            "api_key": "test-ollama-key",
            "model": "gpt-oss:20b",
            "base_url": "https://ollama.com/api",
            "provider": "ollama",
        }
        with patch("rag_synthesis.httpx.AsyncClient", return_value=client), patch(
            "rag_synthesis._materialize_ollama_citations",
            side_effect=lambda payload, *args, **kwargs: payload,
        ), patch(
            "rag_synthesis.verified_synthesis",
            side_effect=[
                {"summary": "Verified.", "protocol": None},
                {"summary": "Verified.", "protocol": {"multiplication": {}}},
            ],
        ):
            result = asyncio.run(
                _generate_synthesis_with_provider(
                    main.ResearchAssistantRequest(species="Musa acuminata"),
                    [dict(PAPER)],
                    provider,
                )
            )

        self.assertEqual(result["summary"], "Verified.")
        call = client.post.await_args
        self.assertEqual(call.args[0], "https://ollama.com/api/chat")
        self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer test-ollama-key")
        self.assertNotIn("format", call.kwargs["json"])
        self.assertIn("required_output", call.kwargs["json"]["messages"][1]["content"])
        self.assertIn("protocol", call.kwargs["json"]["messages"][1]["content"])
        self.assertEqual(client.post.await_count, 2)
        retry_messages = client.post.await_args_list[1].kwargs["json"]["messages"]
        self.assertIn("complete protocol object", retry_messages[-1]["content"])

    def test_cloudflare_retries_invalid_evidence_report(self):
        from rag_synthesis import _generate_synthesis_with_provider

        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_value, traceback):
                return None

        response = Mock()
        response.raise_for_status = Mock()
        response.json.return_value = {
            "choices": [{
                "message": {"content": '{"summary":"incomplete"}'},
                "finish_reason": "stop",
            }],
        }
        client = FakeClient()
        client.post = AsyncMock(return_value=response)
        provider = {
            "api_key": "cf-test-token",
            "model": "@cf/qwen/qwen3.8-27b",
            "base_url": "https://api.cloudflare.com/client/v4/accounts/account-123/ai/v1",
            "provider": "cloudflare",
        }
        with patch("rag_synthesis.httpx.AsyncClient", return_value=client), patch(
            "rag_synthesis.verified_synthesis",
            side_effect=[
                HTTPException(
                    status_code=502,
                    detail="The configured AI provider returned an invalid evidence report (summary_citations: Field required).",
                ),
                {"summary": "Corrected and verified."},
            ],
        ):
            result = asyncio.run(
                _generate_synthesis_with_provider(
                    main.ResearchAssistantRequest(species="Musa acuminata"),
                    [dict(PAPER)],
                    provider,
                )
            )

        self.assertEqual(result["summary"], "Corrected and verified.")
        self.assertEqual(client.post.await_count, 2)
        second_request = client.post.await_args_list[1].kwargs["json"]
        self.assertEqual(second_request["max_completion_tokens"], 6700)
        self.assertIn("summary_citations", second_request["messages"][-1]["content"])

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
        self.assertIn("25", error.exception.detail)
        self.assertIn("business recommendation", error.exception.detail)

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
                "EASYCULTURES_LLM_PROVIDER": "openai",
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

        with patch.dict(os.environ, {
            "EASYCULTURES_LLM_PROVIDER": "mistral",
            "MISTRAL_API_KEY": "",
            "HF_TOKEN": "",
            "OPENAI_API_KEY": "",
            "EASYCULTURES_AI_SERVICE_TOKEN": "",
        }), patch(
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


class RagPipelineV2Tests(ProviderEnvironmentTestCase):
    def test_local_evidence_includes_full_abstract_extraction_and_all_passages(self):
        from rag_synthesis import _compact_evidence_for_llm

        paper = dict(
            PAPER,
            rank=1,
            evidence_passages=[{"section": "Abstract", "quote": PAPER["abstract"]}],
            full_text_evidence=[
                {"section": "METHODS", "quote": f"Source passage {index}. " + ("detail " * 120)}
                for index in range(10)
            ],
            structured_extraction={
                "plant_information": {"scientific_name": "Musa acuminata", "cultivar": "Grand Nain"},
                "culture_medium": {
                    "basal_medium": "MS",
                    "supporting_passages": [{
                        "paper_id": PAPER["id"],
                        "section": "METHODS",
                        "source_passage": "MS medium was used.",
                    }],
                },
                "plant_growth_regulators": [{
                    "name": "BAP",
                    "concentration": "1.0",
                    "unit": "mg/L",
                    "culture_stage": "MULTIPLICATION",
                    "paper_id": PAPER["id"],
                    "section": "Abstract",
                    "source_passage": PAPER["abstract"],
                }],
                "environmental_conditions": {},
                "experimental_outcomes": {},
                "sterilization": [],
                "acclimatization": [],
                "methodology_availability": "Full text examined",
                "relevant_findings_summary": "Musa shoots multiplied on MS with BAP.",
            },
        )

        [evidence] = _compact_evidence_for_llm([paper], for_local_model=True)

        self.assertEqual(len(evidence["abstract_excerpts"]), 1)
        self.assertEqual(evidence["abstract_excerpts"][0]["quote"], PAPER["abstract"])
        self.assertEqual(len(evidence["full_text_excerpts"]), 10)
        self.assertTrue(all(len(item["quote"]) > 520 for item in evidence["full_text_excerpts"]))
        self.assertEqual(evidence["structured_extraction"]["culture_medium"]["basal_medium"], "MS")
        self.assertNotIn("supporting_passages", evidence["structured_extraction"]["culture_medium"])
        self.assertNotIn("source_passage", evidence["structured_extraction"]["plant_growth_regulators"][0])
        self.assertEqual(len(evidence["structured_extraction"]["plant_growth_regulators"]), 1)

    def test_local_synthesis_can_report_an_evidence_gap_without_fabricated_citations(self):
        from rag_synthesis import _materialize_ollama_citations, verified_synthesis

        citation_id = "paper-1-passage-1"
        citation_source = {
            "paper_id": PAPER["id"],
            "section": "Abstract",
            "quote": PAPER["abstract"],
        }
        second_paper = dict(
            PAPER,
            id="10.5678/banana-rooting",
            doi="10.5678/banana-rooting",
            title="Rooting of Musa acuminata shoots",
            abstract="Musa acuminata shoots formed roots in the reported rooting treatment.",
        )
        second_citation_id = "paper-2-passage-1"
        second_citation_source = {
            "paper_id": second_paper["id"],
            "section": "Abstract",
            "quote": second_paper["abstract"],
        }
        local_response = {
            "summary": "The sources report stage-specific Musa culture findings but do not establish acclimatization guidance.",
            "summary_citations": [
                {"citation_id": citation_id},
                {"citation_id": second_citation_id},
            ],
            "stage": "ACCLIMATIZATION",
            "evidence_status": "evidence_gap",
            "action": "Consult the original studies before selecting an acclimatization method.",
            "action_citations": [],
        }
        payload = {
            "choices": [{
                "message": {"content": json.dumps(local_response)},
            }],
        }

        materialized = _materialize_ollama_citations(
            payload,
            {
                citation_id: citation_source,
                second_citation_id: second_citation_source,
            },
            [PAPER["id"], second_paper["id"]],
        )
        result = verified_synthesis(materialized, [dict(PAPER), second_paper])

        self.assertEqual(result["next_steps"][0]["evidence_status"], "evidence_gap")
        self.assertEqual(result["next_steps"][0]["citations"], [])
        self.assertEqual(result["insights"][0]["claim"], PAPER["abstract"])
        self.assertEqual(len(result["insights"]), 2)
        self.assertEqual(len(result["summary_citations"]), 2)
        self.assertEqual(len(result["business_recommendations"]), 1)

        invalid_gap_response = dict(
            local_response,
            action="Apply the treatment at 3.0 mg/L despite the evidence gap.",
        )
        with self.assertRaises(HTTPException) as error:
            _materialize_ollama_citations(
                {"choices": [{"message": {"content": json.dumps(invalid_gap_response)}}]},
                {
                    citation_id: citation_source,
                    second_citation_id: second_citation_source,
                },
                [PAPER["id"], second_paper["id"]],
            )
        self.assertIn("unsupported number", error.exception.detail)

        with self.assertRaises(HTTPException) as error:
            _materialize_ollama_citations(
                {"choices": [{
                    "message": {
                        "content": json.dumps(dict(
                            local_response,
                            summary="The study evaluated the media and described its references.",
                        ))
                    }
                }]},
                {
                    citation_id: citation_source,
                    second_citation_id: second_citation_source,
                },
                [PAPER["id"], second_paper["id"]],
            )
        self.assertIn("paper-focused", error.exception.detail)

        with self.assertRaises(HTTPException) as error:
            _materialize_ollama_citations(
                {"choices": [{
                    "message": {
                        "content": json.dumps(dict(
                            local_response,
                            summary="The first study reports shoot growth under the tested medium.",
                        ))
                    }
                }]},
                {
                    citation_id: citation_source,
                    second_citation_id: second_citation_source,
                },
                [PAPER["id"], second_paper["id"]],
            )
        self.assertIn("paper-focused", error.exception.detail)

        with self.assertRaises(HTTPException) as error:
            _materialize_ollama_citations(
                {"choices": [{
                    "message": {
                        "content": json.dumps(dict(
                            local_response,
                            summary_citations=[
                                {"citation_id": citation_id},
                                {"citation_id": citation_id},
                            ],
                        ))
                    }
                }]},
                {
                    citation_id: citation_source,
                    second_citation_id: second_citation_source,
                },
                [PAPER["id"], second_paper["id"]],
            )
        self.assertIn("omitted one or more retrieved paper citations", error.exception.detail)

        with self.assertRaises(HTTPException) as error:
            _materialize_ollama_citations(
                {"choices": [{
                    "message": {
                        "content": json.dumps(dict(
                            local_response,
                            summary="The retrieved studies support careful local validation",
                        ))
                    }
                }]},
                {
                    citation_id: citation_source,
                    second_citation_id: second_citation_source,
                },
                [PAPER["id"], second_paper["id"]],
            )
        self.assertIn("incomplete summary", error.exception.detail)

        with self.assertRaises(HTTPException) as error:
            _materialize_ollama_citations(
                {"choices": [{
                    "message": {
                        "content": json.dumps(dict(local_response, action="generate_summary"))
                    }
                }]},
                {
                    citation_id: citation_source,
                    second_citation_id: second_citation_source,
                },
                [PAPER["id"], second_paper["id"]],
            )
        self.assertIn("non-actionable", error.exception.detail)

    def test_complete_local_synthesis_is_stage_structured_and_uses_requested_stage(self):
        from rag_synthesis import _materialize_ollama_citations

        citation_id = "paper-1-passage-1"
        second_citation_id = "paper-2-passage-1"
        citation_sources = {
            citation_id: {"paper_id": PAPER["id"], "section": "Abstract", "quote": PAPER["abstract"]},
            second_citation_id: {
                "paper_id": "10.5678/banana-rooting",
                "section": "Abstract",
                "quote": "Musa acuminata shoots formed roots in the reported rooting treatment.",
            },
        }
        response = {
            "summary": "The studies describe different stages, so no single optimum is established.",
            "summary_citations": [
                {"citation_id": citation_id},
                {"citation_id": second_citation_id},
            ],
            "stage_guidance": {
                "initiation": "Use the reported explant and medium only as a starting point.",
                "multiplication": "Compare the cited shoot-growth conditions before adoption.",
                "rooting": "Not established by retrieved evidence.",
                "acclimatization": "Not established by retrieved evidence.",
                "overall": "The studies describe different stages, so no single optimum is established.",
            },
            "stage": "INITIATION",
            "evidence_status": "evidence_gap",
            "action": "Run a stage-by-stage pilot and record growth, rooting, and survival.",
            "action_citations": [],
        }
        payload = {"choices": [{"message": {"content": json.dumps(response)}}]}

        result = _materialize_ollama_citations(
            payload,
            citation_sources,
            [PAPER["id"], "10.5678/banana-rooting"],
            "COMPLETE",
        )
        materialized = json.loads(result["choices"][0]["message"]["content"])
        self.assertEqual(materialized["next_steps"][0]["stage"], "COMPLETE")
        self.assertIn("Initiation: Use the reported explant", materialized["summary"])
        self.assertIn("Rooting: Not established by retrieved evidence.", materialized["summary"])
        self.assertTrue(all(insight["stage"] == "COMPLETE" for insight in materialized["insights"]))

        invalid_response = dict(response, stage_guidance=None)
        with self.assertRaises(HTTPException) as error:
            _materialize_ollama_citations(
                {"choices": [{"message": {"content": json.dumps(invalid_response)}}]},
                citation_sources,
                [PAPER["id"], "10.5678/banana-rooting"],
                "COMPLETE",
            )
        self.assertIn("required stage guidance", error.exception.detail)

    def test_local_model_gets_one_evidence_correction_retry(self):
        from rag_synthesis import _generate_synthesis_with_provider

        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_value, traceback):
                return None

        provider_response = Mock()
        provider_response.raise_for_status = Mock()
        provider_response.json.return_value = {
            "message": {"content": '{"summary":"first response"}'},
            "done_reason": "stop",
        }
        client = FakeClient()
        client.post = AsyncMock(return_value=provider_response)
        ollama = {
            "api_key": None,
            "model": "qwen2.5vl:3b",
            "base_url": "http://127.0.0.1:11434",
            "provider": "ollama",
        }
        with patch("rag_synthesis.httpx.AsyncClient", return_value=client) as async_client, patch(
            "rag_synthesis._materialize_ollama_citations",
            side_effect=lambda payload, _sources, _paper_ids, _stage: payload,
        ), patch(
            "rag_synthesis.verified_synthesis",
            side_effect=[
                HTTPException(
                    status_code=502,
                    detail="The AI provider included unsupported number(s) 500 in a MULTIPLICATION insight.",
                ),
                {"summary": "Corrected and verified."},
            ],
        ):
            result = asyncio.run(
                _generate_synthesis_with_provider(
                    main.ResearchAssistantRequest(
                        species="Musa acuminata",
                        objective="Compare evidence for stage-specific culture guidance.",
                    ),
                    [dict(PAPER)],
                    ollama,
                )
            )

        self.assertEqual(result["summary"], "Corrected and verified.")
        self.assertEqual(client.post.await_count, 2)
        self.assertEqual(async_client.call_count, 2)
        self.assertTrue(
            all(call.kwargs["timeout"].read == 300 for call in async_client.call_args_list)
        )
        first_request = client.post.await_args_list[0].kwargs["json"]
        self.assertEqual(first_request["options"]["num_predict"], 1000)
        self.assertEqual(
            client.post.await_args_list[0].args[0],
            "http://127.0.0.1:11434/api/chat",
        )
        self.assertGreater(first_request["options"]["num_ctx"], 4096)
        self.assertEqual(first_request["format"]["type"], "object")
        self.assertIn("stage_guidance", first_request["format"]["required"])
        first_messages = first_request["messages"]
        system_prompt = first_messages[0]["content"]
        serialized_context = first_messages[1]["content"]
        user_context = json.loads(serialized_context)
        self.assertNotIn("one short evidence-grounded sentence", serialized_context)
        self.assertNotIn("required_output", user_context)
        self.assertNotIn("references", user_context)
        self.assertNotIn("year", user_context["retrieved_evidence"][0])
        self.assertIn(
            "one practical next action",
            (system_prompt + serialized_context).casefold(),
        )
        self.assertIn("do not narrate the task", system_prompt.casefold())
        self.assertIn("do not mention publication years or rank labels", system_prompt.casefold())
        self.assertIn("citation_id values copied from retrieved_evidence", system_prompt.casefold())
        self.assertIn("at least two distinct paper ids", system_prompt.casefold())
        self.assertIn("stage_guidance", system_prompt.casefold())
        self.assertIn("1600 characters", system_prompt.casefold())
        self.assertIn("Compare evidence for stage-specific culture guidance", serialized_context)
        retry_messages = client.post.await_args_list[1].kwargs["json"]["messages"]
        self.assertIn('{"summary":"first response"}', retry_messages[-2]["content"])
        self.assertIn("unsupported number(s) 500", retry_messages[-1]["content"])
        self.assertIn("evidence gap", retry_messages[-1]["content"])

    def test_local_model_retries_summary_with_all_relevant_context(self):
        from rag_synthesis import _generate_synthesis_with_provider

        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_value, traceback):
                return None

        paper = dict(
            PAPER,
            evidence_passages=[{"section": "Abstract", "quote": PAPER["abstract"]}],
            full_text_evidence=[{
                "section": "METHODS",
                "quote": "The shoots were assessed after 30 days in culture.",
            }],
            structured_extraction={
                "culture_medium": {"basal_medium": "MS"},
                "plant_growth_regulators": [{
                    "name": "BAP",
                    "concentration": "1.0",
                    "unit": "mg/L",
                    "source_passage": PAPER["abstract"],
                }],
                "methodology_availability": "Full text examined",
            },
        )
        invalid_response = {
            "summary": "BAP at 1.0 mg/L produced shoots after 30 days.",
            "summary_citations": [{"citation_id": "paper-1-passage-1"}],
            "stage": "MULTIPLICATION",
            "evidence_status": "direct_species",
            "action": "Compare the reported medium in a controlled local trial.",
            "action_citations": [{"citation_id": "paper-1-passage-1"}],
        }
        corrected_response = {
            "summary": "Musa shoots multiplied on MS with BAP at 1.0 mg/L and were assessed after 30 days.",
            "summary_citations": [
                {"citation_id": "paper-1-passage-1"},
                {"citation_id": "paper-1-passage-2"},
            ],
            "stage": "MULTIPLICATION",
            "evidence_status": "direct_species",
            "action": "Compare the reported medium in a controlled local trial.",
            "action_citations": [{"citation_id": "paper-1-passage-1"}],
        }

        def response_for(content):
            provider_response = Mock()
            provider_response.raise_for_status = Mock()
            provider_response.json.return_value = {
                "message": {"content": json.dumps(content)},
                "done_reason": "stop",
            }
            return provider_response

        client = FakeClient()
        client.post = AsyncMock(side_effect=[
            response_for(invalid_response),
            response_for(corrected_response),
        ])
        ollama = {
            "api_key": None,
            "model": "qwen2.5vl:3b",
            "base_url": "http://127.0.0.1:11434",
            "provider": "ollama",
        }

        with patch("rag_synthesis.httpx.AsyncClient", return_value=client):
            result = asyncio.run(
                _generate_synthesis_with_provider(
                    main.ResearchAssistantRequest(
                        species="Musa acuminata",
                        stage="MULTIPLICATION",
                    ),
                    [paper],
                    ollama,
                )
            )

        self.assertEqual(client.post.await_count, 2)
        self.assertEqual(result["summary"], corrected_response["summary"])
        self.assertNotIn("_summary_fallback", result)
        first_request = client.post.await_args_list[0].kwargs["json"]
        retrieved = json.loads(first_request["messages"][1]["content"])["retrieved_evidence"][0]
        self.assertEqual(retrieved["abstract_excerpts"][0]["quote"], PAPER["abstract"])
        self.assertEqual(
            retrieved["full_text_excerpts"][0]["quote"],
            "The shoots were assessed after 30 days in culture.",
        )
        self.assertEqual(
            retrieved["structured_extraction"]["plant_growth_regulators"][0]["concentration"],
            "1.0",
        )

    def test_local_model_retries_evidence_gap_number(self):
        from rag_synthesis import _generate_synthesis_with_provider

        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_value, traceback):
                return None

        provider_response = Mock()
        provider_response.raise_for_status = Mock()
        provider_response.json.return_value = {
            "message": {"content": '{"summary":"corrected response"}'},
            "done_reason": "stop",
        }
        client = FakeClient()
        client.post = AsyncMock(return_value=provider_response)
        ollama = {
            "api_key": None,
            "model": "qwen2.5vl:3b",
            "base_url": "http://127.0.0.1:11434",
            "provider": "ollama",
        }
        with patch("rag_synthesis.httpx.AsyncClient", return_value=client), patch(
            "rag_synthesis._materialize_ollama_citations",
            side_effect=[
                HTTPException(
                    status_code=502,
                    detail="The Ollama model included an unsupported number in an evidence-gap action.",
                ),
                provider_response.json.return_value,
            ],
        ), patch(
            "rag_synthesis.verified_synthesis",
            return_value={"summary": "Corrected and verified."},
        ):
            result = asyncio.run(
                _generate_synthesis_with_provider(
                    main.ResearchAssistantRequest(species="Musa acuminata"),
                    [dict(PAPER)],
                    ollama,
                )
            )

        self.assertEqual(result["summary"], "Corrected and verified.")
        self.assertEqual(client.post.await_count, 2)
        retry_messages = client.post.await_args_list[1].kwargs["json"]["messages"]
        self.assertIn("remove every digit and numeric quantity", retry_messages[-1]["content"])

    def test_mistral_402_falls_back_to_open_weight_huggingface_model(self):
        from rag_synthesis import generate_assistant_synthesis

        mistral = {
            "api_key": "test-key",
            "model": "mistral-small-latest",
            "base_url": "https://api.mistral.ai/v1",
            "provider": "mistral",
        }
        huggingface = {
            "api_key": "hf-test-token",
            "model": "Qwen/Qwen3-14B:deepinfra",
            "base_url": "https://router.huggingface.co/v1",
            "provider": "huggingface",
        }
        fallback_result = {"summary": "Verified Hugging Face synthesis."}
        with patch("rag_synthesis.assistant_provider_config", return_value=mistral), patch(
            "rag_synthesis._huggingface_provider_configs",
            return_value=[huggingface],
        ), patch(
            "rag_synthesis._generate_synthesis_with_provider",
            new=AsyncMock(side_effect=[
                HTTPException(
                    status_code=503,
                    detail="The configured AI provider returned HTTP 402 (subscription required).",
                ),
                fallback_result,
            ]),
        ) as generate:
            result = asyncio.run(
                generate_assistant_synthesis(
                    main.ResearchAssistantRequest(species="Musa acuminata"),
                    [dict(PAPER)],
                )
            )

        fallback_provider = generate.await_args_list[1].args[2]
        self.assertEqual(fallback_provider["provider"], "huggingface")
        self.assertEqual(fallback_provider["model"], "Qwen/Qwen3-14B:deepinfra")
        self.assertEqual(result["_provider"], "huggingface")
        self.assertEqual(result["_model"], "Qwen/Qwen3-14B:deepinfra")
        self.assertEqual(result["_provider_fallback"], "mistral")
        self.assertIn("HTTP 402", result["_fallback_reason"])

    def test_cloudflare_follows_local_ollama_fallback(self):
        from rag_synthesis import generate_assistant_synthesis

        mistral = {
            "api_key": "test-key",
            "model": "mistral-small-latest",
            "base_url": "https://api.mistral.ai/v1",
            "provider": "mistral",
        }
        cloudflare = {
            "api_key": "cf-test-token",
            "model": "@cf/qwen/qwen3.8-27b",
            "base_url": "https://api.cloudflare.com/client/v4/accounts/account-123/ai/v1",
            "provider": "cloudflare",
        }
        huggingface = {
            "api_key": "hf-test-token",
            "model": "Qwen/Qwen3-14B:deepinfra",
            "base_url": "https://router.huggingface.co/v1",
            "provider": "huggingface",
        }
        ollama = {
            "api_key": None,
            "model": "qwen2.5vl:3b",
            "base_url": "http://127.0.0.1:11434",
            "provider": "ollama",
        }
        with patch("rag_synthesis.assistant_provider_config", return_value=mistral), patch(
            "rag_synthesis._cloudflare_provider_config",
            return_value=cloudflare,
        ), patch(
            "rag_synthesis._ollama_provider_config",
            return_value=ollama,
        ), patch(
            "rag_synthesis._ollama_fallback_enabled",
            return_value=True,
        ), patch(
            "rag_synthesis._huggingface_provider_configs",
            return_value=[huggingface],
        ), patch(
            "rag_synthesis._generate_synthesis_with_provider",
            new=AsyncMock(side_effect=[
                HTTPException(status_code=503, detail="Mistral returned HTTP 402."),
                HTTPException(status_code=503, detail="Ollama returned HTTP 402."),
                {"summary": "Verified free-tier synthesis."},
            ]),
        ) as generate:
            result = asyncio.run(
                generate_assistant_synthesis(
                    main.ResearchAssistantRequest(species="Musa acuminata"),
                    [dict(PAPER)],
                )
            )

        self.assertEqual(generate.await_count, 3)
        self.assertEqual(generate.await_args_list[1].args[2], ollama)
        self.assertEqual(generate.await_args_list[2].args[2], cloudflare)
        self.assertEqual(result["_provider"], "cloudflare")
        self.assertEqual(result["_model"], "@cf/qwen/qwen3.8-27b")
        self.assertEqual(result["_provider_fallback"], "mistral")

    def test_huggingface_credit_error_is_shown_without_leaking_token(self):
        import httpx
        from rag_synthesis import _generate_synthesis_with_provider

        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_value, traceback):
                return None

        api_key = "private-hf-token"
        request = httpx.Request("POST", "https://router.huggingface.co/v1/chat/completions")
        response = httpx.Response(
            402,
            request=request,
            json={"error": f"Purchase pre-paid credits. Echoed key: {api_key}"},
        )
        client = FakeClient()
        client.post = AsyncMock(return_value=response)
        provider = {
            "api_key": api_key,
            "model": "Qwen/Qwen3-14B:deepinfra",
            "base_url": "https://router.huggingface.co/v1",
            "provider": "huggingface",
        }

        with patch("rag_synthesis.httpx.AsyncClient", return_value=client):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(
                    _generate_synthesis_with_provider(
                        main.ResearchAssistantRequest(species="Musa acuminata"),
                        [dict(PAPER)],
                        provider,
                    )
                )

        self.assertIn("Purchase pre-paid credits", error.exception.detail)
        self.assertNotIn(api_key, error.exception.detail)

    def test_huggingface_402_continues_through_all_configured_models(self):
        from rag_synthesis import generate_assistant_synthesis

        mistral = {
            "api_key": "test-key",
            "model": "mistral-small-latest",
            "base_url": "https://api.mistral.ai/v1",
            "provider": "mistral",
        }
        huggingface_models = [
            {
                "api_key": "hf-test-token",
                "model": "Qwen/Qwen4-35B-A3B:deepinfra",
                "base_url": "https://router.huggingface.co/v1",
                "provider": "huggingface",
            },
            {
                "api_key": "hf-test-token",
                "model": "deepseek-ai/DeepSeek-V4.1-Flash-1214:deepinfra",
                "base_url": "https://router.huggingface.co/v1",
                "provider": "huggingface",
            },
            {
                "api_key": "hf-test-token",
                "model": "mistralai/NemoChonk-Nano-95B-A7B-Preview:mistral",
                "base_url": "https://router.huggingface.co/v1",
                "provider": "huggingface",
            },
        ]
        with patch("rag_synthesis.assistant_provider_config", return_value=mistral), patch(
            "rag_synthesis._huggingface_provider_configs",
            return_value=huggingface_models,
        ), patch(
            "rag_synthesis._generate_synthesis_with_provider",
            new=AsyncMock(side_effect=[
                HTTPException(status_code=503, detail="Mistral returned HTTP 402."),
                HTTPException(
                    status_code=503,
                    detail="Hugging Face returned HTTP 402 (Purchase pre-paid credits).",
                ),
                HTTPException(
                    status_code=503,
                    detail="Hugging Face returned HTTP 402 (Purchase pre-paid credits).",
                ),
                HTTPException(
                    status_code=503,
                    detail="Hugging Face returned HTTP 402 (Purchase pre-paid credits).",
                ),
            ]),
        ) as generate:
            with self.assertRaises(HTTPException) as error:
                asyncio.run(
                    generate_assistant_synthesis(
                        main.ResearchAssistantRequest(species="Musa acuminata"),
                        [dict(PAPER)],
                    )
                )

        self.assertEqual(generate.await_count, 4)
        self.assertEqual(
            [call.args[2]["model"] for call in generate.await_args_list[1:]],
            [model["model"] for model in huggingface_models],
        )
        self.assertIn("Purchase pre-paid credits", error.exception.detail)

    def test_huggingface_primary_provider_tries_remaining_configured_models(self):
        from rag_synthesis import generate_assistant_synthesis

        models = [
            {
                "api_key": "hf-test-token",
                "model": model,
                "base_url": "https://router.huggingface.co/v1",
                "provider": "huggingface",
            }
            for model in (
                "Qwen/Qwen4-35B-A3B:deepinfra",
                "deepseek-ai/DeepSeek-V4.1-Flash-1214:deepinfra",
                "mistralai/NemoChonk-Nano-95B-A7B-Preview:mistral",
            )
        ]
        with patch("rag_synthesis.assistant_provider_config", return_value=models[0]), patch(
            "rag_synthesis._huggingface_provider_configs",
            return_value=models,
        ), patch(
            "rag_synthesis._generate_synthesis_with_provider",
            new=AsyncMock(side_effect=[
                HTTPException(status_code=503, detail="HTTP 402: credits required."),
                HTTPException(status_code=503, detail="HTTP 402: credits required."),
                {"summary": "Verified alternative model synthesis."},
            ]),
        ) as generate:
            result = asyncio.run(
                generate_assistant_synthesis(
                    main.ResearchAssistantRequest(species="Musa acuminata"),
                    [dict(PAPER)],
                )
            )

        self.assertEqual(generate.await_count, 3)
        self.assertEqual(result["_model"], models[2]["model"])
        self.assertEqual(result["_provider_fallback"], "huggingface")

    def test_huggingface_fallback_tries_the_next_model_when_first_is_unavailable(self):
        from rag_synthesis import generate_assistant_synthesis

        mistral = {
            "api_key": "test-key",
            "model": "mistral-small-latest",
            "base_url": "https://api.mistral.ai/v1",
            "provider": "mistral",
        }
        huggingface_models = [
            {
                "api_key": "hf-test-token",
                "model": "Qwen/Qwen3-14B:deepinfra",
                "base_url": "https://router.huggingface.co/v1",
                "provider": "huggingface",
            },
            {
                "api_key": "hf-test-token",
                "model": "Qwen/Qwen3-30B-A3B:deepinfra",
                "base_url": "https://router.huggingface.co/v1",
                "provider": "huggingface",
            },
        ]
        with patch("rag_synthesis.assistant_provider_config", return_value=mistral), patch(
            "rag_synthesis._huggingface_provider_configs",
            return_value=huggingface_models,
        ), patch(
            "rag_synthesis._generate_synthesis_with_provider",
            new=AsyncMock(side_effect=[
                HTTPException(status_code=503, detail="Mistral returned HTTP 402."),
                HTTPException(status_code=503, detail="Hugging Face returned HTTP 404."),
                {"summary": "Verified alternate Hugging Face synthesis."},
            ]),
        ) as generate:
            result = asyncio.run(
                generate_assistant_synthesis(
                    main.ResearchAssistantRequest(species="Musa acuminata"),
                    [dict(PAPER)],
                )
            )

        self.assertEqual(generate.await_count, 3)
        self.assertEqual(generate.await_args_list[1].args[2], huggingface_models[0])
        self.assertEqual(generate.await_args_list[2].args[2], huggingface_models[1])
        self.assertEqual(result["_model"], "Qwen/Qwen3-30B-A3B:deepinfra")

    def test_huggingface_fallback_is_used_when_mistral_key_is_missing(self):
        from rag_synthesis import generate_assistant_synthesis

        mistral = {
            "api_key": None,
            "model": "mistral-small-latest",
            "base_url": "https://api.mistral.ai/v1",
            "provider": "mistral",
        }
        huggingface = {
            "api_key": "hf-test-token",
            "model": "Qwen/Qwen3-14B:deepinfra",
            "base_url": "https://router.huggingface.co/v1",
            "provider": "huggingface",
        }
        with patch("rag_synthesis.assistant_provider_config", return_value=mistral), patch(
            "rag_synthesis._huggingface_provider_configs",
            return_value=[huggingface],
        ), patch(
            "rag_synthesis._generate_synthesis_with_provider",
            new=AsyncMock(return_value={"summary": "Verified Hugging Face synthesis."}),
        ) as generate:
            result = asyncio.run(
                generate_assistant_synthesis(
                    main.ResearchAssistantRequest(species="Musa acuminata"),
                    [dict(PAPER)],
                )
            )

        generate.assert_awaited_once()
        self.assertEqual(generate.await_args.args[2], huggingface)
        self.assertEqual(result["_provider"], "huggingface")
        self.assertEqual(result["_provider_fallback"], "mistral")
        self.assertIn("API key is not configured", result["_fallback_reason"])

    def test_mistral_failure_without_huggingface_token_explains_required_setup(self):
        from rag_synthesis import generate_assistant_synthesis

        mistral = {
            "api_key": "test-key",
            "model": "mistral-small-latest",
            "base_url": "https://api.mistral.ai/v1",
            "provider": "mistral",
        }
        fallback_without_token = {
            "api_key": None,
            "model": "Qwen/Qwen3-14B:deepinfra",
            "base_url": "https://router.huggingface.co/v1",
            "provider": "huggingface",
        }
        with patch("rag_synthesis.assistant_provider_config", return_value=mistral), patch(
            "rag_synthesis._huggingface_provider_configs",
            return_value=[fallback_without_token],
        ), patch(
            "rag_synthesis._generate_synthesis_with_provider",
            new=AsyncMock(side_effect=HTTPException(
                status_code=503,
                detail="Mistral returned HTTP 402.",
            )),
        ) as generate:
            with self.assertRaises(HTTPException) as error:
                asyncio.run(
                    generate_assistant_synthesis(
                        main.ResearchAssistantRequest(species="Musa acuminata"),
                        [dict(PAPER)],
                    )
                )

        self.assertIn("HF_TOKEN", error.exception.detail)
        generate.assert_awaited_once()

    def test_invalid_provider_credentials_do_not_trigger_fallback(self):
        from rag_synthesis import generate_assistant_synthesis

        provider = {
            "api_key": "test-key",
            "model": "Qwen/Qwen3-14B:deepinfra",
            "base_url": "https://router.huggingface.co/v1",
            "provider": "huggingface",
        }
        with patch("rag_synthesis.assistant_provider_config", return_value=provider), patch(
            "rag_synthesis._generate_synthesis_with_provider",
            new=AsyncMock(side_effect=HTTPException(
                status_code=503,
                detail="The configured AI provider returned HTTP 401.",
            )),
        ) as generate:
            with self.assertRaises(HTTPException) as error:
                asyncio.run(
                    generate_assistant_synthesis(
                        main.ResearchAssistantRequest(species="Musa acuminata"),
                        [dict(PAPER)],
                    )
                )

        self.assertIn("HTTP 401", error.exception.detail)
        generate.assert_awaited_once()

    def test_mistral_error_and_huggingface_fallback_error_are_both_reported(self):
        from rag_synthesis import generate_assistant_synthesis

        provider = {
            "api_key": "test-key",
            "model": "mistral-small-latest",
            "base_url": "https://api.mistral.ai/v1",
            "provider": "mistral",
        }
        huggingface = {
            "api_key": "hf-test-token",
            "model": "Qwen/Qwen3-14B:deepinfra",
            "base_url": "https://router.huggingface.co/v1",
            "provider": "huggingface",
        }
        with patch("rag_synthesis.assistant_provider_config", return_value=provider), patch(
            "rag_synthesis._huggingface_provider_configs",
            return_value=[huggingface],
        ), patch(
            "rag_synthesis._generate_synthesis_with_provider",
            new=AsyncMock(side_effect=[
                HTTPException(status_code=503, detail="Provider returned HTTP 402."),
                HTTPException(status_code=503, detail="Could not connect to Hugging Face."),
            ]),
        ):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(
                    generate_assistant_synthesis(
                        main.ResearchAssistantRequest(species="Musa acuminata"),
                        [dict(PAPER)],
                    )
                )

        self.assertIn("HTTP 402", error.exception.detail)
        self.assertIn("Could not connect to Hugging Face", error.exception.detail)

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
                "EASYCULTURES_LLM_PROVIDER": "mistral",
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


class CloudCitationAndFallbackTests(unittest.TestCase):
    def test_cloud_citation_ids_materialize_to_verified_quotes(self):
        from rag_synthesis import _materialize_cloud_citation_ids, verified_synthesis

        paper = dict(PAPER, id="10.1234/banana", abstract="Musa acuminata shoots multiplied on MS medium with BAP at 1.0 mg/L.")
        sources = {
            "P1-A1": {
                "paper_id": "10.1234/banana",
                "section": "Abstract",
                "quote": paper["abstract"],
            }
        }
        payload = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "summary": "The study reports BAP at 1.0 mg/L on MS medium for shoot multiplication.",
                        "summary_citations": [{"citation_id": "P1-A1"}],
                        "insights": [{
                            "stage": "MULTIPLICATION",
                            "category": "reported_finding",
                            "claim": "Musa acuminata shoots multiplied with BAP at 1.0 mg/L.",
                            "citations": [{"citation_id": "P1-A1"}],
                        }],
                        "business_recommendations": [_business_recommendation({"citation_id": "P1-A1"})],
                    })
                }
            }]
        }
        materialized = _materialize_cloud_citation_ids(payload, sources)
        result = verified_synthesis(materialized, [paper])
        self.assertEqual(result["summary_citations"][0]["quote"], paper["abstract"])
        self.assertEqual(result["insights"][0]["citations"][0]["paper_id"], "10.1234/banana")

    def test_cloudflare_non_reasoning_model_omits_reasoning_effort_and_uses_fallbacks(self):
        from rag_synthesis import _cloudflare_provider_configs, _is_cloudflare_reasoning_model

        self.assertFalse(_is_cloudflare_reasoning_model("@cf/mistralai/mistral-small-3.1-24b-instruct"))
        self.assertTrue(_is_cloudflare_reasoning_model("@cf/qwen/qwen3.8-27b"))
        with patch.dict(os.environ, {
            "CLOUDFLARE_ACCOUNT_ID": "acc-1",
            "CLOUDFLARE_API_TOKEN": "tok-1",
            "CLOUDFLARE_MODEL": "@cf/mistralai/mistral-small-3.1-24b-instruct",
            "CLOUDFLARE_FALLBACK_MODELS": "@cf/meta/llama-3.3-70b-instruct-fp8-fast,@cf/meta/llama-4-scout-17b-16e-instruct",
        }):
            configs = _cloudflare_provider_configs()
        self.assertEqual(
            [c["model"] for c in configs],
            [
                "@cf/mistralai/mistral-small-3.1-24b-instruct",
                "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
                "@cf/meta/llama-4-scout-17b-16e-instruct",
            ],
        )
