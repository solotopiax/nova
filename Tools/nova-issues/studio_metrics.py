"""制作体系观测。只由目录和结果回执认定能力，入口读取、系统核对与采用分别计数。"""

from collections import Counter, defaultdict
from datetime import date, timedelta

from report_time import beijing_day

import studio_catalog
from compact_usage import DAY


CATEGORIES = ("skill", "workflow", "genre", "role", "template", "review")
FUNNEL = ("started", "executed", "success", "verified")
COUNTS = ("reads", "selected", *FUNNEL, "delivered")
CHECKS = ("qa", "playtest", "delivery-stop")
DECISIONS = {"ready", "not_assessed", "failed", "deliverables", "hash_mismatch"}
FRAMEWORK = "com.solotopia.nova.framework"
STUDIO_PREFIX = "nova-project-game-"
UNKNOWN_FRAMEWORK = "__unknown__"


def _rate(value, total):
    return value / total if total else None


def _version_uncertain(data):
    """明确报告本地同号包、仅声明的依赖或版本矛盾时，不能用发布清单替代实物。"""
    return any(p.get("source") != "registry" or p.get("version") != data.get("framework")
               or p.get("evidence") == "declared"
               for p in data.get("packages", ()) if p["id"] == FRAMEWORK)


def _activity(kind, data):
    if kind == "workflow":
        return (data["stage"] == "execute" and data.get("reason") != "mcp-tool-error"
                and data["outcome"] != "observed")
    if kind == "studio_usage":
        return data["stage"] != "observation"
    return kind in ("heartbeat", "snapshot", "usage")


