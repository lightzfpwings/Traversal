"""未来 LLM 提供器使用的受限外部接口契约。

当前开发版只定义接口，不包含模型调用，也不允许 LLM 直接执行命令或修改状态。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol


LLM_PROPOSAL_SCHEMA_VERSION = "llm-proposal-1"


@dataclass(frozen=True)
class LlmProposal:
    """LLM 只能返回待校验提案，不能返回可直接执行的副作用。"""

    provider: str
    kind: str
    payload: Mapping[str, Any]
    evidence: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    schema_version: str = LLM_PROPOSAL_SCHEMA_VERSION


class WorkflowIntentProvider(Protocol):
    def propose(self, intent: str, context: Mapping[str, Any]) -> LlmProposal:
        """把自然语言需求转换为待校验的工作流提案。"""


class FailureDiagnosisProvider(Protocol):
    def diagnose(
        self, log_files: tuple[Path, ...], context: Mapping[str, Any]
    ) -> LlmProposal:
        """根据日志提出失败分类和恢复建议。"""


class ResultExtractionProvider(Protocol):
    def extract(
        self, source_files: tuple[Path, ...], context: Mapping[str, Any]
    ) -> LlmProposal:
        """从任务特有输出提出结构化结果。"""


class VisualizationSpecProvider(Protocol):
    def propose(
        self, structured_data: Mapping[str, Any], context: Mapping[str, Any]
    ) -> LlmProposal:
        """生成待模板验证的可视化规格，而不是原始 Tcl/Shell。"""


__all__ = [
    "FailureDiagnosisProvider",
    "LLM_PROPOSAL_SCHEMA_VERSION",
    "LlmProposal",
    "ResultExtractionProvider",
    "VisualizationSpecProvider",
    "WorkflowIntentProvider",
]
