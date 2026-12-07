"""Lightweight observability: in-process metrics plus structured trace events.

Deliberately dependency-free so the platform exports Prometheus text from ``GET /metrics``
without dragging an OTel collector into every deployment. Span events are emitted as structured
logs and can be forwarded to OpenTelemetry or Langfuse by the host platform (see
``documentation/09-evaluation-and-observability.md``).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from llmteam.logging import get_logger

log = get_logger(__name__)


@dataclass(slots=True)
class _Metric:
    kind: str
    help: str
    values: dict[tuple[tuple[str, str], ...], float] = field(default_factory=dict)


class Metrics:
    """A tiny thread-safe metrics registry (counters, gauges and histograms)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._metrics: dict[str, _Metric] = {}

    def _get(self, name: str, kind: str, help_text: str) -> _Metric:
        metric = self._metrics.get(name)
        if metric is None:
            metric = _Metric(kind=kind, help=help_text)
            self._metrics[name] = metric
        return metric

    def incr(self, name: str, value: float = 1.0, **labels: str) -> None:
        with self._lock:
            metric = self._get(name, "counter", name.replace("_", " "))
            key = tuple(sorted((str(k), str(v)) for k, v in labels.items()))
            metric.values[key] = metric.values.get(key, 0.0) + value

    def observe(self, name: str, value: float, **labels: str) -> None:
        """Record a sample; ``_sum``/``_count`` suffixes make it Prometheus-compatible."""
        with self._lock:
            for suffix in ("_sum", "_count"):
                metric = self._get(f"{name}{suffix}", "counter", name.replace("_", " "))
                key = tuple(sorted((str(k), str(v)) for k, v in labels.items()))
                add = value if suffix == "_sum" else 1.0
                metric.values[key] = metric.values.get(key, 0.0) + add

    def gauge(self, name: str, value: float, **labels: str) -> None:
        with self._lock:
            metric = self._get(name, "gauge", name.replace("_", " "))
            key = tuple(sorted((str(k), str(v)) for k, v in labels.items()))
            metric.values[key] = value

    def render_prometheus(self) -> str:
        """Render the registry in Prometheus text exposition format."""
        lines: list[str] = []
        with self._lock:
            for name, metric in sorted(self._metrics.items()):
                lines.append(f"# HELP {name} {metric.help}")
                lines.append(f"# TYPE {name} {metric.kind}")
                if not metric.values:
                    lines.append(f"{name} 0")
                for key, value in sorted(metric.values.items()):
                    labels = ",".join(f'{k}="{v}"' for k, v in key)
                    suffix = f"{{{labels}}}" if labels else ""
                    lines.append(f"{name}{suffix} {value}")
        return "\n".join(lines) + "\n"

    def snapshot(self) -> dict[str, float]:
        with self._lock:
            return {
                name: sum(metric.values.values()) if metric.values else 0.0
                for name, metric in self._metrics.items()
            }


METRICS = Metrics()


@contextmanager
def span(name: str, **attributes: object) -> Iterator[dict[str, object]]:
    """Time an operation, log it and feed the metrics registry."""
    started = time.perf_counter()
    payload: dict[str, object] = dict(attributes)
    try:
        yield payload
        status = "ok"
    except Exception:
        status = "error"
        raise
    finally:
        elapsed_ms = (time.perf_counter() - started) * 1000
        log.info("span", span=name, status=status, duration_ms=round(elapsed_ms, 2), **payload)
        METRICS.incr("llmteam_span_total", status=status, span=name)
        METRICS.observe("llmteam_span_duration_ms", elapsed_ms, span=name)
