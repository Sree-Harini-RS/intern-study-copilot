import pytest

from copilot.platform_client import segment


@pytest.mark.parametrize("bad", ["../admin", "t1?x=1", "a/b", "", "x" * 65, "slot 1"])
def test_model_chosen_ids_never_steer_the_path(bad):
    with pytest.raises(ValueError):
        segment(bad, "test_id")


def test_plain_ids_pass():
    assert segment("react-basics_2", "test_id") == "react-basics_2"
