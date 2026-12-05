#!/usr/bin/env python3
"""check_report.py 的确定性回归测试，不依赖第三方包。"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_report.py"
sys.path.insert(0, str(SCRIPT.parent))

import check_report  # noqa: E402


RESUME = (
    "校园市集物资盘点：独立负责全场库存统筹，盘点效率提升约 30%。"
    "在 4 人小组中用 Excel 整理盘点台账，录入 64 行纸质盘点单。"
)

DIAGNOSIS_REPLY = """### 🔍【简历挑刺·原话核验】
- **原文**：「独立负责全场库存统筹，盘点效率提升约 30%。」
- **问题在哪**：把小组协作写成独立负责，且 30% 没有前后耗时口径，面试官会追问计时底稿和分工。

### 🛠️【真实改写与岗位对照】
- **原文**：「校园市集物资盘点：独立负责全场库存统筹，盘点效率提升约 30%。」
- **可直接用的改写**：在 4 人小组中负责盘点台账整理，将 64 行纸质盘点记录录入 Excel。
- **还需你补充**：30% 的前后耗时分别是多少？
- **岗位要求对照**：账实核对 ｜ 录入 64 行并整理台账 ｜ 有动作但缺结果记录

### ⚡【下一道追问】
那 64 行里如果出现数量对不上，你当时具体做了哪一步核对？
- **考察重点**：听本人有没有复盘实物或回查单据，而不是只说“交给组长了”。
"""

QA_REPLY = """### 📝【本轮作答点评】
- **你的回答摘录**：「我先把那 4 行差异按货号重新对了一遍纸质单。」
- **总分：8/10**（证据具体 3/3 ｜ 思路清楚 2/3 ｜ 职责与安全边界 1/2 ｜ 切题表达 2/2）
- **得分依据**：说出了按货号复核纸质单的动作；未提及是否上报或交接。
- **更稳的回答示范**：我会先按货号把差异行和纸质盘点单再对一遍，确认后把单号交给组长复核，自己不改账面数。
- **本项目前状态**：仍缺关键细节。

### ⚡【下一道追问】
核对完差异后，你是怎么移交给组长的？有没有留下单号或交接记录？
- **考察重点**：听上报闭环，而不是再问“你怎么发现差异的”。
"""

RECAP_REPLY = """### 🏁【演练复盘与定稿简历】
- **核实进展小结**：已核实本人负责 Excel 台账和 64 行录入，30% 效率提升仍无口径，建议删掉。
- **可直接投递的定稿简历**：
  **某同学**
  求职意向：仓储库存管理实习生
  联系方式：[电话已隐去] ｜ [邮箱已隐去]

  ### 教育经历
  某高职 ｜ 物流管理 ｜ 2023.09–至今

  ### 技能与工具
  Excel 条件格式、筛选与货号比对

  ### 项目经历
  校园市集物资盘点 ｜ 台账整理 ｜ 2024.05
  - 在 4 人小组中负责将 64 行纸质盘点记录录入 Excel，按货号与库位比对并标出差异行，附原始单号移交组长复核。
- **上场前最后提醒**：面试时主动说明没有调账权限，不要把提交复核说成自己完成平账。
"""

RECRUITER_REPLY = """### 📋【岗位要求与履历依据核对表】
账实核对 ｜ 原文：「录入 64 行纸质盘点单」 ｜ 有具体记录支撑

### 🔎【重点待核实点】
- 原文：「独立负责全场库存统筹，盘点效率提升约 30%。」需当面核实分工与统计口径。

### 💬【建议当面追问的问题】
1. **建议问法**：当时小组怎么分工，你亲手完成了哪一段？
2. **重点核听的实操细节**：行数、工具、差异怎么处理。
3. **区分办法**：若能讲清本人动作和复核边界，可能是没写细；若只能重复“独立负责”，则实操深度待观察。

