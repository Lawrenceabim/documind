"""Upload, indexing and search, as the restricted database role, over HTTP."""

import json
import uuid
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.db import connection

from apps.knowledge.keywords import CONFIGS, search_config_for
from apps.knowledge.models import Chunk, Document, DocumentVersion, KnowledgeBase
from apps.knowledge.services import INDEX_VERSION, index_document_version
from apps.tenancy.context import tenant_context
from apps.tenancy.models import Role

from .conftest import REFUNDS, Tenant, add_member, client_for, files, search, url
from .test_parsing import make_pdf

pytestmark = pytest.mark.django_db


def test_upload_index_search_and_delete(
    acme: Tenant,
    app_role: None,
    upload: Any,
    storage: Path,
    django_capture_on_commit_callbacks: Any,
) -> None:
    response = upload(acme)
    assert response.status_code == 201
    assert response.json()["status"] == "pending"

    detail = url(acme, "document-detail", response.json()["id"])
    document = acme.client.get(detail).json()
    assert (document["status"], document["chunk_count"]) == ("ready", 1)
    assert document["size_bytes"] == len(REFUNDS)
    [hit] = search(acme, "What is the refund policy for damages?")
    assert (hit["document_name"], hit["text"]) == ("policy.txt", REFUNDS)

    [stored] = files(storage)
    assert str(acme.organisation.id) in str(stored) and "policy" not in str(stored)
    with django_capture_on_commit_callbacks(execute=True):
        assert acme.client.delete(detail).status_code == 204
    assert search(acme, "refund") == []
    assert files(storage) == []


def test_best_match_comes_first_and_limit_applies(
    acme: Tenant, app_role: None, upload: Any
) -> None:
    upload(acme, "Goods goods goods goods. We sell many goods.", "noise.txt")
    upload(acme, REFUNDS, "refunds.txt")
    upload(acme, "Our office is closed on Sundays.", "hours.txt")

    for mode in ("hybrid", "keyword", "semantic"):
        hits = search(acme, "refund for damaged goods", mode=mode)
        assert [hit["document_name"] for hit in hits] == ["refunds.txt", "noise.txt"], mode
    assert len(search(acme, "refund for damaged goods", limit=1)) == 1


@pytest.mark.parametrize(
    "q", ["the", "zebra", "'; DROP TABLE x; --", "a & | ! ( :*", "https://x/?a=1&b=2"]
)
def test_odd_or_unmatched_queries_return_nothing(
    acme: Tenant, app_role: None, upload: Any, q: str
) -> None:
    upload(acme)
    assert search(acme, q) == []


@pytest.mark.parametrize(
    "params", [{}, {"q": " "}, {"q": "x", "limit": 0}, {"q": "x" * 1001}, {"q": "x", "mode": "?"}]
)
def test_invalid_searches_are_refused(acme: Tenant, app_role: None, params: dict[str, Any]) -> None:
    assert acme.client.get(url(acme, "search"), params).status_code == 400


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("a.html", "x"),
        ("a.pdf", "not a PDF"),
        ("a.docx", "not Word"),
        ("a.txt", ""),
        ("a.txt", "x" * 11),
    ],
)
def test_invalid_uploads_are_refused(
    acme: Tenant,
    app_role: None,
    upload: Any,
    storage: Path,
    settings: Any,
    name: str,
    content: str,
) -> None:
    settings.MAX_UPLOAD_BYTES = 10
    response = upload(acme, content, name)
    assert response.status_code == 400
    assert "file" in response.json()
    assert files(storage) == []


def test_unreadable_file_is_marked_failed_with_a_reason(
    acme: Tenant, app_role: None, upload: Any
) -> None:
    document_id = upload(acme, b"\x00\x01\x02", "image.txt").json()["id"]
    document = acme.client.get(url(acme, "document-detail", document_id)).json()
    assert document["status"] == "failed"
    assert document["error"] == "This does not look like a text file."


def test_indexing_twice_does_not_duplicate_chunks(
    acme: Tenant, app_role: None, upload: Any
) -> None:
    upload(acme, "refund " * 1000)
    before = len(search(acme, "refund", limit=50))
    with tenant_context(acme.organisation.id):
        version_id = DocumentVersion.objects.get().id
    index_document_version(acme.organisation.id, version_id)
    assert before > 1
    assert len(search(acme, "refund", limit=50)) == before


def test_indexing_a_deleted_document_does_nothing(acme: Tenant, app_role: None) -> None:
    index_document_version(acme.organisation.id, uuid.uuid4())


