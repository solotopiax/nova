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
        self.assertEqual(result["routing"], dict(available=2, observable=1, reporting=2, dedicated=3,
                         read_suggested=1, read_other=1, read_without_hint=1, read_rate=1 / 3,
                         general=1, linked=3, with_dedicated=1, with_general=1, without_hint=1, unlinked=3,
                         prompt_coverage=1 / 3,
                         agreement=dict(full=0, partial=0, changed=0, unknown=1, full_rate=None)))
        self.assertEqual((base["dedicated"], base["observable"]), (1, 0))
        self.assertIsNone(base["prompt_coverage"])
        self.assertEqual((base["read_suggested"], base["read_other"], base["read_rate"]), (0, 1, 0))
        self.assertEqual(item(result, "skill", game)["started"], 0)
        self.assertEqual(result["adopted"], 0)
        self.assertNotIn("trace", json.dumps(result["routing"]))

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
