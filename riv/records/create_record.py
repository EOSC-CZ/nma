from flask import current_app
from invenio_access.permissions import system_identity
from invenio_i18n import lazy_gettext as _
from invenio_pidstore.errors import PIDAlreadyExists
from invenio_rdm_records.proxies import current_rdm_records_service
from invenio_records_resources.proxies import current_service_registry

from ..resolvers.utils import (
    CREATORS_PLACEHOLDER,
    PUBLICATION_DATE_PLACEHOLDER,
    RESOURCE_TYPE_PLACEHOLDER,
    TITLE_PLACEHOLDER,
)

from ..config import RIV_CURATORS_GROUP_ID
from ..errors import RIVRegistrationException
from oarepo_related_resources.resolvers.base import ResolverProblem, ResolverProblemLevel


# It will always be the same data that is beeing sent to grant service
grant_data = {
    "grants": [
        {
            "subject": {"type": "role", "id": RIV_CURATORS_GROUP_ID},
            "permission": "manage",
            "notify": True,  # TODO: Could be False?
            "origin": "riv-registration",  # the audit log refuses a grant without it
        }
    ]
}

# a placeholder is published for the missing ones, the user has to be asked to replace it
REQUIRED_FIELDS = {
    "title": _("Title"),
    "publication_date": _("Publication date"),
    "creators": _("Creators"),
    "resource_type": _("Resource type"),
}


def create_record(record_data, persistent_url, problems):
    empty_metadata = {
        "title": TITLE_PLACEHOLDER,
        "publication_date": PUBLICATION_DATE_PLACEHOLDER,
        "creators": CREATORS_PLACEHOLDER,
        "resource_type": {"id": RESOURCE_TYPE_PLACEHOLDER},
        "persistent_url": persistent_url,
    }
    metadata = record_data["metadata"]
    missing = [str(label) for key, label in REQUIRED_FIELDS.items() if key not in metadata]
    if missing:
        problems.append(
            ResolverProblem(
                resolver="record_creation",
                message=_(
                    "The source of this identifier does not provide all the required information. "
                    "Please fill in: %(fields)s.",
                    fields=", ".join(missing),
                ),
                level=ResolverProblemLevel.WARNING,
            )
        )
    for key, value in empty_metadata.items():
        metadata.setdefault(key, value)

    # disable files by default
    record_data = {**record_data, "files": {"enabled": False}}

    # create and publish
    datasets_service = current_service_registry.get("datasets")

    try:
        record = datasets_service.read(identity=system_identity, id_=record_data["id"])
        raise PIDAlreadyExists(
            pid_value=record_data["id"], pid_type=record._record.pid.pid_type
        )
    except PIDAlreadyExists:
        raise
    except Exception:
        # record does not exist, continue
        pass

    try:
        creators = metadata.get("creators", [])
        if len(creators) > 30:
            # limit to 30 creators
            metadata["creators"] = creators[:30]


        draft_record = datasets_service.create(
            identity=system_identity, data=record_data
        )

        if draft_record.errors:
            empty_metadata["persistent_url"] = draft_record.data["metadata"][
                "persistent_url"
            ]
            draft_record.data["metadata"] = empty_metadata

            draft_record = datasets_service.update_draft(
                system_identity, data=draft_record.data, id_=record_data["id"]
            )
            problems.append(
                ResolverProblem(
                    resolver="record_creation",
                    message=_(
                        "Due to an unexpected error, the data could not be loaded correctly. "
                        "Please fill in the required information and save the record. "
                    ),
                    level=ResolverProblemLevel.ERROR,
                )
            )
            current_app.logger.exception(
                "Resolver did not catch the following problems for record_id=%s: %s",
                record_data["id"],
                draft_record.errors,
            )

        published_record = datasets_service.publish(
            identity=system_identity, id_=record_data["id"]
        )

    except PIDAlreadyExists:
        raise

    except Exception as e:
        raise RIVRegistrationException(
            f"Error during record creation/publishing of {record_data["id"]}: {e}"
        )

    try:
        # Grant the curators group manage permission (as a support).
        current_rdm_records_service.access.bulk_create_grants(
            identity=system_identity, id_=draft_record["id"], data=grant_data
        )
    except Exception as e:
        current_app.logger.exception(
            f"Error granting manage permission to curators group for record {draft_record['id']}"
        )

    return published_record