@pytest.mark.parametrize(
    "target",
    [
        "apps.knowledge.tasks.index_document_version",
        "apps.knowledge.tasks.index_document_task.delay",
    ],
)
def test_failures_never_leave_a_document_pending(
    acme: Tenant, app_role: None, upload: Any, target: str
) -> None:
    with mock.patch(target, side_effect=OSError("disk or broker is gone")):
        document_id = upload(acme).json()["id"]
    document = acme.client.get(url(acme, "document-detail", document_id)).json()
    assert document["status"] == "failed"
    assert "gone" not in document["error"]


def test_viewers_can_search_but_not_upload_or_delete(
    acme: Tenant, upload: Any, request: pytest.FixtureRequest
) -> None:
    viewer = add_member(acme.organisation, "viewer@acme.example", Role.VIEWER)
    request.getfixturevalue("app_role")
    document_id = upload(acme).json()["id"]
    client = client_for(viewer)

    assert client.get(url(acme, "search"), {"q": "refund"}).json()["results"]
    assert client.get(url(acme, "document-list")).status_code == 200
    file = SimpleUploadedFile("a.txt", b"x")
    assert client.post(url(acme, "document-list"), {"file": file}).status_code == 403
    assert client.delete(url(acme, "document-detail", document_id)).status_code == 403


DATA = Path(__file__).parent / "data"
HANDBOOK = (DATA / "company-handbook.txt").read_text()


@pytest.mark.parametrize(
    ("q", "heading"),
    [
        ("vacation", "Holiday"),
        ("How much time off do I get?", "Holiday"),
        ("I have the flu", "Sick leave"),
        ("can I do my job from my house", "Remote work"),
        ("my computer was stolen", "Laptops and security"),
        ("resign", "Leaving the company"),
    ],
)
def test_search_finds_the_meaning_without_shared_words(
    acme: Tenant, app_role: None, upload: Any, q: str, heading: str
) -> None:
    upload(acme, HANDBOOK, "handbook.txt")
    for mode in ("semantic", "hybrid"):
        assert search(acme, q, mode=mode)[0]["text"].startswith(heading), mode


@pytest.mark.parametrize(
    ("name", "q", "section", "page"),
    [
        ("travel-policy.pdf", "Which hotel can I afford in Paris?", "Hotels", 2),
        ("travel-policy.pdf", "I got sick on a business trip", "Medical help", 3),
        ("barista-guide.docx", "What does a big cappuccino cost?", "Prices", None),
        ("customer-faq.md", "my parcel arrived broken", "Refunds", None),
    ],
)
def test_every_file_type_is_searchable_and_says_where_it_found_the_answer(
    acme: Tenant,
    app_role: None,
    upload: Any,
    name: str,
    q: str,
    section: str,
    page: int | None,
) -> None:
    for file in ("travel-policy.pdf", "barista-guide.docx", "customer-faq.md"):
        assert upload(acme, (DATA / file).read_bytes(), file).status_code == 201

    best = search(acme, q)[0]
    assert (best["document_name"], best["section_path"][-1]) == (name, section)
    assert (best["page_start"], best["page_end"]) == (page, page)


def test_text_files_have_no_section_or_page(acme: Tenant, app_role: None, upload: Any) -> None:
    upload(acme)
    [hit] = search(acme, "refund")
    assert (hit["section_path"], hit["page_start"], hit["page_end"]) == ([], None, None)


def test_hybrid_search_says_how_each_search_ranked_a_passage(
    acme: Tenant, app_role: None, upload: Any
) -> None:
    upload(acme, HANDBOOK, "handbook.txt")
    by_meaning_only = search(acme, "vacation")[0]
    assert (by_meaning_only["semantic_rank"], by_meaning_only["keyword_rank"]) == (1, None)
    [first, *_] = search(acme, "holiday")
    assert (first["semantic_rank"], first["keyword_rank"]) == (1, 1)
    assert search(acme, "holiday", mode="semantic")[0]["semantic_rank"] is None


RULES = "Article {}\nThe {} must report a serious problem to the authority within {} days."


@pytest.mark.parametrize("q", ["DORA Article 30", "dora article 30"])
def test_a_question_that_names_a_document_searches_it_first(
    acme: Tenant, app_role: None, upload: Any, q: str
) -> None:
    upload(acme, RULES.format(28, "bank", 4), "dora.txt")  # never says "DORA", like the real law
    upload(acme, RULES.format(30, "importer", 9), "products.txt")

    assert search(acme, "article 30")[0]["document_name"] == "products.txt"
    hits = search(acme, q)
    assert hits[0]["document_name"] == "dora.txt"
    assert len(hits) == 2  # the others stay in the list


def test_an_ordinary_word_does_not_name_a_document(
    acme: Tenant, app_role: None, upload: Any
) -> None:
    upload(acme, "The canteen opens at noon.", "holiday.txt")
    upload(acme, HANDBOOK, "handbook.txt")
    assert search(acme, "how much holiday do I get")[0]["document_name"] == "handbook.txt"


