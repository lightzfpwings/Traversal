"""后处理结果解析的可插拔接口。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from time import monotonic
from typing import Any, Mapping, Optional, Protocol

from .step05_multiwfn_analysis import MultiwfnAnalysisResult


class ResultParseStatus(str, Enum):
    """结果解析阶段的标准状态。"""

    SUCCESS = "success"
    ANALYSIS_REJECTED = "analysis_rejected"
    INVALID_REQUEST = "invalid_request"
    PARSER_FAILED = "parser_failed"
    SERIALIZATION_FAILED = "serialization_failed"


@dataclass(frozen=True)
class ResultParseContext:
    """解析器可用的最小上下文。

    不同计算任务可以读取 `analysis_result.output_files` 中的 CSV、TXT 或
    其他文件。未来的 LLM 解析器也只需要实现同一个接口。
    """

    analysis_result: MultiwfnAnalysisResult
    task_name: str
    metadata: Mapping[str, Any] = field(default_factory=dict)

    @property
    def output_files(self) -> tuple[Path, ...]:
        return self.analysis_result.output_files


@dataclass(frozen=True)
class ParsedResult:
    """解析器返回的标准数据包。"""

    data: Mapping[str, Any]
    artifacts: tuple[Path, ...] = ()
    warnings: tuple[str, ...] = ()


class AnalysisResultParser(Protocol):
    """用户自定义解析器和未来 LLM 解析器都应实现的接口。"""

    def parse(self, context: ResultParseContext) -> ParsedResult:
        """把具体任务的后处理文件转换为结构化结果。"""


@dataclass(frozen=True)
class ResultParseRequest:
    """一次后处理结果解析请求。"""

    analysis_result: MultiwfnAnalysisResult
    parser: AnalysisResultParser
    output_file: Path
    task_name: str = "custom"
    metadata: Mapping[str, Any] = field(default_factory=dict)
    overwrite_output: bool = False

    def __post_init__(self) -> None:
        output_file = Path(self.output_file).expanduser().resolve(strict=False)
        object.__setattr__(self, "output_file", output_file)
        if not self.task_name.strip():
            raise ValueError("解析任务名称不能为空")


@dataclass(frozen=True)
class ResultParseResult:
    """结果解析阶段返回给后续渲染模块的数据契约。"""

    status: ResultParseStatus
    task_name: str
    output_file: Path
    source_files: tuple[Path, ...]
    message: str
    duration_seconds: float
    data: Mapping[str, Any] = field(default_factory=dict)
    artifacts: tuple[Path, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def successful(self) -> bool:
        return self.status is ResultParseStatus.SUCCESS


class ResultParserRunner:
    """执行外部提供的解析器，并保存标准化 JSON 结果。"""

    def parse(self, request: ResultParseRequest) -> ResultParseResult:
        start_clock = monotonic()

        if not request.analysis_result.successful:
            return self._finish(
                request,
                ResultParseStatus.ANALYSIS_REJECTED,
                "Multiwfn 分析未成功，拒绝解析结果",
                start_clock,
            )

        invalid_reason = self._validate_request(request)
        if invalid_reason is not None:
            return self._finish(
                request,
                ResultParseStatus.INVALID_REQUEST,
                invalid_reason,
                start_clock,
            )

        context = ResultParseContext(
            analysis_result=request.analysis_result,
            task_name=request.task_name,
            metadata=request.metadata,
        )
        try:
            parsed = request.parser.parse(context)
        except Exception as error:
            return self._finish(
                request,
                ResultParseStatus.PARSER_FAILED,
                f"结果解析器执行失败：{error}",
                start_clock,
            )

        try:
            payload = self._build_payload(request, parsed, start_clock)
            encoded = json.dumps(payload, ensure_ascii=False, indent=2)
        except (TypeError, ValueError) as error:
            return self._finish(
                request,
                ResultParseStatus.SERIALIZATION_FAILED,
                f"解析结果无法写入 JSON：{error}",
                start_clock,
                parsed,
            )

        request.output_file.parent.mkdir(parents=True, exist_ok=True)
        request.output_file.write_text(encoded + "\n", encoding="utf-8")
        return self._finish(
            request,
            ResultParseStatus.SUCCESS,
            "结果解析完成",
            start_clock,
            parsed,
        )

    @staticmethod
    def _validate_request(request: ResultParseRequest) -> Optional[str]:
        if request.output_file.exists() and request.output_file.is_dir():
            return f"解析输出路径不能是目录：{request.output_file}"
        protected_sources = {
            *(
                path.expanduser().resolve(strict=False)
                for path in request.analysis_result.output_files
            ),
            request.analysis_result.log_file.expanduser().resolve(strict=False),
            request.analysis_result.command_file.expanduser().resolve(strict=False),
            request.analysis_result.summary_file.expanduser().resolve(strict=False),
        }
        if request.output_file in protected_sources:
            return f"解析输出不能覆盖分析输入或审计文件：{request.output_file}"
        if request.output_file.exists() and not request.overwrite_output:
            return f"解析输出已经存在，且未允许覆盖：{request.output_file}"
        missing_sources = [
            path for path in request.analysis_result.output_files if not path.is_file()
        ]
        if missing_sources:
            return "分析输出文件不存在：" + ", ".join(
                str(path) for path in missing_sources
            )
        return None

    @staticmethod
    def _build_payload(
        request: ResultParseRequest,
        parsed: ParsedResult,
        start_clock: float,
    ) -> dict[str, Any]:
        return {
            "status": ResultParseStatus.SUCCESS.value,
            "task_name": request.task_name,
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "duration_seconds": round(monotonic() - start_clock, 6),
            "source_files": [str(path) for path in request.analysis_result.output_files],
            "analysis_summary_file": str(request.analysis_result.summary_file),
            "metadata": dict(request.metadata),
            "data": dict(parsed.data),
            "artifacts": [str(path) for path in parsed.artifacts],
            "warnings": list(parsed.warnings),
        }

    @staticmethod
    def _finish(
        request: ResultParseRequest,
        status: ResultParseStatus,
        message: str,
        start_clock: float,
        parsed: Optional[ParsedResult] = None,
    ) -> ResultParseResult:
        parsed = parsed or ParsedResult(data={})
        return ResultParseResult(
            status=status,
            task_name=request.task_name,
            output_file=request.output_file,
            source_files=request.analysis_result.output_files,
            message=message,
            duration_seconds=monotonic() - start_clock,
            data=parsed.data,
            artifacts=parsed.artifacts,
            warnings=parsed.warnings,
        )
