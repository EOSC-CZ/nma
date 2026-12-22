"""Exports of a record with its DOI."""

from copy import copy
from dataclasses import replace

from flask_resources.serializers import BaseSerializer
from idutils import is_doi, normalize_doi
from oarepo_model.customizations import Customization


def with_doi(record):
    """Return a copy of the record with the DOI from metadata.persistent_url in pids.

    NMA does not register the DOIs, so they are not in pids, where the serializers look for them.
    """
    metadata = record["metadata"]
    url = metadata.get("persistent_url") or ""
    if not is_doi(url):
        return record
    doi = normalize_doi(url)
    # OAI-PMH passes a record instance, copy() keeps its class
    record = copy(record)
    record["pids"] = {**record["pids"], "doi": {"identifier": doi}}
    # harvested CCMM records have the same DOI here, it would be exported twice
    identifiers = [i for i in metadata.get("identifiers", []) if i["identifier"].lower() != doi.lower()]
    record["metadata"] = {**metadata, "identifiers": identifiers}
    return record


class WithDOISerializer(BaseSerializer):
    """Pass records with their DOI to another serializer."""

    def __init__(self, serializer):
        self.serializer = serializer

    def serialize_object(self, obj):
        return self.serializer.serialize_object(with_doi(obj))

    def serialize_object_list(self, obj_list):
        hits = obj_list["hits"]
        return self.serializer.serialize_object_list(
            {**obj_list, "hits": {**hits, "hits": [with_doi(hit) for hit in hits["hits"]]}}
        )


class AddDOIToExports(Customization):
    """Add the DOI to all exports, except of the stored record and OpenAIRE, which adds it itself."""

    modifies = ("exports",)
    unchanged = ("json", "ui_json", "csv-full", "aire")

    def __init__(self):
        super().__init__("exports")

    def apply(self, builder, model):
        exports = builder.get_list("exports")
        exports[:] = [
            e if e.code in self.unchanged else replace(e, serializer=WithDOISerializer(e.serializer)) for e in exports
        ]
