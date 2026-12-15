"""制作体系观测。只由目录和结果回执认定能力，入口读取、系统核对与采用分别计数。"""

from collections import Counter, defaultdict
from datetime import timedelta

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


def _window(projects, events, since, until):
    """先隔离跨组和非活跃工作区。窗口前快照仅作版本来源及旧钩子授权的参考。"""
    seen, active, enabled = set(), defaultdict(set), defaultdict(dict)
    snapshots, audit, records = {}, {}, []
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
        scope = (pid, workspace, data.get("framework"))
        if kind == "snapshot":
            candidate = (stamp, _version_uncertain(data), data.get("codex_hook_review") in ("unapproved", "disabled"))
            snapshots[scope] = max(candidate, snapshots.get(scope, candidate))
        if baseline:
            continue
        count = event.get("count", 1)
        classification = event["classification"]
        if classification != "local":
            key = classification, pid, workspace
            row = audit.setdefault(key, {**projects[pid], "workspace": workspace, "events": 0, "reads": 0})
            row["events"] += count
        if classification != "cross-group":
            if _activity(kind, data):
                active[pid].add(scope)
            if kind == "studio_usage":
                day = stamp // DAY
                enabled[scope][day] = min(stamp, enabled[scope].get(day, stamp))
        if ((kind == "usage" and (data.get("entry") == "skill" or data.get("action_operation")))
                or (kind == "workflow" and (data["stage"] in ("started", "check", "execute", "verify")
                    or data["stage"] == "entry" and data["operation"].startswith(STUDIO_PREFIX)))
                or kind == "studio_usage"):
            records.append((scope, event))

    uncertain = {scope for scope, (_, local, _) in snapshots.items() if local}
    unapproved = {scope for scope, (_, _, off) in snapshots.items() if off}
    return active, enabled, uncertain, unapproved, audit, records


class _Totals:
    def __init__(self, enabled):
        self.enabled = enabled
        self.counts = defaultdict(Counter)
        self.projects = defaultdict(Counter)
        self.adoption = defaultdict(set)
        self.daily = Counter()
        self.weekly = defaultdict(Counter)
        self.first_read = None

    def add(self, scope, item, field, stamp, count=1, *, adopted=False):
        pid, category = scope[0], item[0]
        self.projects[pid][field] += count
        self.counts[item][field] += count
        self.counts[category][field] += count
        if adopted and scope in self.enabled:
            self.adoption[item].add(pid)
            self.adoption[category].add(pid)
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


def _routing(active, uncertain, enabled, workflows, tasks):
    """仅比较含制作入口的正式版本。提示、选用均按工作区同版同轮去重，不推断用户意图。"""
    scopes = {s for values in active.values() for s in values if s not in uncertain}
    entries = {}
    for version in {s[2] for s in scopes}:
        catalog = studio_catalog.items_for(version) or {}
        entries[version] = {name for kind, name in catalog
                            if kind == "skill" and name.startswith(STUDIO_PREFIX)}
    eligible = {s for s in scopes if entries[s[2]]}
    selected = defaultdict(dict)
    for (scope, trace, item), stages in tasks.items():
        if scope in eligible and item[0] == "workflow" and stages.get("select"):
            selected[scope, trace][item[1]] = min(stages["select"])[0]

    reporting, hints, linked, reads = set(), Counter(), Counter(), Counter()
    agreement = dict(full=0, partial=0, changed=0, unknown=0)
    for (scope, trace), rows in workflows.items():
        if scope not in eligible:
            continue
        catalog = studio_catalog.items_for(scope[2])
        # 同轮可能先报告通用入口，再报告多个专项入口。只认当版登记过的目标。
        prompts, suggested, opened = {}, {}, {}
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
                kind = ("dedicated" if op in entries[scope[2]] else
                        "general" if op == "nova-project-development" else "other")
                if kind == "dedicated":
                    suggested[op] = min(stamp, suggested.get(op, stamp))
            else:
                continue
            prompts[kind] = min(stamp, prompts.get(kind, stamp))
        if not prompts:
            continue
        reporting.add(scope[0])
        kind = next(k for k in ("dedicated", "general", "other") if k in prompts)
        hints[kind] += 1
        # 必须是同一个入口，不能以同轮任一制作读取冒充采纳提示。早于提示的记录也不计。
        if any(op in suggested and at >= suggested[op] for op, at in opened.items()):
            reads["same"] += 1
        elif any(at >= prompts[kind] and op not in suggested for op, at in opened.items()):
            reads["other" if suggested else "unprompted"] += 1
        # 缺少提交记录、选用早于提示、或旧工具只给随机编号时，都不能证明同轮关系。
        choices = selected.get((scope, trace))
        if choices and min(choices.values()) >= prompts[kind]:
            linked[kind] += 1
            if kind == "dedicated":
                agreement[_agreement(scope[2], suggested, choices)] += 1

    comparable = sum(linked.values())
    agreement["full_rate"] = _rate(agreement["full"], linked["dedicated"] - agreement["unknown"])
    return dict(available=len({s[0] for s in eligible}), observable=len({s[0] for s in eligible if s in enabled}),
                reporting=len(reporting), dedicated=hints["dedicated"], general=hints["general"],
                read_suggested=reads["same"], read_other=reads["other"], read_without_hint=reads["unprompted"],
                read_rate=_rate(reads["same"], hints["dedicated"]),
                linked=comparable, with_dedicated=linked["dedicated"], with_general=linked["general"],
                without_hint=linked["other"], unlinked=len(selected) - comparable,
                prompt_coverage=_rate(linked["dedicated"], comparable), agreement=agreement)


