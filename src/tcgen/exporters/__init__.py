"""Export a TestSuite to CSV, Excel, Markdown, Jira/Xray CSV, Gherkin or JSON."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from tcgen.exporters.excel import to_xlsx
from tcgen.exporters.gherkin import to_feature
from tcgen.exporters.markdown import to_markdown
from tcgen.exporters.tabular import to_csv, to_xray_csv
from tcgen.models import TestSuite


class ExportFormat(StrEnum):
    CSV = "csv"
    XLSX = "xlsx"
    MARKDOWN = "md"
    XRAY = "xray"
    GHERKIN = "feature"
    JSON = "json"


@dataclass(frozen=True)
class Exporter:
    suffix: str
    media_type: str
    render: Callable[[TestSuite], bytes]


def _to_json(suite: TestSuite) -> bytes:
    return suite.model_dump_json(indent=2).encode("utf-8")


EXPORTERS: dict[ExportFormat, Exporter] = {
    ExportFormat.CSV: Exporter(".csv", "text/csv", to_csv),
    ExportFormat.XLSX: Exporter(
        ".xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", to_xlsx
    ),
    ExportFormat.MARKDOWN: Exporter(".md", "text/markdown", to_markdown),
    ExportFormat.XRAY: Exporter("-xray.csv", "text/csv", to_xray_csv),
    ExportFormat.GHERKIN: Exporter(".feature", "text/plain", to_feature),
    ExportFormat.JSON: Exporter(".json", "application/json", _to_json),
}


def export_suite(suite: TestSuite, fmt: ExportFormat | str) -> bytes:
    return EXPORTERS[ExportFormat(fmt)].render(suite)


def filename_for(suite: TestSuite, fmt: ExportFormat | str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", suite.title.lower()).strip("-")[:60] or "test-suite"
    return slug + EXPORTERS[ExportFormat(fmt)].suffix
