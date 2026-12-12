"""OllamaRuntime — the first shipped runtime adapter.

Implements ``RuntimePort`` for Ollama. Uses the optional ``ollama`` SDK when
available; otherwise talks to the Ollama HTTP API directly. Never imports the
SDK at module load (keeps base install light). See Architecture.md §4/§14.
"""

from __future__ import annotations

import time
from typing import Any, List, Optional

from modeldock.adapters.runtimes.base import BaseRuntime
from modeldock.common.errors import (
    DownloadError,
    ModelDockError,
    ModelNotInstalledError,
    RuntimeUnavailableError,
)
from modeldock.domain.model import Device, ModelRef, RuntimeBackend
from modeldock.ports.runtime import PullResult, RunResult

_OLLAMA_DEFAULT_HOST = "http://localhost:11434"

# Environment overrides, highest precedence first. OLLAMA_HOST is Ollama's own
# convention; MODELDOCK_OLLAMA_HOST is the ModelDock-namespaced form set by
# ``Settings.ollama_host``.
_HOST_ENV_VARS = ("MODELDOCK_OLLAMA_HOST", "OLLAMA_HOST")

# Probed in order when no host is configured (see the LM Studio adapter for
# why each address is here).
_HOST_CANDIDATES = (
    "http://localhost:11434",
    "http://127.0.0.1:11434",
    "http://host.docker.internal:11434",
)

# Ollama's root endpoint answers 200 with "Ollama is running".
_PROBE_PATH = "/"
_PULL_VERIFY_BACKOFF_SECONDS = 0.1
_PULL_VERIFY_ATTEMPTS = 10
_CLIENT_TIMEOUT_SECONDS = 30.0


