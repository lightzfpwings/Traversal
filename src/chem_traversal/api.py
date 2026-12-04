"""Stable facade over the seven initial Traversal modules."""

from __future__ import annotations

from pathlib import Path

from .batch import (
    BatchExecutionConfig,
    BatchExecutionResult,
    JobPreparationConfig,
    JobPreparationResult,
    JobPreparer,
    SequentialBatchRunner,
)
from .modules import (
    DiscoveryConfig,
    DiscoveredFile,
    ExecutionRequest,
    ExecutionResult,
    FileDiscovery,
    LocalCalculationRunner,
    LocalEnvironmentPreflight,
    MultiwfnAnalysisRequest,
    MultiwfnAnalysisResult,
    MultiwfnAnalyzer,
    PreflightConfig,
    PreflightGate,
    PreflightResult,
    ResultParseRequest,
    ResultParseResult,
    ResultParserRunner,
    ResultValidator,
    VmdTachyonRenderer,
    VmdVisualizationRequest,
    VmdVisualizationResult,
    WavefunctionExporter,
    WavefunctionExportRequest,
    WavefunctionExportResult,
)


class Traversal:
    """Direct-call facade that preserves the original module contracts.

    The facade owns no mutable workflow state. Each method delegates to the tested
    implementation from the corresponding ``stepNN`` module and returns its original
    result object. Advanced callers may continue importing those modules directly.
    """

    def discover(self, config: DiscoveryConfig) -> list[DiscoveredFile]:
        """Discover calculation input files without starting external software."""

        return FileDiscovery().discover(config)

    def check_environment(self, config: PreflightConfig) -> PreflightResult:
        """Check one configured scientific executable."""

        return LocalEnvironmentPreflight().check(config)

    def require_environment(
        self,
        results: list[PreflightResult],
        log_path: Path,
        *,
        protected_paths: tuple[Path, ...] = (),
    ) -> None:
        """Apply the original fail-closed preflight gate."""

        PreflightGate().require_ready(results, log_path, protected_paths=protected_paths)

    def run_local(
        self,
        preflight: PreflightResult,
        request: ExecutionRequest,
        validator: ResultValidator,
    ) -> ExecutionResult:
        """Run one local calculation with an explicit result validator."""

        return LocalCalculationRunner().run(preflight, request, validator)

    def prepare_jobs(
        self, config: JobPreparationConfig
    ) -> JobPreparationResult:
        """Copy discovered inputs into deterministic, dedicated job directories."""

        return JobPreparer().prepare(config)

    def run_batch(
        self,
        preflight: PreflightResult,
        preparation: JobPreparationResult,
        config: BatchExecutionConfig,
    ) -> BatchExecutionResult:
        """Run prepared jobs sequentially with an atomically persisted summary."""

        return SequentialBatchRunner().run(preflight, preparation, config)

    def export_wavefunction(
        self,
        request: WavefunctionExportRequest,
    ) -> WavefunctionExportResult:
        """Export and validate a text wavefunction artifact."""

        return WavefunctionExporter().export(request)

    def analyze_multiwfn(
        self,
        request: MultiwfnAnalysisRequest,
    ) -> MultiwfnAnalysisResult:
        """Run a validated Multiwfn command sequence."""

        return MultiwfnAnalyzer().analyze(request)

    def parse_result(self, request: ResultParseRequest) -> ResultParseResult:
        """Run a caller-supplied structured result parser."""

        return ResultParserRunner().parse(request)

    def render_vmd(
        self,
        request: VmdVisualizationRequest,
    ) -> VmdVisualizationResult:
        """Export a VMD/Tachyon visualization using the original renderer."""

        return VmdTachyonRenderer().render(request)


__all__ = ["Traversal"]
