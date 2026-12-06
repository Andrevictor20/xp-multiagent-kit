#!/usr/bin/env python3
"""
Unit tests for agy-sanitize utility.
Tests command execution, pipe input, truncation thresholds, and exit code preservation.
"""

import os
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
SANITIZE_BIN = REPO_ROOT / "scripts" / "agy-sanitize"


class TestAgySanitize(unittest.TestCase):
    def setUp(self):
        self.assertTrue(SANITIZE_BIN.exists(), f"Sanitize script not found at {SANITIZE_BIN}")

    def test_short_input_not_truncated(self):
        """Outputs with fewer lines than threshold should pass through completely."""
        short_text = "Line 1\nLine 2\nLine 3\n"
        proc = subprocess.run(
            [str(SANITIZE_BIN)],
            input=short_text,
            text=True,
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Line 1", proc.stdout)
        self.assertIn("Line 2", proc.stdout)
        self.assertIn("Line 3", proc.stdout)
        self.assertNotIn("omitidas", proc.stdout)

    def test_long_input_is_truncated(self):
        """Outputs with many lines should be truncated to head + notice + tail."""
        lines = [f"Output line {i}" for i in range(1, 201)]
        long_text = "\n".join(lines) + "\n"

        proc = subprocess.run(
            [str(SANITIZE_BIN)],
            input=long_text,
            text=True,
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 0)
        # Head lines should be present
        self.assertIn("Output line 1", proc.stdout)
        self.assertIn("Output line 5", proc.stdout)
        # Middle lines should NOT be present
        self.assertNotIn("Output line 100", proc.stdout)
        # Truncation marker should be present
        self.assertIn("omitidas", proc.stdout)
        # Tail lines should be present
        self.assertIn("Output line 200", proc.stdout)

    def test_command_execution_success(self):
        """Executing a command directly via agy-sanitize cmd args."""
        proc = subprocess.run(
            [str(SANITIZE_BIN), "echo", "Hello from sanitized command"],
            text=True,
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Hello from sanitized command", proc.stdout)

    def test_exit_code_preservation_on_failure(self):
        """agy-sanitize MUST preserve the exit code of failing commands."""
        proc = subprocess.run(
            [str(SANITIZE_BIN), "bash", "-c", "echo 'failed step' >&2; exit 42"],
            text=True,
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 42)
        combined = proc.stdout + proc.stderr
        self.assertIn("failed step", combined)

    def test_custom_line_threshold(self):
        """Custom AGY_MAX_LINES environment variable should adjust threshold."""
        lines = [f"Item {i}" for i in range(1, 30)]
        text = "\n".join(lines) + "\n"

        # With default (usually 40), 29 lines is NOT truncated
        proc_default = subprocess.run(
            [str(SANITIZE_BIN)],
            input=text,
            text=True,
            capture_output=True,
        )
        self.assertNotIn("omitidas", proc_default.stdout)

        # With custom limit of 15, it SHOULD be truncated
        env = dict(os.environ, AGY_MAX_LINES="15")
        proc_custom = subprocess.run(
            [str(SANITIZE_BIN)],
            input=text,
            text=True,
            capture_output=True,
            env=env,
        )
        self.assertIn("omitidas", proc_custom.stdout)

    def test_quiet_deprecation_suppresses_banner(self):
        env = dict(os.environ, XP_QUIET_DEPRECATION="1")
        proc = subprocess.run(
            [str(SANITIZE_BIN)],
            input="ok\n",
            text=True,
            capture_output=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("DEPRECAÇÃO", proc.stderr)

    def test_ac_03_single_line_char_truncation_and_spill_to_disk(self):
        """AC-03: saída de 1 linha gigante (>2500 chars) é truncada e salva em disco."""
        import tempfile

        huge_single_line = '{"payload":"' + ("A" * 6000) + '"}\n'
        with tempfile.TemporaryDirectory() as scratch:
            env = dict(os.environ, XP_QUIET_DEPRECATION="1", KIT_SCRATCH_DIR=scratch)
            proc = subprocess.run(
                [str(SANITIZE_BIN)],
                input=huge_single_line,
                text=True,
                capture_output=True,
                env=env,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertLess(len(proc.stdout), 3500)
            self.assertIn("omitidas", proc.stdout.lower())
            self.assertIn(scratch, proc.stdout)
            saved_files = list(Path(scratch).glob("sanitize_*.log"))
            self.assertEqual(len(saved_files), 1)
            self.assertEqual(saved_files[0].read_text(encoding="utf-8"), huge_single_line)

    def test_ac_03_xp_sanitize_subcommand_runs_quietly(self):
        """AC-03: subcomando canônico `xp sanitize` roda sem aviso de depreciação."""
        import sys

        xp_bin = REPO_ROOT / "scripts" / "xp"
        proc = subprocess.run(
            [sys.executable, str(xp_bin), "sanitize"],
            input="hello xp sanitize\n",
            text=True,
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("hello xp sanitize", proc.stdout)
        self.assertNotIn("DEPRECAÇÃO", proc.stderr)


if __name__ == "__main__":
    unittest.main()
