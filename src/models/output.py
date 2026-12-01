from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from ..normalization.categories import Category
from ..normalization.dates import Validity

SCHEMA_VERSION = "1.1"
ResultStatus = Literal["success", "partial", "source_unavailable", "invalid_input"]
CategoryStatus = Literal["complete", "partial", "unavailable"]
DatasetState = Literal["success", "unavailable", "timeout", "invalid_format", "listed_but_not_published", "not_queried"]

SCOPE_NOTE = (
    "Zero matches means no matching records were found in the official datasets successfully checked. "
    "It does not establish that hazards or restrictions are absent. This is official-notice "
    "information, not navigational advice: consult official charts, current Local and Broadcast Notices "
    "to Mariners, VHF broadcasts and applicable Coast Guard instructions."
)
NOT_COVERED = [
    "Broadcast Notices to Mariners (BNM) are not checked in this version.",
    "NAVCEN MSI records without geometry, Light List data, bridge notices and aids-to-navigation discrepancies.",
    "Non-USCG sources (NOAA charts, NGA NAVAREA warnings, AIS, weather, tides).",
]


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    def to_record(self) -> dict[str, Any]:
        return self.model_dump(mode="json", by_alias=True)


class QueryInfo(_Model):
    type: Literal["point", "route", "bbox"] | None = Field(None, description="Query geometry type.")
    at_time: str = Field(description="Time notices were evaluated against (ISO 8601, UTC).")
    radius_nm: float | None = Field(None, description="Search radius around a point, nautical miles.")
    corridor_nm: float | None = Field(None, description="Half-width of the route corridor, nautical miles.")
    route_length_nm: float | None = Field(None, description="Geodesic route length, nautical miles.")
    point_count: int | None = Field(None, description="Number of route points supplied.")
    categories_requested: list[Category] = Field(default_factory=list, description="NAVCEN layer families checked.")


class EffectiveWindow(_Model):
    start: str | None = Field(None, description="BEGIN_DATE from NAVCEN (UTC). Null when NAVCEN gives none.")
    end: str | None = Field(None, description="END_DATE from NAVCEN (UTC). Null = not stated (open-ended or unknown).")


class Relationship(_Model):
    intersects_query_geometry: bool = Field(
        description="Feature touches the point, the route line itself, or the bbox."
    )
    within_search_area: bool = Field(description="Feature intersects the radius circle, route corridor or bbox.")
    minimum_distance_nm: float = Field(description="Geodesic distance from the query geometry; 0 when intersecting.")
    route_position: float | None = Field(
        None, description="Approximate fraction (0-1) of the supplied route length where the notice is nearest."
    )


class NoticeSource(_Model):
    agency: str = Field("U.S. Coast Guard", description="Issuing agency.")
    system: str = Field("NAVCEN Maritime Safety Information", description="Official system the record came from.")
    source_type: str = Field("Local Notice to Mariners geospatial record", description="Kind of official record.")
    dataset: str = Field(description="NAVCEN GeoJSON dataset file name.")
    dataset_url: str = Field(description="Official URL of the GeoJSON dataset file.")
    app_url: str = Field("https://www.navcen.uscg.gov/msi", description="NAVCEN MSI application.")
    record_created: str | None = Field(None, description="NAVCEN record creation time.")
    record_modified: str | None = Field(None, description="NAVCEN record last-modified time.")


class Notice(_Model):
    msi_uid: int | str = Field(description="NAVCEN MSI_UID (LNM_UID for temporary changes).")
    category: Category = Field(description="Layer family, e.g. safety_zone, hazard_to_navigation, aton_discrepancy.")
    native_category: str | None = Field(None, description="NAVCEN SUB_CATEGORY (or ATON_GROUP for temporary changes).")
    native_type: str | None = Field(None, description="NAVCEN notice type verbatim.")
    title: str = Field(description="Notice title as published by NAVCEN.")
    waterway_name: str | None = Field(None, description="Waterway named in the notice.")
    coast_guard_district: int | None = Field(None, description="USCG district number that issued the notice.")
    record_status: str | None = Field(None, description="NAVCEN STATUS field verbatim (e.g. Approved).")
    validity: Validity = Field(description="Computed from the effective window at query.atTime; unknown if no dates.")
    effective_window: EffectiveWindow = Field(description="Official start and end dates of the notice (UTC).")
    geometry: dict[str, Any] = Field(description="Official GeoJSON geometry (WGS84).")
    relationship_to_query: Relationship = Field(description="Intersection, distance and route position.")
    official_text: str | None = Field(None, description="NAVCEN DESCRIPTION verbatim.")
    source: NoticeSource = Field(description="Official NAVCEN dataset and record provenance.")


