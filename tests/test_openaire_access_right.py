"""Access right in the OAI-PMH oai_datacite output."""

import pytest
from flask_resources import MarshmallowSerializer

from models.datasets.oai.openaire import schema_openaire
from models.datasets.oai.openaire.openaire_serializer import OpenAIREXMLSerializer

LICENSE = {"rights": "CC BY 4.0", "rightsUri": "https://creativecommons.org/licenses/by/4.0/"}


@pytest.mark.parametrize("rights", [[LICENSE], []])
@pytest.mark.parametrize(
    ("access", "expected"),
    [
        # the status is metadata-only even for open data, as NMA stores no files
        ({"record": "public", "files": "public", "embargo": {"active": False}, "status": "metadata-only"}, "open"),
        (
            {"record": "public", "files": "restricted", "embargo": {"active": False}, "status": "metadata-only"},
            "restricted",
        ),
        ({"record": "public", "files": "restricted", "embargo": {"active": True}, "status": "embargoed"}, "embargoed"),
    ],
)
def test_access_right_follows_the_record(monkeypatch, access, expected, rights):
    def datacite(self, obj):
        return {"publicationYear": "2026", **({"rightsList": list(rights)} if rights else {})}

    monkeypatch.setattr(MarshmallowSerializer, "dump_obj", datacite)
    record = {"id": "doi/10.1/x", "metadata": {"persistent_url": "https://doi.org/10.1/x"}, "access": access}

    tree = schema_openaire.dump_etree(OpenAIREXMLSerializer().dump_obj(record))

    assert [r.get("rightsURI") for r in tree.iterfind(".//rightsList/rights")] == [
        f"info:eu-repo/semantics/{expected}Access",
        *(r["rightsUri"] for r in rights),
    ]