def test_topics_are_headings_from_this_knowledge_base(
    acme: Tenant, globex: Tenant, app_role: None, upload: Any
) -> None:
    upload(acme, "no headings here", "plain.txt")
    for file in ("travel-policy.pdf", "customer-faq.md"):
        upload(acme, (DATA / file).read_bytes(), file)
    topics = acme.client.get(url(acme, "topic-list")).json()
    assert {topic["document_name"] for topic in topics} == {"travel-policy.pdf", "customer-faq.md"}
    assert "Trains and flights" in {topic["heading"] for topic in topics}
    # The title of the whole document is no use as a topic.
    assert not any("Sunrise" in topic["heading"] for topic in topics)

    assert globex.client.get(url(globex, "topic-list")).json() == []
    assert globex.client.get(url(acme, "topic-list")).status_code == 404


def test_damaged_pdf_is_marked_failed_with_a_reason(
    acme: Tenant, app_role: None, upload: Any
) -> None:
    document_id = upload(acme, b"%PDF-1.7 and then garbage", "a.pdf").json()["id"]
    document = acme.client.get(url(acme, "document-detail", document_id)).json()
    assert document["status"] == "failed"
    assert document["error"] == "This file is damaged and cannot be read."


HANDBUCH = """Handbuch für Beschäftigte

Urlaub
Alle Vollzeitkräfte erhalten jedes Jahr 28 bezahlte Urlaubstage. Den Antrag schickst du \
mindestens zwei Wochen vorher an deine Führungskraft.

Krankheit
Ruf bei einer Erkrankung vor 9 Uhr an. Ab dem vierten Tag ist ein ärztliches Attest nötig.

Kündigung
Die Kündigungsfristen betragen vier Wochen. Laptop und Schlüssel gibst du am letzten Tag zurück.
"""


@pytest.mark.parametrize(
    ("q", "heading"),
    [
        ("Wie viel Freizeit bekomme ich?", "Urlaub"),  # everyday words
        ("How many days of holiday do I get?", "Urlaub"),  # a question in another language
        ("J'ai la grippe", "Krankheit"),
        ("Ich möchte die Firma verlassen", "Kündigung"),
    ],
)
def test_german_documents_are_found_by_meaning_in_any_language(
    acme: Tenant, app_role: None, upload: Any, q: str, heading: str
) -> None:
    upload(acme, HANDBUCH, "handbuch.txt")
    assert heading in search(acme, q)[0]["text"].split("\n")


def test_keyword_search_uses_the_word_endings_of_each_document(
    acme: Tenant, app_role: None, upload: Any
) -> None:
    upload(acme, HANDBUCH, "handbuch.txt")
    upload(acme, HANDBOOK, "handbook.txt")

    [hit] = search(acme, "Kündigungsfrist", mode="keyword")  # the text has "Kündigungsfristen"
    assert hit["document_name"] == "handbuch.txt"
    english = search(acme, "certificates", mode="keyword")  # the text has "certificate"
    assert [hit["document_name"] for hit in english] == ["handbook.txt"]
    assert search(acme, "der die das", mode="keyword") == []  # filler words


@pytest.mark.parametrize(
    ("text", "config"),
    [
        ("Beschädigte Ware kann innerhalb von 30 Tagen zurückgegeben werden.", "german"),
        ("Les marchandises endommagées peuvent être retournées.", "french"),
        ("Uszkodzony towar można zwrócić w ciągu trzydziestu dni.", "simple"),  # no Polish rules
        ("Reisekosten 2026", "simple"),  # too short to tell
        ("", "simple"),
    ],
)
def test_documents_get_the_rules_of_their_language(text: str, config: str) -> None:
    assert search_config_for(text) == config


def test_postgres_has_every_language_in_the_table() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT cfgname FROM pg_ts_config")
        assert {name for (name,) in cursor.fetchall()} >= set(CONFIGS.values())


def test_keyword_mode_only_matches_words(acme: Tenant, app_role: None, upload: Any) -> None:
    upload(acme, HANDBOOK)
    assert search(acme, "vacation", mode="keyword") == []


def test_keyword_search_values_rare_words(acme: Tenant, app_role: None, upload: Any) -> None:
    for number in range(4):
        text = f"The insurance pays. This insurance is the best insurance, says office {number}."
        upload(acme, text, f"noise-{number}.txt")
    upload(acme, "Duration: one year", "contract.txt")
    hits = search(acme, "insurance duration", mode="keyword")
    assert hits[0]["document_name"] == "contract.txt"


def test_a_line_in_a_form_is_found_by_the_name_in_the_footer(
    acme: Tenant, app_role: None, upload: Any
) -> None:
    footer = "\nHarbeck Insurance, Cologne\nPage {} of 2"
    pages = ("Duration: one year" + footer.format(1), "Dental care: yes" + footer.format(2))
    upload(acme, make_pdf(*pages), "scan-0042.pdf")
    hits = search(acme, "harbeck", mode="keyword")
    assert any("Duration: one year" in hit["text"] for hit in hits)


