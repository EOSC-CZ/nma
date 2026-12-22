"""The DOI, which NMA keeps in metadata.persistent_url, in the exports of the model."""

import json
from unittest.mock import MagicMock

import pytest
from ccmm_invenio.resources.serializers.ccmm.schema import dataset
from flask import Flask
from invenio_rdm_records import config

from models.datasets.model import datasets_model

DOI = "10.1234/abc"
EXPORTS = {e.code: e.serializer for e in datasets_model.exports}


def record(**metadata):
    return {
        "id": f"doi/{DOI}",
        "pids": {"oai": {"identifier": "oai:nma:1", "provider": "oai"}},
        "links": {"self": "https://nma/api/1", "self_html": "https://nma/1"},
        "metadata": {
            "title": "T",
            "publication_date": "2026",
            "resource_type": {"id": "dataset"},
            "creators": [{"person_or_org": {"type": "personal", "name": "Doe, J", "family_name": "Doe"}}],
            **metadata,
        },
    }


@pytest.fixture(autouse=True)
def app(monkeypatch):
    app = Flask("test")
    app.config.from_object(config)
    app.config["SITE_UI_URL"] = "https://nma"
    app.extensions["oarepo-runtime"] = MagicMock(models_by_schema={})
    vocabularies = MagicMock()
    vocabularies.read_all.return_value.hits = [{"props": {}}]
    vocabularies.read.return_value.data = {"mappings": [{"relation": "exactMatch", "identifier": "https://voc/1"}]}
    app.extensions["invenio-vocabularies"] = MagicMock(vocabularies_service=vocabularies)
    monkeypatch.setattr(dataset, "vocabulary_item_exists", lambda *args: True)
    with app.test_request_context():
        yield app


@pytest.mark.parametrize("identifiers", [[], [{"scheme": "doi", "identifier": DOI}]])
@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("bibtex", f"doi = {{{DOI}}}"),
        ("ccmm-xml", f"<value>{DOI}</value>"),
        ("csl", f'"DOI": "{DOI}"'),
        ("datacite-json", f'"identifier": "{DOI}", "identifierType": "DOI"'),
        ("datacite-xml", f'<identifier identifierType="DOI">{DOI}</identifier>'),
        ("dublincore", f"<dc:identifier>https://doi.org/{DOI}</dc:identifier>"),
        ("jsonld", f'"identifier": "https://doi.org/{DOI}"'),
    ],
)
def test_doi_is_exported_once(code, expected, identifiers):
    obj = record(persistent_url=f"https://doi.org/{DOI}", identifiers=identifiers)

    out = EXPORTS[code].serialize_object(obj)

    assert " ".join(out.split()).count(expected) == 1, out
    assert "doi" not in obj["pids"]


def test_doi_is_exported_in_search_results():
    hits = {"hits": {"hits": [record(persistent_url=f"https://doi.org/{DOI}")], "total": 1}}

    assert f"<dc:identifier>https://doi.org/{DOI}</dc:identifier>" in EXPORTS["dublincore"].serialize_object_list(hits)


def test_stored_record_and_handle_stay_as_they_are():
    obj = record(persistent_url=f"https://doi.org/{DOI}")
    handle = record(persistent_url="https://hdl.handle.net/11234/1-1508")

    assert json.loads(EXPORTS["json"].serialize_object(obj)) == obj
    assert "DOI" not in EXPORTS["datacite-json"].serialize_object(handle)


def test_unfinished_identifier_of_a_draft_does_not_break_the_export():
    obj = record(persistent_url=f"https://doi.org/{DOI}", identifiers=[{"scheme": "doi"}])

    assert f'"identifier": "https://doi.org/{DOI}"' in EXPORTS["jsonld"].serialize_object(obj)