class OllamaRuntime(BaseRuntime):
    """Runtime adapter for Ollama."""

    backend: RuntimeBackend = RuntimeBackend.OLLAMA

    def __init__(self, host: Optional[str] = None) -> None:
        super().__init__()
        # Host is resolved at client-build time so overrides always apply,
        # even if is_available() was probed earlier.
        self._host = host
        self._client: Any = None

    # --- internal helpers -------------------------------------------------

    def _resolve_host(self) -> str:
        """Resolve the daemon base URL.

        Precedence: explicit arg (config) > MODELDOCK_OLLAMA_HOST >
        OLLAMA_HOST > auto-discovery across the known local addresses >
        ``http://localhost:11434``. See ``BaseRuntime.resolve_host``.
        """
        return self.resolve_host(
            explicit=self._host,
            env_vars=_HOST_ENV_VARS,
            default=_OLLAMA_DEFAULT_HOST,
            candidates=_HOST_CANDIDATES,
            probe_path=_PROBE_PATH,
        )

    def _ensure_client(self) -> Any:
        """Lazily build an ollama.Client; raise if the SDK is missing."""
        if self._client is not None:
            return self._client
        try:
            import ollama
        except ImportError as exc:  # optional extra
            raise RuntimeUnavailableError(
                "ollama",
                hint="Install the SDK with `pip install modeldock[ollama]`.",
            ) from exc
        try:
            self._client = ollama.Client(host=self._resolve_host(), timeout=_CLIENT_TIMEOUT_SECONDS)
        except Exception as exc:  # pragma: no cover - defensive
            raise RuntimeUnavailableError(
                "ollama",
                hint=f"Failed to build Ollama client: {exc}",
            ) from exc
        return self._client

    def _check_available(self) -> bool:
        """True if the daemon is reachable.

        Raises ``RuntimeUnavailableError`` when the SDK itself is missing
        (that is a setup problem, not a "daemon down" condition) so callers can
        present the right fix. Returns False only when the daemon is installed
        but not running / unreachable.
        """
        try:
            client = self._ensure_client()
            client.list()
            return True
        except RuntimeUnavailableError:
            # SDK missing is a setup problem, but is_available() is a boolean
            # probe: report unavailable rather than raising here. Explicit
            # operations (pull/remove/list_installed) still raise via
            # _ensure_client so the user gets the actionable hint.
            return False
        except Exception:
            return False

    def _parse_model_name(self, entry: Any) -> str:
        """Extract a model name from a list() entry (object or dict)."""
        if hasattr(entry, "model"):
            return str(entry.model)
        if isinstance(entry, dict):
            return entry.get("name") or entry.get("model") or ""
        return ""

    # --- RuntimePort hooks ------------------------------------------------

    def list_installed(self) -> List[ModelRef]:
        """Return locally installed models.

        Raises a typed error when the SDK is missing or the daemon is
        unreachable — we must not silently report an empty list, because that
        would make ``is_installed`` lie and cause needless re-pulls.
        """
        client = self._ensure_client()
        try:
            response = client.list()
        except RuntimeUnavailableError:
            # SDK missing is a setup problem — surface the actionable error.
            raise
        except Exception:
            # Daemon down / unreachable is an expected offline state, not an
            # error: report an empty list so installed()/list degrade cleanly.
            return []
        if isinstance(response, dict):
            models = response.get("models", [])
        else:
            models = getattr(response, "models", [])
        refs: List[ModelRef] = []
        for entry in models:
            name = self._parse_model_name(entry)
            if not name:
                continue
            ref = ModelRef.parse(name, backend=RuntimeBackend.OLLAMA)
            refs.append(ref)
        return refs

    def _do_pull(self, ref: ModelRef, progress: Any) -> PullResult:
        client = self._ensure_client()
        if progress is not None:
            progress.start(total=0, desc=f"Pulling {ref.qualified_name()}")
        total_bytes = 0
        try:
            stream = client.pull(ref.qualified_name(), stream=True)
            for event in stream:
                total_bytes = self._report_progress(event, progress, total_bytes)
        except TypeError:
            # Older SDK without stream support: blocking single call.
            client.pull(ref.qualified_name())
        except ModelDockError:
            raise
        except Exception as exc:
            raise DownloadError(ref.name, reason=str(exc)) from exc
        return self._verify_pull(ref, progress, total_bytes)

    def _report_progress(self, event: Any, progress: Any, total_bytes: int) -> int:
        """Consume one streamed pull event, updating progress. Return bytes."""
        status = getattr(event, "status", None)
        if status is None and isinstance(event, dict):
            status = event.get("status")
        completed = getattr(event, "completed", None)
        if completed is None and isinstance(event, dict):
            completed = event.get("completed")
        total = getattr(event, "total", None)
        if total is None and isinstance(event, dict):
            total = event.get("total")
        if progress is not None and completed is not None:
            # Re-base the bar to the running total so it reflects real bytes.
            if total:
                progress.start(total=total, desc="Pulling")
            progress.update(advance=int(completed) - total_bytes)
        if completed is not None:
            return int(completed)
        return total_bytes

    def _verify_pull(self, ref: ModelRef, progress: Any, total_bytes: int) -> PullResult:
        for _ in range(_PULL_VERIFY_ATTEMPTS):
            if self.is_installed(ref):
                if progress is not None:
                    progress.finish(desc=f"Pulled {ref.qualified_name()}")
                return PullResult(ref=ref, success=True, bytes_downloaded=total_bytes)
            time.sleep(_PULL_VERIFY_BACKOFF_SECONDS)
        if progress is not None:
            progress.finish(desc=f"Pull failed: {ref.qualified_name()}")
        return PullResult(
            ref=ref,
            success=False,
            error=f"{ref.qualified_name()} not listed after pull",
        )

    def _get_client(self, ref: ModelRef) -> Any:
        return self._ensure_client()

    def remove(self, ref: ModelRef) -> None:
        # Cloud/subscription models are not managed by the local runtime; a
        # delete call would block on the remote service. Fail fast instead.
        if ref.is_cloud:
            raise DownloadError(
                ref.name,
                reason=(
                    f"{ref.qualified_name()} is a cloud/subscription model and "
                    "cannot be removed locally."
                ),
            )
        client = self._ensure_client()
        try:
            client.delete(ref.qualified_name())
        except ModelDockError:
            raise
        except Exception as exc:
            raise DownloadError(
                ref.name,
                reason=f"Failed to remove model: {exc}",
            ) from exc

    def run(self, ref: ModelRef, prompt: Optional[str] = None, **opts: Any) -> RunResult:
        """Run an interactive session, streaming tokens to stdout.

        When ``prompt`` is given, runs a single completion and returns. When
        ``prompt`` is ``None``, drops into a read-eval-print loop reading lines
        from stdin until EOF or a quit command. Requires the model to be
        installed locally.
        """
        if not self.is_installed(ref):
            raise ModelNotInstalledError(ref.qualified_name())
        client = self._ensure_client()
        if prompt is not None:
            return self._run_single(client, ref, prompt, **opts)
        return self._run_repl(client, ref, **opts)

    def _run_single(self, client: Any, ref: ModelRef, prompt: str, **opts: Any) -> RunResult:
        """Run one completion and stream tokens to stdout."""
        try:
            stream = client.generate(ref.qualified_name(), prompt=prompt, stream=True, **opts)
            completion_tokens = 0
            for event in stream:
                token = self._extract_token(event)
                if token:
                    completion_tokens += 1
                    self._write(token)
            self._write("\n")
            return RunResult(
                ref=ref, success=True, prompt_tokens=0, completion_tokens=completion_tokens
            )
        except ModelDockError:
            raise
        except Exception as exc:
            return RunResult(ref=ref, success=False, error=str(exc))

    def _run_repl(self, client: Any, ref: ModelRef, **opts: Any) -> RunResult:
        """Interactive read-eval-print loop until EOF or a quit command."""
        import sys

        completion_tokens = 0
        self._write(f">>> {ref.qualified_name()} (type 'exit' or Ctrl-D to quit)\n")
        while True:
            try:
                line = sys.stdin.readline()
            except EOFError:
                break
            if not line:
                break
            text = line.rstrip("\n")
            if text.strip().lower() in {"exit", "quit", "/exit", "/quit"}:
                break
            if not text.strip():
                continue
            result = self._run_single(client, ref, text, **opts)
            if not result.success:
                return result
            completion_tokens += result.completion_tokens
        return RunResult(ref=ref, success=True, completion_tokens=completion_tokens)

    @staticmethod
    def _extract_token(event: Any) -> str:
        """Pull the incremental token text out of a streamed generate event."""
        if hasattr(event, "response"):
            return str(getattr(event, "response", "") or "")
        if isinstance(event, dict):
            return str(event.get("response", "") or "")
        return ""

    @staticmethod
    def _write(text: str) -> None:
        """Write text to stdout without an implicit newline."""
        import sys

        sys.stdout.write(text)
        sys.stdout.flush()

    # --- device / status --------------------------------------------------

    def _detect_device(self) -> Device:
        """Detect GPU vs CPU execution from ``ollama ps`` VRAM usage.

        Ollama reports ``size_vram`` for each loaded model. A positive value
        means the model is resident on the GPU; zero/None means CPU execution.
        When no model is loaded we cannot tell, so report ``UNKNOWN``.
        """
        try:
            client = self._ensure_client()
            response = client.ps()
        except Exception:
            # Device detection is best-effort; never fail the status probe.
            return Device.UNKNOWN
        models = self._extract_ps_models(response)
        if not models:
            return Device.UNKNOWN
        for entry in models:
            vram = self._extract_size_vram(entry)
            if vram and int(vram) > 0:
                return Device.GPU
        return Device.CPU

    @staticmethod
    def _extract_ps_models(response: Any) -> List[Any]:
        """Pull the ``models`` list out of a ps() response (object or dict)."""
        if hasattr(response, "models"):
            return list(getattr(response, "models", []) or [])
        if isinstance(response, dict):
            return list(response.get("models", []) or [])
        return []

    @staticmethod
    def _extract_size_vram(entry: Any) -> int:
        """Extract ``size_vram`` (VRAM bytes) from a ps() model entry."""
        if hasattr(entry, "size_vram"):
            return int(entry.size_vram or 0)
        if isinstance(entry, dict):
            return int(entry.get("size_vram") or 0)
        return 0


__all__ = ["OllamaRuntime"]
