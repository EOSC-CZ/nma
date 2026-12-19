# SPDX-FileCopyrightText: 2026 CESNET z.s.p.o.
# SPDX-License-Identifier: MIT

"""Identifiers without a resolver (e.g. IVOIDs) registered by curators."""

import pytest
from flask import Flask
from flask_babel import Babel
from werkzeug.datastructures import MultiDict

from riv.resolvers.utils import id_from_uri
from riv.views import CuratorRegisterForm, RegisterForm


@pytest.fixture
def app():
    app = Flask("test")
    app.config.update(SECRET_KEY="test", WTF_CSRF_ENABLED=False)
    Babel(app)
    with app.test_request_context("/"):
        yield app


def validate(form_cls, **data):
    form = form_cls(formdata=MultiDict(data))
    return form.validate(), form.errors


@pytest.mark.parametrize(
    "pid",
    [
        "10.1234/abc",
        "https://doi.org/10.1234/abc",
        "https://hdl.handle.net/11372/LRT-1028",
        "ivo://CDS.VizieR/J/A+A/714/A46",
        "ivo://irsa/catalog?x#y",  # no dot needed outside http(s)
    ],
)
def test_valid_identifiers(app, pid):
    assert validate(RegisterForm, pid=pid) == (True, {})


@pytest.mark.parametrize("pid", ["https://localhost/x", "climate change", "ivo://"])
def test_invalid_identifiers(app, pid):
    valid, errors = validate(RegisterForm, pid=pid)
    assert not valid
    assert "pid" in errors


def test_persistent_url_is_optional(app):
    assert validate(CuratorRegisterForm, pid="ivo://irsa/x") == (True, {})


def test_persistent_url_must_be_a_web_url(app):
    valid, errors = validate(CuratorRegisterForm, pid="ivo://irsa/x", persistent_url="ivo://irsa/x")
    assert not valid
    assert "persistent_url" in errors


def test_persistent_url_is_curators_only(app):
    assert not hasattr(RegisterForm(), "persistent_url")


def test_id_from_uri():
    assert id_from_uri("ivo://CDS.VizieR/J/A+A/714/A46") == "ivo/CDS.VizieR/J/A+A/714/A46"
