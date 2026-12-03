"""Memoria del proceso y del contenedor, solo para medir (B2 de E5-A).

Lee lo que el sistema operativo expone, sin cambiar ningun limite. Cada
valor esta en KiB y es ``None`` si no se puede leer: Windows y macOS no
tienen ``/proc``; un contenedor puede no exponer su cgroup (en Cloud Run,
el entorno de primera generacion corre sobre gVisor, que emula ``/proc`` y
puede no tener los archivos del cgroup). Nunca falla: una medicion que no
se puede tomar no cambia el resultado de la operacion medida.
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROC = Path("/proc/self/status")
# cgroup v2 y v1: (actual, pico, limite).
_CGROUP_V2 = (
    Path("/sys/fs/cgroup/memory.current"),
    Path("/sys/fs/cgroup/memory.peak"),
    Path("/sys/fs/cgroup/memory.max"),
)
_CGROUP_V1 = (
    Path("/sys/fs/cgroup/memory/memory.usage_in_bytes"),
    Path("/sys/fs/cgroup/memory/memory.max_usage_in_bytes"),
    Path("/sys/fs/cgroup/memory/memory.limit_in_bytes"),
)
# Un limite de cgroup "sin limite" se informa como un numero enorme.
_SIN_LIMITE = 1 << 60


def pico_del_proceso_kb() -> int | None:
    """El pico de memoria residente de este proceso (``ru_maxrss``)."""
    try:
        import resource
    except ImportError:
        return None
    try:
        pico = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except (OSError, ValueError):
        return None
    # Linux informa KiB; macOS, bytes.
    return pico // 1024 if sys.platform == "darwin" else pico


def _proc_status(rutas: Path = _PROC) -> dict[str, int]:
    try:
        texto = rutas.read_text(encoding="ascii", errors="replace")
    except OSError:
        return {}
    valores: dict[str, int] = {}
    for linea in texto.splitlines():
        clave, _, resto = linea.partition(":")
        if clave in ("VmRSS", "VmHWM"):
            partes = resto.split()
            if partes and partes[0].isdigit():
                valores[clave] = int(partes[0])
    return valores


def _bytes_a_kb(ruta: Path) -> int | None:
    try:
        texto = ruta.read_text(encoding="ascii").strip()
    except OSError:
        return None
    if not texto.isdigit():
        return None  # "max": sin limite
    valor = int(texto)
    if valor >= _SIN_LIMITE:
        return None
    return valor // 1024


def _cgroup(rutas) -> tuple[int | None, int | None, int | None]:
    return tuple(_bytes_a_kb(r) for r in rutas)  # type: ignore[return-value]


def memoria_actual(
    *,
    proc: Path = _PROC,
    cgroup_v2=_CGROUP_V2,
    cgroup_v1=_CGROUP_V1,
) -> dict[str, int | None]:
    """Memoria de este proceso y de su contenedor, en KiB."""
    proceso = _proc_status(proc)
    actual, pico, limite = _cgroup(cgroup_v2)
    if actual is None:
        actual, pico, limite = _cgroup(cgroup_v1)
    return {
        "backend_rss_kb": proceso.get("VmRSS"),
        "backend_pico_kb": proceso.get("VmHWM") or pico_del_proceso_kb(),
        "contenedor_actual_kb": actual,
        "contenedor_pico_kb": pico,
        "contenedor_limite_kb": limite,
    }


__all__ = ["memoria_actual", "pico_del_proceso_kb"]
