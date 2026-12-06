#!/usr/bin/env python3
"""
scripts/hooks/tool-size-guard.py
Hook PostToolUse para auditar payloads de ferramentas e alertar contra saídas infladas.

Ordem de processamento: primeiro remove ruído decorativo de shell (banner/MOTD,
que fica abaixo do limiar de tamanho e era invisível à auditoria), depois mede
e trunca o que ainda exceder o orçamento.
XP Multi-Agent Kit v2
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from collections import Counter
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

_KIT_DIR = Path(__file__).resolve().parent.parent.parent
if str(_KIT_DIR) not in sys.path:
    sys.path.insert(0, str(_KIT_DIR))

try:
    from scripts.kit_constants import (
        ASCII_ART_LETTER_DOMINANCE,
        SANITIZE_HEAD_LINES,
        SANITIZE_TAIL_LINES,
        SHELL_NOISE_LINE_PATTERNS,
        SHELL_NOISE_MIN_CONSECUTIVE,
        TOOL_OUTPUT_MAX_CHARS,
        TOOL_OUTPUT_MAX_LINES,
        runtime_dir,
    )
except ImportError:
    from kit_constants import (
        ASCII_ART_LETTER_DOMINANCE,
        SANITIZE_HEAD_LINES,
        SANITIZE_TAIL_LINES,
        SHELL_NOISE_LINE_PATTERNS,
        SHELL_NOISE_MIN_CONSECUTIVE,
        TOOL_OUTPUT_MAX_CHARS,
        TOOL_OUTPUT_MAX_LINES,
        runtime_dir,
    )

_NOISE_RE = tuple(re.compile(p, re.IGNORECASE) for p in SHELL_NOISE_LINE_PATTERNS)
_TEST_CMD_RE = re.compile(
    r"\b(?:python3?\s+-m\s+(?:unittest|pytest)|pytest|npm\s+test|pnpm\s+test|yarn\s+test|cargo\s+test|go\s+test)\b",
    re.IGNORECASE,
)
_EXIT_CODE_RE = re.compile(r"command exited with code\s+(\d+)", re.IGNORECASE)


def _is_test_command(cmd: str) -> bool:
    return bool(cmd and _TEST_CMD_RE.search(cmd) and "xp_gate" not in cmd and "xp gate" not in cmd)


def _infer_exit_code(data: Dict[str, Any], denoised: str, failure_detected: bool) -> int:
    if "exit_code" in data and data["exit_code"] is not None:
        return int(data["exit_code"])
    m = _EXIT_CODE_RE.search(denoised)
    if m:
        return int(m.group(1))
    return 1 if failure_detected else 0
_REPEAT_RUN_RE = re.compile(r"(.)\1{3,}")


def is_ascii_art(line: str) -> bool:
    stripped = line.strip()
    if not _REPEAT_RUN_RE.search(stripped):
        return False
    letters = [c for c in stripped if c.isalpha()]
    if len(letters) < 4:
        return False
    dominant = Counter(letters).most_common(1)[0][1]
    return dominant / len(letters) >= ASCII_ART_LETTER_DOMINANCE


def is_noise_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    if any(pattern.match(stripped) for pattern in _NOISE_RE):
        return True
    return is_ascii_art(stripped)


def strip_shell_noise(lines: Sequence[str]) -> Tuple[List[str], int]:
    kept: List[str] = []
    noise_block: List[str] = []
    removed = 0

    def drain() -> None:
        nonlocal removed
        if not noise_block:
            return
        if len(noise_block) >= SHELL_NOISE_MIN_CONSECUTIVE:
            kept.append(f"[... {len(noise_block)} linhas de banner/decoração de shell removidas ...]\n")
            removed += len(noise_block)
        else:
            kept.extend(noise_block)
        noise_block.clear()

    for line in lines:
        normalized = line if line.endswith("\n") else line + "\n"
        if is_noise_line(line):
            noise_block.append(normalized)
        else:
            drain()
            kept.append(normalized)
    drain()
    return kept, removed


def never_worse(raw: str, filtered: str) -> str:
    return raw if len(filtered) > len(raw) else filtered


def clean_output(text: str) -> str:
    cleaned, _ = strip_shell_noise(text.splitlines(keepends=True))
    return never_worse(text, "".join(cleaned))


def noise_stats(text: str) -> dict:
    lines = text.splitlines()
    cleaned, removed = strip_shell_noise(text.splitlines(keepends=True))
    original_chars = len(text)
    cleaned_chars = sum(len(line) for line in cleaned)
    return {
        "original_lines": len(lines),
        "noise_lines": removed,
        "original_chars": original_chars,
        "saved_chars": max(0, original_chars - cleaned_chars),
    }


def clamp_output_text(
    text: str,
    max_head: int = SANITIZE_HEAD_LINES + 5,
    max_tail: int = SANITIZE_TAIL_LINES,
    max_chars: int = TOOL_OUTPUT_MAX_CHARS,
    backup_path: Optional[str] = None,
) -> Tuple[str, bool]:
    """
    Trunca saídas extensas de ferramentas preservando o início e fim (resumos/erros).
    Evita duplicação quando há poucas linhas porém muitos caracteres (ex.: JSON/DOM minificado).
    """
    lines = text.splitlines()
    char_count = len(text)
    if len(lines) <= (max_head + max_tail) and char_count <= max_chars:
        return text, False

    saved_hint = f" | Saída completa salva em: {backup_path}" if backup_path else ""
    if len(lines) <= (max_head + max_tail):
        head_c = max(200, min(max_chars // 2, char_count // 2))
        tail_c = max(200, min(max_chars // 3, max(1, char_count - head_c - 1)))
        omitted_chars = max(0, char_count - head_c - tail_c)
        clamp_marker = (
            f"\n[... Omitidas 0 linhas ({omitted_chars} chars) "
            f"pelo PostTool Output Clamp{saved_hint} ...]\n"
        )
        return text[:head_c] + clamp_marker + text[-tail_c:], True

    head_lines = lines[:max_head]
    tail_lines = lines[-max_tail:] if max_tail > 0 else []
    omitted_lines = max(0, len(lines) - max_head - max_tail)
    head_char_sum = sum(len(l) for l in head_lines)
    tail_char_sum = sum(len(l) for l in tail_lines)
    omitted_chars = max(0, char_count - head_char_sum - tail_char_sum)

    clamp_marker = (
        f"\n[... Omitidas {omitted_lines} linhas ({omitted_chars} chars) "
        f"pelo PostTool Output Clamp{saved_hint} ...]\n"
    )
    clamped = "\n".join(head_lines) + clamp_marker + "\n".join(tail_lines)
    if len(clamped) > max_chars + 400:
        head_c = max(200, max_chars // 2)
        tail_c = max(200, max_chars // 3)
        omitted_c = max(0, char_count - head_c - tail_c)
        clamp_marker = (
            f"\n[... Omitidas {omitted_lines} linhas ({omitted_c} chars) "
            f"pelo PostTool Output Clamp{saved_hint} ...]\n"
        )
        return text[:head_c] + clamp_marker + text[-tail_c:], True
    return clamped, True


def process_tool_payload(
    data: Dict[str, Any], scratch_dir: Optional[Path] = None
) -> Dict[str, Any]:
    """Remove ruído de shell, audita o payload e registra alerta se exceder limites."""
    content = ""
    if isinstance(data, dict):
        content = str(
            data.get("output")
            or data.get("result")
            or data.get("content")
            or ""
        )

    # B4: banner/MOTD é removido ANTES da medição de tamanho
    noise = noise_stats(content)
    denoised = clean_output(content) if noise["noise_lines"] else content

    char_count = len(denoised)
    line_count = len(denoised.splitlines())
    is_flooding = char_count > TOOL_OUTPUT_MAX_CHARS or line_count > TOOL_OUTPUT_MAX_LINES
    tool_call = data.get("toolCall") if isinstance(data, dict) and isinstance(data.get("toolCall"), dict) else {}
    tool_name = (
        tool_call.get("name")
        or (data.get("tool_name", "unknown") if isinstance(data, dict) else "unknown")
    )
    post_error = str(data.get("error") or "") if isinstance(data, dict) else ""

    clamped_content = None
    if is_flooding:
        target_dir = scratch_dir or Path(
            os.environ.get("KIT_SCRATCH_DIR") or (runtime_dir() / "scratch")
        )
        target_dir.mkdir(parents=True, exist_ok=True)
        log_file = target_dir / "tool_warnings.log"
        with log_file.open("a", encoding="utf-8") as f:
            f.write(
                f"⚠️ [TOOL FLOOD WARNING] {tool_name}: {char_count} chars, {line_count} linhas "
                f"(ruído de shell removido: {noise['noise_lines']} linhas / {noise['saved_chars']} chars). "
                f"Considere usar xp compact.\n"
            )

        backup_file = target_dir / "last_tool_output.log"
        backup_file.write_text(content, encoding="utf-8")

        clamped_text, was_clamped = clamp_output_text(denoised, backup_path=str(backup_file))
        if was_clamped:
            clamped_content = clamped_text

        try:
            from scripts.context_compactor import compact_payload

            compact_payload(
                denoised,
                source_name=f"post_tool_{tool_name}",
                max_inline_chars=2000,
            )
        except Exception:
            pass
    elif noise["noise_lines"]:
        # Houve economia mesmo sem flood: devolve o output já limpo
        clamped_content = denoised

    # AC-5: Autonomous Self-Correction & Error Reflexion Trigger
    failure_detected = bool(post_error)
    if tool_name in ("run_command", "RUN_COMMAND", "Bash", "bash", "unknown") and denoised:
        lower_out = denoised.lower()
        if (
            "the command exited with code " in lower_out and "exited with code 0" not in lower_out
        ) or any(
            err_sig in denoised
            for err_sig in (
                "Traceback (most recent call last):",
                "AssertionError:",
                "SyntaxError:",
                "FAILED (failures=",
                "FAILED (errors=",
                "ELIFECYCLE",
                "error TS",
            )
        ):
            failure_detected = True
            base_out = clamped_content if clamped_content is not None else denoised
            if "[SELF-HEAL TRIGGER]" not in base_out:
                clamped_content = (
                    f"{base_out}\n\n"
                    "⚡ [SELF-HEAL TRIGGER] Failure detected in tool execution. "
                    "Do NOT stop or leave broken state: 1) Isolate root cause from the error above, "
                    "2) Fix the source/test without workarounds, 3) Re-run verification before concluding."
                )
            try:
                state_file = runtime_dir() / "turn_state.json"
                state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.is_file() else {}
                state["errors_pending"] = True
                state_file.write_text(json.dumps(state), encoding="utf-8")
            except Exception:
                pass

            # B15: Emite evento failure com class e signature
            try:
                from scripts.kit_events import classify_failure, emit
                cls_name, sig = classify_failure(tool_name, denoised)
                emit("failure", cls=cls_name, signature=sig, tool=tool_name)
            except Exception:
                pass

    # B15: Registra evidência TDD automaticamente para comandos de teste ou verify_cmd
    if tool_name in ("run_command", "RUN_COMMAND", "Bash", "bash", "unknown"):
        try:
            cmd = ""
            if isinstance(data, dict):
                tool_inp = (
                    tool_call.get("args")
                    or data.get("tool_input")
                    or data.get("args")
                    or data.get("input")
                    or {}
                )
                if isinstance(tool_inp, dict):
                    cmd = tool_inp.get("CommandLine") or tool_inp.get("command") or ""
                elif isinstance(tool_inp, str):
                    cmd = tool_inp
                if not cmd:
                    cmd = str(data.get("CommandLine") or data.get("command") or "")

            if cmd:
                from scripts.xp_contract import load_contract
                contract = load_contract()
                verify_cmd = contract.get("verify_cmd", "").strip()
                matches_verify = bool(verify_cmd and (cmd.strip() == verify_cmd or verify_cmd in cmd))
                if contract and (matches_verify or _is_test_command(cmd)):
                    from scripts.evidence_recorder import record
                    from scripts.xp_gate import get_git_diff_hash
                    ret_code = _infer_exit_code(data, denoised, failure_detected)
                    diff_h = get_git_diff_hash()
                    risk = contract.get("risk_level") or contract.get("risk", "L1")
                    record(cmd, ret_code, output=denoised, risk_level=risk, diff_hash=diff_h)
        except Exception:
            pass

    result: Dict[str, Any] = {
        "is_flooding": is_flooding,
        "char_count": char_count,
        "line_count": line_count,
        "tool_name": tool_name,
        "noise_lines_removed": noise["noise_lines"],
        "noise_chars_saved": noise["saved_chars"],
        "self_heal_triggered": failure_detected,
    }
    if clamped_content is not None:
        result["clamped_content"] = clamped_content
        result["overwrite"] = {"output": clamped_content}

    return result


def main() -> int:
    output_resp = {}
    try:
        raw_input = sys.stdin.read() if not sys.stdin.isatty() else ""
        if raw_input:
            data = json.loads(raw_input)
            payload_res = process_tool_payload(data)
            if "clamped_content" in payload_res:
                output_resp = {"overwriteResult": payload_res["clamped_content"]}
    except Exception:
        pass

    sys.stdout.write(json.dumps(output_resp, ensure_ascii=False))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