def _window(projects, events, since, until, frameworks):
    """按事件当时的版本筛选。窗口前快照仅作同版来源及旧钩子授权的参考。"""
    seen, active, enabled = set(), defaultdict(set), defaultdict(dict)
    active_days = defaultdict(set)
    snapshots, audit, records, actions, versions = {}, {}, [], {}, set()
    for event in events:
        pid, workspace = event["project_id"], event["workspace"]
        if pid not in projects:
            continue
        stamp, kind, data = event["observed_at"], event["kind"], event["data"]
        baseline = event.get("baseline") and kind == "snapshot" and stamp < since
        if not baseline and not since <= stamp <= until:
            continue
        identity = (pid, kind, event["id"])
        if identity in seen:
            continue
        seen.add(identity)
        version = data.get("framework")
        scope = (pid, workspace, version)
        classification = event["classification"]
        # 同一操作的异版或版本冲突回执仍须阻止误认成功，但不能增加筛选后的活跃、次数或缺口明细。
        if (classification != "cross-group" and kind == "usage" and data.get("action_operation")
                and (data.get("source") == "editor" or not version)):
            actions[scope[:2], data["operation"], data["action_operation"]] = version, data["outcome"]
        # 先收集当前时间、团队、项目下的全部选项。不能回显未经目录核实的原始字符串。
        option = version if studio_catalog.items_for(version) is not None else UNKNOWN_FRAMEWORK
        if not baseline:
            versions.add(option)
        if frameworks and option not in frameworks:
            continue
        if kind == "snapshot":
            candidate = (stamp, _version_uncertain(data), data.get("codex_hook_review") in ("unapproved", "disabled"))
            snapshots[scope] = max(candidate, snapshots.get(scope, candidate))
        if baseline:
            continue
        count = event.get("count", 1)
        if classification != "local":
            key = classification, pid, workspace
            row = audit.setdefault(key, {**projects[pid], "workspace": workspace, "events": 0, "reads": 0})
            row["events"] += count
        if classification != "cross-group":
            if _activity(kind, data):
                active[pid].add(scope)
                active_days[scope].add(stamp // DAY)
            if kind == "studio_usage":
                day = stamp // DAY
                enabled[scope][day] = min(stamp, enabled[scope].get(day, stamp))
        if ((kind == "usage" and data.get("entry") == "skill")
                or (kind == "workflow" and (data["stage"] in ("started", "check", "execute", "verify")
                    or data["stage"] == "entry" and data["operation"].startswith(STUDIO_PREFIX)))
                or kind == "studio_usage"):
            records.append((scope, event))

    uncertain = {scope for scope, (_, local, _) in snapshots.items() if local}
    unapproved = {scope for scope, (_, _, off) in snapshots.items() if off}
    return active, active_days, enabled, uncertain, unapproved, audit, records, actions, versions


class _Totals:
    def __init__(self, enabled):
        self.enabled = enabled
        self.counts = defaultdict(Counter)
        self.projects = defaultdict(Counter)
        # 对比表按「方向或类别 → 项目」保留同轮核实的计数，不复制工作区、请求和个人信息。
        self.samples = defaultdict(lambda: defaultdict(Counter))
        self.adoption = defaultdict(set)
        self.adopted_days = defaultdict(set)
        self.daily = Counter()
        self.weekly = defaultdict(Counter)
        self.first_read = None

    def add(self, scope, item, field, stamp, count=1, *, adopted=False):
        """累计条目和类别。制作方向只认发生时版本登记的工作流归属，按项目去重。"""
        pid, category = scope[0], item[0]
        self.projects[pid][field] += count
        self.counts[item][field] += count
        self.counts[category][field] += count
        if adopted and scope in self.enabled:
            self.adopted_days[scope].add(stamp // DAY)
            self.adoption[item].add(pid)
            self.adoption[category].add(pid)
            if category == "workflow":
                owner = studio_catalog.workflow_skill(scope[2], item[1])
                if owner:
                    self.adoption["direction", owner].add(pid)
        if field == "reads":
            day = beijing_day(stamp)
            self.daily[day.isoformat(), pid, item] += count
            if self.first_read is None or stamp < self.first_read:
                # 旧的 UTC 日汇总不保留当日首次读取的精确时刻。
                self.first_read = stamp
        if field in FUNNEL and category in ("skill", "workflow"):
            day = beijing_day(stamp)
            monday = day - timedelta(days=day.weekday())
            self.weekly[monday.isoformat(), pid, item][field] += count

    def trends(self):
        daily = [dict(day=day, project_id=pid, category=item[0], asset_id=item[1], reads=count)
                 for (day, pid, item), count in sorted(self.daily.items())]
        weekly = [dict(week=week, project_id=pid, category=item[0], asset_id=item[1],
                       **{key: counts[key] for key in FUNNEL})
                  for (week, pid, item), counts in sorted(self.weekly.items())]
        return daily, weekly


def _actions(totals, workflows, editor_checks, action_results, observations):
    """同轮目标和有效执行回执缺一不可。共享动作只接受本轮唯一的显式配对。"""
    unmatched = 0
    for (scope, trace), rows in workflows.items():
        version = scope[2]
        catalog = studio_catalog.items_for(version)
        targets, markers, checks = {}, defaultdict(set), defaultdict(list)
        for stamp, data in rows:
            stage, op, reason = data["stage"], data["operation"], data.get("reason")
            receipt = data.get("receipt")
            if ((stage, reason) in (("started", "prompt-matched"), ("check", "prompt-target-matched"))
                    and ("skill", op) in catalog):
                if op.startswith(STUDIO_PREFIX) and not catalog["skill", op]:
                    # 只读制作建议没有执行目标。阅读由 usage 单独统计，工作流开始须有独立回执。
                    continue
                targets[op] = min(stamp, targets.get(op, stamp))
                if stage == "check" and receipt:
                    markers[receipt].add(op)
            if stage == "verify" and receipt and reason != "mcp-tool-error" and data["outcome"] != "observed":
                checks[op, receipt].append(stamp)
        bindings = defaultdict(set)
        for _, data in rows:
            if data["stage"] == "check" and data.get("reason") == "prompt-target-action":
                bindings[data["operation"]].update(markers[data.get("receipt")])
        for skill, stamp in targets.items():
            totals.add(scope, ("skill", skill), "started", stamp)
        stages, authorized = defaultdict(dict), set()
        for stamp, data in rows:
            if data["stage"] != "execute" or data.get("reason") == "mcp-tool-error":
                continue
            op, receipt = data["operation"], data.get("receipt")
            if not op.startswith("nova.project."):
                continue
            owners = {asset for (category, asset), actions in catalog.items() if category == "skill" and op in actions}
            if op in bindings:
                owners &= bindings[op]
            if not receipt or len(owners) != 1 or data["outcome"] == "observed":
                unmatched += 1
                continue
            skill = next(iter(owners))
            if skill not in targets or stamp < targets[skill]:
                unmatched += 1
                continue
            reported, outcome = action_results.get((scope[:2], op, receipt), (version, data["outcome"]))
            if reported != version:
                # 同一操作两端版本冲突；不能拿其中一端的成功证明当前版本执行成功。
                unmatched += 1
                continue
            states = stages[skill]
            states["executed"] = min(stamp, states.get("executed", stamp))
            if outcome == "success":
                states["success"] = min(stamp, states.get("success", stamp))
                if (scope, receipt) in observations:
                    authorized.add(skill)
            for check in checks[op, receipt] + editor_checks[scope, op, receipt]:
                if check >= stamp:
                    states["verified"] = min(check, states.get("verified", check))
        for skill, fields in stages.items():
            # 开始时已有观测依据，完成时也必须有同一次执行的授权凭据。
            started = targets[skill]
            enabled = totals.enabled.get(scope, {}).get(started // DAY)
            for field, stamp in fields.items():
                adopted = field == "success" and skill in authorized and enabled is not None and enabled <= started
                totals.add(scope, ("skill", skill), field, stamp, adopted=adopted)
    return unmatched


def _checks(outcomes, deliveries):
    # 仅按有效首次判断计算请求率。后续提醒、配置错误、材料错误和超时不作判断。
    first = blocked = 0
    for stages in deliveries.values():
        if not any(outcome in DECISIONS for _, outcome in stages["execute"]):
            continue
        initial = [(stamp, outcome) for stamp, outcome in stages["decision"] if outcome in ("block", "allow")]
        if initial:
            first += 1
            blocked += min(initial)[1] == "block"
    result = []
    for name in CHECKS:
        counts = outcomes[name]
        row = dict(asset_id=name, total=sum(counts.values()), outcomes=dict(sorted(counts.items())),
                   first=0, blocked=0, block_rate=None)
        if name == "delivery-stop":
            row.update(first=first, blocked=blocked, block_rate=_rate(blocked, first))
        result.append(row)
    return result


def _milestones(totals, tasks):
    """按任务×条目合并重试和复验。跨工作区只允许项目级同卡的时间先后观察。"""
    review, role, responsibilities = Counter(), Counter(), set()
    cards, validated, judged = {}, set(), set()
    for (scope, trace, item), stages in tasks.items():
        if "select" in stages:
            stamp = min(stages["select"])[0]
            totals.add(scope, item, "selected", stamp)
            if item[0] == "genre":
                key = scope[0], item
                cards[key] = min(stamp, cards.get(key, stamp))

    for (scope, trace, item), stages in tasks.items():
        category, asset = item
        required = min(stages["required"], default=None)
        execution = min(stages["execute"], default=None)
        delivery = min(stages["deliver"], default=None)
        if category == "workflow" and stages["start"]:
            totals.add(scope, item, "started", min(stages["start"])[0])
        if category == "review":
            if required and required[1] == "not_applicable":
                continue
            review["required"] += bool(required)
            if execution:
                review["executed"] += 1
                review["returned"] += execution[1] == "returned"
                if required and required[0] <= execution[0]:
                    review["completed"] += 1
                    review["first_returned"] += execution[1] == "returned"
                    if execution[1] == "returned":
                        checks = [(t, o) for t, o in stages["verify"] if t >= execution[0]]
                        if checks:
                            review["rechecked"] += 1
                            last = max(t for t, _ in checks)
                            review["passed"] += {o for t, o in checks if t == last} == {"passed"}
        if category == "role":
            role["required"] += bool(required)
            if delivery:
                responsibilities.add(asset)
                role["fulfilled"] += bool(required and required[0] <= delivery[0])
        if category == "genre":
            key = scope[0], item
            if execution and key in cards and (cards[key] < execution[0] or
                    any(t <= execution[0] for t, _ in stages["select"])):
                validated.add(scope[0])
            if (not execution or not delivery or execution[0] > delivery[0]
                    or not any(t <= execution[0] for t, _ in stages["select"])):
                delivery = None
            else:
                judged.add(scope[0])
        if execution:
            totals.add(scope, item, "executed", execution[0], adopted=category == "review")
            if execution[1] in ("success", "passed"):
                totals.add(scope, item, "success", execution[0], adopted=category == "workflow")
            valid = [t for t, _ in stages["verify"] if t >= execution[0]]
            if valid:
                totals.add(scope, item, "verified", min(valid))
        if delivery:
            totals.add(scope, item, "delivered", delivery[0], adopted=True)

    reviews = {key: review[key] for key in ("required", "executed", "completed", "returned", "first_returned",
                                            "rechecked", "passed")}
    reviews.update(execution_rate=_rate(review["completed"], review["required"]),
                   return_rate=_rate(review["first_returned"], review["completed"]),
                   recheck_rate=_rate(review["passed"], review["rechecked"]))
    roles = dict(required=role["required"], fulfilled=role["fulfilled"], distinct=len(responsibilities),
                 single=None, independent=None, coverage=_rate(role["fulfilled"], role["required"]))
    genres = dict(selected=len({pid for pid, _ in cards}), validated=len(validated), judged=len(judged),
                  released=None, conversion_rate=None)
    return reviews, roles, genres


def _agreement(version, suggested, choices):
    """比较每项首次选用时是否已提示所属入口。多给的备选不扣分，有一项缺归属就保留未知。"""
    matched = 0
    for workflow, stamp in choices.items():
        owner = studio_catalog.workflow_skill(version, workflow)
        if owner is None:
            return "unknown"
        if owner in suggested and suggested[owner] <= stamp:
            matched += 1
    if matched == len(choices):
        return "full"
    return "partial" if matched else "changed"


def _selected_progress(stages, choice):
    """同一工作流按发生时间核对。第一次失败后复验成功也能支持后续里程碑，同秒接受批量登记。"""
    start = min((t for t, _ in stages.get("start", ()) if t >= choice), default=None)
    if start is None:
        return set()
    progress = {"started"}
    executions = [(t, result) for t, result in stages.get("execute", ()) if t >= start]
    if not executions:
        return progress
    progress.add("executed")
    first = min(t for t, _ in executions)
    passed = min((t for t, result in executions + list(stages.get("verify", ()))
                  if t >= first and result == "success"), default=None)
    if passed is not None and any(t >= passed and result == "milestone" for t, result in stages.get("deliver", ())):
        progress.add("delivered")
    return progress


def _direction_turn(counts, owners, scope, trace, suggested, choices, tasks, daily_observations):
    """同轮可以推荐多个方向，每个方向只认自己的提示和其后选用的同一工作流。"""
    observed = set()
    for entry, stamp in suggested.items():
        counts[entry][scope[0]]["dedicated"] += 1
        receipt = daily_observations.get((scope, stamp // DAY))
        if entry in owners and receipt is not None and receipt <= stamp:
            counts[entry][scope[0]]["observed"] += 1
            observed.add(entry)
    selected, started = set(), set()
    for method, choice in choices.items():
        entry = studio_catalog.workflow_skill(scope[2], method)
        if entry in observed and choice >= suggested[entry]:
            selected.add(entry)
            if "started" in _selected_progress(tasks[scope, trace, ("workflow", method)], choice):
                started.add(entry)
    for entry in selected:
        counts[entry][scope[0]]["selected"] += 1
        counts[entry][scope[0]]["started"] += int(entry in started)


def _category_turns(tasks, observed_turns, samples):
    """附表没有独立提示。只在可观测的制作提示后，核对同轮同一条目的选用及后续动作。"""
    stages_by_category = {"genre": "execute", "role": "deliver", "template": "deliver", "review": "execute"}
    selected, acted = defaultdict(set), defaultdict(set)
    for (scope, trace, item), stages in tasks.items():
        turn, category = (scope, trace), item[0]
        if category not in stages_by_category or turn not in observed_turns or not stages.get("select"):
            continue
        choice = min(stages["select"])[0]
        if choice < observed_turns[turn]:
            continue
        if category == "review" and any(outcome == "not_applicable" for _, outcome in stages.get("required", ())):
            continue
        selected[category].add(turn)
        if any(t >= choice for t, _ in stages.get(stages_by_category[category], ())):
            acted[category].add(turn)
    for category in stages_by_category:
        for pid, counts in samples["workflow"].items():
            if counts["observed"]:
                samples[category][pid]["observed"] = counts["observed"]
        for turn in selected[category]:
            counts = samples[category][turn[0][0]]
            counts["selected"] += 1
            counts["started"] += int(turn in acted[category])


def _routing(active, uncertain, totals, workflows, tasks, daily_observations, display_catalog):
    """仅比较含制作入口的正式版本。提示、选用均按工作区同版同轮去重，不推断用户意图。"""
    scopes = {s for values in active.values() for s in values if s not in uncertain}
    entries, owners = {}, {}
    directions = dict.fromkeys(name for kind, name in display_catalog
                               if kind == "skill" and name.startswith(STUDIO_PREFIX))
    observed_turns = {}
    for version in {s[2] for s in scopes}:
        items = studio_catalog.items_for(version) or {}
        entries[version] = {name for kind, name in items if kind == "skill" and name.startswith(STUDIO_PREFIX)}
        owners[version] = {studio_catalog.workflow_skill(version, name)
                           for kind, name in items if kind == "workflow"} - {None}
        for name in entries[version]:
            directions.setdefault(name)
    eligible = {s for s in scopes if entries[s[2]]}
    selected = defaultdict(dict)
    for (scope, trace, item), stages in tasks.items():
        if scope in eligible and item[0] == "workflow" and stages.get("select"):
            selected[scope, trace][item[1]] = min(stages["select"])[0]

    # 每轮只分到一个版本。项目可以跨版本升级或并用，汇总项目数必须另行去重。
    by_project_version, by_day = defaultdict(Counter), defaultdict(Counter)
    installed, observed, reporting = defaultdict(set), defaultdict(set), defaultdict(set)
    for scope in eligible:
        installed[scope[2]].add(scope[0])
        if scope in totals.enabled:
            observed[scope[2]].add(scope[0])
            for entry in entries[scope[2]] & owners[scope[2]]:
                totals.samples[entry][scope[0]]["observable"] = 1
    reads = Counter()
    agreement = dict(full=0, partial=0, changed=0, unknown=0)
    for (scope, trace), rows in workflows.items():
        if scope not in eligible:
            continue
        catalog = studio_catalog.items_for(scope[2])
        # 同轮可能先报告通用入口，再报告多个专项入口。只认当版登记过的目标。
        prompts, suggested, opened = {}, {}, {}
        matched_skill = False
        for stamp, data in rows:
            op = data["operation"]
            event = (data["stage"], data.get("reason"))
            if data["outcome"] != "observed":
                continue
            if data["stage"] == "entry" and op in entries[scope[2]]:
                opened[op] = max(stamp, opened.get(op, stamp))
                continue
            if event == ("started", "prompt-unmatched") and op == "nova-task":
                kind = "other"
            elif (event in (("started", "prompt-matched"), ("check", "prompt-target-matched"))
                    and ("skill", op) in catalog):
                matched_skill = True
                kind = ("dedicated" if op in entries[scope[2]] else
                        "general" if op == "nova-project-development" else "other")
                if kind == "dedicated":
                    suggested[op] = min(stamp, suggested.get(op, stamp))
            else:
                continue
            prompts[kind] = min(stamp, prompts.get(kind, stamp))
        if not prompts:
            continue
        version = scope[2]
        reporting[version].add(scope[0])
        counts = by_project_version[scope[0], version]
        kind = next(k for k in ("dedicated", "general", "other") if k in prompts)
        # 一轮的选用和开始始终归在首次同类提示日，避免跨日后分子和分母错位。
        stamp = prompts[kind]
        daily = by_day[stamp // DAY]
        counts[kind] += 1
        counts["skill_hints"] += int(matched_skill)
        daily[kind] += 1
        # 必须是同一个入口，不能以同轮任一制作读取冒充采纳提示。早于提示的记录也不计。
        if any(op in suggested and at >= suggested[op] for op, at in opened.items()):
            counts["read_suggested"] += 1
        elif any(at >= prompts[kind] and op not in suggested for op, at in opened.items()):
            reads["other" if suggested else "unprompted"] += 1
        # 缺少提交记录、选用早于提示、或旧工具只给随机编号时，都不能证明同轮关系。
        choices = selected.get((scope, trace), {})
        linked = bool(choices) and min(choices.values()) >= prompts[kind]
        if linked:
            counts["linked"] += 1
            counts["with_" + kind] += 1
            if kind == "dedicated":
                agreement[_agreement(scope[2], suggested, choices)] += 1
        if kind != "dedicated":
            continue
        _direction_turn(totals.samples, owners[version], scope, trace, suggested, choices, tasks, daily_observations)
        # 先看当日独立观测回执，再看选用。不能因已经选用了才把该轮加入分母。
        observation = daily_observations.get((scope, stamp // DAY))
        if observation is None or observation > stamp:
            counts["missing"] += 1
            counts["selected_without_observation"] += int(linked)
            continue
        counts["observed"] += 1
        observed_turns[scope, trace] = stamp
        daily["observed"] += 1
        if linked:
            counts["selected"] += 1
            daily["selected"] += 1
            # 先逐个核实完整顺序，再按轮次取并集，不能把不同方法的选用、执行和交付拼在一起。
            progress = set()
            for method, choice in choices.items():
                progress.update(_selected_progress(tasks[scope, trace, ("workflow", method)], choice))
            counts.update(progress)
            daily.update(progress)

    def prompts_summary(counts):
        """按互斥的提示类型还原本版请求总数，供总览和各方向共用。"""
        submissions = counts["dedicated"] + counts["general"] + counts["other"]
        return dict(submissions=submissions, dedicated=counts["dedicated"], general=counts["general"],
                    other=counts["other"], dedicated_rate=_rate(counts["dedicated"], submissions),
                    read_suggested=counts["read_suggested"], linked=counts["linked"],
                    with_dedicated=counts["with_dedicated"])

    # 项目与版本共用同一轮统计。方向的触发率分母仅含提供该入口的版本。
    by_version = defaultdict(Counter)
    for (pid, version), counts in by_project_version.items():
        by_version[version].update(counts)
        submissions = prompts_summary(counts)["submissions"]
        for entry in entries[version]:
            totals.samples[entry][pid]["submissions"] += submissions
        totals.samples["skill"][pid].update(submissions=submissions, dedicated=counts["skill_hints"])
        totals.samples["workflow"][pid].update(submissions=submissions, dedicated=counts["dedicated"],
                                                observed=counts["observed"], selected=counts["selected"],
                                                started=counts["started"])
    _category_turns(tasks, observed_turns, totals.samples)
    versions, total = [], Counter()
    for version in reversed(studio_catalog.SUPPORTED_VERSIONS):
        if version in installed:
            total.update(by_version[version])
            summary = prompts_summary(by_version[version])
            versions.append(dict(framework=version, available=len(installed[version]),
                                 reporting=len(reporting[version]), observable=len(observed[version]),
                                 **summary))
    comparable = total["linked"]
    after_hint = {key: total[key] for key in ("observed", "missing", "selected", "selected_without_observation",
                                              "started", "executed", "delivered")}
    after_hint["selection_rate"] = _rate(total["selected"], total["observed"])
    agreement["full_rate"] = _rate(agreement["full"], total["with_dedicated"] - agreement["unknown"])
    route = dict(available=len(set().union(*installed.values())), observable=len(set().union(*observed.values())),
                reporting=len(set().union(*reporting.values())), versions=versions, **prompts_summary(total),
                read_other=reads["other"], read_without_hint=reads["unprompted"],
                read_rate=_rate(total["read_suggested"], total["dedicated"]), with_general=total["with_general"],
                without_hint=total["with_other"], unlinked=len(selected) - comparable,
                prompt_coverage=_rate(total["with_dedicated"], comparable), agreement=agreement, after_hint=after_hint)
    return route, by_day, by_version, directions


def _evidence(totals, active, uncertain, audit, records, actions, catalog):
    """只汇总筛选范围内的记录，操作终态按完整配对证据复核。"""
    workflows, editor_checks = defaultdict(list), defaultdict(list)
    tasks, deliveries = defaultdict(lambda: defaultdict(list)), defaultdict(lambda: defaultdict(list))
    outcomes, observations = defaultdict(Counter), set()
    daily_observations = {}
    for scope, event in records:
        pid, workspace, version = scope
        kind, data, stamp = event["kind"], event["data"], event["observed_at"]
        classification = event["classification"]
        if scope in uncertain or studio_catalog.items_for(version) is None:
            continue
        if kind == "usage" and data.get("entry") == "skill" and data["outcome"] == "executed":
            category, asset = "skill", data["operation"]
        elif kind == "studio_usage" and data["stage"] == "read":
            category, asset = data["category"], data["asset_id"]
        else:
            category = asset = None
        if category:
            canonical = studio_catalog.resolve(version, category, asset)
            if canonical:
                count = event.get("count", 1)
                if classification != "local":
                    audit[classification, pid, workspace]["reads"] += count
                if classification != "cross-group":
                    totals.add(scope, (category, canonical), "reads", stamp, count)
            continue
        if classification == "cross-group" or scope not in active.get(pid, ()):
            continue
        if kind == "usage":
            continue
        stage, trace, outcome = data["stage"], data["trace"], data["outcome"]
        if kind == "workflow":
            if data["source"] == "codex":
                workflows[scope, trace].append((stamp, data))
            if (data["source"] == "editor" and stage == "verify" and trace == data.get("receipt")
                    and outcome != "observed"):
                editor_checks[scope, data["operation"], trace].append(stamp)
        elif data["category"] == "check":
            if data["asset_id"] == "studio" and stage == "observation" and outcome == "enabled":
                observations.add((scope, trace))
                key = scope, stamp // DAY
                daily_observations[key] = min(stamp, daily_observations.get(key, stamp))
            if stage == "execute":
                outcomes[data["asset_id"]][outcome] += 1
            if data["asset_id"] == "delivery-stop":
                deliveries[scope, trace][stage].append((stamp, outcome))
        else:
            category = data["category"]
            asset = studio_catalog.resolve(version, category, data["asset_id"])
            if asset:
                tasks[scope, trace, (category, asset)][stage].append((stamp, outcome))

    unmatched = _actions(totals, workflows, editor_checks, actions, observations)
    reviews, roles, genres = _milestones(totals, tasks)
    routing, by_day, by_version, directions = _routing(
        active, uncertain, totals, workflows, tasks, daily_observations, catalog)
    return dict(reviews=reviews, roles=roles, genres=genres, checks=_checks(outcomes, deliveries),
                routing=routing), unmatched, by_day, by_version, directions


def _overview(totals, active_days, uncertain, by_day, by_version, since, until):
    """按 UTC 日和正式版本分别去重。项目可跨天、跨版本出现，不能把各行相加当作总数。"""
    observable, adopted = defaultdict(set), defaultdict(set)
    versions = set()
    for scope, days in active_days.items():
        pid, _, version = scope
        if scope in uncertain or studio_catalog.items_for(version) is None:
            continue
        versions.add(version)
        if scope not in totals.enabled:
            continue
        observable[version].add(pid)
        used = totals.adopted_days.get(scope, set())
        if used:
            adopted[version].add(pid)
        for day in days.intersection(totals.enabled[scope]):
            observable[day].add(pid)
            if day in used:
                adopted[day].add(pid)

    def sample(key, counts):
        return dict(submissions=counts["dedicated"] + counts["general"] + counts["other"],
                    dedicated=counts["dedicated"], observed=counts["observed"], selected=counts["selected"],
                    started=counts["started"], observable=len(observable[key]), adopted=len(adopted[key]))

    return dict(daily=[dict(date=(date(1970, 1, 1) + timedelta(days=d)).isoformat(), **sample(d, by_day[d]))
                       for d in range(since // DAY, until // DAY + 1)],
                versions=[dict(framework=v, **sample(v, by_version[v]))
                          for v in reversed(studio_catalog.SUPPORTED_VERSIONS) if v in versions])


def _coverage(projects, active, uncertain, unapproved, audit, totals, catalog):
    """用指定目录计算覆盖。旧版未提供的类别没有条目，不能按空集合判为完整覆盖。"""
    by_category = {name: {item for item in catalog if item[0] == name} for name in CATEGORIES}
    coverage = defaultdict(Counter)
    teams, rows = defaultdict(Counter), []
    gaps = dict.fromkeys(("unknown_version", "unverified", "unsupported", "partial", "unapproved", "unobserved"), 0)
    unclaimed = {pid for classification, pid, _ in audit if classification == "unclaimed"}
    for pid, scopes in sorted(active.items()):
        available = set(catalog)
        known, observable, versions = set(), set(), set()
        unknown = False
        for scope in scopes:
            version = scope[2]
            items = studio_catalog.items_for(version)
            if items is not None:
                versions.add(version)
            else:
                unknown = True
            if scope in uncertain or items is None:
                available.clear()
                continue
            available.intersection_update(items)
            known.update(items)
            if scope in totals.enabled:
                observable.update(items)
        pending = unknown or bool(scopes & uncertain)
        details = Counter()
        for item in catalog:
            state = ("available" if item in available else "partial" if item in known else
                     "unknown" if pending else "unsupported")
            details[state] += 1
            coverage[item][state] += 1
            coverage[item]["observable"] += item in observable
        for category, members in by_category.items():
            state = ("available" if members and members <= available else "partial" if members & known else
                     "unknown" if pending else "unsupported")
            coverage[category][state] += 1
            if members & observable:
                coverage[category]["observable"] += 1
                totals.samples[category][pid]["observable"] = 1
        state = ("full" if available == catalog.keys() else "unknown" if not known and pending else
                 "unsupported" if known <= by_category["skill"] else "partial")
        gaps["unknown_version"] += unknown
        gaps["unverified"] += bool(scopes & uncertain)
        # 仅有技能的早期版本能完整覆盖当版目录，仍须在观测缺口中说明缺少其他五类。
        gaps["unsupported"] += bool(known) and known <= by_category["skill"]
        gaps["partial"] += state == "partial"
        gaps["unapproved"] += bool(scopes & unapproved)
        gaps["unobserved"] += not observable
        adopted = any(pid in totals.adoption[name] for name in CATEGORIES)
        row = dict(projects[pid], versions=sorted(versions), coverage=state, unclaimed=pid in unclaimed,
                   observable=bool(observable), adopted=adopted, available=details["available"],
                   partial=details["partial"], unknown=details["unknown"],
                   **{key: totals.projects[pid][key] for key in COUNTS})
        rows.append(row)
        teams[row["team"]].update(active=1, observable=int(row["observable"]), adopted=int(adopted), reads=row["reads"])

    def report(key):
        counts = coverage[key]
        adopted = len(totals.adoption[key])
        return dict(available=counts["available"], partial=counts["partial"], unknown=counts["unknown"],
                    unsupported=counts["unsupported"], observable=counts["observable"], adopted=adopted,
                    penetration=_rate(adopted, counts["observable"]),
                    **{field: totals.counts[key][field] for field in COUNTS})

    categories = [dict(category=c, total=len(by_category[c]), **report(c)) for c in CATEGORIES]
    items = [dict(category=c, asset_id=asset, total=1, **report((c, asset)))
             for c in CATEGORIES for _, asset in sorted(by_category[c])]
    groups = [dict(team=team, **counts, penetration=_rate(counts["adopted"], counts["observable"]))
              for team, counts in sorted(teams.items(), key=lambda pair: pair[0] or "")]
    observed = sum(row["observable"] for row in rows)
    adopted = sum(row["adopted"] for row in rows)
    return dict(active=len(rows), observable=observed, adopted=adopted, penetration=_rate(adopted, observed),
                categories=categories, items=items, projects=rows, teams=groups, gaps=gaps)


def _comparison(projects, totals, directions):
    """先按项目给出可加总的分子、分母，再汇总对比表。每个项目跨版本只计一次渗透率。"""
    prompts = ("submissions", "dedicated")
    progress = ("observed", "selected", "started")

    def row(key, fields, *, direction=False):
        """无独立提示或选用信号的类别保留缺项，项目数与能力清单共用可观测和采用证据。"""
        samples = totals.samples[key]
        adopted = totals.adoption["direction", key] if direction else totals.adoption[key]
        rows = []
        for pid in sorted(samples.keys() | adopted):
            counts = samples[pid]
            rows.append(dict(projects[pid], observable=counts["observable"], adopted=int(pid in adopted),
                             **{field: counts[field] for field in fields}))
        if direction:
            fields += ("observable", "adopted")
        return dict(projects=rows, **{field: sum(project[field] for project in rows) for field in fields})

    categories = {category: row(category, prompts if category == "skill" else
                                prompts + progress if category == "workflow" else progress) for category in CATEGORIES}
    return dict(directions=[dict(asset_id=name, **row(name, prompts + progress, direction=True)) for name in directions],
                categories=categories)


def summarize(projects, events, since, until, *, framework="", frameworks=()):
    """单版按当版目录核对。全部版本沿用最新目录，版本待核实的记录只列缺口，不授予能力。"""
    index = {p["id"]: {"id": p["id"], "name": p["name"], "team": p["team"]} for p in projects}
    selected = list(dict.fromkeys(v for v in (framework, *frameworks) if v))
    framework = selected[0] if len(selected) == 1 else ""
    active, active_days, enabled, uncertain, unapproved, audit, records, actions, versions = _window(
        index, events, since, until, set(selected))
    options = [v for v in reversed(studio_catalog.SUPPORTED_VERSIONS) if v in versions]
    if UNKNOWN_FRAMEWORK in versions:
        options.append(UNKNOWN_FRAMEWORK)
    catalog_version = framework if framework in studio_catalog.SUPPORTED_VERSIONS else studio_catalog.SUPPORTED_VERSIONS[-1]
    totals = _Totals(enabled)
    catalog = studio_catalog.items_for(catalog_version)
    evidence, unmatched, by_day, by_version, directions = _evidence(totals, active, uncertain, audit, records, actions, catalog)
    overview = _overview(totals, active_days, uncertain, by_day, by_version, since, until)
    result = _coverage(index, active, uncertain, unapproved, audit, totals, catalog)
    result["gaps"].update(unmatched_actions=unmatched, first_read_at=totals.first_read)
    daily, weekly = totals.trends()
    return dict(since=since, until=until, framework=framework, selected_frameworks=selected, frameworks=options,
                catalog_framework=catalog_version, comparison=_comparison(index, totals, directions),
                **result, **evidence, overview=overview, daily=daily, weekly=weekly,
                cross_group=[row for key, row in sorted(audit.items()) if key[0] == "cross-group"],
                unclaimed=[row for key, row in sorted(audit.items()) if key[0] == "unclaimed"])
