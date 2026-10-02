"""Providers de dependencias. Las implementaciones se cablean en `main.create_app`."""

from typing import Annotated

from fastapi import Depends, Request

from moveeasy.application.analyze_room import AnalyzeRoom
from moveeasy.application.estimate_packing import EstimatePacking
from moveeasy.application.ports import (
    CatalogRepository,
    ImageSanitizer,
    PackingRulesRepository,
    ReadinessProbe,
    VisionAnalyzer,
)


def get_catalog_repository(request: Request) -> CatalogRepository:
    repository: CatalogRepository = request.app.state.catalog_repository
    return repository


def get_image_sanitizer(request: Request) -> ImageSanitizer:
    sanitizer: ImageSanitizer = request.app.state.image_sanitizer
    return sanitizer


def get_vision_analyzer(request: Request) -> VisionAnalyzer:
    analyzer: VisionAnalyzer = request.app.state.vision_analyzer
    return analyzer


def get_analyze_room(
    sanitizer: Annotated[ImageSanitizer, Depends(get_image_sanitizer)],
    analyzer: Annotated[VisionAnalyzer, Depends(get_vision_analyzer)],
    catalog_repository: Annotated[CatalogRepository, Depends(get_catalog_repository)],
) -> AnalyzeRoom:
    return AnalyzeRoom(sanitizer, analyzer, catalog_repository)


def get_packing_rules_repository(request: Request) -> PackingRulesRepository:
    repository: PackingRulesRepository = request.app.state.packing_rules_repository
    return repository


def get_estimate_packing(
    rules_repository: Annotated[PackingRulesRepository, Depends(get_packing_rules_repository)],
    catalog_repository: Annotated[CatalogRepository, Depends(get_catalog_repository)],
) -> EstimatePacking:
    return EstimatePacking(rules_repository, catalog_repository)


def get_readiness_probe(request: Request) -> ReadinessProbe:
    probe: ReadinessProbe = request.app.state.readiness_probe
    return probe
