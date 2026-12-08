"""Rules of the report widget (ADR-90).

A report widget keeps the data configuration of the metrics workspace and adds
the presentation the report template owns: an interchangeable chart type, a
palette, style overrides, filters, a sort, and its size in the grid. The
allowed values live here, in the domain, so the API and the frontend agree on
one contract.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.domain.errors import DomainValidationError
from app.domain.services import metric_rules

CHART_TYPES: tuple[str, ...] = (
    "kpi",
    "bar",
    "bar_horizontal",
    "bar_stacked",
    "donut",
    "line",
    "area",
    "heatmap",
    "table",
)
PALETTES: tuple[str, ...] = ("single", "category", "sequential")
FILTER_FIELDS: tuple[str, ...] = ("status", "assignee", "service", "service_version")
SORTS: tuple[str, ...] = ("value_desc", "value_asc", "label_asc", "label_desc")
BORDER_SIDES: tuple[str, ...] = ("top", "right", "bottom", "left")
# The board a user sees before configuring anything opens with a chart that
# takes the whole width, and holds one widget of every chart type (ADR-91,
# amended by ADR-92).
MAX_WIDGETS = 12
MAX_FILTER_VALUES = 20
MAX_VALUE_LENGTH = 120
MAX_TITLE_LENGTH = 80
MIN_WIDTH = 1
MAX_WIDTH = 4
MIN_HEIGHT = 1
MAX_HEIGHT = 3
MAX_OPACITY = 100
MAX_BORDER_WIDTH = 4
MAX_BORDER_RADIUS = 2

# The buckets of the `age` dimension, from the youngest to the oldest. They
# mirror the cases of `public.risk_metrics` (migration 046): the name of a
# bucket is a label, and the order of the labels is not the order of the ages.
AGE_BUCKETS: tuple[str, ...] = (
    "0-7 days",
    "8-30 days",
    "31-90 days",
    "more than 90 days",
)


def age_position(bucket: str) -> int:
    """Return the position of an age bucket, and the last position when it is unknown."""
    try:
        return AGE_BUCKETS.index(bucket)
    except ValueError:
        return len(AGE_BUCKETS)

_HEX_COLOR = re.compile(r"#[0-9a-f]{3}(?:[0-9a-f]{3}(?:[0-9a-f]{2})?)?", re.IGNORECASE)
_RGB_COLOR = re.compile(
    r"rgb\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*\)",
    re.IGNORECASE,
)
_RGBA_COLOR = re.compile(
    r"rgba\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,"
    r"\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*\)",
    re.IGNORECASE,
)
_MAX_COLOR_CHANNEL = 255
_MAX_COLOR_ALPHA = 1


@dataclass(frozen=True)
class WidgetVisual:
    """The presentation overrides of one report widget."""

    type: str = "kpi"
    palette: str = "single"
    title: str | None = None
    show_title: bool = True
    background: str | None = None
    opacity: int | None = None
    border_color: str | None = None
    border_width: int | None = None
    border_sides: tuple[str, ...] = ()
    border_radius: int | None = None
    title_color: str | None = None
    show_labels: bool = False


@dataclass(frozen=True)
class ReportWidget:
    """One widget of a report: its data, its presentation, and its grid size."""

    metric: str
    dimension: str = "none"
    scope: str = "organization"
    period_days: int = 0
    threshold_days: int = 0
    service: str | None = None
    visual: WidgetVisual = WidgetVisual()
    filters: tuple[tuple[str, tuple[str, ...]], ...] = ()
    sort: str = "value_desc"
    width: int = 2
    height: int = 2


def is_valid_color(value: str) -> bool:
    """Decide whether a color uses a supported hexadecimal or RGB notation."""
    if _HEX_COLOR.fullmatch(value) is not None:
        return True

    rgb_match = _RGB_COLOR.fullmatch(value)
    if rgb_match is not None:
        return all(float(channel) <= _MAX_COLOR_CHANNEL for channel in rgb_match.groups())

    rgba_match = _RGBA_COLOR.fullmatch(value)
    if rgba_match is None:
        return False
    channels = rgba_match.groups()
    return all(float(channel) <= _MAX_COLOR_CHANNEL for channel in channels[:3]) and (
        float(channels[3]) <= _MAX_COLOR_ALPHA
    )


def validate_visual(visual: WidgetVisual) -> None:
    """Reject a presentation outside the chart, palette, color, and style contract."""
    if visual.type not in CHART_TYPES:
        raise DomainValidationError(f"Unknown chart type: {visual.type}")
    if visual.palette not in PALETTES:
        raise DomainValidationError(f"Unknown palette: {visual.palette}")
    if visual.title is not None:
        if not visual.title.strip():
            raise DomainValidationError(f"The title is blank: {visual.title!r}")
        if len(visual.title) > MAX_TITLE_LENGTH:
            raise DomainValidationError(
                f"The title is too long ({len(visual.title)} characters): {visual.title!r}"
            )
    for attribute, color in (
        ("background", visual.background),
        ("border color", visual.border_color),
        ("title color", visual.title_color),
    ):
        if color is not None and not is_valid_color(color):
            raise DomainValidationError(f"The {attribute} is not a valid color: {color}")
    if visual.opacity is not None and not 0 <= visual.opacity <= MAX_OPACITY:
        raise DomainValidationError(
            f"The opacity must be between 0 and {MAX_OPACITY}: {visual.opacity}"
        )
    if visual.border_width is not None and not 0 <= visual.border_width <= MAX_BORDER_WIDTH:
        raise DomainValidationError(
            f"The border width must be between 0 and {MAX_BORDER_WIDTH}: {visual.border_width}"
        )
    if len(set(visual.border_sides)) != len(visual.border_sides):
        repeated_side = next(
            side
            for index, side in enumerate(visual.border_sides)
            if side in visual.border_sides[:index]
        )
        raise DomainValidationError(f"The border side is repeated: {repeated_side}")
    for side in visual.border_sides:
        if side not in BORDER_SIDES:
            raise DomainValidationError(f"Unknown border side: {side}")
    if visual.border_radius is not None and not 0 <= visual.border_radius <= MAX_BORDER_RADIUS:
        raise DomainValidationError(
            f"The border radius must be between 0 and {MAX_BORDER_RADIUS}: {visual.border_radius}"
        )


def validate_filters(filters: tuple[tuple[str, tuple[str, ...]], ...]) -> None:
    """Reject filters with an unknown or repeated field, or invalid values."""
    seen_fields: set[str] = set()
    for field, values in filters:
        if field not in FILTER_FIELDS:
            raise DomainValidationError(f"Unknown filter field: {field}")
        if field in seen_fields:
            raise DomainValidationError(f"The filter field is repeated: {field}")
        seen_fields.add(field)
        if not 1 <= len(values) <= MAX_FILTER_VALUES:
            raise DomainValidationError(
                f"The filter '{field}' needs between 1 and {MAX_FILTER_VALUES} values; "
                f"it has {len(values)}"
            )
        for value in values:
            if not value.strip():
                raise DomainValidationError(f"The filter '{field}' has a blank value: {value!r}")
            if len(value) > MAX_VALUE_LENGTH:
                raise DomainValidationError(
                    f"The filter '{field}' value is too long ({len(value)} characters): {value!r}"
                )


def validate_bucket(dimension: str, bucket: str | None) -> None:
    """Reject a group the dimension of the widget cannot produce (ADR-93).

    A drill-down asks for the rows of one group of a chart. The group only
    exists when the widget groups its findings, and the buckets of `age` are a
    fixed sequence, so a group outside that sequence is a request that could
    never match a row.
    """
    if bucket is None:
        return
    if dimension == "none":
        raise DomainValidationError("A group needs a widget that groups its findings")
    if not bucket.strip():
        raise DomainValidationError("The group is blank")
    if len(bucket) > MAX_VALUE_LENGTH:
        raise DomainValidationError(
            f"The group is too long ({len(bucket)} characters): {bucket!r}"
        )
    if dimension == "age" and bucket not in AGE_BUCKETS:
        raise DomainValidationError(f"Unknown age group: {bucket}")


def validate_widget(widget: ReportWidget) -> None:
    """Reject a widget whose data, presentation, filters, sort, or grid size is invalid."""
    metric_rules.validate_widget(
        metric_rules.MetricWidget(
            metric=widget.metric,
            dimension=widget.dimension,
            scope=widget.scope,
            period_days=widget.period_days,
            threshold_days=widget.threshold_days,
            service=widget.service,
        )
    )
    validate_visual(widget.visual)
    validate_filters(widget.filters)
    if widget.sort not in SORTS:
        raise DomainValidationError(f"Unknown sort: {widget.sort}")
    if not MIN_WIDTH <= widget.width <= MAX_WIDTH:
        raise DomainValidationError(
            f"The width must be between {MIN_WIDTH} and {MAX_WIDTH}: {widget.width}"
        )
    if not MIN_HEIGHT <= widget.height <= MAX_HEIGHT:
        raise DomainValidationError(
            f"The height must be between {MIN_HEIGHT} and {MAX_HEIGHT}: {widget.height}"
        )


def validate_layout(widgets: list[ReportWidget]) -> None:
    """Reject a layout that is empty, too long, or holds an invalid widget."""
    if not widgets:
        raise DomainValidationError("The layout needs at least one widget")
    if len(widgets) > MAX_WIDGETS:
        raise DomainValidationError(f"The layout accepts at most {MAX_WIDGETS} widgets")
    for widget in widgets:
        validate_widget(widget)


def default_visual() -> WidgetVisual:
    """Return the presentation a widget uses when it overrides nothing."""
    return WidgetVisual()


def default_widget(metric: str = "open") -> ReportWidget:
    """Return a widget with the default presentation, filters, sort, and grid size."""
    return ReportWidget(metric=metric)
