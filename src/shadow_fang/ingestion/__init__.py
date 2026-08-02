"""Durable streaming ingestion pipeline."""

from .pipeline import IngestionResult, ingest_file

__all__ = ["IngestionResult", "ingest_file"]
