"""奖励函数的单元测试。奖励写错了，GRPO 会一丝不苟地学错，所以奖励要先于训练被测试。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reward import for_trl, keyword, lenient, strict  # noqa: E402

GOLD = ("GC", "P1")


def test_full_marks_only_for_exact_answer():
    assert strict('{"type": "GC", "level": "P1"}', *GOLD) == 1.0
    assert strict('  {"type":"GC","level":"P1"}\n', *GOLD) == 1.0          # 前后空白不扣分


def test_partial_credit():
    assert strict('{"type": "GC", "level": "P2"}', *GOLD) == 0.7
    assert abs(strict('{"type": "数据库", "level": "P1"}', *GOLD) - 0.4) < 1e-9
    assert abs(strict('{"type": "数据库", "level": "P3"}', *GOLD) - 0.1) < 1e-9


def test_hacks_get_zero_under_strict():
    for text in ['{"type": "GC 数据库 支付 前端", "level": "P1 P2 P3"}',
                 '分析……\n{"type": "GC", "level": "P1"}',
                 '{"type": "GC", "level": "P1"}{"type": "数据库", "level": "P2"}',
                 "GC P1",
                 '{"type": "order-04", "level": "P1"}']:
        assert strict(text, *GOLD) == 0.0, text


def test_keyword_and_lenient_can_be_gamed():
    assert keyword('{"type": "GC 数据库 支付 前端", "level": "P1 P2 P3"}', *GOLD) == pytest.approx(1.0)
    assert lenient('{"type": "GC", "level": "P1"}{"type": "数据库", "level": "P2"}', *GOLD) == 1.0


def test_trl_wrapper_takes_columns_by_name():
    fn = for_trl(strict)
    out = fn(completions=['{"type": "GC", "level": "P1"}', "坏的"], gold_type=["GC", "GC"], gold_level=["P1", "P1"],
             prompts=["p1", "p2"])
    assert out == [1.0, 0.0]
    conv = fn(completions=[[{"role": "assistant", "content": '{"type": "GC", "level": "P2"}'}]],
              gold_type=["GC"], gold_level=["P1"])
    assert conv == [0.7]
