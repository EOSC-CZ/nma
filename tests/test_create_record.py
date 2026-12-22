"""A record published with placeholders has to ask the user for the real values."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from ccmm_invenio.related_resources.handle import map_handle
from flask import Flask
from flask_babel import Babel

from riv.records import create_record as module
from riv.resolvers.nma_resolvers import NMAHandleResolver

URL = "https://hdl.handle.net/11012/254886"


@pytest.fixture(autouse=True)
def service(monkeypatch):
    service = MagicMock()
    service.read.side_effect = LookupError  # not registered yet
    service.create.return_value.errors = []
    monkeypatch.setattr(module, "current_service_registry", {"datasets": service})
    monkeypatch.setattr(module, "current_rdm_records_service", MagicMock())
    app = Flask("test")
    Babel(app)
    app.config["RELATED_RESOURCES_HANDLE_MAPPER"] = map_handle
    app.config["RELATED_RESOURCES_DEFAULT_RESOURCE_TYPE"] = "dataset"
    with app.test_request_context("/"):
        yield service


def register(page, monkeypatch):
    """Register a handle leading to the page, return the problems shown to the user."""
    resolver = NMAHandleResolver()
    monkeypatch.setattr(resolver, "fetch", lambda _identifier: SimpleNamespace(content=page))
    metadata, problems = resolver.resolve(URL)
    module.create_record({"id": "handle/11012/254886", "metadata": metadata}, URL, problems)
    return [str(problem.message) for problem in problems]


def test_a_page_without_metadata_is_reported(service, monkeypatch):
    page = b"<html><head><title>Making sure you're not a bot!</title></head><body></body></html>"

    (message,) = register(page, monkeypatch)

    assert message.endswith("Please fill in: Title, Publication date, Creators.")
    assert service.create.call_args.kwargs["data"]["metadata"]["title"] == "Unknown title"


def test_only_the_missing_fields_are_reported(monkeypatch):
    page = b"""<html><head><meta name="citation_title" content="A dataset">
        <meta name="citation_author" content="Doe, Jane"></head><body></body></html>"""

    (message,) = register(page, monkeypatch)

    assert message.endswith("Please fill in: Publication date.")


def test_a_complete_page_has_no_problem(monkeypatch):
    page = b"""<html><head><meta name="citation_title" content="A dataset">
        <meta name="citation_author" content="Doe, Jane">
        <meta name="citation_date" content="2024-05-01"></head><body></body></html>"""

    assert register(page, monkeypatch) == []
