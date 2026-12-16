from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import manage_tools


class PruneTests(unittest.TestCase):
    def test_versioned_real_binary_survives_pruning(self):
        with tempfile.TemporaryDirectory() as directory:
            tools = Path(directory) / "tools"
            root = tools / "platforms" / "windows-x86_64"
            (root / "bin").mkdir(parents=True)
            (root / ".cverify-toolchain").write_text("{}", encoding="utf-8")
            for name in ("clang-tidy", "clang-tidy-23", "opt"):
                (root / "bin" / name).write_bytes(b"fixture")
            with mock.patch.object(manage_tools, "TOOLS", tools):
                manage_tools.prune(["windows-x86_64"])
            self.assertTrue((root / "bin" / "clang-tidy").exists())
            self.assertTrue((root / "bin" / "clang-tidy-23").exists())
            self.assertFalse((root / "bin" / "opt").exists())
    def test_windows_foreign_create_keeps_subcommand_and_virtual_packages(self):
        with tempfile.TemporaryDirectory() as directory:
            tools = Path(directory) / "tools"
            executable = tools / "bootstrap" / "micromamba-linux-64" / "micromamba"
            executable.parent.mkdir(parents=True)
            executable.write_bytes(b"fixture")
            with mock.patch.object(manage_tools, "TOOLS", tools), \
                    mock.patch.object(manage_tools, "platform_key", return_value="windows-x86_64"), \
                    mock.patch.object(manage_tools, "wsl_path", return_value="/mnt/c/private"), \
                    mock.patch.object(manage_tools, "relocate"), \
                    mock.patch.object(manage_tools.subprocess, "run") as run:
                manage_tools.create(["linux-x86_64"])
            command = run.call_args.args[0]
            self.assertEqual(command[:3], ["C:/Windows/System32/wsl.exe", "--", "env"])
            self.assertIn("CONDA_OVERRIDE_GLIBC=2.17", command)
            self.assertIn("CONDA_OVERRIDE_LINUX=5.10", command)
            self.assertIn("create", command)
            self.assertGreater(command.index("create"), command.index("/mnt/c/private"))


if __name__ == "__main__":
    unittest.main()
