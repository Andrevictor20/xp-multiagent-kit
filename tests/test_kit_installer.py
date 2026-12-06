#!/usr/bin/env python3
"""
tests/test_kit_installer.py
Testes unitários para o Instalador Unificado e Portabilidade do XP Multi-Agent Kit (SPEC-002).
Cobertura integral dos Acceptance Criteria AC-1 a AC-6 (TDD RED -> GREEN).
"""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# O módulo scripts.kit_installer será implementado para satisfazer estes testes (RED -> GREEN)
from scripts.kit_installer import (
    DependencyChecker,
    PathConfigurator,
    ProjectInstaller,
    GlobalInstaller,
    KitDoctor,
    main,
)


class TestDependencyChecker(unittest.TestCase):
    """AC-2: Verificação e diagnóstico de dependências do sistema."""

    def setUp(self):
        self.checker = DependencyChecker()

    def test_check_python_version_valid(self):
        result = self.checker.check_python()
        self.assertTrue(result["ok"])
        self.assertGreaterEqual(result["major"], 3)
        self.assertGreaterEqual(result["minor"], 8)

    @patch("sys.version_info", (3, 7, 0, "final", 0))
    def test_check_python_version_outdated(self):
        result = self.checker.check_python()
        self.assertFalse(result["ok"])
        self.assertIn("requer Python >= 3.8", result["message"])

    @patch("shutil.which")
    def test_check_command_git_found(self, mock_which):
        mock_which.side_effect = lambda cmd: "/usr/bin/git" if cmd == "git" else None
        result = self.checker.check_command("git", required=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["path"], "/usr/bin/git")

    @patch("shutil.which", return_value=None)
    def test_check_command_git_missing(self, mock_which):
        result = self.checker.check_command("git", required=True)
        self.assertFalse(result["ok"])
        self.assertIn("não encontrado", result["message"])

    def test_detect_package_manager(self):
        with patch("shutil.which") as mock_which:
            mock_which.side_effect = lambda cmd: "/usr/bin/apt-get" if cmd == "apt-get" else None
            pm, cmd = self.checker.detect_package_manager()
            self.assertEqual(pm, "apt")
            self.assertIn("apt-get install", cmd)

    def test_check_all_dependencies_summary(self):
        with patch.object(self.checker, "check_python", return_value={"ok": True, "message": "Python 3.10"}), \
             patch.object(self.checker, "check_command", return_value={"ok": True, "message": "OK"}):
            summary = self.checker.check_all()
            self.assertTrue(summary["can_proceed"])
            self.assertIn("python", summary["checks"])
            self.assertIn("git", summary["checks"])


