"""Regression gates for the December production log defects."""
import json
import logging
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import Mock
from videovaudio import VideoToAudioConverter
from test_audio_regressions import Harness
import test_audio_run_regressions as run_tests

class ProductionRegressions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_clean_probe_stdout_under_concurrency(self):
        from concurrent.futures import ThreadPoolExecutor
        app = object.__new__(VideoToAudioConverter)
        app.process_output_dir = str(self.root)
        app.process_lock = threading.Lock()
        app.active_processes = set()
        app.process_contexts = {}
        app.cancel_requested = False
        app.logger = logging.getLogger("probe-test")
        app.update_active_state = Mock()
        app.write_problem = Mock()
        src = self.root / "sample.wav"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=duration=0.1",str(src)], check=True)
        cmd = ["ffprobe","-v","error","-show_format","-of","json",str(src)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: app.run_process(cmd,operation="ffprobe_test"), range(12)))
        for result in results:
            self.assertEqual(result.returncode, 0)
            self.assertGreater(float(json.loads(result.stdout)["format"]["duration"]), 0)
        self.assertFalse(app.active_processes)
        self.assertFalse(app.process_contexts)

    def test_runtime_identity_from_real_module_directory(self):
        app = object.__new__(VideoToAudioConverter)
        app.app_dir = str(Path(__file__).resolve().parents[1] / "videovaudio")
        identity = app.get_source_identity()
        self.assertRegex(identity["sha256"], r"^[0-9a-f]{64}$")
        self.assertIn("videovaudio/audio/file_conversion.py", identity["files"])

    def test_duration_repair_before_publication(self):
        app = Harness()
        src = self.root / "input.mp4"
        src.write_bytes(b"input")
        out = self.root / "out"
        stage = self.root / "stage"
        out.mkdir()
        stage.mkdir()
        calls = []
        def run(cmd, **kwargs):
            calls.append(cmd)
            Path(cmd[-1]).write_bytes(b"candidate")
            return subprocess.CompletedProcess(cmd,0,"","")
        app.run_process = run
        app.get_audio_info = lambda p: {"duration_seconds": 100 if Path(p)==src or len(calls)>1 else 80, "duration_source":"stream","sample_rate_hz":44100,"channels":2}
        result = app.convert_single_file((0,str(src),str(stage),str(out),0))
        self.assertTrue(result["success"],result)
        self.assertEqual(len(calls),2)
        self.assertIn("async=1",calls[1][calls[1].index("-af")+1])

    def test_real_timestamp_gap_is_repaired(self):
        app = Harness()
        src = self.root / "gap.m4a"
        stage = self.root / "stage"
        out = self.root / "out"
        stage.mkdir()
        out.mkdir()
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i",
                        "sine=frequency=440:duration=10","-af",
                        r"asetpts=PTS+if(gte(T\,3)\,8/TB\,0)","-c:a","aac",str(src)],
                       check=True,capture_output=True,timeout=30)
        app.run_process = lambda cmd, **kw: subprocess.run(cmd,capture_output=True,text=True,timeout=30)
        source_duration = app.get_audio_info(str(src))["duration_seconds"]
        self.assertGreater(source_duration,17)
        result = app.convert_single_file((0,str(src),str(stage),str(out),0))
        self.assertTrue(result["success"],result)
        self.assertEqual(result["fallback_mode"],"audio_timeline_repair")
        self.assertLess(abs(result["duration_seconds"]-source_duration),0.2)
        pcm = subprocess.run(["ffmpeg","-v","error","-i",result["path"],"-f","s16le","-ac","1","-ar","8000","-"],check=True,capture_output=True,timeout=30).stdout
        import array
        samples = array.array("h",pcm)
        def rms(start,end):
            part = samples[start*8000:end*8000]
            return (sum(x*x for x in part)/len(part))**0.5
        self.assertGreater(rms(1,2),100)
        self.assertLess(rms(5,10),10)
        self.assertGreater(rms(15,17),100)

    def test_failed_timeline_repair_preserves_existing_output(self):
        app = Harness()
        src = self.root / "input.mp4"
        src.write_bytes(b"input")
        out = self.root / "out"
        stage = self.root / "stage"
        out.mkdir()
        stage.mkdir()
        previous = out / "001_input.mp3"
        previous.write_bytes(b"previous")
        calls = []
        def run(cmd, **kwargs):
            calls.append(cmd)
            Path(cmd[-1]).write_bytes(b"candidate")
            return subprocess.CompletedProcess(cmd,0,"","")
        app.run_process = run
        app.get_audio_info = lambda p: {"duration_seconds":100 if Path(p)==src else 70,"duration_source":"stream"}
        result = app.convert_single_file((0,str(src),str(stage),str(out),0))
        self.assertFalse(result["success"])
        self.assertEqual(len(calls),2)
        self.assertEqual(previous.read_bytes(),b"previous")
        self.assertFalse(list(stage.glob("*.mp3")))

    def test_real_concat_manifest_copy_duration(self):
        from videovaudio.audio.folder_workflow import write_audio_concat_manifest, estimated_concat_padding
        app = Harness()
        app.run_process = lambda cmd, **kw: subprocess.run(cmd,capture_output=True,text=True,timeout=30)
        files = []
        for i, duration in enumerate((0.31,0.73,1.21)):
            path = self.root / f"{i}.mp3"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i",f"sine=frequency={440+i*220}:duration={duration}","-ar","44100","-ac","2","-b:a","128k",str(path)],check=True,capture_output=True,timeout=30)
            info = app.get_audio_info(str(path))
            files.append({"path":str(path),"duration_seconds":info["duration_seconds"],
                          "duration_source":info["duration_source"],"start_time_seconds":info["start_time_seconds"],
                          "audio_profile":info})
        ordered = files*20
        manifest = self.root / "concat.txt"
        write_audio_concat_manifest(manifest,ordered,app.escape_concat_path)
        output = self.root / "full.mp3"
        subprocess.run(["ffmpeg","-v","error","-f","concat","-safe","0","-i",str(manifest),"-c:a","copy","-avoid_negative_ts","make_zero",str(output)],check=True,capture_output=True,timeout=30)
        duration = app.get_audio_info(str(output))["duration_seconds"]
        expected = sum(x["duration_seconds"] for x in ordered)
        padding = estimated_concat_padding(ordered)
        self.assertGreater(duration-expected,1)
        self.assertLess(abs((duration-expected)-padding),0.2)
        long_list = files*200
        self.assertGreater(estimated_concat_padding(long_list),15)
        write_audio_concat_manifest(manifest,long_list,app.escape_concat_path)
        repaired = self.root / "repaired.mp3"
        subprocess.run(["ffmpeg","-v","error","-f","concat","-safe","0","-i",str(manifest),
                        "-af","aresample=44100,asetpts=N/SR/TB","-ar","44100","-ac","2","-c:a","libmp3lame","-b:a","128k",str(repaired)],
                       check=True,capture_output=True,timeout=60)
        self.assertLess(abs(app.get_audio_info(str(repaired))["duration_seconds"]-sum(x["duration_seconds"] for x in long_list)),0.2)

    def test_problem_skip_is_unresolved(self):
        app = object.__new__(VideoToAudioConverter)
        self.assertEqual(app.default_resolution_status("media_file_skipped"),"unresolved")
        self.assertEqual(app.default_resolution_status("input_skipped_no_audio"),"expected_skip")

    def test_adaptive_worker_limit(self):
        from videovaudio.diagnostics.resources import adaptive_worker_limit
        self.assertEqual(adaptive_worker_limit(4, {"available_physical_bytes": 500*1024**2}),1)
        self.assertEqual(adaptive_worker_limit(4, {"available_physical_bytes": 1536*1024**2}),2)
        self.assertEqual(adaptive_worker_limit(4, {"available_physical_bytes": 5*1024**3}),4)
        self.assertEqual(adaptive_worker_limit(1, {}),1)

    def test_concat_manifest_has_validated_durations(self):
        from videovaudio.audio.folder_workflow import write_audio_concat_manifest
        dst = self.root / "concat.txt"
        app = Harness()
        write_audio_concat_manifest(dst, [{"path":"first.mp3","duration_seconds":12.5},{"path":"second.mp3","duration_seconds":3.25}],app.escape_concat_path)
        self.assertIn("duration 12.500000",dst.read_text())
        self.assertIn("duration 3.250000",dst.read_text())

class PartialRunRegression(unittest.TestCase):
    def test_problem_files_make_run_partial(self):
        case = run_tests.AudioRunRegressions("test_success_unchanged")
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.app.process_single_folder.return_value = {"outcome":"success","folder":"synthetic-folder","skipped_files":1,"skipped_problem_files":1}
        case.app.normalize_folder_key = lambda p:p
        case.execute()
        self.assertEqual(case.app.last_run_summary["status"],"completed_with_errors")
        self.assertEqual(case.app.folder_queue,["synthetic-folder"])
        case.app.update_progress.assert_called_with(100, "\u041e\u0448\u0438\u0431\u043a\u0438")

if __name__ == "__main__":
    unittest.main()
