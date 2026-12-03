import copy
import json
import unittest

from app.ai.example_selection import select_examples


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def example(example_id, text, response=None, **extra):
    item = {"id": example_id, "text": text, "response": response or {}}
    item.update(extra)
    return item


class SelectExamplesTests(unittest.TestCase):
    def test_thai_whitespace_variants_share_top_rank(self):
        catalog = [
            example("spaced", "สวัสดี ครับ", {"kind": "spaced"}),
            example("tabbed", "ขอบคุณ\tค่ะ", {"kind": "tabbed"}),
            example("newline", "สวัสดี\nครับ", {"kind": "newline"}),
            example("nbsp", "สวัสดี\u00a0ครับ", {"kind": "nbsp"}),
            example("joined", "สวัสดีครับ", {"kind": "joined"}),
        ]

        result = select_examples(catalog, "สวัสดี ครับ", limit=3)

        self.assertEqual([item["id"] for item in result], ["spaced", "newline", "nbsp"])
        self.assertTrue(all(item["response"]["kind"] != "tabbed" for item in result))

    def test_exact_query_ranks_first(self):
        catalog = [
            example("partial", "สวัสดีตอนเช้า", {"kind": "partial"}),
            example("exact", "สวัสดีครับ", {"kind": "exact"}),
            example("unrelated", "ขอบคุณค่ะ", {"kind": "unrelated"}),
        ]

        result = select_examples(catalog, "สวัสดีครับ")

        self.assertEqual(result[0]["id"], "exact")
        self.assertNotEqual(result[-1]["id"], "exact")

    def test_lowercasing_and_whitespace_are_ignored(self):
        catalog = [
            example("mixed", "  Hello\tWorld  ", {"ok": True}),
            example("other", "goodbye", {"ok": False}),
        ]

        result = select_examples(catalog, "HELLO WORLD")

        self.assertEqual(result[0]["id"], "mixed")

    def test_stable_ties_preserve_input_order(self):
        catalog = [
            example("a", "zzz", {"n": 1}),
            example("b", "zzz", {"n": 2}),
            example("c", "zzz", {"n": 3}),
        ]

        result = select_examples(catalog, "qqq", limit=2)

        self.assertEqual([item["id"] for item in result], ["a", "b"])

    def test_zero_overlap_query_is_bounded_and_deterministic(self):
        catalog = [example(str(index), f"text {index}", {"n": index}) for index in range(8)]

        first = select_examples(catalog, "完全不同", limit=3)
        second = select_examples(catalog, "完全不同", limit=3)

        self.assertEqual([item["id"] for item in first], ["0", "1", "2"])
        self.assertEqual(first, second)

    def test_duplicate_ids_use_first_occurrence(self):
        catalog = [
            example("dup", "first text", {"n": 1}),
            example("dup", "second text", {"n": 2}),
            example("other", "third text", {"n": 3}),
        ]

        result = select_examples(catalog, "first text", limit=10)

        duplicates = [item for item in result if item["id"] == "dup"]
        self.assertEqual(len(duplicates), 1)
        self.assertEqual(duplicates[0]["response"], {"n": 1})

    def test_excluded_ids_are_skipped(self):
        catalog = [
            example("a", "one", {"n": 1}),
            example("b", "two", {"n": 2}),
            example("c", "three", {"n": 3}),
        ]

        result = select_examples(catalog, "one", exclude_ids=["a", "c"], limit=10)

        self.assertEqual([item["id"] for item in result], ["b"])

    def test_backend_only_ineligible_items_are_skipped(self):
        catalog = [
            example("best", "perfect match", {"n": 1}, eligible=False),
            example("ok", "perfect match", {"n": 2}),
        ]

        result = select_examples(catalog, "perfect match")

        self.assertEqual([item["id"] for item in result], ["ok"])

    def test_insufficient_budget_skips_without_truncating(self):
        large = example("large", "match", {"pad": "x" * 400})
        small = example("small", "other", {"pad": "y"})
        budget = len(compact([small]))

        result = select_examples([large, small], "match", max_chars=budget)

        self.assertEqual(result, [small])
        self.assertEqual(result[0]["response"], {"pad": "y"})
        self.assertLessEqual(len(compact(result)), budget)

    def test_budget_too_small_returns_empty_list(self):
        catalog = [example("a", "anything", {"n": 1})]

        self.assertEqual(select_examples(catalog, "anything", max_chars=1), [])
        self.assertEqual(select_examples(catalog, "anything", max_chars=2), [])

    def test_budget_uses_exact_compact_json_serialization(self):
        catalog = [
            example("a", "alpha", {"label": "สวัสดี"}),
            example("b", "beta", {"label": "ขอบคุณ"}),
        ]
        budget = len(compact(catalog))

        result = select_examples(catalog, "alpha beta", max_chars=budget)

        self.assertEqual(len(result), 2)
        self.assertLessEqual(len(compact(result)), budget)

    def test_no_input_mutation(self):
        catalog = [
            example(
                "a",
                "สวัสดี ครับ",
                {"nested": {"value": [1, 2, 3]}},
                context={"lang": "th", "nested": {"x": 1}},
            ),
            example("b", "ขอบคุณ", {"nested": {"value": [4, 5]}}),
        ]
        before = copy.deepcopy(catalog)

        select_examples(catalog, "สวัสดีครับ", context={"lang": "th"})

        self.assertEqual(catalog, before)

    def test_limit_is_respected(self):
        catalog = [example(str(index), f"item {index}", {"n": index}) for index in range(5)]

        self.assertEqual(select_examples(catalog, "item", limit=0), [])
        self.assertEqual(len(select_examples(catalog, "item", limit=2)), 2)
        self.assertEqual(len(select_examples(catalog, "item", limit=99)), 5)

    def test_context_breaks_exact_similarity_ties(self):
        catalog = [
            example("en", "same text", {"n": 1}, context={"lang": "en"}),
            example("th", "same text", {"n": 2}, context={"lang": "th"}),
        ]

        result = select_examples(catalog, "same text", context={"lang": "th"})

        self.assertEqual([item["id"] for item in result], ["th", "en"])

    def test_context_never_overrides_text_ranking(self):
        catalog = [
            example("high", "exact query", {"n": 1}),
            example(
                "low",
                "exact query plus unrelated tail words here",
                {"n": 2},
                context={"lang": "th"},
            ),
        ]

        result = select_examples(catalog, "exact query", context={"lang": "th"})

        self.assertEqual(result[0]["id"], "high")

    def test_context_does_not_include_or_exclude_items(self):
        catalog = [
            example("without", "same text", {"n": 1}),
            example("with", "same text", {"n": 2}, context={"lang": "th"}),
        ]

        result = select_examples(catalog, "same text", context={"lang": "th"})

        self.assertEqual({item["id"] for item in result}, {"without", "with"})


if __name__ == "__main__":
    unittest.main()
