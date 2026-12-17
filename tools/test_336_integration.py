"""Headless full-folder integration; uses isolated test logs and media."""
import importlib.util
import logging
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import videovaudio

ROOT = Path(__file__).resolve().parents[1]
import smoke_fixture as smoke

class FullFolderIntegration(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="zeter-336-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.app = smoke.make_converter(self.root / "isolated")
        self.addCleanup(self.close_logger)
        self.app.max_workers = 4

    def close_logger(self):
        for handler in list(self.app.logger.handlers):
            handler.close()
            self.app.logger.removeHandler(handler)

    def test_real_folder_low_memory_and_problem_classification(self):
        course = self.root / "course"
        course.mkdir()
        source = self.root / "fixtures"
        source.mkdir()
        good = source / "001_good_with_audio.mp4"
        silent = source / "002_good_without_audio.mp4"
        bad = source / "003_corrupt.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=size=64x64:duration=2", "-f", "lavfi", "-i", "sine=duration=2", "-c:v", "mpeg4", "-c:a", "aac", "-shortest", str(good)], check=True, capture_output=True, timeout=30)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=size=64x64:duration=1", "-c:v", "mpeg4", str(silent)], check=True, capture_output=True, timeout=30)
        bad.write_bytes(b"not a valid video")
        for i in range(4):
            shutil.copyfile(good, course / f"{i:03}.mp4")
        shutil.copyfile(silent,course / "004.mp4")
        shutil.copyfile(bad,course / "005.mp4")
        original = self.app.convert_single_file
        sample = self.app.system_resource_sample
        def low_memory(*args, **kwargs):
            result = sample(*args,**kwargs)
            result["memory"] = {"available_physical_bytes":600*1024**2}
            return result
        self.app.system_resource_sample = low_memory
        lock = threading.Lock()
        running = 0
        peak = 0
        def tracked(data):
            nonlocal running, peak
            with lock:
                running += 1
                peak = max(peak,running)
            try:
                return original(data)
            finally:
                with lock:
                    running -= 1
        self.app.convert_single_file = tracked
        result = self.app.process_single_folder(str(course),1,1)
        self.assertTrue(result["success"],result)
        self.assertEqual(result["converted_files"],4)
        self.assertEqual(result["skipped_no_audio_files"],1)
        self.assertEqual(result["skipped_problem_files"],1)
        self.assertEqual(result["stage_metrics"]["adaptive_worker_limits"],[1])
        self.assertEqual(peak,1)
        self.assertFalse(result["stage_metrics"]["concat_preflight_transcode"])
        self.assertTrue(result["concat_validation"]["duration_valid"])
        self.assertTrue(any(x=="unresolved" for x in self.app.event_status.values()))
        self.assertTrue(any(x=="expected_skip" for x in self.app.event_status.values()))
        self.assertFalse(self.app.active_processes)
        # Re-run with ample RAM: adaptive capacity returns to the user maximum.
        def high_memory(*args, **kwargs):
            result = sample(*args,**kwargs)
            result["memory"] = {"available_physical_bytes":8*1024**3}
            return result
        self.app.system_resource_sample = high_memory
        peak = 0
        repeated = self.app.process_single_folder(str(course),1,1)
        self.assertTrue(repeated["success"],repeated)
        self.assertEqual(repeated["stage_metrics"]["adaptive_worker_limits"],[4])
        self.assertGreaterEqual(peak,2)
        self.assertEqual(repeated["converted_files"],4)
        self.assertTrue(repeated["concat_validation"]["duration_valid"])

    def test_preflight_actual_concat_without_wasted_copy(self):
        course = self.root / "course"
        course.mkdir()
        fixtures=[]
        for i,duration in enumerate((0.31,0.73,1.21)):
            src=self.root/f"{i}.mp3"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i",f"sine=frequency={440+i*220}:duration={duration}",
                            "-ar","44100","-ac","2","-b:a","128k",str(src)],
                           check=True,capture_output=True,timeout=30)
            info=self.app.get_audio_info(str(src))
            fixtures.append((src,info))
        for i in range(300):
            (course/f"{i:03}.mp4").write_bytes(b"synthetic scanner input")
        def staged(data):
            index, file, temp, separate, flags=data
            src,info=fixtures[index%3]
            dest=Path(separate)/f"{index+1:03}_sample.mp3"
            shutil.copyfile(src,dest)
            return {"success":True,"index":index,"input_file":file,"name":Path(file).name,
                    "path":str(dest),"duration_seconds":info["duration_seconds"],
                    "duration_source":info["duration_source"],"start_time_seconds":info["start_time_seconds"],
                    "audio_profile":info,"elapsed_seconds":0.001,
                    "input_size_bytes":Path(file).stat().st_size,"output_size_bytes":dest.stat().st_size}
        self.app.convert_single_file=staged
        result=self.app.process_single_folder(str(course),1,1)
        self.assertTrue(result["success"],result)
        self.assertEqual(result["converted_files"],300)
        self.assertEqual(result["concat_mode"],"transcode_preflight")
        self.assertTrue(result["stage_metrics"]["concat_preflight_transcode"])
        self.assertNotIn("concat_copy_seconds",result["stage_metrics"])
        self.assertLess(result["concat_validation"]["difference_seconds"],0.2)
        self.assertTrue(result["concat_validation"]["duration_valid"])
        self.assertTrue(result["output_files"])

    def test_process_cancel_releases_context(self):
        def cancel():
            deadline = time.monotonic() + 5
            while not self.app.active_processes and time.monotonic() < deadline:
                time.sleep(0.01)
            self.app.cancel_requested = True
        worker = threading.Thread(target=cancel)
        worker.start()
        try:
            result = self.app.run_process([sys.executable,"-c","import time; time.sleep(20)"],timeout=10,operation="regression_cancel")
        finally:
            worker.join(6)
        self.assertEqual(result.returncode,-999)
        self.assertFalse(self.app.active_processes)
        self.assertFalse(self.app.process_contexts)

    def test_process_timeout_releases_context(self):
        result=self.app.run_process([sys.executable,"-c","import time; time.sleep(20)"],timeout=0.1,operation="regression_timeout")
        self.assertEqual(result.returncode,-998)
        self.assertFalse(self.app.active_processes)
        self.assertFalse(self.app.process_contexts)

if __name__=="__main__":
    unittest.main()
