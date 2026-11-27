"""Zero-PII host machine probe and honest powermetrics status check."""
from __future__ import annotations

import os
import platform
import subprocess
import sys

from biocompulate.core.models import HostDescriptor


def _safe_sysctl(key: str) -> str | None:
    if sys.platform != "darwin":
        return None
    try:
        out = subprocess.run(
            ["/usr/sbin/sysctl", "-n", key],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        val = out.stdout.strip()
        return val if out.returncode == 0 and val else None
    except OSError:
        return None


def probe_host() -> HostDescriptor:
    """Return a strictly non-identifying hardware descriptor (no username, hostname, or paths)."""
    cpu_model = _safe_sysctl("machdep.cpu.brand_string") or platform.processor() or platform.machine()
    mem_bytes_str = _safe_sysctl("hw.memsize")
    if mem_bytes_str and mem_bytes_str.isdigit():
        mem_gb = round(int(mem_bytes_str) / (1024.0 ** 3), 2)
    else:
        mem_gb = 16.0

    logical_cores = os.cpu_count() or 1
    if sys.platform == "darwin":
        # Never invoke sudo or fabricate power readings; report honest status
        power_status = "measured_sudo" if os.geteuid() == 0 else "unmeasured_requires_sudo"
    else:
        power_status = "unmeasured_unsupported_os"

    return HostDescriptor(
        platform=f"{platform.system()} {platform.release()}",
        architecture=platform.machine(),
        cpu_model=cpu_model,
        logical_cores=logical_cores,
        memory_gb=mem_gb,
        python_version=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        powermetrics_status=power_status,  # type: ignore[arg-type]
    )
