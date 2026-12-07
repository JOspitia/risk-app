"""The report widget respects the contract of its layout (ADR-90)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.domain.errors import DomainValidationError
from app.domain.services import report_rules

pytestmark = pytest.mark.unit


def test_default_widget_is_valid() -> None:
    widget = report_rules.default_widget()

    report_rules.validate_widget(widget)

    assert widget == report_rules.ReportWidget(metric="open")
    assert widget.visual == report_rules.default_visual()


def test_unknown_chart_type_is_rejected() -> None:
    widget = replace(report_rules.default_widget(), visual=report_rules.WidgetVisual(type="pie"))

    with pytest.raises(DomainValidationError, match="pie"):
        report_rules.validate_widget(widget)


def test_blank_title_is_rejected() -> None:
    visual = replace(report_rules.default_visual(), title="   ")

    with pytest.raises(DomainValidationError, match="title is blank"):
        report_rules.validate_visual(visual)


def test_title_longer_than_the_limit_is_rejected() -> None:
    title = "x" * (report_rules.MAX_TITLE_LENGTH + 1)
    visual = replace(report_rules.default_visual(), title=title)

    with pytest.raises(DomainValidationError, match="81 characters"):
        report_rules.validate_visual(visual)


def test_unknown_palette_is_rejected() -> None:
    widget = replace(
        report_rules.default_widget(), visual=report_rules.WidgetVisual(palette="rainbow")
    )

    with pytest.raises(DomainValidationError, match="rainbow"):
        report_rules.validate_widget(widget)


def test_unknown_sort_is_rejected() -> None:
    widget = replace(report_rules.default_widget(), sort="label_descending")

    with pytest.raises(DomainValidationError, match="label_descending"):
        report_rules.validate_widget(widget)


def test_unknown_filter_field_is_rejected() -> None:
    widget = replace(report_rules.default_widget(), filters=(("owner", ("Ana",)),))

    with pytest.raises(DomainValidationError, match="owner"):
        report_rules.validate_widget(widget)


def test_width_outside_the_grid_is_rejected() -> None:
    widget = replace(report_rules.default_widget(), width=report_rules.MAX_WIDTH + 1)

    with pytest.raises(DomainValidationError, match="5"):
        report_rules.validate_widget(widget)


def test_height_outside_the_grid_is_rejected() -> None:
    widget = replace(report_rules.default_widget(), height=report_rules.MIN_HEIGHT - 1)

    with pytest.raises(DomainValidationError, match="0"):
        report_rules.validate_widget(widget)


def test_opacity_outside_the_range_is_rejected() -> None:
    widget = replace(report_rules.default_widget(), visual=report_rules.WidgetVisual(opacity=101))

    with pytest.raises(DomainValidationError, match="101"):
        report_rules.validate_widget(widget)


def test_border_width_outside_the_range_is_rejected() -> None:
    widget = replace(
        report_rules.default_widget(), visual=report_rules.WidgetVisual(border_width=5)
    )

    with pytest.raises(DomainValidationError, match="5"):
        report_rules.validate_widget(widget)


def test_border_radius_outside_the_range_is_rejected() -> None:
    widget = replace(
        report_rules.default_widget(), visual=report_rules.WidgetVisual(border_radius=3)
    )

    with pytest.raises(DomainValidationError, match="3"):
        report_rules.validate_widget(widget)


def test_colors_are_checked() -> None:
    valid_colors = (
        "#abc",
        "#AABBCC",
        "#aabbccdd",
        "rgb(10, 20, 30)",
        "RGBA(10, 20, 30, 0.5)",
    )
    invalid_colors = ("red", "#12", "rgb(10, 20)", "rgba(10, 20, 30)")

    assert all(report_rules.is_valid_color(color) for color in valid_colors)
    assert not any(report_rules.is_valid_color(color) for color in invalid_colors)

    for attribute in ("background", "border_color", "title_color"):
        visual = replace(report_rules.default_visual(), **{attribute: "red"})

        with pytest.raises(DomainValidationError, match="red"):
            report_rules.validate_visual(visual)


def test_filter_without_values_is_rejected() -> None:
    widget = replace(report_rules.default_widget(), filters=(("status", ()),))

    with pytest.raises(DomainValidationError, match="status"):
        report_rules.validate_widget(widget)


def test_filter_value_longer_than_the_limit_is_rejected() -> None:
    value = "x" * (report_rules.MAX_VALUE_LENGTH + 1)
    widget = replace(report_rules.default_widget(), filters=(("status", (value,)),))

    with pytest.raises(DomainValidationError, match="121 characters"):
        report_rules.validate_widget(widget)


def test_filter_with_too_many_values_is_rejected() -> None:
    values = tuple(str(index) for index in range(report_rules.MAX_FILTER_VALUES + 1))
    widget = replace(report_rules.default_widget(), filters=(("status", values),))

    with pytest.raises(DomainValidationError, match="status"):
        report_rules.validate_widget(widget)


def test_filter_with_a_blank_value_is_rejected() -> None:
    widget = replace(report_rules.default_widget(), filters=(("status", ("open", "  ")),))

    with pytest.raises(DomainValidationError, match="status"):
        report_rules.validate_widget(widget)


def test_repeated_filter_field_is_rejected() -> None:
    widget = replace(
        report_rules.default_widget(),
        filters=(("status", ("open",)), ("status", ("closed",))),
    )

    with pytest.raises(DomainValidationError, match="status"):
        report_rules.validate_widget(widget)


def test_border_side_outside_the_four_is_rejected() -> None:
    visual = replace(report_rules.default_visual(), border_sides=("top", "center"))

    with pytest.raises(DomainValidationError, match="center"):
        report_rules.validate_visual(visual)


def test_repeated_border_side_is_rejected() -> None:
    visual = replace(report_rules.default_visual(), border_sides=("top", "top"))

    with pytest.raises(DomainValidationError, match="top"):
        report_rules.validate_visual(visual)


def test_empty_layout_is_rejected() -> None:
    with pytest.raises(DomainValidationError, match="at least one widget"):
        report_rules.validate_layout([])


def test_layout_with_more_widgets_than_the_limit_is_rejected() -> None:
    widgets = [report_rules.default_widget() for _ in range(report_rules.MAX_WIDGETS + 1)]

    with pytest.raises(DomainValidationError, match="at most 12 widgets"):
        report_rules.validate_layout(widgets)


def test_the_default_board_fits_in_the_limit() -> None:
    assert report_rules.MAX_WIDGETS == 12


def test_unknown_metric_is_rejected_by_the_metric_rules() -> None:
    widget = report_rules.ReportWidget(metric="invented")

    with pytest.raises(DomainValidationError, match="Unknown metric: invented"):
        report_rules.validate_widget(widget)
