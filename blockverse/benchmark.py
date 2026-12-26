"""Times one production and records peak memory against the plan's budget (section 3.5)."""
import argparse
import json
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUDGET = {'render_seconds_per_30s': 60, 'total_seconds': 180, 'peak_vram_mib': 3072,
          'peak_ram_increase_mib': 8192, 'draw_calls': 100, 'triangles': 100_000}


def vram_mib():
    try:
        return int(subprocess.check_output(
            ['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
            text=True, timeout=5, stderr=subprocess.DEVNULL).splitlines()[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


class Monitor:
    """Samples whole-machine memory, so Ollama and Chrome are both included."""

    def __enter__(self):
        import psutil
        self.ram = lambda: psutil.virtual_memory().used // 2**20
        self.base_ram, self.base_vram = self.ram(), vram_mib()
        self.peak_ram, self.peak_vram = self.base_ram, self.base_vram
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._poll, daemon=True)
        self.thread.start()
        return self

    def _poll(self):
        while not self.stop.wait(.2):
            self.peak_ram = max(self.peak_ram, self.ram())
            now = vram_mib()
            if now is not None:
                self.peak_vram = max(self.peak_vram or 0, now)

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()


def over_budget(measured):
    return [f'{key}: {measured[key]} (budget {limit})' for key, limit in BUDGET.items()
            if measured.get(key) is not None and measured[key] > limit]


def main(argv=None):
    from .pipeline import build_parser, run
    parser = argparse.ArgumentParser(prog='blockverse benchmark', description=__doc__,
                                     epilog='Other options are passed to generate.')
    parser.add_argument('--report', default='dist/benchmark.json')
    args, rest = parser.parse_known_args(argv)
    generate = build_parser().parse_args(rest)
    generate.idea = generate.idea_option or generate.idea
    if not generate.plan and not generate.idea:
        generate.plan = str(ROOT / 'examples/dialogue_plan.json')
    if generate.output == 'dist/short.mp4':
        generate.output = 'dist/benchmark.mp4'
    with Monitor() as monitor:
        start = time.perf_counter()
        result = run(generate)
        total = time.perf_counter() - start
    if not result:
        parser.error('benchmark needs a cast-and-beats plan or an idea (and no --dry-run)')
    measured = {
        'total_seconds': round(total, 1),
        'video_seconds': result['video_seconds'],
        'stage_seconds': result['timings'],
        'render_seconds_per_30s': round(result['timings']['render'] * 30 / result['video_seconds'], 1),
        'peak_vram_mib': monitor.peak_vram,
        'vram_increase_mib': None if monitor.base_vram is None else monitor.peak_vram - monitor.base_vram,
        'peak_ram_increase_mib': monitor.peak_ram - monitor.base_ram,
        'draw_calls': result['draw_calls'], 'triangles': result['triangles'],
        'gpu': result['gpu'], 'encoder': result['encoder'],
    }
    measured['over_budget'] = over_budget(measured)
    report = Path(args.report)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(measured, indent=2), encoding='utf-8')
    print(json.dumps(measured, indent=2))
