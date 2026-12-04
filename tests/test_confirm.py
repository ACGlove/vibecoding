from asyncio import run

from src.confirm import Confirmer


def test_auto_yes_approves_and_logs():
    events = []
    confirmer = Confirmer(auto_yes=True, log_event=lambda event, data=None: events.append((event, data)))
    assert run(confirmer.confirm("安装依赖")) is True
    assert [event for event, _ in events] == ["confirm_request", "confirm_auto"]


def test_no_input_denies_without_prompting():
    events = []
    confirmer = Confirmer(
        no_input=True,
        input_fn=lambda prompt: (_ for _ in ()).throw(AssertionError("不应交互")),
        log_event=lambda event, data=None: events.append((event, data)),
    )
    assert run(confirmer.confirm("写仓库外文件")) is False
    assert events[-1][0] == "confirm_denied"


def test_non_tty_denies():
    confirmer = Confirmer(is_tty=False, input_fn=lambda prompt: "y")
    assert run(confirmer.confirm("操作")) is False


def test_interactive_yes():
    prompts = []
    confirmer = Confirmer(is_tty=True, input_fn=lambda prompt: prompts.append(prompt) or "y")
    assert run(confirmer.confirm("发布", detail="repo X")) is True
    assert "发布" in prompts[0] and "[y/N]" in prompts[0]


def test_interactive_default_no():
    confirmer = Confirmer(is_tty=True, input_fn=lambda prompt: "")
    assert run(confirmer.confirm("删除")) is False


def test_interactive_no():
    confirmer = Confirmer(is_tty=True, input_fn=lambda prompt: "n")
    assert run(confirmer.confirm("删除")) is False