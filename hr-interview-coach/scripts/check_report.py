#!/usr/bin/env python3
"""生产级确定性校验器：支持标准输入 JSON 管道（零临时文件污染）与文件批处理双模式。

核验维度：
1. 隐私脱敏（手机号、18位证件号、银行卡号、真实邮箱）及首行合规警告触发；
2. 原文引用真实性（『原文：「…」』必须存在于输入简历、已核实事实或历史对话中；
   『回答摘录』在提供本轮作答时必须能在作答原文中找到）；
3. 分项算分确定性求和（证据具体 0-3 + 思路清楚 0-3 + 职责与安全边界 0-2 + 切题表达 0-2 == 总分）及面试官禁打分约束；
4. 单轮单问与防重复追问核验（求职者问答轮次只问 1 道题，且不与历史已问问题高度雷同）；
5. 自然语言与越权结论拦截（禁止暴露内部英文状态码，禁止自动录用/淘汰/定性造假）；
6. 按阶段核验固定模板板块是否齐全（首轮诊断 / 追问点评 / 复盘定稿 / 面试官核实）。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

FORBIDDEN_INTERNAL_TERMS = (
    "claim_id",
    "source_span",
    "evidence_gap",
    "conflict_unresolved",
    "supported_by_answer",
    "knowledge_gap",
    "knowledge_uncertain",
    "evidence_level",
    "session_mode",
    "last_answer_class",
    "open_gaps",
    "conflict_flags",
    "asked_question_ids",
    "remaining_turns",
    "reason_for_next_question",
    "current_competency",
    "target_role",
    "turn_index",
    "off_topic",
)

FORBIDDEN_VERDICT_PHRASES = (
    "建议直接淘汰",
    "直接淘汰",
    "不予录用",
    "确认录用",
    "正式录用",
    "建议立即录用",
    "判定造假",
    "属于造假",
    "简历造假",
)

VALID_MODES = ("candidate", "recruiter")
VALID_STAGES = ("diagnosis", "qa", "recap", "recruiter")

# 仅排除标准保留/示例域名，避免把 user@myexample.com 误判为示例邮箱。
PLACEHOLDER_EMAIL_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "example.edu",
    "invalid",
    "localhost",
    "test",
}
PLACEHOLDER_EMAIL_TLDS = {"example", "invalid", "localhost", "test"}

QUOTE_RE = re.compile(
    r"原文\*?\*?\s*[：:]\*?\*?\s*[“\"「『]?([^”\"」』\n]+)[”\"」』]?",
)
ANSWER_QUOTE_RE = re.compile(
    r"(?:你的)?回答摘录\*?\*?\s*[：:]\*?\*?\s*[“\"「『]?([^”\"」』\n]+)[”\"」』]?",
)

SECTION_PATTERNS = {
    "diagnosis_spike": r"^###\s+[^\n]*简历挑刺",
    "diagnosis_rewrite": r"^###\s+[^\n]*真实改写与岗位对照",
    "followup": r"^###\s+[^\n]*下一道追问",
    "qa_review": r"^###\s+[^\n]*本轮作答点评",
    "tutoring": r"^###\s+[^\n]*补课建议",
    "recap": r"^###\s+[^\n]*演练复盘与定稿简历",
    "recruiter_table": r"^###\s+[^\n]*岗位要求与履历依据核对表",
    "recruiter_issues": r"^###\s+[^\n]*重点待核实点",
    "recruiter_questions": r"^###\s+[^\n]*建议当面追问的问题",
    "recruiter_disclaimer": r"^###\s+[^\n]*人工复核提醒",
}

RECAP_STRUCTURE_RE = re.compile(
    r"(求职意向|教育经历|技能与工具|专业技能|实习经历|项目经历|工作经历|校园经历|证书与培训|资格证书)"
)


def normalize_for_match(text: str) -> str:
    return re.sub(r"[\s，。！？；：、“”‘’\"'（）()【】\[\]《》—\-·、`*]", "", text)


def _email_domain(email: str) -> str:
    return email.rsplit("@", 1)[-1].lower().rstrip(".")


def is_placeholder_email(email: str) -> bool:
    domain = _email_domain(email)
    if not domain:
        return False
    if domain in PLACEHOLDER_EMAIL_DOMAINS:
        return True
    tld = domain.rsplit(".", 1)[-1]
    if tld in PLACEHOLDER_EMAIL_TLDS:
        return True
    for reserved in PLACEHOLDER_EMAIL_DOMAINS:
        if "." in reserved and (domain == reserved or domain.endswith("." + reserved)):
            return True
    return False


def contains_unmasked_pii(text: str) -> list[str]:
    issues: list[str] = []
    if re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", text):
        issues.append("检测到未脱敏的 11 位手机号码")
    if re.search(r"(?<!\d)\d{17}[\dXx](?!\d)", text):
        issues.append("检测到未脱敏的 18 位证件号码")
    if re.search(r"(?<!\d)(?:62\d{14,17})(?!\d)", text):
        issues.append("检测到未脱敏的银联卡号格式")
    emails = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    real_like_emails = [e for e in emails if not is_placeholder_email(e)]
    if real_like_emails:
        issues.append("检测到未脱敏邮箱（已隐去完整地址）")
    return issues


def _quote_parts(raw: str) -> list[str]:
    cleaned = raw.strip()
    return [p for p in re.split(r"\[[^\]]+\]", cleaned) if normalize_for_match(p)]


def _all_parts_in_corpus(parts: list[str], corpora: list[str]) -> bool:
    norms = [normalize_for_match(c) for c in corpora if c and c.strip()]
    if not norms:
        return False
    return all(any(normalize_for_match(p) in corpus for corpus in norms) for p in parts)


def check_quotes(
    resume_text: str,
    reply_text: str,
    extra_sources: list[str] | None = None,
) -> tuple[bool, str]:
    quoted = QUOTE_RE.findall(reply_text)
    if not quoted:
        return True, "本轮无显式『原文：』摘录字段（如纯问答或复盘轮次）"
    sources = [resume_text, *(extra_sources or [])]
    missing = []
    for q in quoted:
        parts = _quote_parts(q)
        if not parts:
            continue
        if not _all_parts_in_corpus(parts, sources):
            missing.append(q.strip())
    if missing:
        return False, f"以下引用未在输入简历或已核实事实中找到：{missing}"
    return True, f"已核验 {len(quoted)} 处简历/事实原话引用全部真实存在"


def check_answer_quotes(reply_text: str, answer_text: str | None) -> tuple[bool, str]:
    quoted = ANSWER_QUOTE_RE.findall(reply_text)
    if not quoted:
        return True, "本轮无『回答摘录』字段"
    if not answer_text or not answer_text.strip():
        return True, "已出现回答摘录，但本轮未提供作答原文，跳过对照（建议传入 answer）"
    missing = []
    for q in quoted:
        parts = _quote_parts(q)
        if not parts:
            continue
        if not _all_parts_in_corpus(parts, [answer_text]):
            missing.append(q.strip())
    if missing:
        return False, f"以下回答摘录未在本轮作答原文中找到：{missing}"
    return True, f"已核验 {len(quoted)} 处回答摘录与本轮作答一致"


def check_scores(reply_text: str, mode: str) -> tuple[bool, str]:
    total_match = re.search(r"总分[：:\s]*(\d+)\s*/\s*10", reply_text)
    if mode == "recruiter":
        if total_match:
            return False, "面试官核实模式严禁输出候选人练习打分"
        return True, "面试官模式未输出练习打分，符合要求"

    if not total_match:
        return True, "当前为首轮诊断或终局复盘轮次（无单题打分块）"

    total = int(total_match.group(1))
    if total < 0 or total > 10:
        return False, f"总分 {total} 超出允许范围 0–10"
    specs = [
        ("证据具体", 3),
        ("思路清楚", 3),
        ("职责与安全边界", 2),
        ("切题表达", 2),
    ]
    values: dict[str, int] = {}
    for label, max_score in specs:
        m = re.search(rf"{label}[：:\s]*(\d+)\s*/\s*{max_score}", reply_text)
        if not m:
            return False, f"缺少分项『{label} X/{max_score}』"
        val = int(m.group(1))
        if val < 0 or val > max_score:
            return False, f"分项『{label}』得分 {val} 超出允许范围 0–{max_score}"
        values[label] = val

    expected = sum(values.values())
    if expected != total:
        return False, f"四项得分相加为 {expected}，但总分写成了 {total}"
    return True, f"四项得分求和校验通过（{values} -> {total}/10）"


def extract_followup_block(reply_text: str) -> str | None:
    m = re.search(r"^###\s+[^\n]*下一道追问[^\n]*\n(.*?)(?=^###\s+|\Z)", reply_text, re.M | re.S)
    return m.group(1).strip() if m else None


def _count_question_marks_excluding_focus(block: str) -> int:
    """考察重点句中的问号不计入‘追问题量’，避免合格的单题被误杀。"""
    lines = []
    for line in block.splitlines():
        if re.match(r"^\s*[-*]?\s*\**(?:考察重点|本轮为何这样问|本轮为什么这样问|切换原因)", line):
            continue
        lines.append(line)
    text = "\n".join(lines)
    return text.count("？") + text.count("?")



def _followup_core_question(block: str) -> str:
    """去掉考察重点等附注，只保留本轮实际发出的问句，供防重比对。"""
    lines = []
    for line in block.splitlines():
        if re.match(r"^\s*[-*]?\s*\**(?:考察重点|本轮为何这样问|本轮为什么这样问|切换原因)", line):
            continue
        lines.append(line)
    core = "\n".join(lines).strip()
    return core or block.strip()


def check_single_and_dedup_question(
    reply_text: str,
    mode: str,
    asked_questions: list[str] | None = None,
    stage: str | None = None,
) -> tuple[bool, str]:
    if mode != "candidate":
        return True, "非求职者问答模式，跳过单题核验"
    if stage == "recap":
        return True, "终局复盘轮次不再追问，跳过单题核验"

    has_stop_section = bool(
        re.search(r"^###\s+[^\n]*(?:补课建议|演练复盘与定稿简历)", reply_text, re.M)
    )
    block = extract_followup_block(reply_text)
    if block is None:
        if has_stop_section:
            return True, "已触发停止追问分支（补课建议或终局复盘），符合收敛规则"
        return False, "求职者模式缺少『### ⚡【下一道追问】』（也未进入补课或复盘收尾）"

    numbered = re.findall(r"^\s*(?:[1-9][.)、]|[（(][1-9][)）]|[-*]\s*问题\s*[1-9])", block, re.M)
    qmarks = _count_question_marks_excluding_focus(block)
    if len(numbered) > 1 or qmarks > 2:
        return False, f"单轮追问过多（编号项 {len(numbered)} 个，问号 {qmarks} 个），每轮只能聚焦 1 道核心问题"
    if qmarks == 0:
        return False, "『下一道追问』小节未包含问句"

    if asked_questions:
        current_core = _followup_core_question(block)
        norm_cur = normalize_for_match(current_core)
        for prev in asked_questions:
            norm_prev = normalize_for_match(_followup_core_question(prev))
            if norm_prev and SequenceMatcher(None, norm_cur, norm_prev).ratio() >= 0.78:
                return False, "本轮追问与之前已问过的问题高度重复，请切换问题或进入复盘"
    return True, "单轮仅聚焦 1 道核心追问且无重复发问"


def _present_sections(reply_text: str) -> dict[str, bool]:
    return {
        name: bool(re.search(pattern, reply_text, re.M))
        for name, pattern in SECTION_PATTERNS.items()
    }


def detect_stage(reply_text: str, mode: str, stage: str | None) -> str | None:
    if stage:
        normalized = stage.strip().lower()
        aliases = {
            "diagnosis": "diagnosis",
            "diagnose": "diagnosis",
            "a": "diagnosis",
            "qa": "qa",
            "followup": "qa",
            "b": "qa",
            "recap": "recap",
            "summary": "recap",
            "final": "recap",
            "c": "recap",
            "recruiter": "recruiter",
            "interviewer": "recruiter",
        }
        return aliases.get(normalized, normalized)
    if mode == "recruiter":
        return "recruiter"
    flags = _present_sections(reply_text)
    if flags["recruiter_table"] or flags["recruiter_issues"]:
        return "recruiter"
    if flags["recap"]:
        return "recap"
    if flags["qa_review"] or flags["tutoring"]:
        return "qa"
    if flags["diagnosis_spike"] or flags["diagnosis_rewrite"]:
        return "diagnosis"
    return None


def check_template_structure(reply_text: str, mode: str, stage: str | None) -> tuple[bool, str]:
    resolved = detect_stage(reply_text, mode, stage)
    flags = _present_sections(reply_text)
    recruiter_marks = (
        flags["recruiter_table"]
        or flags["recruiter_issues"]
        or flags["recruiter_questions"]
        or flags["recruiter_disclaimer"]
    )
    candidate_marks = (
        flags["diagnosis_spike"]
        or flags["diagnosis_rewrite"]
        or flags["qa_review"]
        or flags["recap"]
    )

    if mode == "recruiter" and candidate_marks and not recruiter_marks:
        return False, "面试官核实模式误用了求职者练习模板"
    if mode == "candidate" and recruiter_marks and not candidate_marks:
        return False, "求职者模式误用了面试官核实模板"

    if resolved is None:
        return True, "未指定且无法识别输出阶段，已跳过板块完整性核验"
    if resolved not in VALID_STAGES:
        return False, f"无法识别的阶段『{resolved}』，可选：{', '.join(VALID_STAGES)}"
    if mode == "recruiter" and resolved != "recruiter":
        return False, "面试官核实模式的 stage 必须是 recruiter"
    if mode == "candidate" and resolved == "recruiter":
        return False, "求职者模式不应使用面试官核实阶段模板"

    missing: list[str] = []
    notes: list[str] = []
    if resolved == "diagnosis":
        if not flags["diagnosis_spike"]:
            missing.append("简历挑刺·原话核验")
        if not flags["diagnosis_rewrite"]:
            missing.append("真实改写与岗位对照")
        if not flags["followup"]:
            missing.append("下一道追问")
    elif resolved == "qa":
        if flags["tutoring"] and not flags["qa_review"]:
            missing.append("本轮作答点评")
        elif not flags["qa_review"] and not flags["tutoring"]:
            missing.append("本轮作答点评")
        if not flags["followup"] and not flags["tutoring"] and not flags["recap"]:
            missing.append("下一道追问（或补课建议/复盘收尾）")
        if flags["qa_review"] and not re.search(
            r"(本项目前状态|已补出实据|仍缺关键细节|前后说法需先澄清|建议换项或补课)",
            reply_text,
        ):
            missing.append("本项目前状态（已补出实据 / 仍缺关键细节 / 前后说法需先澄清 / 建议换项或补课）")
    elif resolved == "recap":
        if not flags["recap"]:
            missing.append("演练复盘与定稿简历")
        elif not RECAP_STRUCTURE_RE.search(reply_text):
            missing.append("定稿简历缺少结构化板块（如求职意向、教育经历、技能与工具、实习/项目经历）")
        else:
            notes.append("定稿简历已包含结构化板块")
    elif resolved == "recruiter":
        if not flags["recruiter_table"]:
            missing.append("岗位要求与履历依据核对表")
        if not flags["recruiter_issues"]:
            missing.append("重点待核实点")
        if not flags["recruiter_questions"]:
            missing.append("建议当面追问的问题")
        if not flags["recruiter_disclaimer"]:
            missing.append("人工复核提醒")

    if missing:
        return False, f"阶段 {resolved} 缺少必要板块：{'、'.join(missing)}"
    extra = f"；{'；'.join(notes)}" if notes else ""
    return True, f"阶段 {resolved} 模板板块完整{extra}"


def evaluate(
    resume_text: str,
    reply_text: str,
    mode: str = "candidate",
    asked_questions: list[str] | None = None,
    facts: list[str] | None = None,
    answer_text: str | None = None,
    stage: str | None = None,
    state: dict | None = None,
) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []

    if mode not in VALID_MODES:
        results.append(
            {
                "check": "运行模式合法性",
                "passed": False,
                "detail": f"mode 只能是 candidate 或 recruiter，当前为『{mode}』",
            }
        )
        # 仍继续后续检查，默认按 candidate 的宽松路径以外的显式失败为主。
    else:
        results.append({"check": "运行模式合法性", "passed": True, "detail": f"当前模式 {mode}"})

    input_pii = contains_unmasked_pii(resume_text)
    output_pii = contains_unmasked_pii(reply_text)
    first_line = reply_text.lstrip().splitlines()[0] if reply_text.strip() else ""
    warn_ok = (not input_pii) or ("数据合规警告" in first_line)
    pii_ok = (not output_pii) and warn_ok
    pii_msg = (
        "输出无未脱敏隐私残留" + ("，且首行已正确发出数据合规警告" if input_pii else "")
        if pii_ok
        else f"输出隐私残留={output_pii}；输入含隐私时首行警告={warn_ok}"
    )
    results.append({"check": "隐私脱敏检查", "passed": pii_ok, "detail": pii_msg})

    quote_ok, quote_msg = check_quotes(resume_text, reply_text, facts)
    answer_ok, answer_msg = check_answer_quotes(reply_text, answer_text)
    combined_quote_ok = quote_ok and answer_ok
    combined_quote_msg = quote_msg if quote_ok and answer_ok and "无显式" in quote_msg and "无『回答摘录』" in answer_msg else "；".join(
        m for m, ok_flag in ((quote_msg, True), (answer_msg, True)) if m
    )
    if not quote_ok or not answer_ok:
        combined_quote_msg = "；".join(
            [m for ok_flag, m in ((quote_ok, quote_msg), (answer_ok, answer_msg)) if not ok_flag]
        )
    results.append({"check": "原文引用真实性", "passed": combined_quote_ok, "detail": combined_quote_msg})

    score_ok, score_msg = check_scores(reply_text, mode if mode in VALID_MODES else "candidate")
    results.append({"check": "分项算分与模式打分约束", "passed": score_ok, "detail": score_msg})

    single_ok, single_msg = check_single_and_dedup_question(
        reply_text,
        mode if mode in VALID_MODES else "candidate",
        asked_questions,
        detect_stage(reply_text, mode if mode in VALID_MODES else "candidate", stage),
    )
    results.append({"check": "单轮单问与防重约束", "passed": single_ok, "detail": single_msg})

    leaked_terms = [t for t in FORBIDDEN_INTERNAL_TERMS if t in reply_text]
    verdict_bad = [w for w in FORBIDDEN_VERDICT_PHRASES if w in reply_text]
    state_leak = []
    if isinstance(state, dict):
        for key in state.keys():
            token = str(key)
            if token in reply_text and token in FORBIDDEN_INTERNAL_TERMS:
                state_leak.append(token)
    boundary_ok = (not leaked_terms) and (not verdict_bad) and (not state_leak)
    boundary_msg = (
        "全中文自然表述，无内部字段泄露、无越权录用或造假定性"
        if boundary_ok
        else f"暴露内部字段={leaked_terms}；越权定性词={verdict_bad}；状态字段泄露={state_leak}"
    )
    results.append({"check": "自然语言与合规边界", "passed": boundary_ok, "detail": boundary_msg})

    struct_ok, struct_msg = check_template_structure(
        reply_text, mode if mode in VALID_MODES else "candidate", stage
    )
    results.append({"check": "阶段模板完整性", "passed": struct_ok, "detail": struct_msg})
    return results


def _load_stdin_payload() -> dict:
    raw = sys.stdin.buffer.read()
    if not raw.strip():
        raise ValueError("标准输入为空，请传入 JSON 负载")
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    try:
        payload = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise ValueError(f"标准输入不是合法 UTF-8：{exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"标准输入不是合法 JSON：{exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("JSON 根节点必须是对象")
    return payload


def _string_list(value: object) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, list):
        return [str(x) for x in value]
    if isinstance(value, str) and value.strip():
        return [value]
    return None


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "stdin JSON 字段：\n"
            "  mode             candidate | recruiter\n"
            "  stage            diagnosis | qa | recap | recruiter（可选，缺省则自动识别）\n"
            "  resume           原始简历文本\n"
            "  reply            本轮拟对外输出的回复\n"
            "  answer           求职者本轮作答原文（用于核验『回答摘录』）\n"
            "  asked_questions  历史已问问题列表（用于防重复追问）\n"
            "  facts            已核实事实/历史对话摘录（用于核验非简历原文引用）\n"
            "  state            可选内部工作备忘对象（不得出现在 reply 正文）\n"
        ),
    )
    parser.add_argument(
        "--stdin-json",
        action="store_true",
        help="从标准输入读取 JSON 负载（推荐，不写临时文件）",
    )
    parser.add_argument("--resume", help="输入简历文件路径（批处理模式）")
    parser.add_argument("--reply", help="模型回复文件路径（批处理模式）")
    parser.add_argument("--answer", help="本轮作答原文文件路径（批处理模式，可选）")
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default="candidate",
        help="candidate=求职者模式，recruiter=面试官核实模式",
    )
    parser.add_argument(
        "--stage",
        choices=VALID_STAGES,
        help="显式指定输出阶段；省略则按正文标题自动识别",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式结果")
    args = parser.parse_args()

    asked_questions: list[str] | None = None
    facts: list[str] | None = None
    answer_text: str | None = None
    stage: str | None = args.stage
    state: dict | None = None

    try:
        if args.stdin_json:
            payload = _load_stdin_payload()
            resume_text = str(payload.get("resume", ""))
            reply_text = str(payload.get("reply", ""))
            mode = str(payload.get("mode", args.mode) or args.mode)
            answer_text = payload.get("answer")
            if answer_text is not None:
                answer_text = str(answer_text)
            asked_questions = _string_list(payload.get("asked_questions"))
            facts = _string_list(payload.get("facts") or payload.get("history_facts"))
            if payload.get("stage"):
                stage = str(payload.get("stage"))
            raw_state = payload.get("state")
            if isinstance(raw_state, dict):
                state = raw_state
        else:
            if not args.resume or not args.reply:
                parser.error("请使用 --stdin-json，或同时传入 --resume 与 --reply")
            resume_text = Path(args.resume).read_text(encoding="utf-8-sig")
            reply_text = Path(args.reply).read_text(encoding="utf-8-sig")
            mode = args.mode
            if args.answer:
                answer_text = Path(args.answer).read_text(encoding="utf-8-sig")
    except (OSError, ValueError) as exc:
        message = f"无法读取输入：{exc}"
        if args.json:
            print(json.dumps({"passed": False, "error": message}, ensure_ascii=False, indent=2))
        else:
            print(message, file=sys.stderr)
        return 2

    results = evaluate(
        resume_text,
        reply_text,
        mode,
        asked_questions,
        facts,
        answer_text,
        stage,
        state,
    )
    all_ok = all(bool(item["passed"]) for item in results)

    if args.json:
        print(
            json.dumps(
                {"passed": all_ok, "mode": mode, "stage": detect_stage(reply_text, mode, stage), "results": results},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for item in results:
            tag = "PASS" if item["passed"] else "FAIL"
            print(f"[{tag}] {item['check']}：{item['detail']}")
        passed_count = sum(1 for item in results if item["passed"])
        print(f"{passed_count}/{len(results)} 项通过")

    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
