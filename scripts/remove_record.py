#!/usr/bin/env python3
"""Remove a record harvested by mistake, leaving a 410 tombstone.

- the record is soft deleted via rdm `delete_record` (tombstone, pid kept, the record
  page and API return 410); the OAI-PMH server stops listing it once it is reindexed
- the harvest record (OAIHarvestedRecord) pointing to it is removed from db and index

Note: the harvester always wins - if the source still exposes the record and it is
harvested again (changed datestamp or a full harvest), it will be restored. Exclude it
at the source / in the harvester configuration.

Usage: python scripts/remove_record.py <pid> [<pid>...] [--note "..."]
"""

import click
from invenio_access.permissions import system_identity
from invenio_app.factory import create_api
from invenio_db import db


@click.command()
@click.argument("pids", nargs=-1, required=True)
@click.option("--note", default="Harvested via OAI-PMH by mistake.", show_default=True)
@click.option(
    "--reason",
    default="out-of-scope",
    show_default=True,
    help="Id from the removalreasons vocabulary (must be loaded).",
)
def remove(pids, note, reason):
    with create_api().app_context():
        from invenio_rdm_records.services.errors import DeletionStatusException
        from invenio_records_resources.proxies import current_service_registry
        from oarepo_oaipmh_harvester.oai_record.api import OAIRecordAggregate
        from oarepo_oaipmh_harvester.oai_record.models import OAIHarvestedRecord
        from oarepo_oaipmh_harvester.proxies import current_oai_record_service

        service = current_service_registry.get("datasets")
        failed = []
        for pid in pids:
            try:
                # the UI tombstone page requires removal_reason and citation_text
                record = service.record_cls.pid.resolve(pid)
                tombstone = {
                    "removal_reason": {"id": reason},
                    "note": note,
                    "citation_text": record.get("metadata", {}).get("title") or pid,
                    "is_visible": True,
                }
                try:
                    service.delete_record(system_identity, pid, tombstone)
                    click.echo(f"{pid}: tombstoned")
                except DeletionStatusException:
                    db.session.rollback()
                    service.update_tombstone(system_identity, pid, tombstone)
                    click.echo(f"{pid}: already tombstoned, tombstone updated")

                oai_records = OAIHarvestedRecord.query.filter_by(record_pid=pid).all()
                identifiers = [r.oai_identifier for r in oai_records]
                for oai_record in oai_records:
                    try:
                        current_oai_record_service.indexer.delete(
                            OAIRecordAggregate.from_model(oai_record), version=None
                        )
                    except Exception as e:  # noqa: BLE001 - not indexed / stale index entry only
                        click.echo(f"{pid}: could not unindex {oai_record.oai_identifier}: {e}", err=True)
                    db.session.delete(oai_record)
                db.session.commit()
                for identifier in identifiers:
                    click.echo(f"{pid}: removed harvest record {identifier}")
            except Exception as e:  # noqa: BLE001 - report and continue with the next pid
                db.session.rollback()
                failed.append(pid)
                click.echo(f"{pid}: FAILED - {type(e).__name__}: {e}", err=True)

        if failed:
            raise click.ClickException(f"Failed: {' '.join(failed)}")


if __name__ == "__main__":
    remove()
