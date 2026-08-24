"""Reporting (plots + HTML)."""
from .plots import generate_plots
from .html_report import render_html_report, render_json_report

__all__ = ["generate_plots", "render_html_report", "render_json_report"]
