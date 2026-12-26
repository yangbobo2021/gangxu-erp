# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
"""Independent expectations for the boundary between mail, sales and existing procurement."""

from django.test import TestCase, override_settings

from core.access import principal
from core.contracts import Problem
from dev.journey import make_drafts, offered, review, row
from dev.returned import letter, read, returned
from dev.scenario import act, clock, seed
from modules.inquiry.models import Inquiry
from modules.mailroom.models import Arrival
from modules.pricing.models import Draft
from modules.procurement.models import RateCheck
from runtime import intake, tracking, workspace
from . import test_resume_rates
from .test_adopt import Timeline, choose, edit, manual, pair
from .test_channel import message
from .test_mr_evidence import SAME_USE, finish_identity, receive


def screen(person, view=workspace.intake, **scope):
    with principal(person.user) as actor:
        return view(actor, scope)


class PracticeHandback(TestCase):
    def test_explicit_delivery_separates_actual_checks_from_drafts(self):
        people = seed()
        seller, buyer = people["lin"], people["zhou"]
        uid, _other = offered(people)
        job = act(
            seller,
            "buy.request",
            edit(row(seller, uid), to=buyer.pk, due_at=clock("13:45").isoformat()),
        )["object"]

        def respond(decision, version):
            act(
                buyer,
                "buy.respond",
                dict(id=job, version=version, decision=decision, reason="核实两份报价"),
            )

        with self.assertRaises(Problem):
            make_drafts(people, uid)
        self.assertFalse(RateCheck.objects.filter(inquiry=uid).exists())
        respond("accept", 1)
        self.assertEqual(make_drafts(people, uid), job)
        receipts = list(RateCheck.objects.filter(inquiry=uid).order_by("link").values())
        self.assertEqual(len(receipts), 2)
        self.assertFalse(Draft.objects.exists())
        self.assertEqual(screen(buyer, workspace.page, inquiry=uid)["help"][0]["state"], "accepted")
        respond("return", 2)
        self.assertFalse(Draft.objects.exists())
        self.assertIsNone(make_drafts(people, uid))
        self.assertEqual(list(RateCheck.objects.filter(inquiry=uid).order_by("link").values()), receipts)
        self.assertCountEqual(
            Draft.objects.values_list("link", flat=True), [r["link"] for r in receipts]
        )
        self.assertEqual(row(seller, uid)["owner_id"], seller.pk)