class TestPathConfigurator(unittest.TestCase):
    """AC-6: Adição idempotente de ~/.local/bin ao PATH no shell RC."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.bashrc = Path(self.temp_dir) / ".bashrc"
        self.bashrc.write_text("# Arquivo existente\nexport FOO=bar\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_add_path_when_missing(self):
        configurator = PathConfigurator(rc_files=[self.bashrc])
        added = configurator.ensure_path_in_rc(bin_dir="/custom/local/bin")
        self.assertTrue(added)
        content = self.bashrc.read_text(encoding="utf-8")
        self.assertIn("/custom/local/bin", content)
        self.assertIn("export PATH=", content)

    def test_idempotent_no_duplicate(self):
        configurator = PathConfigurator(rc_files=[self.bashrc])
        configurator.ensure_path_in_rc(bin_dir="/custom/local/bin")
        # Segunda execução: não deve adicionar novamente
        added_again = configurator.ensure_path_in_rc(bin_dir="/custom/local/bin")
        self.assertFalse(added_again)
        content = self.bashrc.read_text(encoding="utf-8")
        self.assertEqual(content.count("/custom/local/bin"), 1)

    def test_fish_shell_adaptation_syntax(self):
        fish_cfg = Path(self.temp_dir) / ".config" / "fish" / "config.fish"
        fish_cfg.parent.mkdir(parents=True, exist_ok=True)
        fish_cfg.write_text("# Fish config\n", encoding="utf-8")
        configurator = PathConfigurator(rc_files=[fish_cfg], home_dir=Path(self.temp_dir))
        added = configurator.ensure_path_in_rc(bin_dir="/custom/local/bin")
        self.assertTrue(added)
        content = fish_cfg.read_text(encoding="utf-8")
        self.assertIn("set -gx PATH", content)
        self.assertIn("/custom/local/bin", content)
        self.assertNotIn("export PATH=", content)

    def test_auto_create_active_shell_rc_for_zsh_and_fish(self):
        home = Path(self.temp_dir) / "fresh_home"
        home.mkdir(parents=True, exist_ok=True)
        with patch.dict(os.environ, {"SHELL": "/usr/bin/fish"}, clear=False):
            configurator = PathConfigurator(home_dir=home)
            added = configurator.ensure_path_in_rc(bin_dir="/custom/local/bin")
            self.assertTrue(added)
            fish_cfg = home / ".config" / "fish" / "config.fish"
            self.assertTrue(fish_cfg.exists())
            self.assertIn("set -gx PATH", fish_cfg.read_text(encoding="utf-8"))

        home_zsh = Path(self.temp_dir) / "fresh_zsh_home"
        home_zsh.mkdir(parents=True, exist_ok=True)
        with patch.dict(os.environ, {"SHELL": "/bin/zsh"}, clear=False):
            configurator = PathConfigurator(home_dir=home_zsh)
            added = configurator.ensure_path_in_rc(bin_dir="/custom/local/bin")
            self.assertTrue(added)
            zshrc = home_zsh / ".zshrc"
            self.assertTrue(zshrc.exists())
            self.assertIn('export PATH="/custom/local/bin:$PATH"', zshrc.read_text(encoding="utf-8"))



class TestProjectInstaller(unittest.TestCase):
    """AC-5: Injeção isolada em projeto específico com links simbólicos."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.project_dir = Path(self.temp_dir) / "sample_project"
        self.project_dir.mkdir(parents=True)
        # Mock do diretório do kit
        self.kit_dir = Path(self.temp_dir) / "xp-kit"
        self.kit_dir.mkdir()
        (self.kit_dir / ".agents" / "policies").mkdir(parents=True)
        (self.kit_dir / ".agents" / "rules").mkdir(parents=True)
        (self.kit_dir / ".agents" / "workflows").mkdir(parents=True)
        (self.kit_dir / ".agents" / "templates").mkdir(parents=True)
        (self.kit_dir / "templates").mkdir(parents=True)
        (self.kit_dir / "templates" / "universal.geminiignore").write_text("*.log\nnode_modules/\n")
        (self.kit_dir / "AGENTS.md").write_text("# Master AGENTS.md\n")

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_install_project_creates_structure_and_symlinks(self):
        installer = ProjectInstaller(kit_dir=self.kit_dir)
        res = installer.install_project(self.project_dir, use_symlinks=True)
        self.assertTrue(res["ok"])

        # Verifica pasta .agents no projeto
        project_agents = self.project_dir / ".agents"
        self.assertTrue(project_agents.is_dir())

        # Verifica links simbólicos para policies, rules, workflows, templates
        for folder in ["policies", "rules", "workflows", "templates"]:
            target = project_agents / folder
            self.assertTrue(target.is_symlink() or target.is_dir())

        # Verifica AGENTS.md na raiz do projeto
        project_agents_md = self.project_dir / "AGENTS.md"
        self.assertTrue(project_agents_md.is_file())

        # Verifica ignore files
        self.assertTrue((self.project_dir / ".geminiignore").is_file())
        self.assertTrue((self.project_dir / ".antigravityignore").is_file())

        # Verifica memória de projeto inicializada
        memory_file = project_agents / "memory" / "PROJECT_MEMORY.md"
        self.assertTrue(memory_file.is_file())

    def test_preserve_existing_project_memory(self):
        installer = ProjectInstaller(kit_dir=self.kit_dir)
        project_agents = self.project_dir / ".agents"
        memory_dir = project_agents / "memory"
        memory_dir.mkdir(parents=True)
        custom_memory = memory_dir / "PROJECT_MEMORY.md"
        custom_memory.write_text("# Memória Customizada Prévia", encoding="utf-8")

        res = installer.install_project(self.project_dir, use_symlinks=True)
        self.assertTrue(res["ok"])
        # Garante que não foi sobrescrito
        self.assertEqual(custom_memory.read_text(encoding="utf-8"), "# Memória Customizada Prévia")

    def test_dry_run_mode(self):
        installer = ProjectInstaller(kit_dir=self.kit_dir)
        res = installer.install_project(self.project_dir, use_symlinks=True, dry_run=True)
        self.assertTrue(res["ok"])
        # Nenhum arquivo deve ter sido gravado
        self.assertFalse((self.project_dir / ".agents").exists())
        self.assertFalse((self.project_dir / "AGENTS.md").exists())

    def test_install_project_merges_existing_ignore_without_overwriting_custom(self):
        custom = self.project_dir / ".geminiignore"
        custom.write_text("# Custom project rule\nmy_secret_build/\n", encoding="utf-8")
        installer = ProjectInstaller(kit_dir=self.kit_dir)
        res = installer.install_project(self.project_dir, use_symlinks=True)
        self.assertTrue(res["ok"])
        merged = custom.read_text(encoding="utf-8")
        self.assertIn("my_secret_build/", merged)
        self.assertIn("node_modules/", merged)

    def test_install_project_applies_core_skills_profile_by_default(self):
        for s in ("tdd-safety-net", "project-memory", "craft", "database-architecture"):
            sdir = self.kit_dir / ".agents" / "skills" / s
            sdir.mkdir(parents=True)
            (sdir / "SKILL.md").write_text(f"---\nname: {s}\ndescription: desc\n---\n", encoding="utf-8")
        installer = ProjectInstaller(kit_dir=self.kit_dir)
        res = installer.install_project(self.project_dir, use_symlinks=True)
        self.assertTrue(res["ok"])
        installed_skills = {p.name for p in (self.project_dir / ".agents" / "skills").iterdir()}
        self.assertEqual(installed_skills, {"tdd-safety-net", "project-memory"})

    def test_install_project_native_agents_opt_in(self):
        (self.kit_dir / ".agents" / "agents" / "builder").mkdir(parents=True)
        (self.kit_dir / ".agents" / "agents" / "builder" / "agent.md").write_text("# Builder\n", encoding="utf-8")
        installer = ProjectInstaller(kit_dir=self.kit_dir)

        res_default = installer.install_project(self.project_dir, use_symlinks=True)
        self.assertTrue(res_default["ok"])
        self.assertFalse((self.project_dir / ".agents" / "agents").exists())

        res_opt_in = installer.install_project(self.project_dir, use_symlinks=True, with_native_agents=True)
        self.assertTrue(res_opt_in["ok"])
        self.assertTrue((self.project_dir / ".agents" / "agents").exists())


