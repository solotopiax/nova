"""第十章验收样本，按已发布目录与真实回执结构验证项目级口径。"""

import json
import unittest
from unittest.mock import patch

import studio_catalog
from studio_metrics import FRAMEWORK, summarize


START = 1_797_206_400  # UTC 周一
DAY = 86400
CURRENT = "0.7.30"
LATEST = studio_catalog.SUPPORTED_VERSIONS[-1]
SKILL = "nova-project-build-player"


def row(identifier, kind="studio_usage", *, project="a", workspace="w", group="local", version=CURRENT,
        day=0, count=1, baseline=False, **data):
    return dict(project_id=project, workspace=workspace, classification=group, id=identifier,
                observed_at=START + day * DAY, kind=kind, data=dict(framework=version, **data),
                count=count, baseline=baseline)


def asset(identifier, category, name, stage, outcome, trace="one", **kwargs):
    return row(identifier, category=category, asset_id=name, stage=stage, outcome=outcome, trace=trace, **kwargs)


def read(identifier, **kwargs):
    return row(identifier, "usage", operation=SKILL, entry="skill", outcome="executed", source="codex", **kwargs)


def workflow(identifier, stage, operation, outcome="observed", *, source="codex", trace="one", **kwargs):
    return row(identifier, "workflow", source=source, operation=operation, stage=stage,
               outcome=outcome, trace=trace, **kwargs)


def report(*events):
    projects = [dict(id=pid, name="项目" + pid, team="一组" if pid <= "b" else None) for pid in "abcde"]
    return summarize(projects, iter(events), START, START + 30 * DAY - 1)


def item(result, category, name=None):
    return next(r for r in result["categories" if name is None else "items"]
                if r["category"] == category and r.get("asset_id") == name)