@override_settings(GX_MR_RATES=True)
class DutyToSales(TestCase):
    def setUp(self):
        self.people = seed({})
        self.su, self.lin = (self.people[key] for key in ("su", "lin"))
        intake.configure("SHA-A", enabled=True, model=False)
        self.original, self.follow = pair().items
        self.other = message("询价 LC-185", "请单独核对 LC-185，6 箱印刷品，60 kg。")

    def test_wait_and_duplicate_poll_do_not_replace_the_follow_up_clock(self):
        box = Timeline(self.original)
        intake.collect("SHA-A", box)
        before = screen(self.su)["item"]
        self.assertEqual((before["owner"], before["due_at"]), ("苏禾", clock("11:00").isoformat()))
        self.assertTrue(before["draft"]["differences"]["gross_kg"]["unresolved"])
        with self.assertRaises(Problem):
            act(self.su, "intake.confirm", manual(before, self.lin))
        act(self.su, "intake.wait", edit(before, next_check=clock("10:41").isoformat()))
        intake.collect("SHA-A", box)
        self.assertEqual(Arrival.objects.count(), 1)
        self.assertFalse(Inquiry.objects.filter(team_id="SHA-A").exists())
        clock("10:41", advance=True)
        self.assertEqual(tracking.tick("SHA-A"), 1)
        self.assertEqual(tracking.tick("SHA-A"), 0)
        view = screen(self.su)
        item, card = view["item"], view["records"][0]
        self.assertEqual(card["state"], "waiting")
        self.assertGreater(card["next_check"], clock("10:41").isoformat())
        self.assertEqual(card["next_check"], item["schedule"]["next_check"])
        self.assertEqual(card["due_at"], before["due_at"])
        self.assertTrue(item["schedule"]["receipt"])

    def test_decline_reoffer_and_explicit_accept_keep_the_same_customer_deadline(self):
        box = Timeline(self.original, self.other, self.follow)
        intake.collect("SHA-A", box)
        opening = screen(self.su)
        first = opening["item"]
        self.assertEqual(first["reference"], "LC-184")
        neighbor = opening["records"][1]
        invitation = manual(first, self.lin) | dict(for_pricing=SAME_USE)
        uid = act(self.su, "intake.confirm", invitation)["object"]
        invite = screen(self.lin)["item"]
        self.assertEqual((invite["owner"], invite["pending"]), ("苏禾", "林悦"))
        act(self.lin, "inquiry.decline", edit(invite["current"]) | {"reason": "交接内容待核"})
        back = screen(self.su, item=first["id"])
        self.assertEqual((back["item"]["owner"], back["item"]["pending"]), ("苏禾", None))
        self.assertEqual(back["events"][-1]["reason"], "交接内容待核")
        act(self.su, "inquiry.assign", edit(row(self.su, uid), to=self.lin.id))
        with self.assertRaises(Problem):
            act(self.lin, "inquiry.accept", edit(invite["current"]))
        act(self.lin, "inquiry.accept", edit(row(self.lin, uid)))
        owned = screen(self.lin, item=first["id"])["item"]
        self.assertEqual(owned["schedule"]["owner_id"], self.lin.pk)
        self.assertEqual(owned["schedule"]["due_at"], first["due_at"])
        self.assertEqual(owned["current"]["missing"], ["preference"])
        self.assertFalse(owned["current"]["replied_at"])
        view = screen(self.lin, workspace.page, inquiry=uid)
        origin = next(doc for doc in view["docs"] if doc["document"] == first["available"][0])
        self.assertEqual(view["unverified"], {origin["id"]: ["preference"]})
        self.assertFalse(view["party"]["confirmed"])
        for person in (self.su, self.people["zhou"]):
            self.assertFalse(screen(person, workspace.page, inquiry=uid)["unverified"])
        self.assertEqual(screen(self.su)["records"][0], neighbor)

    def test_first_invitation_on_both_surfaces_before_any_previous_completion(self):
        clock("12:10", 24, advance=True)
        uid = receive(self.people, pair())
        finish_identity(self.people, uid)
        zhou = self.people["zhou"]
        self.assertEqual(screen(zhou, workspace.page)["tasks"], [])
        due = clock("12:45", 24).isoformat()
        reason = "交回时说明适用范围与未核项"
        order = act(
            self.lin,
            "buy.request",
            edit(row(self.lin, uid), to=zhou.id, due_at=due) | {"reason": reason},
        )
        board = screen(zhou, workspace.board)
        self.assertIsNone(board["item"])
        self.assertEqual(board["actor"], zhou.id)
        self.assertEqual(board["tasks"], screen(zhou, workspace.page)["tasks"])
        self.assertEqual(len(board["tasks"]), 1)
        self.assertEqual(screen(zhou, workspace.page, inquiry=uid)["candidates"], [])
        self.assertEqual(board["tasks"][0]["inquiry"], uid)
        self.assertEqual(screen(self.people["chen"], workspace.page)["tasks"], [])
        invite = screen(zhou, workspace.page, inquiry=uid)["help"][0]
        self.assertEqual((invite["owner"], invite["pending"], invite["note"]), ("林悦", "周明", reason))
        act(
            zhou,
            "buy.respond",
            dict(id=order["object"], version=order["version"], decision="accept", reason="同意核价"),
        )
        for actor in (zhou, self.lin):
            current = screen(actor, workspace.page, inquiry=uid)
            help_item = current["help"][0]
            self.assertEqual((current["q"]["owner"], help_item["owner"]), ("林悦", "周明"))
            self.assertEqual((help_item["due_at"], help_item["note"]), (due, reason))
            self.assertEqual(help_item["next_check"], clock("12:40", 24).isoformat())
        self.assertFalse(screen(self.lin, workspace.page, inquiry=uid)["candidates"])
        self.assertFalse(screen(self.people["chen"], workspace.page, inquiry=uid)["candidates"])
        purchase = screen(zhou, workspace.page, inquiry=uid)
        by_code = {m["code"]: m for m in purchase["candidates"]}
        self.assertEqual(set(by_code), {"A-71", "B-29", "C-03"})
        self.assertEqual(purchase["coverage"]["missing"], ["A-71", "B-29"])
        self.assertEqual(purchase["rates"], [])
        self.assertFalse(by_code["C-03"]["required"])
        self.assertIn("服务范围不同", by_code["C-03"]["issues"])
        self.assertIn("缺安检费", by_code["C-03"]["issues"])
        self.assertIn("warehouse", by_code["C-03"]["terms"])
        first = by_code["A-71"]
        act(zhou, "mail.link", dict(inquiry=uid, filename=first["filename"], reason="核实来源"))
        linked = screen(zhou, workspace.page, inquiry=uid)
        self.assertEqual([m["code"] for m in linked["candidates"]], ["B-29", "C-03"])
        self.assertEqual(linked["rates"][0]["sha"], first["sha"])
        self.assertFalse(linked["rates"][0]["checked"])
        self.assertEqual(linked["coverage"]["done"], 0)
        self.assertEqual(linked["supplements"], [])
        test_resume_rates.associate(zhou, uid, "B")
        seen = screen(zhou, workspace.page, inquiry=uid)
        (proof,) = seen["supplements"]
        self.assertEqual((proof["code"], proof["matches"]), ("B-29", False))
        self.assertIn("245 kg", proof["terms"])
        self.assertEqual((seen["coverage"]["total"], seen["coverage"]["done"]), (2, 0))
        for other in (self.lin, self.people["chen"]):
            self.assertEqual(screen(other, workspace.page, inquiry=uid)["supplements"], [])
        test_resume_rates.associate(zhou, uid, "B-proof")
        after = screen(zhou, workspace.page, inquiry=uid)
        self.assertEqual(after["supplements"], [])
        b = next(r for r in after["rates"] if r["code"] == "B-29")
        self.assertEqual(b["transfer"], "中转条件待核")
        self.assertIn("不符", b["transfer_sources"][0]["verdict"])