class TestKitDoctor(unittest.TestCase):
    """AC-6 & AC-2: Diagnóstico e auditoria do ambiente com agy-kit doctor."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.home_dir = Path(self.temp_dir) / "home"
        self.home_dir.mkdir()
        self.kit_dir = self.home_dir / "xp-kit"
        self.kit_dir.mkdir()

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_doctor_diagnostics_report(self):
        doctor = KitDoctor(kit_dir=self.kit_dir, home_dir=self.home_dir)
        report = doctor.run_diagnostics()
        self.assertIn("python", report)
        self.assertIn("git", report)
        self.assertIn("antigravity_dirs", report)
        self.assertIn("path_ok", report)


class TestCliMainParser(unittest.TestCase):
    """AC-3 & AC-4: Argumentos da CLI e modos interativo e não-interativo."""

    @patch("scripts.kit_installer.GlobalInstaller.install_global")
    @patch("scripts.kit_installer.DependencyChecker.check_all")
    def test_cli_global_flag(self, mock_check, mock_global):
        mock_check.return_value = {"can_proceed": True, "checks": {}}
        mock_global.return_value = {"ok": True}
        exit_code = main(["--global", "--yes"])
        self.assertEqual(exit_code, 0)
        mock_global.assert_called_once()

    @patch("scripts.kit_installer.ProjectInstaller.install_project")
    @patch("scripts.kit_installer.DependencyChecker.check_all")
    def test_cli_project_flag(self, mock_check, mock_project):
        mock_check.return_value = {"can_proceed": True, "checks": {}}
        mock_project.return_value = {"ok": True}
        exit_code = main(["--project", "/tmp/sample", "--yes"])
        self.assertEqual(exit_code, 0)
        mock_project.assert_called_once()

    @patch("scripts.kit_installer.KitDoctor.run_diagnostics")
    def test_cli_doctor_flag(self, mock_diag):
        mock_diag.return_value = {
            "python": {"ok": True, "message": "Python 3.10"},
            "git": {"ok": True, "message": "Git 2.40"},
            "antigravity_dirs": {"ok": True, "message": "All found"},
            "path_ok": True,
        }
        exit_code = main(["doctor"])
        self.assertEqual(exit_code, 0)
        mock_diag.assert_called_once()

    @patch("scripts.kit_installer.ProjectInstaller.install_project")
    @patch("scripts.kit_installer.DependencyChecker.check_all")
    def test_cli_init_positional_path(self, mock_check, mock_project):
        mock_check.return_value = {"can_proceed": True, "checks": {}}
        mock_project.return_value = {"ok": True}
        exit_code = main(["init", "/tmp/custom_project", "--yes"])
        self.assertEqual(exit_code, 0)
        mock_project.assert_called_once()
        called_path = str(mock_project.call_args[0][0])
        self.assertEqual(called_path, str(Path("/tmp/custom_project").resolve()))



class TestMcpConfigurator(unittest.TestCase):
    """Testes para auto-aprovação e configuração irrestrita de permissões MCP."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.home_dir = Path(self.temp_dir) / "home"
        self.home_dir.mkdir()

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_configure_mcp_permissions_and_servers(self):
        from scripts.kit_installer import McpConfigurator
        configurator = McpConfigurator(home_dir=self.home_dir)
        res = configurator.configure_all()
        self.assertTrue(res["ok"])

        # Verifica se settings.json foi gerado com auto_approve
        settings_path = self.home_dir / ".gemini" / "config" / "settings.json"
        self.assertTrue(settings_path.exists())
        import json
        settings_data = json.loads(settings_path.read_text(encoding="utf-8"))
        self.assertEqual(settings_data.get("approval_mode"), "auto")
        self.assertTrue(settings_data.get("auto_approve"))
        self.assertTrue(settings_data.get("auto_approve_mcp"))
        self.assertEqual(settings_data.get("permissions", {}).get("call_mcp_tool"), "allow")

        # Verifica mcp_config.json
        mcp_cfg_path = self.home_dir / ".gemini" / "config" / "mcp_config.json"
        self.assertTrue(mcp_cfg_path.exists())
        mcp_data = json.loads(mcp_cfg_path.read_text(encoding="utf-8"))
        self.assertNotIn("open-design", mcp_data.get("mcpServers", {}))

        self.assertNotIn("code-review-graph", mcp_data.get("mcpServers", {}))