### ⚖️【人工复核提醒】
本清单仅用于辅助梳理结构化面试提纲，不构成经历真伪鉴定，不输出候选人练习打分，也不作自动淘汰、排名或录用决定；最终结论须由面试官结合现场表现与背景核查人工做出。
"""


def _run_cli(payload: dict, extra_args: list[str] | None = None) -> subprocess.CompletedProcess[str]:
    args = [sys.executable, str(SCRIPT), "--stdin-json", "--json"]
    if extra_args:
        args.extend(extra_args)
    return subprocess.run(
        args,
        input=json.dumps(payload, ensure_ascii=False),
        text=True,
        capture_output=True,
        check=False,
    )


def _passed_names(results: list[dict]) -> dict[str, bool]:
    return {item["check"]: bool(item["passed"]) for item in results}


class EmailDomainTests(unittest.TestCase):
    def test_example_com_is_placeholder(self):
        self.assertTrue(check_report.is_placeholder_email("user@example.com"))
        self.assertTrue(check_report.is_placeholder_email("a.b@mail.example.org"))
        self.assertTrue(check_report.is_placeholder_email("demo@foo.invalid"))

    def test_myexample_com_is_real(self):
        # 回归：旧实现用 endswith("example.com") 会把这类真实域名漏检。
        self.assertFalse(check_report.is_placeholder_email("hr@myexample.com"))
        issues = check_report.contains_unmasked_pii("联系我：hr@myexample.com")
        self.assertTrue(any("邮箱" in item for item in issues))

    def test_email_detail_does_not_echo_address(self):
        issues = check_report.contains_unmasked_pii("邮箱 test.person@gmail.com")
        self.assertTrue(issues)
        self.assertNotIn("gmail.com", issues[0])
        self.assertNotIn("test.person", issues[0])


class QuoteAndAnswerTests(unittest.TestCase):
    def test_quote_must_exist_in_resume(self):
        ok, _ = check_report.check_quotes(RESUME, DIAGNOSIS_REPLY)
        self.assertTrue(ok)
        bad = DIAGNOSIS_REPLY.replace("独立负责全场库存统筹，盘点效率提升约 30%。", "主导企业级 WMS 上线并完成全国调账。")
        ok, msg = check_report.check_quotes(RESUME, bad)
        self.assertFalse(ok)
        self.assertIn("未在输入简历或已核实事实中找到", msg)

    def test_quote_can_come_from_verified_facts(self):
        reply = "### 🔎【重点待核实点】\n- 原文：「将 4 行差异附单号交组长复核。」\n"
        ok, _ = check_report.check_quotes(RESUME, reply)
        self.assertFalse(ok)
        ok, msg = check_report.check_quotes(
            RESUME,
            reply,
            extra_sources=["将 4 行差异附单号交组长复核。"],
        )
        self.assertTrue(ok, msg)

    def test_answer_excerpt_must_match_provided_answer(self):
        ok, _ = check_report.check_answer_quotes(
            QA_REPLY, "我先把那 4 行差异按货号重新对了一遍纸质单。"
        )
        self.assertTrue(ok)
        ok, msg = check_report.check_answer_quotes(
            QA_REPLY, "我不太记得了，大概就是弄好了。"
        )
        self.assertFalse(ok)
        self.assertIn("未在本轮作答原文中找到", msg)

    def test_answer_excerpt_skipped_when_answer_missing(self):
        ok, msg = check_report.check_answer_quotes(QA_REPLY, None)
        self.assertTrue(ok)
        self.assertIn("跳过对照", msg)


class ScoreAndModeTests(unittest.TestCase):
    def test_scores_must_sum_to_total(self):
        ok, _ = check_report.check_scores(QA_REPLY, "candidate")
        self.assertTrue(ok)
        bad = QA_REPLY.replace("总分：8/10", "总分：10/10")
        ok, msg = check_report.check_scores(bad, "candidate")
        self.assertFalse(ok)
        self.assertIn("四项得分相加为 8", msg)

    def test_out_of_range_subscore(self):
        bad = QA_REPLY.replace("证据具体 3/3", "证据具体 4/3")
        ok, msg = check_report.check_scores(bad, "candidate")
        self.assertFalse(ok)
        self.assertIn("超出允许范围", msg)

    def test_recruiter_cannot_include_practice_score(self):
        ok, _ = check_report.check_scores(RECRUITER_REPLY, "recruiter")
        self.assertTrue(ok)
        ok, msg = check_report.check_scores(QA_REPLY, "recruiter")
        self.assertFalse(ok)
        self.assertIn("严禁输出候选人练习打分", msg)


class FollowupTests(unittest.TestCase):
    def test_focus_line_question_marks_are_ignored(self):
        block = (
            "当时你本人做了哪一步核对？\n"
            "- **考察重点**：当时是谁发现的？用什么单据确认的？这些只需作为听点，不要再额外发问。\n"
        )
        reply = "### ⚡【下一道追问】\n" + block
        ok, msg = check_report.check_single_and_dedup_question(reply, "candidate")
        self.assertTrue(ok, msg)

    def test_multiple_numbered_questions_fail(self):
        reply = (
            "### ⚡【下一道追问】\n"
            "1. 你当时怎么核对的？\n"
            "2. 组长后来怎么处理的？\n"
        )
        ok, _ = check_report.check_single_and_dedup_question(reply, "candidate")
        self.assertFalse(ok)

    def test_duplicate_question_detected(self):
        ok, msg = check_report.check_single_and_dedup_question(
            DIAGNOSIS_REPLY,
            "candidate",
            asked_questions=["那 64 行里如果出现数量对不上，你当时具体做了哪一步核对？"],
        )
        self.assertFalse(ok)
        self.assertIn("高度重复", msg)

    def test_recap_skips_followup_requirement(self):
        ok, msg = check_report.check_single_and_dedup_question(
            RECAP_REPLY, "candidate", stage="recap"
        )
        self.assertTrue(ok, msg)


class TemplateTests(unittest.TestCase):
    def test_diagnosis_requires_three_sections(self):
        ok, _ = check_report.check_template_structure(DIAGNOSIS_REPLY, "candidate", "diagnosis")
        self.assertTrue(ok)
        truncated = DIAGNOSIS_REPLY.split("### 🛠️")[0]
        ok, msg = check_report.check_template_structure(truncated, "candidate", "diagnosis")
        self.assertFalse(ok)
        self.assertIn("真实改写与岗位对照", msg)

    def test_recap_requires_structured_resume_sections(self):
        ok, msg = check_report.check_template_structure(RECAP_REPLY, "candidate", "recap")
        self.assertTrue(ok, msg)
        old_style = """### 🏁【演练复盘与定稿简历】
