import json
import logging
import os
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from videovaudio import VideoToAudioConverter
ROOT = Path(__file__).resolve().parents[1]

def make_converter(work_dir):
    converter = object.__new__(VideoToAudioConverter)
    converter.SPLIT_HOURS = 10.0
    converter.bitrate = "128k"
    converter.max_workers = 2
    converter.is_running = False
    converter.cancel_requested = False
    converter.active_processes = set()
    converter.process_lock = threading.Lock()
    converter.log_lock = threading.Lock()
    converter.state_lock = threading.Lock()
    converter.resource_metrics_lock = threading.Lock()
    converter.run_resource_metrics = {}
    converter.previous_cpu_times = None
    converter.last_run_summary = {}
    converter.problem_counter = 0
    converter.problem_counts = Counter()
    converter.problem_severity_counts = Counter()
    converter.codex_priorities = {}
    converter.problem_signature_stats = {}
    converter.event_records = {}
    converter.event_status = {}
    converter.process_contexts = {}
    converter.active_state = {}
    converter.session_id = "smoke-session"
    converter.current_run_id = "smoke-run"
    converter.session_started_monotonic = time.monotonic()
    converter.heartbeat_stop_event = threading.Event()
    converter.heartbeat_thread = None
    converter.process_log_counter = 0
    converter.build_id = "smoke-build"
    converter.app_dir = str(ROOT)
    converter.log_dir = str(work_dir / "logs")
    converter.process_output_dir = str(work_dir / "logs" / "process_output")
    converter.problem_log_file = str(work_dir / "logs" / "problems_smoke.jsonl")
    converter.summary_log_file = str(work_dir / "logs" / "summary_smoke.json")
    converter.latest_run_file = str(work_dir / "logs" / "latest_run.json")
    converter.latest_completed_run_file = str(
        work_dir / "logs" / "latest_completed_run.json"
    )
    converter.current_session_file = str(
        work_dir / "logs" / "current_session.json"
    )
    converter.latest_problem_summary_file = str(
        work_dir / "logs" / "latest_problem_summary.md"
    )
    converter.report_file = str(work_dir / "logs" / "report_smoke.md")
    converter.health_history_file = str(work_dir / "logs" / "health_history.jsonl")
    converter.schema_guide_file = str(work_dir / "logs" / "README_FOR_CODEX.md")
    converter.active_state_file = str(work_dir / "logs" / "active_run_state.json")
    converter.log_file = str(work_dir / "logs" / "conversion_smoke.log")
    converter.runtime_context = {"test": True}
    converter.cleanup_stats = {}
    os.makedirs(converter.process_output_dir, exist_ok=True)

    converter.logger = logging.getLogger("videovaudio-smoke")
    converter.logger.handlers.clear()
    converter.logger.propagate = False
    converter.logger.setLevel(logging.INFO)
    handler = logging.FileHandler(converter.log_file, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    converter.logger.addHandler(handler)

    Path(converter.problem_log_file).write_text("", encoding="utf-8")
    converter.ui_after = lambda callback: None
    converter.set_status = lambda message: None
    converter.update_progress = lambda value, text: None
    converter.log_message = lambda message, level="info", persist=True: (
        getattr(converter.logger, level, converter.logger.info)(str(message))
        if persist else None
    )
    return converter
