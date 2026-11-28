"""System & Docker resource monitoring."""

from dataclasses import dataclass

import psutil

try:
    import docker
    from docker.errors import DockerException
except ImportError:
    docker = None
    DockerException = Exception


@dataclass
class ResourceStats:
    cpu_percent: float = 0.0
    ram_used_mb: float = 0.0
    ram_total_mb: float = 0.0
    ram_percent: float = 0.0
    docker_mem_mb: float = 0.0
    docker_running: int = 0
    docker_total: int = 0


def collect_stats() -> ResourceStats:
    stats = ResourceStats()

    try:
        mem = psutil.virtual_memory()
        stats.ram_used_mb = mem.used / (1024 * 1024)
        stats.ram_total_mb = mem.total / (1024 * 1024)
        stats.ram_percent = mem.percent
        stats.cpu_percent = psutil.cpu_percent(interval=None)
    except Exception:
        pass

    if docker is None:
        return stats

    try:
        client = docker.from_env()
        containers = client.containers.list(
            all=True, filters={"label": "vpp.managed=true"}
        )
        stats.docker_total = len(containers)
        mem_total = 0.0
        running = 0
        for c in containers:
            if c.status == "running":
                running += 1
                try:
                    s = c.stats(stream=False)
                    usage = s.get("memory_stats", {}).get("usage", 0)
                    mem_total += usage / (1024 * 1024)
                except Exception:
                    pass
        stats.docker_running = running
        stats.docker_mem_mb = mem_total
    except Exception:
        pass

    return stats