@override_settings(GX_MR_RATES=True)
class SuspendedCost(TestCase):
    def setUp(self):
        self.people = seed({})
        self.uid = returned(self.people)
        self.original = list(Draft.objects.order_by("id").values())
        self.checks = list(RateCheck.objects.order_by("id").values())

    def change(self, text, minute="12:17"):
        at = clock(minute, 24, advance=True)
        act(
            self.people["su"],
            "intake.import",
            dict(
                message=letter("更正 LC-184", text, at),
                received_at=at.isoformat(),
                reason="收到客户补件",
            ),
        )
        view = screen(self.people["lin"], workspace.board, inquiry=self.uid)
        self.assertEqual(view["q"]["gross_kg"], "245.000")
        self.assertFalse(any(o["verified"] or o["current"] for o in view["item"]["options"]))
        self.assertEqual(self.original, list(Draft.objects.order_by("id").values()))
        self.assertEqual(self.checks, list(RateCheck.objects.order_by("id").values()))
        buyer = screen(self.people["zhou"], workspace.board, inquiry=self.uid)
        self.assertEqual(buyer["item"]["state"], "hold")
        self.assertIsNone(buyer["pending"])
        costs = view["pending"]["cost_changes"]
        return {c["code"]: costs[c["link"]] for c in view["item"]["checks"] if c["link"] in costs}

    def test_cost_is_conditional_private_and_withdrawn_on_another_pending_letter(self):
        self.assertEqual(
            self.change("仅 LC-184 毛重更正为 255 kg。LC-185 不变。"),
            {
                "A-71": dict(charged=255, cost="657.50", delta="25.00"),
                "B-29": dict(charged=255, cost="734.00", delta="28.00"),
            },
        )
        self.assertIsNone(screen(self.people["zhou"], workspace.board, inquiry=self.uid)["pending"])
        self.assertEqual(self.change("LC-184 毛重改为 256 kg。", "12:18"), {})

    def test_two_changed_fields_cannot_be_reduced_to_weight(self):
        self.assertEqual(self.change("LC-184 毛重改为 255 kg，件数改为 19 箱。"), {})

    def test_no_amount_outside_the_supplier_bracket(self):
        self.assertEqual(self.change("LC-184 毛重改为 9999 kg。"), {})