def _evidence(totals, active, uncertain, audit, records):
    workflows, editor_checks, actions = defaultdict(list), defaultdict(list), {}
    tasks, deliveries = defaultdict(lambda: defaultdict(list)), defaultdict(lambda: defaultdict(list))
    outcomes, observations = defaultdict(Counter), set()
    for scope, event in records:
        pid, workspace, version = scope
        kind, data, stamp = event["kind"], event["data"], event["observed_at"]
        classification = event["classification"]
        if (classification != "cross-group" and kind == "usage" and data.get("action_operation")
                and (data.get("source") == "editor" or not version)):
            actions[scope[:2], data["operation"], data["action_operation"]] = version, data["outcome"]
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
            if stage == "execute":
                outcomes[data["asset_id"]][outcome] += 1
            if data["asset_id"] == "delivery-stop":
                deliveries[scope, trace][stage].append((stamp, outcome))
        else:
            category = data["category"]
            asset = studio_catalog.resolve(version, category, data["asset_id"])
            if asset:
                tasks[scope, trace, (category, asset)][stage].append((stamp, outcome))

    routing = _routing(active, uncertain, totals.enabled, workflows, tasks)
    unmatched = _actions(totals, workflows, editor_checks, actions, observations)
    reviews, roles, genres = _milestones(totals, tasks)
    return dict(reviews=reviews, roles=roles, genres=genres, checks=_checks(outcomes, deliveries),
                routing=routing), unmatched


def _coverage(projects, active, uncertain, unapproved, audit, totals):
    catalog = studio_catalog.items_for(studio_catalog.SUPPORTED_VERSIONS[-1])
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
            state = ("available" if members <= available else "partial" if members & known else
                     "unknown" if pending else "unsupported")
            coverage[category][state] += 1
            coverage[category]["observable"] += bool(members & observable)
        state = ("full" if available == catalog.keys() else "unknown" if not known and pending else
                 "unsupported" if known <= by_category["skill"] else "partial")
        gaps["unknown_version"] += unknown
        gaps["unverified"] += bool(scopes & uncertain)
        gaps["unsupported"] += state == "unsupported"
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


def summarize(projects, events, since, until):
    """输入为完成权限过滤的候选项目与已校验事件，含旧版按 UTC 日累计的 usage.count。"""
    index = {p["id"]: {"id": p["id"], "name": p["name"], "team": p["team"]} for p in projects}
    active, enabled, uncertain, unapproved, audit, records = _window(index, events, since, until)
    totals = _Totals(enabled)
    evidence, unmatched = _evidence(totals, active, uncertain, audit, records)
    result = _coverage(index, active, uncertain, unapproved, audit, totals)
    result["gaps"].update(unmatched_actions=unmatched, first_read_at=totals.first_read)
    daily, weekly = totals.trends()
    return dict(since=since, until=until, **result, **evidence, daily=daily, weekly=weekly,
                cross_group=[row for key, row in sorted(audit.items()) if key[0] == "cross-group"],
                unclaimed=[row for key, row in sorted(audit.items()) if key[0] == "unclaimed"])
