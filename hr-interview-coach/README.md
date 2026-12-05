# 简历照妖镜（hr-interview-coach）

面向求职者与招聘方的双模式离线技能包：按证据链核验简历、零编造改写经历、根据上一轮回答自适应追问，并为面试官生成客观的核实清单与追问提纲。

- 使用时机与执行流程：[`SKILL.md`](SKILL.md)
- 改动、验收与待实测边界：[`CHANGELOG.md`](CHANGELOG.md)
- 参赛简介与演示提醒：[`CONTEST-NOTES.md`](CONTEST-NOTES.md)

本包不包含已完成的跨模型评测，也不表示已在 TeleAgent 赛事环境安装或验证。

## 环境

- Python 3.10+（仅用标准库，无需安装第三方依赖）
- 脚本是**可选**质检工具。若宿主不能运行 Python，请按 `SKILL.md` 做人工核对，不要宣称“已自动校验”。

## 校验拟输出的回复

不在磁盘写草稿，推荐用标准输入传入 JSON：

```bash
printf '%s' "$payload" | python3 scripts/check_report.py --stdin-json --json
```

必填字段：`mode`（`candidate` 或 `recruiter`）、`resume`、`reply`。

建议补全：`stage`、`asked_questions`、`facts`、`answer`；可选 `state`（内部工作备忘，不得写入 `reply`）。

退出码：`0` 全部通过，`1` 存在核验失败，`2` 输入无法解析。

## 运行回归测试

在技能根目录执行：

```bash
python3 -m unittest tests.test_check_report -v
```

当前为 34 个用例，包含官方虚构演示案例的两路追问分叉冒烟。这些测试验证的是校验规则与示例回复，不是真实模型对话或跨模型 A/B。