@override_settings(GX_MR_RATES=True)
class PartialReturn(TestCase):
    def release(self, linked):
        case = test_resume_rates.ResumeRates()
        case.setUp()
        case.request()
        case.attach(linked)
        case.check("A-71")
        case.respond("release")
        page = screen(case.seller, workspace.page, inquiry=case.uid)
        desk = screen(case.seller, workspace.board, inquiry=case.uid)
        self.assertTrue(page["can_request"])
        last = page["help"][0]
        self.assertEqual(
            (last["state"], last["reason"], last["checks"]), ("returned", "只核当前原件", [])
        )
        self.assertEqual(page["q"]["owner"], "林悦")
        gap = last["scope"]["progress"]
        self.assertEqual(desk["item"]["rate_work"]["progress"], gap)
        return gap

    def test_corrected_weight_needs_its_own_proof_when_transfers_are_forbidden(self):
        case = test_resume_rates.ResumeRates()
        case.setUp()
        seller, uid = case.seller, case.uid

        def arrive(message, minute):
            at = clock(minute, 24, advance=True)
            act(
                case.people["su"],
                "intake.import",
                dict(
                    message=letter("更正 LC-184", message, at),
                    received_at=at.isoformat(),
                    reason="同票客户变更",
                ),
            )
            item = next(i for i in read(seller, "intake") if i["inquiry"] == uid)
            return item, item["available"][-1]

        item, doc = arrive("LC-184 全程禁止中转。", "12:11")
        act(
            seller,
            "intake.confirm",
            edit(
                item,
                documents=[doc],
                choices=[choose("preference", "全程禁止中转", doc)],
            ),
        )
        source = next(d for d in read(seller, "mail", object=uid) if d["document"] == doc)
        review(seller, uid, source["id"], ["preference"], transfer_policy="no_transfer")
        case.q = row(seller, uid)
        case.attach("AB")
        case.request()
        test_resume_rates.associate(case.buyer, uid, "B-proof")
        case.check("B-29")
        case.respond("return")
        first = screen(seller, workspace.board, inquiry=uid)
        (check,) = first["item"]["checks"]
        self.assertEqual((check["code"], check["cost"]), ("B-29", "706.00"))
        before = list(RateCheck.objects.order_by("id").values())
        arrive("仅 LC-184 毛重更正为 255 kg。LC-185 不变。", "12:17")
        view = screen(seller, workspace.board, inquiry=uid)
        self.assertEqual(view["q"]["gross_kg"], "245.000")
        self.assertEqual(view["item"]["checks"], [check])
        self.assertEqual(view["pending"]["cost_changes"], {})
        self.assertEqual(before, list(RateCheck.objects.order_by("id").values()))

    def test_direct_preference_is_not_permission_to_reroute(self):
        case = test_resume_rates.ResumeRates()
        case.setUp()
        self.assertEqual(
            (case.q["preference"], case.q["transfer_policy"]), ("直达优先", "prefer_direct")
        )
        snapshots = list(Draft.objects.order_by("id").values())
        case.request()
        case.attach("AB")
        test_resume_rates.associate(case.buyer, case.uid, "B-proof")
        for code in ("A-71", "B-29"):
            case.check(code)
        case.finish()
        offer = test_resume_rates.pricing(case.buyer, case.uid)["B-29"]
        current = act(
            case.seller,
            "draft.save",
            test_resume_rates.edit(
                case.q,
                "核对本批直飞依据",
                link=offer["link"],
                sale="835.50",
                valid_before=clock("14:00", 26).isoformat(),
            ),
        )
        self.assertEqual(list(Draft.objects.filter(sequence=1).order_by("id").values()), snapshots)
        self.assertEqual(row(case.seller, case.uid), case.q)
        for d in [r["snapshot"] for r in snapshots] + [Draft.objects.get(pk=current["object"]).snapshot]:
            with self.subTest(code=d["code"], route=d["transfer"]):
                copy = d["customer_text"]
                self.assertNotIn("允许中转", copy)
                self.assertIn("直达优先", copy)
                self.assertIn(
                    {
                        "需要中转": "本方案需要中转",
                        "缺直飞证明": "是否中转待核",
                        "全程直飞有据": "按直飞条件",
                    }[d["transfer"]],
                    copy,
                )
                self.assertNotIn(d["code"], copy)
                self.assertNotIn("毛利", copy)

    def test_price_only_after_both_receipts_are_handed_back(self):
        case = test_resume_rates.ResumeRates()
        case.setUp()
        case.request()
        case.attach("AB")
        case.check("A-71")
        (proof,) = screen(case.buyer, workspace.page, inquiry=case.uid)["supplements"]
        self.assertEqual((proof["code"], proof["matches"]), ("B-29", True))
        offer = next(
            r for r in screen(case.seller, workspace.page, inquiry=case.uid)["rates"] if r["checked"]
        )
        args = test_resume_rates.edit(
            case.q,
            "先核甲",
            link=offer["link"],
            sale="879.15",
            valid_before=clock("13:30", 25).isoformat(),
        )
        drafts = list(Draft.objects.order_by("id").values())
        for count in (1, 2):
            if count == 2:
                case.check("B-29")
            with self.subTest(checked=count), self.assertRaisesRegex(Problem, "交回"):
                act(case.seller, "draft.save", args)
            self.assertEqual(list(Draft.objects.order_by("id").values()), drafts)
        case.finish()
        saved = act(case.seller, "draft.save", args)
        self.assertEqual(Draft.objects.get(pk=saved["object"]).snapshot["sale"], "879.15")

    def test_shared_scope_names_both_linked_offers(self):
        self.assertEqual(self.release("AB"), dict(checked=["A-71"], remaining=["B-29"], unresolved=0))

    def test_unlinked_offer_only_contributes_a_count(self):
        self.assertEqual(self.release("A"), dict(checked=["A-71"], remaining=[], unresolved=1))
