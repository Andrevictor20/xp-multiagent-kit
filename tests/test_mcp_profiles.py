#!/usr/bin/env python3
"""tests/test_mcp_profiles.py — Testes TDD para gerenciamento sob demanda de MCPs (F1)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.mcp_profiles import (
    apply_profile,
    auto_detect_profile,
    disable_item,
    enable_item,
    get_status,
    main,
    sync_catalog,
)


class TestMcpProfiles(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.cfg_dir = self.home / ".gemini" / "config"
        self.cfg_dir.mkdir(parents=True)
        (self.cfg_dir / "plugins" / "rtk").mkdir(parents=True)

        self.primary_cfg = self.cfg_dir / "mcp_config.json"
        self.primary_cfg.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "chrome-devtools": {"command": "npx", "args": ["-y", "chrome-devtools-mcp@latest", "--viewport", "390x844"]},
                        "playwright": {"command": "npx", "args": ["-y", "@playwright/mcp@latest"]},
                        "mobile-mcp": {"command": "npx", "args": ["-y", "@mobilenext/mobile-mcp@latest"], "env": {"ANDROID_HOME": "/sdk"}},
                        "image-compare": {"command": "npx", "args": ["-y", "mcp-image-compare-server"]},
                        "expo": {"url": "https://mcp.expo.dev/mcp"},
                    }
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_sync_catalog_preserves_all_servers_and_env(self) -> None:
        catalog = sync_catalog(home_dir=self.home)
        servers = catalog["servers"]
        self.assertEqual(set(servers.keys()), {"chrome-devtools", "playwright", "mobile-mcp", "image-compare", "expo"})
        self.assertEqual(servers["mobile-mcp"]["env"]["ANDROID_HOME"], "/sdk")

    def test_apply_minimal_profile_disables_all_mcps_without_losing_catalog(self) -> None:
        res = apply_profile("minimal", home_dir=self.home)
        self.assertEqual(res["profile"], "minimal")
        self.assertEqual(res["active_mcps"], [])

        primary = json.loads(self.primary_cfg.read_text(encoding="utf-8"))
        self.assertEqual(primary["mcpServers"], {})

        # Reativar mobile deve restaurar ANDROID_HOME intacto
        res_mob = apply_profile("mobile", home_dir=self.home)
        self.assertEqual(set(res_mob["active_mcps"]), {"mobile-mcp", "image-compare", "expo"})
        primary_mob = json.loads(self.primary_cfg.read_text(encoding="utf-8"))
        self.assertEqual(primary_mob["mcpServers"]["mobile-mcp"]["env"]["ANDROID_HOME"], "/sdk")

    def test_apply_web_and_chrome_profiles(self) -> None:
        apply_profile("web", home_dir=self.home)
        primary = json.loads(self.primary_cfg.read_text(encoding="utf-8"))
        self.assertEqual(list(primary["mcpServers"].keys()), ["playwright"])

        apply_profile("chrome", home_dir=self.home)
        primary2 = json.loads(self.primary_cfg.read_text(encoding="utf-8"))
        self.assertEqual(list(primary2["mcpServers"].keys()), ["chrome-devtools"])

    def test_enable_and_disable_individual_mcp(self) -> None:
        apply_profile("minimal", home_dir=self.home)
        self.assertTrue(enable_item("chrome-devtools", home_dir=self.home)["ok"])
        st = get_status(home_dir=self.home)
        self.assertEqual(st["active_mcps"], ["chrome-devtools"])

        self.assertTrue(disable_item("chrome-devtools", home_dir=self.home)["ok"])
        st2 = get_status(home_dir=self.home)
        self.assertEqual(st2["active_mcps"], [])

    def test_auto_detect_profile_by_project_manifests(self) -> None:
        proj = Path(self.tmp.name) / "sample_proj"
        proj.mkdir()
        self.assertEqual(auto_detect_profile(proj), "minimal")

        (proj / "playwright.config.ts").write_text("export default {};", encoding="utf-8")
        self.assertEqual(auto_detect_profile(proj), "web")
        (proj / "playwright.config.ts").unlink()

        (proj / "mobile").mkdir()
        (proj / "mobile" / "app.json").write_text('{"expo": {"name": "vito"}}', encoding="utf-8")
        self.assertEqual(auto_detect_profile(proj), "mobile")

    def test_cli_status_list_profile_and_auto(self) -> None:
        self.assertEqual(main(["--home", str(self.home), "profile", "minimal"]), 0)
        self.assertEqual(main(["--home", str(self.home), "status"]), 0)
        self.assertEqual(main(["--home", str(self.home), "list"]), 0)
        self.assertEqual(main(["--home", str(self.home), "auto", "--dir", str(self.tmp.name)]), 0)


if __name__ == "__main__":
    unittest.main()