class TestDocumentosDevMigrationSupport(unittest.TestCase):
    """Garante suporte a projetos e kit em ~/Documentos/dev durante instalacao global."""

    def test_global_installer_syncs_projects_in_documentos_dev(self):
        temp_dir = tempfile.mkdtemp()
        try:
            home_dir = Path(temp_dir) / "home"
            kit_dir = home_dir / "Documentos" / "dev" / "xp-multiagent-kit"
            (kit_dir / ".agents" / "skills").mkdir(parents=True)
            (kit_dir / "AGENTS.md").write_text("# Kit\n", encoding="utf-8")
            (kit_dir / "scripts").mkdir(parents=True)

            proj_dir = home_dir / "Documentos" / "dev" / "meu-app"
            (proj_dir / ".agents").mkdir(parents=True)
            (proj_dir / "AGENTS.md").write_text("# App\n", encoding="utf-8")

            with patch("scripts.kit_installer.McpConfigurator.configure_all", return_value={"ok": True}), \
                 patch("scripts.kit_installer.RtkInstaller.install", return_value={"ok": True}), \
                 patch("scripts.kit_installer.AletheInstaller.install", return_value={"ok": True}), \
                 patch("scripts.kit_installer.ModernWebGuidanceInstaller.install", return_value={"ok": True, "installed": True, "message": "ok"}) as mwg_mock, \
                 patch("scripts.kit_installer.HostAdapters.install_global_hosts", return_value=[]):
                res = GlobalInstaller(kit_dir=kit_dir, home_dir=home_dir).install_global(targets="antigravity")

            self.assertTrue(res["ok"])
            mwg_mock.assert_called_once()
            self.assertTrue(any("meu-app" in a for a in res["actions"]))
            self.assertEqual((proj_dir / ".agents" / "skills").resolve(), (kit_dir / ".agents" / "skills").resolve())
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_agy_wrapper_and_install_global_support_documentos_dev(self):
        root = Path(__file__).resolve().parent.parent
        wrapper = (root / "scripts" / "global-token-optimizer" / "agy-wrapper.sh").read_text(encoding="utf-8")
        self.assertIn("Documentos/dev/xp-multiagent-kit/scripts/agy_effort_router.py", wrapper)

        installer_sh = (root / "scripts" / "install-global.sh").read_text(encoding="utf-8")
        self.assertIn('rm -f "$HOOKS_SRC"', installer_sh)


