import pytest

from app.naming import normalise, variant_rank


def test_normalise_strips_vendor_prefix_and_date():  # Review Focus 5
    assert normalise("anthropic/claude-opus-5.5") == "claude opus 5.5"
    assert normalise("Claude Opus 5.5 (20261105)") == "claude opus 5.5"
    assert normalise("Claude Opus 5.5 (2026-11-05)") == "claude opus 5.5"
    assert normalise("claude-opus-5.5-1105") == "claude opus 5.5"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Anthropic: Claude Fable 5.2", "claude fable 5.2"),
        ("x-ai/grok-4.7", "grok 4.7"),
        ("claude-opus-4-5-20251101", "claude opus 4.5"),
        ("DeepSeek-V4-Pro (High, 20260813)", "deepseek v4 pro high"),
        ("DeepSeek V4 Pro 0813", "deepseek v4 pro"),
        ("Qwen3.8 Max (0902)", "qwen3.8 max"),
        ("Grok 4.7 (xHigh)", "grok 4.7 xhigh"),
    ],
)
def test_normalise_real_names(raw, expected):
    assert normalise(raw) == expected


def test_variant_rank_default():
    assert variant_rank("Claude Opus 5.5", "Claude Opus 5.5") == 0
    assert variant_rank("anthropic/claude-opus-5.5", "Claude Opus 5.5") == 0


def test_variant_rank_orders_thinking_after_effort():
    thinking = variant_rank("claude-opus-5.5-thinking", "Claude Opus 5.5")
    high = variant_rank("Claude Opus 5.5 (high)", "Claude Opus 5.5")
    assert thinking > high > 0
    assert variant_rank("X (low)", "X") < variant_rank("X (medium)", "X") < high
    assert high < variant_rank("X (xHigh)", "X") < variant_rank("X (Max)", "X") < thinking


def test_variant_rank_rejects_siblings():
    assert variant_rank("Gemini 3.5 Flash", "Gemini 3.5 Pro") is None
    assert variant_rank("GPT-6 mini", "GPT-6") is None
    assert variant_rank("GLM-5.3-Flash", "GLM 5.3") is None


def test_variant_rank_rejects_other_versions_and_previews():
    assert variant_rank("Claude Opus 5.4", "Claude Opus 5.5") is None
    assert variant_rank("Claude Opus 5.55", "Claude Opus 5.5") is None
    assert variant_rank("DeepSeek-V4-Pro Preview (High)", "DeepSeek V4 Pro 0813") is None


def test_variant_rank_name_word_that_is_also_an_effort():
    # "Max" is part of the Qwen name; "(Max)" after it is the effort setting.
    assert variant_rank("Qwen4 Max", "Qwen4 Max") == 0
    assert variant_rank("Qwen4 Max (Max)", "Qwen4 Max") == variant_rank("X (Max)", "X")