class DatasetStatus(_Model):
    category: Category | None = Field(None, description="Layer family of the dataset file.")
    dataset: str = Field(description="NAVCEN dataset file name.")
    url: str = Field(description="Official URL of the dataset file.")
    status: DatasetState = Field(description="Outcome of fetching and parsing the file.")
    published_at: str | None = Field(None, description="Publication time stated in NAVCEN's file index.")
    feature_count: int | None = Field(None, description="Features in the file.")
    from_cache: bool = Field(False, description="Served from this Actor's short-lived cache.")


class CategoryCoverage(_Model):
    status: CategoryStatus = Field(
        description="complete: every indexed dataset file for the category was checked. partial: at least one file "
        "was checked and at least one was not. unavailable: no file in the category could be checked."
    )
    checked: list[str] = Field(default_factory=list, description="Dataset files retrieved and evaluated.")
    unavailable: list[str] = Field(
        default_factory=list, description="Dataset files that were unavailable, timed out or malformed."
    )
    listed_but_not_published: list[str] = Field(
        default_factory=list,
        description="Dataset files listed in NAVCEN's file index but not served (HTTP 404). Not checked, not empty.",
    )


class Coverage(_Model):
    official_sources_checked: list[str] = Field(default_factory=list, description="Official sources queried.")
    categories_requested: list[Category] = Field(default_factory=list, description="Layer families requested.")
    categories_checked: list[Category] = Field(
        default_factory=list,
        description="Categories with at least one dataset file checked (fully or partially; see categories).",
    )
    categories_partially_checked: list[Category] = Field(
        default_factory=list,
        description="Checked categories where some dataset files could not be checked; see categories.",
    )
    categories_unavailable: list[Category] = Field(
        default_factory=list, description="Categories where no dataset file could be checked."
    )
    categories_failed: list[Category] = Field(
        default_factory=list,
        description="Categories with at least one dataset file that was unavailable, timed out or malformed. "
        "Other files in the category may still have been checked; see categories.",
    )
    categories_incomplete: list[Category] = Field(
        default_factory=list,
        description="Categories with at least one dataset file listed in NAVCEN's file index but not published "
        "(HTTP 404). Other files in the category may still have been checked; see categories.",
    )
    categories: dict[Category, CategoryCoverage] = Field(
        default_factory=dict, description="Per requested category: status and dataset files by outcome."
    )
    complete_for_requested_layers: bool = Field(description="True only when every requested dataset file was checked.")
    coverage_note: str | None = Field(None, description="Present when coverage is incomplete.")
    source_failures: list[DatasetStatus] = Field(default_factory=list, description="Dataset files that failed.")
    unpublished_datasets: list[DatasetStatus] = Field(
        default_factory=list, description="Dataset files listed in NAVCEN's file index but not published (HTTP 404)."
    )
    datasets: list[DatasetStatus] = Field(default_factory=list, description="Every dataset file and its outcome.")
    features_skipped: int = Field(0, description="Features skipped for missing or invalid geometry.")
    not_covered: list[str] = Field(
        default_factory=lambda: list(NOT_COVERED), description="Official information this Actor does not check."
    )


class Summary(_Model):
    matched_notice_count: int = Field(0, description="Notices in the search area.")
    active_count: int = Field(0, description="Matched notices in effect at query.atTime.")
    upcoming_count: int = Field(0, description="Matched notices starting after query.atTime.")
    unknown_validity_count: int = Field(0, description="Matched notices with no official dates.")
    expired_excluded_count: int = Field(0, description="Notices in the area that had ended; not returned.")
    categories_matched: list[Category] = Field(default_factory=list, description="Layer families with matches.")
    by_category: dict[str, int] = Field(default_factory=dict, description="Matched notice count per layer family.")


class Billing(_Model):
    billable: bool = Field(description="Whether this run was charged.")
    event_name: str | None = Field(None, description="Charged event name or null.")
    reason: str = Field(description="Why the run was or was not charged.")


class QueryResult(_Model):
    schema_version: str = Field(SCHEMA_VERSION, description="Output schema version.")
    status: ResultStatus = Field(description="Overall result; partial or source_unavailable when layers failed.")
    checked_at: str = Field(description="When NAVCEN was queried (ISO 8601, UTC).")
    query: QueryInfo = Field(description="What was checked.")
    coverage: Coverage = Field(description="Which NAVCEN dataset files were checked, failed or not published.")
    summary: Summary = Field(description="Counts of matched notices.")
    notices: list[Notice] = Field(default_factory=list, description="Matched official notices, nearest first.")
    errors: list[str] = Field(default_factory=list, description="Input or source error messages.")
    scope_note: str = Field(SCOPE_NOTE, description="What this check covers; not a safety determination.")
    billing: Billing = Field(description="Billing decision for this run.")