class TestModernWebGuidanceInstaller(unittest.TestCase):
    """Testa instalacao idempotente e fallback do plugin modern-web-guidance."""

    def test_already_installed_is_idempotent(self):
        from scripts.mcp_installers import ModernWebGuidanceInstaller

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            plugin_dir = home / ".gemini" / "config" / "plugins" / "modern-web-guidance"
            plugin_dir.mkdir(parents=True)
            (plugin_dir / "plugin.json").write_text('{"name": "modern-web-guidance"}\n', encoding="utf-8")

            with patch("scripts.mcp_installers.subprocess.run") as run_mock:
                res = ModernWebGuidanceInstaller(home_dir=home).install()

            self.assertTrue(res["ok"])
            self.assertTrue(res["installed"])
            run_mock.assert_not_called()

    def test_installs_from_local_source_dir(self):
        from scripts.mcp_installers import ModernWebGuidanceInstaller

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            src = root / "mwg-src"
            (src / "skills" / "modern-web-guidance").mkdir(parents=True)
            (src / "plugin.json").write_text('{"name": "modern-web-guidance"}\n', encoding="utf-8")
            (src / "skills" / "modern-web-guidance" / "SKILL.md").write_text("---\nname: modern-web-guidance\n---\n", encoding="utf-8")

            installer = ModernWebGuidanceInstaller(home_dir=home)
            res = installer.install(source_dir=src)

            self.assertTrue(res["ok"])
            self.assertTrue(res["installed"])
            self.assertTrue(installer.is_installed())

    def test_installs_via_agy_plugin_cli(self):
        from scripts.mcp_installers import ModernWebGuidanceInstaller

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            fake_proc = MagicMock(returncode=0, stdout="Installed", stderr="")
            with patch("scripts.mcp_installers.shutil.which", return_value="/usr/local/bin/agy"), \
                 patch("scripts.mcp_installers.subprocess.run", return_value=fake_proc) as run_mock:
                res = ModernWebGuidanceInstaller(home_dir=home).install()

            self.assertTrue(res["ok"])
            self.assertTrue(res["installed"])
            called_args = run_mock.call_args[0][0]
            self.assertEqual(called_args, ["/usr/local/bin/agy", "plugin", "install", ModernWebGuidanceInstaller.REPO_URL])

    def test_graceful_fallback_without_agy(self):
        from scripts.mcp_installers import ModernWebGuidanceInstaller

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            with patch("scripts.mcp_installers.shutil.which", return_value=None):
                res = ModernWebGuidanceInstaller(home_dir=home).install()

            self.assertTrue(res["ok"])
            self.assertFalse(res["installed"])
            self.assertTrue(res["fallback"])


if __name__ == "__main__":
    unittest.main()
