# 简历照妖镜

STRIP THE NOISE.  
剥去水分，看见实力。

「简历照妖镜」（对外也叫「毒舌 HR」）是一套可加载的离线技能包。它按「简历原话—本人动作—实际结果—现有依据—待核实问题」审阅履历、改写经历，并按上一轮回答决定下一问。求职者用它找出证据缺口，把经历改写成能拿去说的表述，并练习被追问时怎么答；招聘方用同一套方法生成提问提纲和待核实清单。招聘方模式仅供参考，不替代人工判断，也不自动决定录用或淘汰。

作品面向唐山市 TeleAgent 智能体高校开发者大赛「AI 就业赋能」赛道，作者单位为唐山科技职业技术学院。技能包目录名是 `hr-interview-coach`。

「毒舌」只是求职者模式里可选的口气，评分标准和证据判断不跟着变，也不会在没有依据时指控造假。规则里有一句写清楚的原则：证据不足，不等于造假。

仓库里的「园区网络运维实习生」是虚构示例。人物、经历和数字都是演示用的，文档和演示里会标明这一点，不能当成真实简历，也不能套到真人头上。

## 已实现

仓库里放的是完整离线技能包，包括审查规则、追问策略、网络运维 / 机电 / 仓储三类岗位卡、报告模板、虚构演示案例、可选的校验脚本，以及使用说明。

2026 年 11 月 22 日，在技能根目录执行过 `python3 -m unittest tests.test_check_report -v`，34 项全部通过。覆盖的是格式、引用、算分、隐私脱敏和两路追问分叉这类确定性检查。它验证的是规则和示例回复，不是真实多轮对话，也不是平台上的实际效果。

## 设计目标 / 待验证

技能能否导入 TeleAgent、脚本能否在指定环境执行、跨轮状态能不能保住，都还没有实测。用同一模型对比「普通提示词」和「加载本技能」的表现，以及跨模型对比，也还没有做。这些评测完成前，只讲机制和演示，不谈准确率，也不宣称已经部署或已经有使用量。

## 怎么用

1. 在能够加载技能文件的对话环境里，把 `hr-interview-coach/` 作为技能目录导入，入口是 `SKILL.md`。
2. 求职者模式：先提供脱敏后的简历和目标岗位，按首轮诊断、一对一追问、复盘定稿的顺序使用。
3. 招聘方模式：另开一个会话，不要带入求职者练习记录。输出仅供参考，不替代人工判断。
4. 可选质检需要 Python 3.10 及以上（只用标准库）。在 `hr-interview-coach/` 目录执行：

```bash
python3 -m unittest tests.test_check_report -v
printf '%s' "$payload" | python3 scripts/check_report.py --stdin-json --json
```

宿主跑不了 Python 时，按 `SKILL.md` 做人工核对，不要写成“已自动校验”。演示请用 `hr-interview-coach/references/demo-case.md` 里标明虚构的园区网络运维案例。

更完整的项目说明见 `简历照妖镜-项目大纲.md` 和 `简历照妖镜-技能说明.pdf`。

## 文件说明

| 路径 | 说明 |
| --- | --- |
| `hr-interview-coach/` | 离线技能包，含 `SKILL.md`、规则、岗位卡、校验脚本和测试 |
| `简历照妖镜-项目大纲.md` | 项目大纲 |
| `简历照妖镜-技能说明.pdf` | 技能说明（10 页） |
| `毒舌HR-路演静态版.pdf` | 路演 HTML 演示的 14 页静态备份，可直接翻阅 |
| `简历照妖镜-功能演示-720p.mp4` | 功能演示的 720p 压缩预览（1280×720，30 fps，约 3 分 48 秒） |
| `LICENSE` | MIT 许可证 |

## English

Resume Mirror (also called Toxic HR) is an offline skill pack for evidence-chain resume review, rewrite from confirmed facts only, and follow-up questions chosen from the previous answer. The same method can help a recruiter draft questions and a verification list. Recruiter mode is advisory only and does not replace human judgment or decide hiring outcomes.

Brand line: STRIP THE NOISE. / 剥去水分，看见实力。

This repository is a contest entry for the Tangshan TeleAgent college developer competition (AI employment track), from Tangshan Vocational College of Science and Technology. The skill directory is `hr-interview-coach`.

A core rule is: lack of evidence is not the same as fabrication. The “campus network operations intern” case is a fictional example and is labeled as such.

What is already in the pack: review rules, follow-up strategy, role cards, report templates, the fictional demo case, an optional checker script, and docs. On 22 Nov 2026, 34 local unit tests of the checker and sample replies passed. Those tests are deterministic checks of format, quotes, scoring, and two follow-up branches. They are not a measure of live interview quality.

Not yet verified: import into TeleAgent, script execution and session state on the target platform, end-to-end interview quality, and any comparison against a plain prompt or across models. Do not treat planned work as proven results, and do not claim accuracy, usage counts, or a production deployment.

Load `hr-interview-coach/` (entry: `SKILL.md`) in an environment that accepts skill files. Optional checks need Python 3.10+ (stdlib only). See the table above for the other files in this repository.
