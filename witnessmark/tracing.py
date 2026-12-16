"""Future AGI tracing (traceAI). Every model call, tool call, check and eval is a span.

With FI_API_KEY and FI_SECRET_KEY set, spans go to the Future AGI dashboard. Either way the same
spans are also written to data/traces/, which is what the app's trace view reads.
"""
import json
import os
import threading
from contextlib import contextmanager

from fi_instrumentation import register
from fi_instrumentation.fi_types import ProjectType
from opentelemetry import trace as otel
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from traceai_openai import OpenAIInstrumentor

from .config import DATA

TRACES = DATA / "traces"
CLOUD = bool(os.environ.get("FI_API_KEY") and os.environ.get("FI_SECRET_KEY"))
_lock = threading.Lock()


class LocalExporter(SpanExporter):
    def export(self, spans):
        with _lock:
            for s in spans:
                c = s.get_span_context()
                with open(TRACES / f"{c.trace_id:032x}.jsonl", "a", encoding="utf8") as f:
                    f.write(json.dumps({
                        "id": f"{c.span_id:016x}", "parent": f"{s.parent.span_id:016x}" if s.parent else None, "name": s.name,
                        "start": s.start_time // 1_000_000, "ms": (s.end_time - s.start_time) // 1_000_000,
                        "ok": s.status.status_code.name != "ERROR", "attributes": {k: v for k, v in (s.attributes or {}).items()},
                    }, default=str) + "\n")
        return SpanExportResult.SUCCESS


if CLOUD:
    provider = register(project_name="proof-of-engineering", project_type=ProjectType.OBSERVE, verbose=False)
    provider.add_span_processor(SimpleSpanProcessor(LocalExporter()))
else:
    provider = register(project_name="proof-of-engineering", project_type=ProjectType.OBSERVE, verbose=False, batch=False, span_exporter=LocalExporter())
OpenAIInstrumentor().instrument(tracer_provider=provider)
_tracer = provider.get_tracer("proof-of-engineering")


@contextmanager
def span(name: str, kind: str, input=None, **attrs):
    """kind: AGENT, CHAIN, TOOL, GUARDRAIL or EVALUATOR"""
    with _tracer.start_as_current_span(name) as s:
        s.set_attribute("gen_ai.span.kind", kind)
        if input is not None:
            s.set_attribute("input.value", input if isinstance(input, str) else json.dumps(input, default=str))
        for k, v in attrs.items():
            s.set_attribute(k, v)
        s.out = lambda v: s.set_attribute("output.value", v if isinstance(v, str) else json.dumps(v, default=str))
        yield s


def current_trace_id() -> str:
    return f"{otel.get_current_span().get_span_context().trace_id:032x}"


def read(trace_id: str) -> list:
    f = TRACES / f"{trace_id}.jsonl"
    if not trace_id.isalnum() or not f.exists():
        return []
    return sorted((json.loads(x) for x in f.read_text(encoding="utf8").splitlines()), key=lambda s: s["start"])


def flush():
    provider.force_flush()