def test_documents_from_before_semantic_search_are_indexed_again(
    acme: Tenant, globex: Tenant, upload: Any
) -> None:
    current = upload(globex).json()["id"]
    old = upload(acme, HANDBOOK).json()["id"]
    DocumentVersion.objects.filter(document=old).update(index_version=0)
    Chunk.objects.filter(document=old).update(embedding=None)
    kept = set(Chunk.objects.filter(document=current).values_list("id", flat=True))

    assert search(acme, "vacation") == []
    assert search(acme, "holiday")  # still found by keyword in the meantime
    call_command("reindex_documents")

    assert search(acme, "vacation")[0]["text"].startswith("Holiday")
    assert DocumentVersion.objects.get(document=old).index_version == INDEX_VERSION
    assert set(Chunk.objects.filter(document=current).values_list("id", flat=True)) == kept


def test_reindexing_as_the_app_role_is_refused(acme: Tenant, app_role: None) -> None:
    with pytest.raises(CommandError, match="table owner"):
        call_command("reindex_documents")


def test_a_document_deleted_while_it_is_indexed_leaves_nothing_behind(
    acme: Tenant, upload: Any
) -> None:
    from apps.knowledge import services

    document_id = upload(acme).json()["id"]
    version_id = DocumentVersion.objects.get().id

    def delete_then_embed(texts: list[str], titles: list[str]) -> list[list[float]]:
        Document.objects.filter(pk=document_id).delete()
        return [[1.0] * 768 for _ in texts]

    with mock.patch.object(services, "get_embedder") as embedder:
        embedder.return_value.embed_passages = delete_then_embed
        index_document_version(acme.organisation.id, version_id)
    assert not Chunk.objects.exists()


# --- Isolation ----------------------------------------------------------------


def test_documents_and_search_never_cross_organisations(
    acme: Tenant, globex: Tenant, app_role: None, upload: Any
) -> None:
    ours, theirs = upload(acme).json()["id"], upload(globex).json()["id"]

    assert [hit["document_id"] for hit in search(acme, "refund")] == [ours]
    listed = acme.client.get(url(acme, "document-list")).json()
    assert theirs not in json.dumps(listed) and ours in json.dumps(listed)

    for path in (
        url(globex, "document-list"),
        url(globex, "document-detail", theirs),
        url(globex, "search") + "?q=refund",
        # Their ids under our own organisation.
        url(acme, "document-detail", theirs),
        url(acme, "document-list", kb=globex.knowledge_base),
        url(acme, "search", kb=globex.knowledge_base) + "?q=refund",
    ):
        assert acme.client.get(path).status_code == 404, path
    assert acme.client.delete(url(acme, "document-detail", theirs)).status_code == 404
    file = SimpleUploadedFile("a.txt", b"planted")
    for path in (
        url(globex, "document-list"),
        url(acme, "document-list", kb=globex.knowledge_base),
    ):
        assert acme.client.post(path, {"file": file}).status_code == 404
    assert len(search(globex, "refund")) == 1


@pytest.mark.parametrize("mode", ["keyword", "semantic"])
def test_a_search_that_forgets_every_filter_still_does_not_leak(
    acme: Tenant, globex: Tenant, app_role: None, upload: Any, mode: str
) -> None:
    from apps.knowledge import retrieval

    ours = upload(acme).json()["id"]
    upload(globex)
    name = f"_{mode.upper()}_SEARCH"
    buggy = (
        getattr(retrieval, name)
        .replace("c.organisation_id = %(org_id)s", "true")
        .replace("c.knowledge_base_id = %(knowledge_base_id)s", "true")
    )
    assert buggy.count("true") == 2
    with mock.patch.object(retrieval, name, buggy):
        assert [hit["document_id"] for hit in search(acme, "refund", mode=mode)] == [ours]


def test_worker_cannot_index_a_document_under_the_wrong_org(
    acme: Tenant, globex: Tenant, app_role: None, upload: Any
) -> None:
    upload(globex)
    with tenant_context(globex.organisation.id):
        theirs = DocumentVersion.objects.get().id
    index_document_version(acme.organisation.id, theirs)
    with tenant_context(acme.organisation.id):
        assert not Document.objects.exists() and not Chunk.objects.exists()


def test_search_stays_inside_one_knowledge_base(
    acme: Tenant, upload: Any, request: pytest.FixtureRequest
) -> None:
    other = KnowledgeBase.objects.create(organisation=acme.organisation, name="Other")
    request.getfixturevalue("app_role")
    upload(acme)
    response = acme.client.get(url(acme, "search", kb=other), {"q": "refund"})
    assert response.json() == {"results": []}
