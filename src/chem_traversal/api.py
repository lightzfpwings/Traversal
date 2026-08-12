"""Stable direct-call facade over the Traversal prototype and legacy modules."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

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
    WavefunctionFileValidator,
)
from .orchestration import (
    PrototypeWorkflow,
    PrototypeWorkflowConfig,
    PrototypeWorkflowResult,
)


class Traversal:
    """Stateless public facade for direct Python calls.

    ``run`` exposes the current discovery-to-state prototype. The remaining methods
    preserve direct access to the seven tested legacy modules without exposing their
    physical ``stepNN`` file layout.
    """

    def run(self, config: PrototypeWorkflowConfig) -> PrototypeWorkflowResult:
        """Run the current versioned workflow in dry-run or execute mode."""

        return PrototypeWorkflow().run(config)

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
    ) -> None:
        """Apply the fail-closed environment gate."""

        PreflightGate().require_ready(results, log_path)

    def run_local(
        self,
        preflight: PreflightResult,
        request: ExecutionRequest,
        validator: ResultValidator,
    ) -> ExecutionResult:
        """Run one local calculation with an explicit result validator."""

        return LocalCalculationRunner().run(preflight, request, validator)

    def export_wavefunction(
        self,
        request: WavefunctionExportRequest,
        validator: Optional[WavefunctionFileValidator] = None,
    ) -> WavefunctionExportResult:
        """Export and validate a text wavefunction artifact."""

        return WavefunctionExporter().export(request, validator)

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
        """Export a VMD/Tachyon visualization using the tested renderer."""

        return VmdTachyonRenderer().render(request)


__all__ = ["Traversal"]
