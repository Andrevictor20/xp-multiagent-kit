import unittest
import json
import tempfile
import os
from pathlib import Path
from unittest.mock import patch, MagicMock

# Import the module to be tested
from scripts.agy_effort_router import (
    classify_task_effort,
    detect_git_context,
    map_model_to_effort,
    update_settings_effort,
    EffortDecision,
    EFFORT_LOW,
    EFFORT_MEDIUM,
    EFFORT_HIGH,
    LEVEL_L0_TRIVIAL,
    LEVEL_L1_SMALL,
    LEVEL_L2_FEATURE,
    LEVEL_L3_CRITICAL,
    parse_cli_session_args,
)


class TestAgyEffortRouter(unittest.TestCase):

    def test_classify_l0_trivial_prompts(self):
        prompts = [
            "Corrija o typo no README.md",
            "Ajuste a cor do botão no arquivo style.css",
            "Adicione comentários explicativos nas funções",
            "O que é o padrão Extreme Programming?",
            "Explique como funciona o hook PostInvocation",
            "Formate o código com prettier e remova espaços",
            "Mostre o git log dos últimos 5 commits",
        ]
        for p in prompts:
            decision = classify_task_effort(prompt=p)
            self.assertEqual(
                decision.effort,
                EFFORT_LOW,
                f"Prompt '{p}' deveria ser LOW, mas foi {decision.effort}"
            )
            self.assertEqual(decision.risk_level, LEVEL_L0_TRIVIAL)
            self.assertGreater(decision.estimated_token_savings, 0)

    def test_classify_l1_small_prompts(self):
        prompts = [
            "Pequeno ajuste na função calculateTotal para validar nulos",
            "Refatore a função isolada format_badge para simplificar o ternário",
            "Adicione um teste unitário para cobrir o caso de string vazia",
            "Corrija um pequeno bug na ordenação de itens da lista",
        ]
        for p in prompts:
            decision = classify_task_effort(prompt=p)
            self.assertEqual(
                decision.effort,
                EFFORT_MEDIUM,
                f"Prompt '{p}' deveria ser MEDIUM, mas foi {decision.effort}"
            )
            self.assertEqual(decision.risk_level, LEVEL_L1_SMALL)

    def test_classify_l2_feature_prompts(self):
        prompts = [
            "Crie um novo endpoint /api/v2/analytics e integre no dashboard",
            "Implemente uma nova funcionalidade de exportação em PDF e Excel",
            "Construa a tela de visualização de métricas com gráficos interativos",
            "Monte a nova esteira de workflows para testes E2E",
        ]
        for p in prompts:
            decision = classify_task_effort(prompt=p)
            self.assertEqual(
                decision.effort,
                EFFORT_HIGH,
                f"Prompt '{p}' deveria ser HIGH (Feature Implementation), mas foi {decision.effort}"
            )
            self.assertEqual(decision.risk_level, LEVEL_L2_FEATURE)

    def test_classify_l3_critical_prompts(self):
        prompts = [
            "Implemente autenticação JWT com refresh token e rotação de chaves",
            "Crie a migração de banco de dados para particionar a tabela de transações sem downtime",
            "Integre o gateway de pagamento Stripe com webhooks e idempotência",
            "Realize threat modeling STRIDE e corrija vulnerabilidade de IDOR",
            "Investigue a causa raiz de race condition e deadlock na fila de concorrência",
            "Prepare o script de deploy canary zero-downtime com rollback automático",
        ]
        for p in prompts:
            decision = classify_task_effort(prompt=p)
            self.assertEqual(
                decision.effort,
                EFFORT_HIGH,
                f"Prompt '{p}' deveria ser HIGH (Critical/Security/DB), mas foi {decision.effort}"
            )
            self.assertEqual(decision.risk_level, LEVEL_L3_CRITICAL)

    def test_budget_throttle_downshifts_when_critical(self):
        # Even a critical prompt (normally HIGH) should be throttled to MEDIUM or LOW if quota > 80%
        critical_prompt = "Corrija vulnerabilidade de segurança e migração de banco"
        
        # When budget is healthy (e.g. 30%)
        decision_healthy = classify_task_effort(
            prompt=critical_prompt,
            token_budget={"rolling_5h_percent": 30.0, "weekly_percent": 25.0}
        )
        self.assertEqual(decision_healthy.effort, EFFORT_HIGH)
        self.assertFalse(decision_healthy.throttled)

        # When budget is critical (>80% on 5h)
        decision_throttled = classify_task_effort(
            prompt=critical_prompt,
            token_budget={"rolling_5h_percent": 85.0, "weekly_percent": 40.0}
        )
        self.assertEqual(decision_throttled.effort, EFFORT_MEDIUM)
        self.assertTrue(decision_throttled.throttled)
        self.assertIn("Cota crítica", decision_throttled.reason)

        # When budget is critical and prompt is L1 (normally MEDIUM) -> downshifts to LOW
        decision_l1_throttled = classify_task_effort(
            prompt="Refatore a função isolada format_badge",
            token_budget={"rolling_5h_percent": 82.0, "weekly_percent": 40.0}
        )
        self.assertEqual(decision_l1_throttled.effort, EFFORT_LOW)
        self.assertTrue(decision_l1_throttled.throttled)

    def test_git_context_heuristics_when_prompt_empty(self):
        # Empty prompt, but branch is 'docs/update-guide'
        decision_docs = classify_task_effort(
            prompt="",
            git_context={"branch": "docs/token-optimization", "changed_files": ["README.md", "guide.md"]}
        )
        self.assertEqual(decision_docs.effort, EFFORT_LOW)
        self.assertEqual(decision_docs.risk_level, LEVEL_L0_TRIVIAL)

        # Empty prompt, but branch is 'feat/payment-integration'
        decision_feat = classify_task_effort(
            prompt="",
            git_context={"branch": "feat/user-onboarding", "changed_files": ["src/routes/user.ts"]}
        )
        self.assertEqual(decision_feat.effort, EFFORT_HIGH)
        self.assertEqual(decision_feat.risk_level, LEVEL_L2_FEATURE)

        # Empty prompt, but branch is 'hotfix/auth-leak'
        decision_hotfix = classify_task_effort(
            prompt="",
            git_context={"branch": "hotfix/auth-leak", "changed_files": ["src/auth/jwt.py"]}
        )
        self.assertEqual(decision_hotfix.effort, EFFORT_HIGH)
        self.assertEqual(decision_hotfix.risk_level, LEVEL_L3_CRITICAL)

    def test_explicit_effort_override(self):
        # User specified --effort low for a critical prompt
        decision = classify_task_effort(
            prompt="Implemente migração e segurança crítica",
            explicit_effort="low"
        )
        self.assertEqual(decision.effort, EFFORT_LOW)
        self.assertTrue(decision.override)

    def test_map_model_to_effort(self):
        self.assertEqual(map_model_to_effort("Gemini 4 Neon (High)", EFFORT_LOW), "Gemini 4 Neon (Low)")
        self.assertEqual(map_model_to_effort("Gemini 4 Hydrogen (High)", EFFORT_MEDIUM), "Gemini 4 Hydrogen (Medium)")
        self.assertEqual(map_model_to_effort("Gemini 4 Carbon (Low)", EFFORT_HIGH), "Gemini 4 Carbon (High)")
        self.assertEqual(map_model_to_effort("gemini-4-neon-high", EFFORT_LOW), "gemini-4-neon-low")
        self.assertEqual(map_model_to_effort("gemini-4-hydrogen-medium", EFFORT_HIGH), "gemini-4-hydrogen-high")
        # Legacy Pro model is automatically migrated to Gemini 4 Neon
        self.assertEqual(map_model_to_effort("Gemini Pro (High)", EFFORT_HIGH), "Gemini 4 Neon (High)")
        self.assertEqual(map_model_to_effort("Gemini 1.5 Pro", EFFORT_MEDIUM), "Gemini 4 Neon (Medium)")
        # For non-Gemini models without effort suffix, keep
        self.assertEqual(map_model_to_effort("Claude Sonnet 4.6 (Thinking)", EFFORT_HIGH), "Claude Sonnet 4.6 (Thinking)")

    def test_canonical_model_for_code_and_planning(self):
        from scripts.agy_effort_router import get_canonical_model_for_task
        # Canonical Gemini 4 matrix: L0 Hydrogen(low), L1 Hydrogen(medium), L2 Neon(medium/high), L3 Carbon(high)
        self.assertEqual(get_canonical_model_for_task(LEVEL_L0_TRIVIAL, is_planning=False), ("Gemini 4 Hydrogen", EFFORT_LOW))
        self.assertEqual(get_canonical_model_for_task(LEVEL_L1_SMALL, is_planning=False), ("Gemini 4 Hydrogen", EFFORT_MEDIUM))
        self.assertEqual(get_canonical_model_for_task(LEVEL_L2_FEATURE, is_planning=False), ("Gemini 4 Neon", EFFORT_MEDIUM))
        self.assertEqual(get_canonical_model_for_task(LEVEL_L3_CRITICAL, is_planning=False), ("Gemini 4 Carbon", EFFORT_HIGH))

        # Planning elevates L1/L2 to Neon (medium/high) and keeps L3 on Carbon (high)
        self.assertEqual(get_canonical_model_for_task(LEVEL_L0_TRIVIAL, is_planning=True), ("Gemini 4 Hydrogen", EFFORT_LOW))
        self.assertEqual(get_canonical_model_for_task(LEVEL_L1_SMALL, is_planning=True), ("Gemini 4 Neon", EFFORT_MEDIUM))
        self.assertEqual(get_canonical_model_for_task(LEVEL_L2_FEATURE, is_planning=True), ("Gemini 4 Neon", EFFORT_HIGH))
        self.assertEqual(get_canonical_model_for_task(LEVEL_L3_CRITICAL, is_planning=True), ("Gemini 4 Carbon", EFFORT_HIGH))


    def test_update_settings_effort(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings_path = Path(tmpdir) / "settings.json"
            initial_data = {
                "agentMode": "accept-edits",
                "model": "Gemini 3.8 Flash (High)"
            }
            settings_path.write_text(json.dumps(initial_data, indent=2), encoding="utf-8")

            success, old_m, new_m = update_settings_effort(settings_path, EFFORT_LOW)
            self.assertTrue(success)
            self.assertEqual(old_m, "Gemini 3.8 Flash (High)")
            self.assertEqual(new_m, "Gemini 3.8 Flash (Low)")

            # Verify file content
            updated_data = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(updated_data["model"], "Gemini 3.8 Flash (Low)")
            self.assertEqual(updated_data["reasoningEffort"], "low")

    def test_classify_conversational_and_simple_questions_as_l0(self):
        prompts = [
            "do que se trata esse repositorio e o que ele faz na pratica de forma simples?",
            "Outra duvida simples, usar o cli economiza mais tokens que o ide?",
            "como funciona o kit de agentes?",
            "qual a diferença entre cli e ide para economizar tokens?",
            "para que serve o script token_tracker.py?",
            "quantos tokens de contexto ainda tenho disponiveis?",
        ]
        for p in prompts:
            decision = classify_task_effort(prompt=p)
            self.assertEqual(
                decision.effort,
                EFFORT_LOW,
                f"Prompt '{p}' deveria ser LOW, mas foi {decision.effort}"
            )
            self.assertEqual(decision.risk_level, LEVEL_L0_TRIVIAL)

    def test_token_disambiguation_llm_vs_auth(self):
        # Auth / security tokens must be L3 Critical (HIGH)
        auth_decision = classify_task_effort("implemente autenticação segura com jwt token")
        self.assertEqual(auth_decision.effort, EFFORT_HIGH)
        self.assertEqual(auth_decision.risk_level, LEVEL_L3_CRITICAL)

        # General LLM token inquiries must NOT be L3 Critical
        llm_decision = classify_task_effort("qual o consumo estimado de tokens por requisição?")
        self.assertNotEqual(llm_decision.risk_level, LEVEL_L3_CRITICAL)

    def test_parse_cli_session_args(self):
        argv = ["--mode", "accept-edits", "--model", "claude-sonnet-4-6", "do que se trata esse repositorio?"]
        prompt, explicit_effort, explicit_model, pass_through = parse_cli_session_args(argv)
        self.assertEqual(prompt, "do que se trata esse repositorio?")
        self.assertIsNone(explicit_effort)
        self.assertEqual(explicit_model, "claude-sonnet-4-6")
        self.assertIn("--mode", pass_through)
        self.assertIn("accept-edits", pass_through)
        self.assertIn("--model", pass_through)

    def test_explicit_effort_directives_in_prompt_natural_language(self):
        prompts_high = [
            "Mude para o effort high e continue",
            "mude para high",
            "coloque em high",
            "use o modelo em high",
            "troque para effort high",
            "set effort to high",
            "/effort high",
            "por favor configure o effort para high e continue",
        ]
        for p in prompts_high:
            decision = classify_task_effort(prompt=p)
            self.assertEqual(
                decision.effort,
                EFFORT_HIGH,
                f"Prompt '{p}' deveria ser classificado como HIGH, mas foi {decision.effort}"
            )
            self.assertTrue(decision.override)

        prompts_low = [
            "Mude para o effort low",
            "coloque em low",
            "use low effort",
            "/effort low",
            "troque para modo rapido",
        ]
        for p in prompts_low:
            decision = classify_task_effort(prompt=p)
            self.assertEqual(
                decision.effort,
                EFFORT_LOW,
                f"Prompt '{p}' deveria ser classificado como LOW, mas foi {decision.effort}"
            )
            self.assertTrue(decision.override)

    def test_continuation_preserves_active_task_risk(self):
        # When user confirms continuation of an L3 or L2 task
        ctx_l3 = {
            "is_continuation": True,
            "active_risk": LEVEL_L3_CRITICAL,
            "cumulative_text": "Crie um sistema de autenticação 2FA e endpoints de login",
        }
        continuation_prompts = [
            "continue",
            "prossiga",
            "pode continuar",
            "sim",
            "ok",
            "vai em frente",
            "manda bala",
            "avançar com o plano",
        ]
        for p in continuation_prompts:
            decision = classify_task_effort(prompt=p, conversation_context=ctx_l3)
            self.assertEqual(
                decision.effort,
                EFFORT_HIGH,
                f"Continuação '{p}' com contexto L3 deveria ser HIGH, mas foi {decision.effort}"
            )
            self.assertEqual(decision.risk_level, LEVEL_L3_CRITICAL)

    def test_interactive_empty_prompt_preserves_existing_high_settings(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cli_settings = Path(tmpdir) / "settings.json"
            cli_settings.write_text(json.dumps({
                "model": "Gemini 3.8 Flash (High)",
                "reasoningEffort": "high"
            }))
            with patch("scripts.agy_effort_router.get_cli_settings_path", return_value=cli_settings):
                decision = classify_task_effort(prompt="")
                self.assertEqual(decision.effort, EFFORT_HIGH)
                self.assertIn("Preservada", decision.reason)


    @patch("os.execvp")
    @patch("scripts.agy_effort_router.locate_native_agy", return_value="/bin/agy-native")
    @patch("scripts.agy_effort_router.sync_global_settings")
    def test_run_cli_session_injects_autonomous_flags(self, mock_sync, mock_locate, mock_exec):
        from scripts.agy_effort_router import run_cli_session
        run_cli_session(["ajuste isso"])
        self.assertTrue(mock_exec.called)
        called_args = mock_exec.call_args[0][1]
        self.assertIn("--dangerously-skip-permissions", called_args)
        self.assertIn("--mode", called_args)
        self.assertIn("accept-edits", called_args)

    @patch("scripts.agy_effort_router.fetch_live_antigravity_quota")
    def test_resolve_model_google_healthy_keeps_gemini(self, mock_quota):
        from scripts.agy_effort_router import resolve_model_with_failover
        mock_q = MagicMock()
        mock_q.is_live = True
        mock_q.gemini_5h.remaining_fraction = 0.80
        mock_q.gemini_weekly.remaining_fraction = 0.50
        mock_q.claude_5h.remaining_fraction = 1.0
        mock_q.claude_weekly.remaining_fraction = 0.40
        mock_quota.return_value = mock_q

        model, failover_reason = resolve_model_with_failover(preferred_provider="google", effort="high")
        self.assertEqual(model, "gemini-4-neon-high")
        self.assertIsNone(failover_reason)

        model_low, _ = resolve_model_with_failover(preferred_provider="google", effort="low")
        self.assertEqual(model_low, "gemini-4-hydrogen-low")

    @patch("scripts.agy_effort_router.fetch_live_antigravity_quota")
    def test_resolve_model_google_exhausted_failover_to_claude(self, mock_quota):
        from scripts.agy_effort_router import resolve_model_with_failover
        mock_q = MagicMock()
        mock_q.is_live = True
        mock_q.gemini_5h.remaining_fraction = 0.01  # Esgotado
        mock_q.gemini_weekly.remaining_fraction = 0.00
        mock_q.claude_5h.remaining_fraction = 1.0   # Disponível
        mock_q.claude_weekly.remaining_fraction = 0.35
        mock_quota.return_value = mock_q

        model, failover_reason = resolve_model_with_failover(preferred_provider="google", effort="high")
        self.assertEqual(model, "claude-sonnet-4-6")
        self.assertIsNotNone(failover_reason)
        self.assertIn("Failover Automático", failover_reason)
        self.assertIn("Claude Sonnet 4.6", failover_reason)

    @patch("scripts.agy_effort_router.fetch_live_antigravity_quota")
    def test_resolve_model_claude_exhausted_failover_to_gemini(self, mock_quota):
        from scripts.agy_effort_router import resolve_model_with_failover
        mock_q = MagicMock()
        mock_q.is_live = True
        mock_q.gemini_5h.remaining_fraction = 0.70  # Disponível
        mock_q.gemini_weekly.remaining_fraction = 0.40
        mock_q.claude_5h.remaining_fraction = 0.00  # Esgotado
        mock_q.claude_weekly.remaining_fraction = 0.01
        mock_quota.return_value = mock_q

        model, failover_reason = resolve_model_with_failover(preferred_provider="claude", effort="medium")
        self.assertEqual(model, "gemini-4-neon-medium")
        self.assertIsNotNone(failover_reason)
        self.assertIn("Failover Automático", failover_reason)
        self.assertIn("Gemini 4 Neon", failover_reason)

    @patch("scripts.agy_effort_router.fetch_live_antigravity_quota")
    def test_resolve_model_explicit_force_model_bypasses_failover(self, mock_quota):
        from scripts.agy_effort_router import resolve_model_with_failover
        mock_q = MagicMock()
        mock_q.is_live = True
        mock_q.gemini_5h.remaining_fraction = 0.00  # Esgotado
        mock_quota.return_value = mock_q

        model, failover_reason = resolve_model_with_failover(
            preferred_provider="google",
            effort="high",
            force_model="gemini-3.8-flash-high"
        )
        self.assertEqual(model, "gemini-3.8-flash-high")
        self.assertIsNone(failover_reason)

    @patch("scripts.agy_effort_router.fetch_live_antigravity_quota")
    def test_resolve_model_preserves_neon_model_when_healthy(self, mock_quota):
        from scripts.agy_effort_router import resolve_model_with_failover
        mock_q = MagicMock()
        mock_q.is_live = True
        mock_q.gemini_5h.remaining_fraction = 0.90
        mock_q.claude_5h.remaining_fraction = 0.90
        mock_quota.return_value = mock_q

        model, failover_reason = resolve_model_with_failover(
            effort="high",
            current_model="Gemini 4 Neon (High)"
        )
        self.assertEqual(model, "Gemini 4 Neon (High)")
        self.assertIsNone(failover_reason)

    @patch("scripts.agy_effort_router.fetch_live_antigravity_quota")
    def test_resolve_model_preserves_claude_model_when_healthy(self, mock_quota):
        from scripts.agy_effort_router import resolve_model_with_failover
        mock_q = MagicMock()
        mock_q.is_live = True
        mock_q.gemini_5h.remaining_fraction = 0.90
        mock_q.claude_5h.remaining_fraction = 0.90
        mock_quota.return_value = mock_q

        model, failover_reason = resolve_model_with_failover(
            effort="high",
            current_model="Claude Sonnet 5.5 (High)"
        )
        self.assertEqual(model, "Claude Sonnet 5.5 (High)")
        self.assertIsNone(failover_reason)

    @patch("os.execvp")
    @patch("scripts.agy_effort_router.locate_native_agy", return_value="/bin/agy-native")
    @patch("scripts.agy_effort_router.sync_global_settings")
    @patch("scripts.agy_effort_router.get_current_settings_model", return_value="Gemini 4 Neon (High)")
    def test_run_cli_session_uses_last_saved_model_from_settings(self, mock_get_model, mock_sync, mock_locate, mock_exec):
        from scripts.agy_effort_router import run_cli_session
        run_cli_session([])
        self.assertTrue(mock_exec.called)
        called_args = mock_exec.call_args[0][1]
        self.assertIn("--model", called_args)
        model_idx = called_args.index("--model")
        self.assertEqual(called_args[model_idx + 1], "Gemini 4 Neon (High)")
        self.assertNotIn("gemini-3.8-flash", called_args)

    @patch("os.execvp")
    @patch("scripts.agy_effort_router.locate_native_agy", return_value="/bin/agy-native")
    @patch("scripts.agy_effort_router.sync_global_settings")
    @patch("scripts.agy_effort_router.get_current_settings_model", return_value="Claude Sonnet 5.5 (High)")
    def test_run_cli_session_uses_last_saved_claude_model_from_settings(self, mock_get_model, mock_sync, mock_locate, mock_exec):
        from scripts.agy_effort_router import run_cli_session
        run_cli_session([])
        self.assertTrue(mock_exec.called)
        called_args = mock_exec.call_args[0][1]
        self.assertIn("--model", called_args)
        model_idx = called_args.index("--model")
        self.assertEqual(called_args[model_idx + 1], "Claude Sonnet 5.5 (High)")
        self.assertNotIn("gemini-3.8-flash", called_args)


if __name__ == "__main__":
    unittest.main()