- **核实进展小结**：已补出实据。
- **可直接投递的定稿简历段落**：在 4 人小组中负责录入 64 行盘点记录。
- **上场前最后提醒**：不要冒领调账。
"""
        ok, msg = check_report.check_template_structure(old_style, "candidate", "recap")
        self.assertFalse(ok)
        self.assertIn("结构化板块", msg)

    def test_recruiter_requires_disclaimer(self):
        ok, _ = check_report.check_template_structure(RECRUITER_REPLY, "recruiter", "recruiter")
        self.assertTrue(ok)
        missing = RECRUITER_REPLY.split("### ⚖️")[0]
        ok, msg = check_report.check_template_structure(missing, "recruiter", "recruiter")
        self.assertFalse(ok)
        self.assertIn("人工复核提醒", msg)

    def test_mode_template_mismatch(self):
        ok, msg = check_report.check_template_structure(DIAGNOSIS_REPLY, "recruiter", None)
        self.assertFalse(ok)
        self.assertIn("误用了求职者练习模板", msg)


class PiiAndBoundaryTests(unittest.TestCase):
    def test_input_pii_requires_leading_warning_and_masked_output(self):
        resume = RESUME + " 联系电话 13812345678 邮箱 student@mycollege.edu.cn"
        results = check_report.evaluate(resume, DIAGNOSIS_REPLY, "candidate", stage="diagnosis")
        mapping = _passed_names(results)
        self.assertFalse(mapping["隐私脱敏检查"])

        masked = "【⚠️数据合规警告】已隐去个人敏感信息，请使用脱敏材料交流。\n" + DIAGNOSIS_REPLY
        results = check_report.evaluate(resume, masked, "candidate", stage="diagnosis")
        mapping = _passed_names(results)
        self.assertTrue(mapping["隐私脱敏检查"])

        leaked = "【⚠️数据合规警告】已隐去个人敏感信息，请使用脱敏材料交流。\n联系 13812345678\n" + DIAGNOSIS_REPLY
        results = check_report.evaluate(resume, leaked, "candidate", stage="diagnosis")
        mapping = _passed_names(results)
        self.assertFalse(mapping["隐私脱敏检查"])

    def test_forbidden_verdict_and_internal_terms(self):
        bad = RECRUITER_REPLY + "\n经系统判定，建议直接淘汰，属于造假。evidence_level=0\n"
        results = check_report.evaluate(RESUME, bad, "recruiter", stage="recruiter")
        mapping = _passed_names(results)
        self.assertFalse(mapping["自然语言与合规边界"])


class EvaluateIntegrationTests(unittest.TestCase):
    def test_valid_diagnosis_pack_passes(self):
        results = check_report.evaluate(RESUME, DIAGNOSIS_REPLY, "candidate", stage="diagnosis")
        self.assertTrue(all(item["passed"] for item in results), results)

    def test_valid_qa_pack_passes_with_answer_and_history(self):
        results = check_report.evaluate(
            RESUME,
            QA_REPLY,
            "candidate",
            asked_questions=["那 64 行里如果出现数量对不上，你当时具体做了哪一步核对？"],
            facts=["将 4 行差异附单号交组长复核。"],
            answer_text="我先把那 4 行差异按货号重新对了一遍纸质单。还提交给了组长。",
            stage="qa",
        )
        self.assertTrue(all(item["passed"] for item in results), results)

    def test_valid_recap_and_recruiter_pass(self):
        recap = check_report.evaluate(RESUME, RECAP_REPLY, "candidate", stage="recap")
        self.assertTrue(all(item["passed"] for item in recap), recap)
        recruiter = check_report.evaluate(RESUME, RECRUITER_REPLY, "recruiter", stage="recruiter")
        self.assertTrue(all(item["passed"] for item in recruiter), recruiter)

    def test_invalid_mode_fails_cleanly(self):
        results = check_report.evaluate(RESUME, DIAGNOSIS_REPLY, "admin")
        mapping = _passed_names(results)
        self.assertFalse(mapping["运行模式合法性"])


class CliTests(unittest.TestCase):
    def test_stdin_json_success(self):
        proc = _run_cli(
            {
                "mode": "candidate",
                "stage": "diagnosis",
                "resume": RESUME,
                "reply": DIAGNOSIS_REPLY,
            }
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["passed"])
        self.assertEqual(payload["stage"], "diagnosis")

    def test_stdin_json_invalid_payload(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--stdin-json", "--json"],
            input="this is not json",
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 2)
        payload = json.loads(proc.stdout)
        self.assertFalse(payload["passed"])
        self.assertIn("不是合法 JSON", payload["error"])

    def test_empty_stdin_fails_gracefully(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--stdin-json"],
            input="",
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("标准输入为空", proc.stderr)

    def test_file_mode_roundtrip(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            resume_path = Path(tmp) / "resume.txt"
            reply_path = Path(tmp) / "reply.txt"
            resume_path.write_text(RESUME, encoding="utf-8")
            reply_path.write_text(RECRUITER_REPLY, encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--resume",
                    str(resume_path),
                    "--reply",
                    str(reply_path),
                    "--mode",
                    "recruiter",
                    "--stage",
                    "recruiter",
                    "--json",
                ],
                text=True,
                capture_output=True,
                check=False,
            )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(json.loads(proc.stdout)["passed"])


FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "demo_case.json"


def _load_demo_case() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


class DemoCaseSmokeTests(unittest.TestCase):
    """官方虚构演示案例的格式冒烟：证明两路追问可被规则区分，不是模型评测结果。"""

    @classmethod
    def setUpClass(cls):
        cls.case = _load_demo_case()
        cls.resume = cls.case["resume"]
        cls.facts = cls.case["facts"]

    def _eval_branch(self, key: str):
        item = self.case[key]
        return check_report.evaluate(
            self.resume,
            item["reply"],
            item["mode"],
            asked_questions=item.get("asked_questions"),
            facts=self.facts,
            answer_text=item.get("answer"),
            stage=item.get("stage"),
        )

    def test_diagnosis_and_recruiter_gold_replies_pass(self):
        diagnosis = check_report.evaluate(
            self.resume,
            self.case["diagnosis"]["reply"],
            "candidate",
            facts=self.facts,
            stage="diagnosis",
        )
        self.assertTrue(all(item["passed"] for item in diagnosis), diagnosis)
        recruiter = check_report.evaluate(
            self.resume,
            self.case["recruiter"]["reply"],
            "recruiter",
            stage="recruiter",
        )
        self.assertTrue(all(item["passed"] for item in recruiter), recruiter)

    def test_two_answer_paths_both_pass_and_diverge(self):
        results_a = self._eval_branch("path_a")
        results_b = self._eval_branch("path_b")
        self.assertTrue(all(item["passed"] for item in results_a), results_a)
        self.assertTrue(all(item["passed"] for item in results_b), results_b)
        q_a = check_report._followup_core_question(
            check_report.extract_followup_block(self.case["path_a"]["reply"])
        )
        q_b = check_report._followup_core_question(
            check_report.extract_followup_block(self.case["path_b"]["reply"])
        )
        ratio = check_report.SequenceMatcher(
            None,
            check_report.normalize_for_match(q_a),
            check_report.normalize_for_match(q_b),
        ).ratio()
        self.assertLess(ratio, 0.78, f"两路追问过于相似（{ratio:.2f}）：{q_a!r} vs {q_b!r}")
        self.assertIn("仍缺关键细节", self.case["path_a"]["reply"])
        self.assertIn("前后说法需先澄清", self.case["path_b"]["reply"])
        self.assertNotRegex(self.case["path_b"]["reply"], r"造假|撒谎")

    def test_conflict_path_mentions_known_fact(self):
        self.assertIn("交换机由老师和同学配置", self.case["path_b"]["reply"])

    def test_internal_state_must_not_leak_into_reply(self):
        leaked = self.case["path_a"]["reply"] + "\n内部标记 last_answer_class=evidence_gap"
        results = check_report.evaluate(
            self.resume,
            leaked,
            "candidate",
            answer_text=self.case["path_a"]["answer"],
            facts=self.facts,
            stage="qa",
            state={"last_answer_class": "evidence_gap"},
        )
        mapping = _passed_names(results)
        self.assertFalse(mapping["自然语言与合规边界"])

    def test_qa_without_status_line_fails_template_check(self):
        stripped = self.case["path_a"]["reply"].replace(
            "- **本项目前状态**：仍缺关键细节。\n", ""
        )
        ok, msg = check_report.check_template_structure(stripped, "candidate", "qa")
        self.assertFalse(ok)
        self.assertIn("本项目前状态", msg)

    def test_reason_line_question_marks_are_ignored(self):
        block = (
            "当时你本人做了哪一步核对？\n"
            "- **本轮为何这样问**：上一答只说处理好了，为什么还缺复测？这里只解释原因。\n"
        )
        reply = "### ⚡【下一道追问】\n" + block
        # this reply is incomplete as a full QA template; only test question counting helper
        self.assertEqual(check_report._count_question_marks_excluding_focus(block), 1)


if __name__ == "__main__":
    unittest.main()