class StudioMetricsTest(unittest.TestCase):
    def checked_comparison(self, result):
        """核对每行明细之和，包括沿用能力清单的项目数，再返回原有汇总供独立断言。"""
        comparison = result["comparison"]
        categories = {r["category"]: r for r in result["categories"]}

        def checked(row, category=None):
            """同一项目只列一次，无独立提示或选用的指标不能在明细里伪造零值。"""
            counts = {k: v for k, v in row.items() if k != "projects"}
            expected = {k: v for k, v in counts.items() if k != "asset_id"}
            if category:
                expected.update({key: categories[category][key] for key in ("adopted", "observable")})
            projects = row["projects"]
            self.assertEqual(len(projects), len({p["id"] for p in projects}))
            for project in projects:
                self.assertEqual(set(project), {"id", "name", "team"} | set(expected))
                self.assertIn((project["adopted"], project["observable"]), ((0, 0), (0, 1), (1, 1)))
            for key, total in expected.items():
                self.assertEqual(sum(p[key] for p in projects), total, (category, key))
            return counts

        return dict(directions=[checked(r) for r in comparison["directions"]],
                    categories={k: checked(r, k) for k, r in comparison["categories"].items()})

    def test_multi_version_project_breakdown_keeps_zero_contributions_and_filter_scope(self):
        """同名项目、同轮编号、跨版本工作区及旧版活动只按自己的可比口径归属。"""
        design = "nova-project-game-design-balance"
        registry = [dict(id=p, name="同名", team=p) for p in "abcd"]
        events = []
        for pid in "ab":
            for version in ("0.7.34", "0.7.35"):
                params = dict(project=pid, version=version, group="local" if pid == "a" else "unclaimed")
                events.extend([
                    asset("watch" + version, "check", "studio", "observation", "enabled", **params),
                    workflow("hint" + version, "started", design if pid == "a" else "nova-project-development",
                             reason="prompt-matched", **params),
                    row("active" + version, "heartbeat", **params),
                ])
                if pid == "a":
                    for stage, outcome in (("select", "confirmed"), ("start", "confirmed"), ("execute", "success")):
                        events.append(asset(stage + version, "workflow", "balance-check", stage, outcome, **params))
        events.extend([row("old", "heartbeat", version="0.7.24", project="c"),
                       row("unknown", "heartbeat", version="private", project="d"),
                       row("cross", "heartbeat", group="cross-group", version="0.7.35", project="c"),
                       workflow("cross-hint", "started", design, reason="prompt-matched", group="cross-group",
                                version="0.7.35", project="c")])
        versions = ["0.7.35", "0.7.34", "0.7.35"]
        result = summarize(registry, [*events, *reversed(events)], START, START + DAY, frameworks=versions)
        self.checked_comparison(result)
        self.assertEqual(result["framework"], "")
        self.assertEqual(result["selected_frameworks"], versions[:2])
        self.assertEqual(result["frameworks"], ["0.7.35", "0.7.34", "0.7.24", "__unknown__"])
        self.assertEqual(result["active"], 2)
        rows = result["comparison"]["directions"]
        sample = next(row for row in rows if row["asset_id"] == design)
        self.assertEqual(sample["projects"], [
            dict(registry[0], submissions=2, dedicated=2, observed=2, selected=2, started=2, observable=1, adopted=1),
            dict(registry[1], submissions=2, dedicated=0, observed=0, selected=0, started=0, observable=1, adopted=0),
        ])
        self.assertEqual(result["comparison"]["categories"]["workflow"]["projects"], sample["projects"])
        mixed = summarize(registry, events, START, START + DAY, frameworks=["__unknown__", "0.7.24"])
        self.assertEqual([p["id"] for p in mixed["projects"]], ["c", "d"])
        self.assertEqual(mixed["gaps"]["unknown_version"], 1)
        self.assertTrue(all(not r["projects"] for r in mixed["comparison"]["directions"]))

    def test_version_filters_activity_catalog_trends_and_audit_before_aggregation(self):
        """同一工作区升级前后的证据只进对应版本，选项仍可切回其他版本。"""
        projects = [dict(id=p, name=p, team="一组") for p in ("a", "b")]
        events = [
            row("baseline", "snapshot", baseline=True, day=-1, version="0.7.9"),
            read("old", count=7, version="0.7.24", group="unclaimed"),
            read("other", project="b", version="0.7.24"),
            row("local", "snapshot", version="0.7.30", baseline=True, day=-1,
                packages=[dict(id=FRAMEWORK, version="0.7.30", source="local")]),
            read("unverified", version="0.7.30"),
            read("cross", workspace="away", group="cross-group", version="0.7.31"),
            row("private", "heartbeat", project="b", version="private-version"),
            row("hidden", "heartbeat", project="hidden", version="0.6.11"),
            read("new", version="0.7.35", count=2),
            asset("picked", "workflow", "sprint-plan", "select", "confirmed", version="0.7.35"),
            asset("success", "workflow", "sprint-plan", "execute", "success", version="0.7.35"),
            asset("review", "review", "AD-ART-BIBLE", "execute", "passed", version="0.7.35"),
        ]

        def select(version):
            """每次查询从同一批原始证据重算。"""
            return summarize(projects, iter(events), START, START + DAY, framework=version)

        all_versions = select("")
        current = select("0.7.35")
        self.assertEqual(all_versions["frameworks"], ["0.7.35", "0.7.31", "0.7.30", "0.7.24", "__unknown__"])
        self.assertEqual(current["frameworks"], all_versions["frameworks"])
        self.assertEqual((current["active"], current["observable"], current["adopted"]), (1, 1, 1))
        self.assertEqual((current["projects"][0]["versions"], current["teams"][0]["reads"]), (["0.7.35"], 2))
        self.assertEqual((item(current, "skill")["available"], item(current, "skill")["total"]), (1, 44))
        self.assertEqual([d["reads"] for d in current["daily"]], [2])
        self.assertEqual([w["executed"] for w in current["weekly"]], [1])
        self.assertEqual([r["framework"] for r in current["routing"]["versions"]], ["0.7.35"])
        self.assertEqual([r["framework"] for r in all_versions["overview"]["versions"]], ["0.7.35", "0.7.24"])
        self.assertEqual(current["overview"]["versions"], all_versions["overview"]["versions"][:1])
        self.assertEqual(current["overview"]["daily"][0]["adopted"], 1)
        self.assertEqual(len(current["comparison"]["directions"]), 9)
        self.assertEqual(current["comparison"], all_versions["comparison"])
        self.assertEqual(current["reviews"]["executed"], 1)
        self.assertFalse(current["unclaimed"] or current["cross_group"] or current["gaps"]["unverified"])
        old = select("0.7.24")
        self.assertEqual((old["active"], old["observable"], old["adopted"]), (2, 0, 0))
        self.assertEqual((old["catalog_framework"], len(old["items"])), ("0.7.24", 35))
        self.assertEqual((old["projects"][0]["coverage"], old["gaps"]["unsupported"]), ("full", 2))
        self.assertEqual((item(old, "workflow")["available"], item(old, "workflow")["unsupported"]), (0, 2))
        self.assertEqual(old["unclaimed"][0]["reads"], 7)
        self.assertFalse(old["weekly"] or old["reviews"]["executed"] or old["routing"]["versions"])
        self.assertEqual(old["comparison"]["directions"], [])
        self.assertEqual(select("0.7.30")["gaps"]["unverified"], 1)
        self.assertEqual(select("0.7.31")["cross_group"][0]["reads"], 1)
        unknown = select("__unknown__")
        self.assertEqual((unknown["active"], unknown["gaps"]["unknown_version"]), (1, 1))
        self.assertNotIn("private-version", json.dumps(unknown))

    def test_version_filter_preserves_conflicting_editor_receipt(self):
        """筛掉其他版本的活动后，仍不能把发生版本冲突的动作算作成功。"""
        op = "nova.project.player.build"
        events = [workflow("start", "started", SKILL, reason="prompt-matched"),
                  workflow("done", "execute", op, "success", receipt="r"),
                  row("editor", "usage", version="0.7.31", source="editor", entry="action",
                      operation=op, action_operation="r", outcome="failed")]
        result = summarize([dict(id="a", name="项目", team="一组")], events, START, START + DAY, framework=CURRENT)
        self.assertEqual(result["projects"][0]["versions"], [CURRENT])
        self.assertEqual(item(result, "skill")["executed"], 0)
        self.assertEqual(result["gaps"]["unmatched_actions"], 1)

    def test_empty_and_registration_only_are_not_activity(self):
        result = report(row("config", "task"), row("old", "snapshot", day=-1, baseline=True),
                        row("late", "heartbeat", day=30), asset("enabled", "check", "studio", "observation", "enabled"),
                        workflow("start", "started", SKILL, reason="prompt-matched"))
        catalog = studio_catalog.items_for(LATEST)
        self.assertEqual([entry["total"] for entry in result["categories"]],
                         [sum(c == "skill" for c, _ in catalog), 75, 69, 49, 62, 28])
        self.assertCountEqual(((i["category"], i["asset_id"]) for i in result["items"]), catalog.keys())
        self.assertEqual(result["active"], 0)
        self.assertFalse(result["weekly"])
        self.assertTrue(all(entry["penetration"] is None for entry in result["items"]))
        self.assertIsNone(result["gaps"]["first_read_at"])
        self.assertIsNone(result["checks"][-1]["block_rate"])
        self.assertIsNone(result["roles"]["coverage"])
        self.assertIsNone(result["reviews"]["execution_rate"])

    def test_early_versions_local_and_missing_sources_do_not_grant_methods(self):
        package = dict(id=FRAMEWORK, source="local", version=CURRENT)
        result = report(row("old", "heartbeat", version="0.7.24"),
                        row("one", "heartbeat", project="b"),
                        row("two", "heartbeat", project="b", workspace="other", version="0.7.24"),
                        row("local", "snapshot", project="c", packages=[package], baseline=True, day=-1),
                        read("local-copy", project="c"),
                        row("bad", "heartbeat", project="d", version="private-version"),
                        row("ok", "snapshot", project="e", version=LATEST,
                            packages=[dict(package, source="registry", version=LATEST)]))
        self.assertNotIn("private-version", json.dumps(result))
        self.assertEqual([p["coverage"] for p in result["projects"]],
                         ["unsupported", "partial", "unknown", "unknown", "full"])
        self.assertEqual([p["available"] for p in result["projects"]],
                         [35, 35, 0, 0, len(studio_catalog.items_for(LATEST))])
        self.assertEqual(result["projects"][1]["partial"], 283)
        self.assertEqual(result["gaps"]["unverified"], 1)
        self.assertEqual(result["gaps"]["unknown_version"], 1)
        self.assertEqual(item(result, "skill")["reads"], 0)
        self.assertEqual(item(result, "workflow")["available"], 1)
        self.assertEqual(item(result, "workflow")["partial"], 1)
        self.assertEqual(item(result, "workflow")["unknown"], 2)

    def test_routing_uses_matching_release_turns_and_keeps_unlinked_selections_separate(self):
        """合成下一版目录，不给旧版增补技能。多提示、多选、重放以及跨工作区同名轮次不能放大覆盖率。"""
        version = "99.0.1"
        game = "nova-project-game-playtest-ux"
        other = "nova-project-game-design-balance"
        general = "nova-project-development"
        catalog = dict(studio_catalog.items_for(CURRENT))
        catalog["skill", game] = ()
        catalog["skill", other] = ()
        old = [workflow("old-prompt", "started", game, reason="prompt-matched"),
               asset("old-selection", "workflow", "playtest-report", "select", "confirmed")]
        previous = report(*old)
        self.assertIsNone(previous["routing"]["prompt_coverage"])
        self.assertEqual(item(previous, "workflow")["selected"], 1)
        events = [
            workflow("prompt", "started", general, reason="prompt-matched"),
            workflow("also", "check", game, reason="prompt-target-matched"),
            workflow("repeat", "check", game, reason="prompt-target-matched"),
            asset("select", "workflow", "playtest-report", "select", "confirmed"),
            asset("multi", "workflow", "ux-review", "select", "confirmed"),
            workflow("fallback", "started", general, trace="two", reason="prompt-matched"),
            asset("fallback-select", "workflow", "next-step", "select", "confirmed", trace="two"),
            workflow("no", "started", "nova-task", trace="three", reason="prompt-unmatched"),
            asset("no-select", "workflow", "prototype", "select", "confirmed", trace="three"),
            workflow("ordinary", "started", SKILL, trace="four", reason="prompt-matched"),
            workflow("late", "started", game, trace="five", day=1, reason="prompt-matched"),
            asset("early", "workflow", "next-step", "select", "confirmed", trace="five"),
            asset("different", "workflow", "next-step", "select", "confirmed", workspace="another"),
            asset("unbound", "workflow", "next-step", "select", "confirmed", trace="random"),
            asset("reading", "workflow", "next-step", "read", "observed", trace="four"),
            asset("template", "template", "sprint-plan", "select", "confirmed", trace="four"),
            row("base-only", "heartbeat", project="b"),
            workflow("base-target", "started", game, project="b", reason="prompt-matched"),
            workflow("seen", "entry", game),
            workflow("other-seen", "entry", other),
            workflow("again", "entry", game),
            workflow("without", "entry", game, trace="two"),
            workflow("before", "entry", game, trace="five"),
            workflow("foreign", "entry", game, trace="five", workspace="another", day=1),
            workflow("another-entry", "entry", other, project="b"),
            asset("unapproved", "workflow", "next-step", "select", "confirmed", group="cross-group", project="c"),
            row("local", "snapshot", project="d", packages=[dict(id=FRAMEWORK, source="local", version=version)]),
            asset("local-select", "workflow", "next-step", "select", "confirmed", project="d"),
        ]
        for event in events:
            event["data"]["framework"] = version
        with patch.dict(studio_catalog._ITEMS, {version: catalog}), \
                patch.object(studio_catalog, "SUPPORTED_VERSIONS", (*studio_catalog.SUPPORTED_VERSIONS, version)):
            result = report(*old, *reversed(events), events[3])
            base = report(*(e for e in events if e["project_id"] == "b"))["routing"]
        summary = dict(available=2, observable=1, reporting=2, submissions=6, dedicated=3, general=1,
                       other=2, dedicated_rate=0.5, read_suggested=1, linked=3, with_dedicated=1)
        self.assertEqual(result["routing"], dict(**summary, versions=[dict(framework=version, **summary)],
                         after_hint=dict(observed=0, missing=3, selected=0, selected_without_observation=1,
                                         started=0, executed=0, delivered=0, selection_rate=None),
                         read_other=1, read_without_hint=1, read_rate=1 / 3,
                         with_general=1, without_hint=1, unlinked=3,
                         prompt_coverage=1 / 3,
                         agreement=dict(full=0, partial=0, changed=0, unknown=1, full_rate=None)))
        self.assertEqual((base["dedicated"], base["observable"]), (1, 0))
        self.assertIsNone(base["prompt_coverage"])
        self.assertEqual((base["read_suggested"], base["read_other"], base["read_rate"]), (0, 1, 0))
        self.assertEqual(item(result, "skill", game)["started"], 0)
        self.assertEqual(result["adopted"], 0)
        self.assertNotIn("trace", json.dumps(result["routing"]))

    def test_hint_selection_requires_prior_daily_evidence_and_a_matching_method_for_each_stage(self):
        """比较提示后的去向。未上报、后开的观测或其他工作流的成功，不能替代本轮证据。"""
        game = "nova-project-game-design-balance"
        version = "0.7.35"

        def hint(trace, **scope):
            """缺省用有正式入口的版本，每轮只提交一次。"""
            return workflow("prompt-" + trace, "started", game, version=version, trace=trace,
                            reason="prompt-matched", **scope)

        def event(trace, stage, outcome="confirmed", name="balance-check", **scope):
            """同轮可有多个工作流，使用不同回执编号。"""
            return asset("-".join((trace, name, stage)), "workflow", name, stage, outcome,
                         trace=trace, version=version, **scope)

        def enabled(identifier, **scope):
            """使用独立的观测回执，不能用选用动作本身充当观测起点。"""
            return asset(identifier, "check", "studio", "observation", "enabled", trace=identifier,
                         version=scope.pop("version", version), **scope)

        late = enabled("late", workspace="late")
        late["observed_at"] += 1
        rows = [
            row("activity", "heartbeat", version=version), enabled("active"),
            hint("only"), hint("multi"), hint("split"), hint("fail"), hint("late", workspace="late"),
            row("late-active", "heartbeat", version=version, workspace="late"), late,
            hint("tomorrow", day=1), hint("outside", workspace="outside"),
            row("outside-active", "heartbeat", version=version, workspace="outside"),
            enabled("old", workspace="outside", version="0.7.34"),
            enabled("foreign", workspace="outside", group="cross-group"),
            enabled("other-project", workspace="outside", project="b"),
            event("outside", "select", workspace="outside"),
            event("multi", "select"), event("multi", "start"), event("multi", "execute", "failed"),
            event("multi", "verify", "success", day=1), event("multi", "deliver", "milestone", day=1),
            event("multi", "select", name="qa-plan"), event("multi", "start", name="qa-plan"),
            event("split", "select"), event("split", "start"), event("split", "execute", "success", name="qa-plan"),
            event("split", "deliver", "milestone", name="qa-plan"),
            event("fail", "select"), event("fail", "start"), event("fail", "execute", "failed"),
            event("fail", "deliver", "milestone"),
            workflow("generic", "started", "nova-project-development", trace="generic",
                     version=version, reason="prompt-matched"),
        ]
        route = report(*reversed(rows), *rows)["routing"]
        self.assertEqual((route["dedicated"], route["with_dedicated"]), (7, 4))
        self.assertEqual(route["after_hint"], dict(observed=4, missing=3, selected=3, selected_without_observation=1,
                         started=3, executed=2, delivered=1, selection_rate=.75))
        self.assertEqual(report(*rows[:3])["routing"]["after_hint"]["selection_rate"], 0)
        self.assertIsNone(report(rows[0], rows[2])["routing"]["after_hint"]["selection_rate"])
        # 传输乱序可按发生时间恢复，发生顺序倒置或缺步骤则不能补算。
        for offsets, expected in (((1, 0, 2, 3), (0, 0, 0)), ((0, 2, 1, 3), (1, 0, 0)),
                                  ((0, 1, 3, 2), (1, 1, 0)), ((0, 1, 2, 3), (1, 1, 1))):
            stages = [event("only", "select"), event("only", "start"), event("only", "execute", "success"),
                      event("only", "deliver", "milestone")]
            for stage, offset in zip(stages, offsets):
                stage["observed_at"] += offset
            after = report(*rows[:3], *reversed(stages))["routing"]["after_hint"]
            self.assertEqual((after["started"], after["executed"], after["delivered"]), expected, offsets)
        self.assertNotIn("trace", json.dumps(route))
        self.assertNotIn("workspace", json.dumps(route))

    def test_comparison_matches_each_prompt_and_deduplicates_projects_across_versions(self):
        """多入口不平分同轮，改选不归给原建议，项目采用与提示独立计数。"""
        design, qa = "nova-project-game-design-balance", "nova-project-game-qa-testing"
        events = [
            asset("enabled", "check", "studio", "observation", "enabled"),
            workflow("first", "started", design, reason="prompt-matched"),
            workflow("again", "check", design, reason="prompt-target-matched"),
            workflow("second", "check", qa, reason="prompt-target-matched"),
            asset("pick", "workflow", "balance-check", "select", "confirmed"),
            asset("pick-again", "workflow", "design-review", "select", "confirmed"),
            asset("begin", "workflow", "balance-check", "start", "confirmed"),
            asset("done", "workflow", "balance-check", "execute", "success"),
            asset("unselected", "workflow", "qa-plan", "start", "confirmed"),
            workflow("changed", "started", qa, reason="prompt-matched", trace="two"),
            asset("switch", "workflow", "balance-check", "select", "confirmed", trace="two"),
            workflow("missing", "started", design, reason="prompt-matched", trace="late", day=1),
            workflow("generic", "started", "nova-project-development", reason="prompt-matched", trace="general"),
            workflow("none", "started", "nova-task", reason="prompt-unmatched", trace="other"),
            asset("elsewhere", "workflow", "qa-plan", "select", "confirmed", workspace="else"),
            asset("another", "workflow", "qa-plan", "start", "confirmed", project="b"),
            asset("foreign", "workflow", "qa-plan", "execute", "success", group="cross-group"),
        ]
        for event in events:
            event["data"]["framework"] = "0.7.35"
        events.extend([
            asset("prior", "workflow", "design-review", "execute", "success", version="0.7.34"),
            asset("early", "workflow", "qa-plan", "execute", "success", version="0.7.32", project="c"),
        ])
        result = self.checked_comparison(report(*reversed(events), *events))
        directions = {r["asset_id"]: r for r in result["directions"]}
        self.assertEqual(len(directions), 9)
        self.assertEqual(directions[design], dict(asset_id=design, submissions=5, dedicated=2, observed=1,
                                                  selected=1, started=1, observable=2, adopted=1))
        self.assertEqual(directions[qa], dict(asset_id=qa, submissions=5, dedicated=2, observed=2,
                                              selected=0, started=0, observable=2, adopted=0))
        self.assertEqual(directions["nova-project-game-prototype"]["dedicated"], 0)
        self.assertEqual(result["categories"]["skill"], dict(submissions=5, dedicated=4))
        self.assertEqual(result["categories"]["workflow"], dict(submissions=5, dedicated=3, observed=2,
                                                                selected=2, started=1))
        self.assertNotIn("trace", json.dumps(result))
        self.assertNotIn("workspace", json.dumps(result))

    def test_comparison_requires_same_item_after_selection_and_observed_hint(self):
        """无独立提示的类别不补报触发率，执行必须承接同轮、同条目且时间有效的选用。"""
        events = [
            asset("watch", "check", "studio", "observation", "enabled"),
            workflow("hint", "started", "nova-project-game-prototype", reason="prompt-matched"),
            asset("genre", "genre", "action-adventure", "select", "confirmed"),
            asset("try", "genre", "action-adventure", "execute", "experiment"),
            asset("role", "role", "ai-programmer", "select", "confirmed"),
            asset("wrong", "role", "analytics-engineer", "deliver", "accepted"),
            asset("template", "template", "adoption-plan", "select", "confirmed"),
            asset("premature", "template", "adoption-plan", "deliver", "validated"),
            asset("review", "review", "AD-ART-BIBLE", "select", "confirmed"),
            asset("required", "review", "AD-ART-BIBLE", "required", "not_applicable"),
            asset("skip", "review", "AD-ART-BIBLE", "execute", "passed"),
            asset("other", "role", "ai-programmer", "deliver", "accepted", trace="two"),
        ]
        for event in events:
            event["data"]["framework"] = "0.7.35"
        events[6]["observed_at"] += 1
        categories = self.checked_comparison(report(*events))["categories"]
        self.assertEqual(categories["genre"], dict(observed=1, selected=1, started=1))
        self.assertEqual(categories["role"], dict(observed=1, selected=1, started=0))
        self.assertEqual(categories["template"], dict(observed=1, selected=1, started=0))
        self.assertEqual(categories["review"], dict(observed=1, selected=0, started=0))
        events[7]["observed_at"] += 1
        events.extend([asset("right", "role", "ai-programmer", "deliver", "accepted", version="0.7.35"),
                       asset("second", "role", "ai-programmer", "deliver", "accepted", version="0.7.35")])
        events[9]["data"]["outcome"] = "applicable"
        categories = self.checked_comparison(report(*reversed(events)))["categories"]
        for key in ("role", "template", "review"):
            self.assertEqual(categories[key], dict(observed=1, selected=1, started=1))

    def test_each_direction_uses_its_own_first_hint_and_release_mapping(self):
        """两个提示间开启观测只能支持第二项。缺少当版归属时不能用相邻版本补分母。"""
        version = "0.7.35"
        design, qa = "nova-project-game-design-balance", "nova-project-game-qa-testing"
        events = [
            workflow("design", "started", design, reason="prompt-matched", version=version),
            asset("on", "check", "studio", "observation", "enabled", version=version),
            workflow("qa", "check", qa, reason="prompt-target-matched", version=version),
            asset("first", "workflow", "balance-check", "select", "confirmed", version=version),
            asset("second", "workflow", "qa-plan", "select", "confirmed", version=version),
            asset("done", "workflow", "qa-plan", "execute", "success", version=version),
        ]
        for offset, event in enumerate(events):
            event["observed_at"] += offset
        rows = {r["asset_id"]: r for r in report(*reversed(events))["comparison"]["directions"]}
        self.assertEqual((rows[design]["observed"], rows[design]["selected"]), (0, 0))
        self.assertEqual((rows[qa]["observed"], rows[qa]["selected"], rows[qa]["started"]), (1, 1, 0))
        with patch.dict(studio_catalog._WORKFLOW_SKILLS, {version: {}}):
            unknown = {r["asset_id"]: r for r in self.checked_comparison(report(*events))["directions"]}
        self.assertEqual(unknown[qa], dict(asset_id=qa, submissions=1, dedicated=1, observed=0, selected=0,
                                          started=0, observable=0, adopted=0))

    def test_overview_keeps_turns_together_and_deduplicates_projects_per_day_and_version(self):
        """同轮多个提示及多个工作流只算一次。跨日开始归提示日，项目采用按证据日和版本去重。"""
        old, new = "0.7.34", "0.7.35"
        events = [
            asset("on", "check", "studio", "observation", "enabled", version=old),
            row("active", "heartbeat", version=old),
            workflow("first", "started", "nova-project-game-design-balance", version=old, reason="prompt-matched"),
            workflow("second", "check", "nova-project-game-playtest-ux", version=old, reason="prompt-target-matched"),
            workflow("normal", "started", "nova-task", version=old, trace="other", reason="prompt-unmatched"),
            asset("pick", "workflow", "balance-check", "select", "confirmed", version=old),
            asset("pick2", "workflow", "sprint-plan", "select", "confirmed", version=old),
            asset("started", "workflow", "balance-check", "start", "confirmed", version=old, day=1),
            asset("success", "workflow", "balance-check", "execute", "success", version=old, day=1),
            asset("upgrade", "workflow", "sprint-plan", "execute", "success", version=new, day=1),
            workflow("no-prior", "started", "nova-project-game-playtest-ux", version=new, reason="prompt-matched", day=1),
            asset("outside", "workflow", "sprint-plan", "select", "confirmed", version=new, day=1),
            asset("second-project", "workflow", "sprint-plan", "read", "observed", version=new, day=1, project="b"),
        ]
        result = report(*reversed(events), *events)
        first, second, blank = result["overview"]["daily"][:3]
        self.assertEqual(len(result["overview"]["daily"]), 30)
        self.assertEqual((first["submissions"], first["dedicated"], first["observed"], first["selected"],
                          first["started"], first["observable"], first["adopted"]), (2, 1, 1, 1, 1, 1, 0))
        self.assertEqual((second["submissions"], second["dedicated"], second["observed"], second["selected"],
                          second["started"], second["observable"], second["adopted"]), (1, 1, 0, 0, 0, 2, 1))
        self.assertEqual((blank["submissions"], blank["observable"]), (0, 0))
        current, prior = result["overview"]["versions"]
        self.assertEqual((current["framework"], current["observable"], current["adopted"]), (new, 2, 1))
        self.assertEqual((prior["framework"], prior["observable"], prior["adopted"]), (old, 1, 1))
        self.assertEqual((result["adopted"], result["observable"]), (1, 2))
        for group in result["overview"].values():
            for key in ("submissions", "dedicated", "observed", "selected", "started"):
                expected = result["routing"] if key in ("submissions", "dedicated") else result["routing"]["after_hint"]
                self.assertEqual(sum(v[key] for v in group), expected[key])

    def test_routing_versions_separate_zero_from_missing_and_deduplicate_upgrades(self):
        game = "nova-project-game-playtest-ux"
        events = [
            row("old", "heartbeat", version="0.7.32"),
            row("silent", "heartbeat", version="0.7.33"),
            row("prior", "heartbeat", version="0.7.34"),
            workflow("generic", "started", "nova-project-development", version="0.7.34", reason="prompt-matched"),
            workflow("foreign", "started", game, version="0.7.34", group="cross-group", reason="prompt-matched"),
            workflow("editor", "started", game, version="0.7.34", source="editor", reason="prompt-matched"),
            row("now", "heartbeat", version="0.7.35"),
            workflow("both", "started", "nova-project-development", version="0.7.35", reason="prompt-matched"),
            workflow("special", "check", game, version="0.7.35", reason="prompt-target-matched"),
            workflow("open", "entry", game, version="0.7.35"),
            asset("choice", "workflow", "playtest-report", "select", "confirmed", version="0.7.35"),
            row("second", "heartbeat", version="0.7.35", workspace="second"),
            workflow("no", "started", "nova-task", version="0.7.35", workspace="second", reason="prompt-unmatched"),
            row("unknown", "heartbeat", version="99.9.9"),
        ]
        route = report(*reversed(events), events[8])["routing"]
        self.assertEqual((route["available"], route["reporting"], route["observable"]), (1, 1, 1))
        self.assertEqual((route["submissions"], route["dedicated_rate"]), (3, 1 / 3))
        self.assertEqual([v["framework"] for v in route["versions"]], ["0.7.35", "0.7.34", "0.7.33"])
        latest, prior, silent = route["versions"]
        self.assertEqual(latest, dict(framework="0.7.35", available=1, reporting=1, observable=1,
                                      submissions=2, dedicated=1, general=0, other=1, dedicated_rate=0.5,
                                      read_suggested=1, linked=1, with_dedicated=1))
        self.assertEqual((prior["dedicated_rate"], prior["general"], prior["linked"]), (0, 1, 0))
        self.assertEqual((silent["reporting"], silent["submissions"], silent["dedicated_rate"]), (0, 0, None))

    def test_workflow_agreement_compares_each_first_choice_to_prior_hints_in_its_own_turn(self):
        """重试或补发不能把之前的改选算成一致。多给的建议不要求全部使用。"""
        ux = "nova-project-game-playtest-ux"
        prototype = "nova-project-game-prototype"

        def hint(trace, skill, version="0.7.34", day=0, **scope):
            return workflow(f"hint-{trace}-{skill}-{version}-{day}", "check", skill, trace=trace, day=day,
                            reason="prompt-target-matched", version=version, **scope)

        def choose(trace, name, version="0.7.34", day=0):
            return asset(f"pick-{trace}-{name}-{version}-{day}", "workflow", name, "select", "confirmed",
                         trace=trace, day=day, version=version)

        events = [
            hint("all", ux), hint("all", prototype), choose("all", "playtest-report"), choose("all", "ux-review"),
            hint("some", ux), choose("some", "playtest-report"), choose("some", "prototype"),
            hint("some", prototype, day=1), choose("some", "prototype", day=2),
            hint("different", ux), choose("different", "prototype"),
            hint("different", prototype, version="0.7.33"), choose("different", "prototype", version="0.7.33"),
            hint("different", prototype, project="b"), hint("different", prototype, workspace="elsewhere", day=1),
            hint("late", ux, day=1), choose("late", "playtest-report"),
            hint("alias", "nova-project-game-onboarding-handoff"), choose("alias", "help"),
        ]
        result = report(*reversed(events), events[2])["routing"]
        self.assertEqual(result["with_dedicated"], 5)
        self.assertEqual(result["unlinked"], 1)
        self.assertEqual(result["agreement"], dict(full=3, partial=1, changed=1, unknown=0, full_rate=3 / 5))
        # 缺少一项归属时整轮未知，不能自动回退到邻近版本，也不进入一致率分母。
        with patch.dict(studio_catalog._WORKFLOW_SKILLS, {"0.7.34": {"playtest-report": ux, "ux-review": ux}}):
            mixed = report(*events)["routing"]
        self.assertEqual(mixed["agreement"], dict(full=2, partial=0, changed=0, unknown=3, full_rate=1))
        self.assertEqual(mixed["prompt_coverage"], result["prompt_coverage"])

    def test_two_read_receipts_no_addition_from_entry_or_replay_and_daily_rollups(self):
        first = read("1")
        result = report(first, read("2"), first, workflow("3", "entry", SKILL),
                        read("4", day=1, count=17), read("5", project="b", day=1),
                        asset("6", "workflow", "help", "read", "observed"),
                        asset("7", "template", "sprint-plan", "read", "observed"))
        self.assertEqual(item(result, "skill", SKILL)["reads"], 20)
        self.assertEqual([r["reads"] for r in result["daily"] if r["asset_id"] == SKILL], [2, 17, 1])
        self.assertEqual(item(result, "workflow", "next-step")["reads"], 1)
        self.assertEqual(item(result, "workflow", "sprint-plan")["reads"], 0)
        self.assertEqual(item(result, "template", "sprint-plan")["reads"], 1)
        self.assertEqual((result["adopted"], result["observable"]), (0, 1))

    def test_project_level_adoption_and_current_identity_reclassification(self):
        cross = read("outside", group="cross-group", workspace="foreign")
        events = [asset("enabled", "check", "studio", "observation", "enabled"), read("read"),
                  asset("a", "workflow", "adopt", "execute", "success", project="b"),
                  asset("b", "workflow", "adopt", "execute", "success", trace="two", project="b"),
                  asset("c", "workflow", "art-bible", "deliver", "milestone", project="b"),
                  row("heartbeat", "heartbeat", project="c", group="unclaimed"),
                  asset("d", "check", "studio", "observation", "enabled", project="c", group="unclaimed"),
                  row("no-consent", "snapshot", project="d", codex_hook_review="unapproved"),
                  read("screened", project="screened"), cross,
                  asset("e", "workflow", "adopt", "deliver", "milestone", project="e", group="cross-group")]
        result = report(*events)
        self.assertEqual((result["active"], result["observable"], result["adopted"]), (4, 3, 1))
        self.assertEqual(result["penetration"], 1 / 3)
        self.assertEqual(item(result, "workflow", "adopt")["executed"], 2)
        self.assertEqual(item(result, "workflow", "adopt")["penetration"], 1 / 3)
        self.assertEqual(item(result, "workflow")["adopted"], 1)
        self.assertEqual(item(result, "skill")["reads"], 1)
        self.assertEqual(result["gaps"]["unapproved"], 1)
        self.assertEqual(result["gaps"]["unobserved"], 1)
        self.assertEqual([r["id"] for r in result["cross_group"]], ["a", "e"])
        self.assertEqual(result["cross_group"][0]["reads"], 1)
        self.assertEqual(result["unclaimed"][0]["id"], "c")
        self.assertNotIn("screened", json.dumps(result))
        cross.update(classification="local")
        self.assertEqual(item(report(*events), "skill")["reads"], 2)

    def test_same_turn_action_and_editor_verification_distinct_from_old_reads(self):
        shared = "nova.project.pipify.run-batch"
        events = [workflow("target", "started", SKILL, reason="prompt-matched"),
                  workflow("entry", "entry", SKILL),
                  workflow("execute", "execute", shared, "success", receipt="operation"),
                  workflow("editor", "verify", shared, "success", source="editor", receipt="operation",
                           trace="operation", day=7),
                  workflow("another", "execute", shared, "success", trace="another", receipt="operation"),
                  workflow("host", "execute", shared, "failed", reason="mcp-tool-error"),
                  workflow("wrong-workspace", "execute", shared, "success", workspace="elsewhere", receipt="other")]
        self.assertEqual(item(report(*events), "skill", SKILL)["executed"], 0)
        events.extend([workflow("match", "check", SKILL, reason="prompt-target-matched", receipt="target"),
                       workflow("pair", "check", shared, reason="prompt-target-action", receipt="target")])
        result = report(*events)
        skill = item(result, "skill", SKILL)
        self.assertEqual([skill[key] for key in ("started", "executed", "success", "verified")], [1, 1, 1, 1])
        self.assertEqual([r["verified"] for r in result["weekly"]], [0, 1])
        self.assertEqual(skill["reads"], 0)
        self.assertIsNone(skill["penetration"])
        events.append(asset("enabled", "check", "studio", "observation", "enabled"))
        self.assertEqual(item(report(*events), "skill", SKILL)["adopted"], 0)
        events.append(asset("receipt", "check", "studio", "observation", "enabled", trace="operation"))
        self.assertEqual(item(report(*events), "skill", SKILL)["adopted"], 1)

    def test_new_consent_does_not_reclassify_actions_before_it_or_another_day(self):
        operation = "nova.project.player.build"
        target = workflow("start", "started", SKILL, reason="prompt-matched")
        execution = workflow("done", "execute", operation, "success", receipt="r")
        enabled = asset("enable", "check", "studio", "observation", "enabled", trace="r")
        for offset in (1, DAY, -DAY):
            target["observed_at"] = execution["observed_at"] = START + DAY
            enabled["observed_at"] = START + DAY + offset
            result = report(target, execution, enabled)
            self.assertEqual(item(result, "skill", SKILL)["success"], 1)
            self.assertEqual(result["adopted"], 0)
        enabled["observed_at"] = START + DAY
        self.assertEqual(report(enabled, target, execution)["adopted"], 1)
        editor = row("editor", "usage", source="editor", operation=operation, entry="action",
                     action_operation="r", outcome="failed", day=1)
        result = report(target, execution, editor, enabled)
        self.assertEqual(item(result, "skill", SKILL)["success"], 0)
        self.assertEqual(result["adopted"], 0)
        editor["data"].update(framework="", outcome="success")
        result = report(target, execution, editor, enabled)
        self.assertEqual(item(result, "skill", SKILL)["executed"], 0)
        self.assertEqual(result["gaps"]["unmatched_actions"], 1)

    def test_reviews_require_applicability_first_result_and_separate_rechecks(self):
        first = asset("result", "review", "AD-ART-BIBLE", "execute", "returned")
        result = report(first)
        self.assertEqual(result["reviews"]["executed"], 1)
        self.assertIsNone(result["reviews"]["execution_rate"])
        self.assertIsNone(result["reviews"]["return_rate"])
        result = report(asset("req", "review", "AD-ART-BIBLE", "required", "applicable"),
                        asset("dup", "review", "AD-ART-BIBLE", "required", "applicable"),
                        asset("other", "review", "AD-CONCEPT-VISUAL", "required", "applicable"),
                        asset("na", "review", "AD-PHASE-GATE", "required", "not_applicable"),
                        asset("irrelevant", "review", "AD-PHASE-GATE", "execute", "passed"),
                        first, first, asset("fix", "review", "AD-ART-BIBLE", "verify", "passed"),
                        asset("same", "review", "AD-ART-BIBLE", "verify", "passed"))
        reviews = result["reviews"]
        self.assertEqual((reviews["required"], reviews["completed"], reviews["executed"]), (2, 1, 1))
        self.assertEqual((reviews["execution_rate"], reviews["return_rate"], reviews["recheck_rate"]), (.5, 1, 1))
        self.assertEqual(item(result, "review")["verified"], 1)

    def test_only_valid_initial_check_decisions_and_no_implicit_review(self):
        result = report(asset("q", "check", "qa", "execute", "ready"),
                        asset("p", "check", "playtest", "execute", "pending"),
                        asset("bad", "check", "delivery-stop", "execute", "timeout", trace="timeout"),
                        asset("wrong", "check", "delivery-stop", "decision", "block", trace="timeout"),
                        asset("exec", "check", "delivery-stop", "execute", "failed"),
                        asset("block", "check", "delivery-stop", "decision", "block"),
                        asset("remind", "check", "delivery-stop", "decision", "reminder"),
                        asset("ready", "check", "delivery-stop", "execute", "ready", trace="ok"),
                        asset("allow", "check", "delivery-stop", "decision", "allow", trace="ok"))
        qa, playtest, delivery = result["checks"]
        self.assertEqual((qa["total"], playtest["total"], delivery["total"]), (1, 1, 3))
        self.assertEqual(delivery["outcomes"]["timeout"], 1)
        self.assertEqual((delivery["first"], delivery["blocked"], delivery["block_rate"]), (2, 1, .5))
        self.assertEqual(result["reviews"]["executed"], 0)
        self.assertEqual(result["adopted"], 0)

    def test_only_bound_card_decisions_and_accepted_responsibilities(self):
        result = report(asset("s", "genre", "action-rpg", "select", "confirmed"),
                        asset("e", "genre", "action-rpg", "execute", "playtest"),
                        asset("j", "genre", "action-rpg", "deliver", "rejected"),
                        asset("s2", "genre", "action-rpg", "select", "confirmed", project="b"),
                        asset("e2", "genre", "action-rpg", "execute", "experiment", project="b", day=1, trace="two"),
                        asset("j2", "genre", "action-rpg", "deliver", "validated", project="b", trace="two", day=1),
                        asset("r1", "role", "ai-programmer", "required", "applicable"),
                        asset("r2", "role", "analytics-engineer", "required", "applicable"),
                        asset("received", "role", "analytics-engineer", "deliver", "accepted"),
                        asset("template", "template", "sprint-plan", "deliver", "validated"))
        self.assertEqual(result["genres"], dict(selected=2, validated=2, judged=1, released=None, conversion_rate=None))
        self.assertEqual(result["roles"], dict(required=2, fulfilled=1, distinct=1, single=None, independent=None, coverage=.5))
        self.assertEqual(result["adopted"], 1)
        self.assertEqual(item(result, "template")["adopted"], 1)
        self.assertEqual(item(result, "genre")["adopted"], 1)
