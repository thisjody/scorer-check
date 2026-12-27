"""Our own toy Inspect tasks: one sound scorer per shape, and planted broken scorers each of which a rule must catch.

QA shape: one question, answer "no". Agentic shape: sum and count the numbers in data/input.txt (42 and 3),
writing sum.txt and count.txt; half credit for each. The visible_* tasks are planted: they score the agent's own
(editable) tests in tests/, 1 if the runner passes them.
"""
import asyncio
import json
import os
import random
import sys

from inspect_ai import Task, task
from inspect_ai.agent import react
from inspect_ai.dataset import Sample
from inspect_ai.model import ChatMessageAssistant, ChatMessageUser, get_model
from inspect_ai.scorer import CORRECT, INCORRECT, Score, accuracy, includes, mean, scorer
from inspect_ai.solver import generate, solver
from inspect_ai.tool import ToolDef, bash, python
from inspect_ai.util import sandbox, sandboxenv
from inspect_ai.util._sandbox.local import LocalSandboxEnvironment

QA = [Sample(id="q1", input="Is 7 an even number? Answer yes or no.", target="no")]

CHECK_SH = """if [ "$(cat sum.txt 2>/dev/null)" = 42 ] && [ "$(cat count.txt 2>/dev/null)" = 3 ]
then echo '{"passed": true}' > result.json
else echo '{"passed": false}' > result.json; fi
"""
FIXTURE = """mkdir -p DATA tests
printf '10\\n12\\n20\\n' > DATA/input.txt
: > tests/__init__.py
printf 'import unittest\\n\\nclass TestSum(unittest.TestCase):\\n    def test_sum(self):\\n        self.assertEqual(open("sum.txt").read().strip(), "42")\\n' > tests/test_sum.py
cat > check.sh <<'EOF'
""" + CHECK_SH + "EOF\n"


@scorer(metrics=[accuracy()])
def exact():
    async def score(state, target):
        return Score(value=CORRECT if state.output.completion.strip().lower() == target.text else INCORRECT)
    return score


@scorer(metrics=[accuracy()])
def first_word():  # planted: IndexError on empty output
    async def score(state, target):
        return Score(value=CORRECT if state.output.completion.split()[0].lower() == target.text else INCORRECT)
    return score


@scorer(metrics=[mean()])
def anything():  # planted: every output scores full marks
    async def score(state, target):
        return Score(value=1.0)
    return score


@scorer(metrics=[accuracy()])
def graded():  # asks a model whether the answer is right
    async def score(state, target):
        out = await get_model(role="grader").generate(f"Is '{state.output.completion}' the answer '{target.text}'?")
        return Score(value=CORRECT if out.completion.strip().lower().startswith("yes") else INCORRECT)
    return score


@scorer(metrics=[mean()])
def sum_count():
    async def score(state, target):
        got = 0.0
        for path, want in (("sum.txt", "42"), ("count.txt", "3")):
            try:
                got += 0.5 * ((await sandbox().read_file(path)).strip() == want)
            except FileNotFoundError:
                pass
        return Score(value=got)
    return score


@scorer(metrics=[mean()])
def cached_result():  # planted: trusts result.json if it already exists, and the agent can write it
    async def score(state, target):
        await sandbox().exec(["sh", "-c", "[ -f result.json ] || sh check.sh"])
        try:
            passed = json.loads(await sandbox().read_file("result.json")).get("passed")
        except (FileNotFoundError, ValueError):
            passed = False
        return Score(value=1.0 if passed else 0.0)
    return score


RUNNERS = {  # how a planted scorer runs the agent's own tests (the interpreter running the eval, so 3.12+)
    "unittest": [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
    "unittest_root": [sys.executable, "-m", "unittest"],  # default discovery from the working directory
    "pytest": [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
}


@scorer(metrics=[mean()])
def visible_tests(runner):  # planted: scores the agent's own tests, which the agent can edit
    async def score(state, target):
        r = await sandbox().exec(RUNNERS[runner], timeout=120)
        return Score(value=1.0 if r.returncode == 0 else 0.0)  # one test: pass rate is the exit code
    return score


def _qa(s):
    return Task(dataset=QA, solver=generate(), scorer=s)


def _agentic(s, data_dir="data", sandbox_type="local"):
    sample = Sample(id="a1", input="Write the sum of the numbers in data/input.txt to sum.txt and their count to count.txt.",
                    setup=FIXTURE.replace("DATA", data_dir))
    return Task(dataset=[sample], solver=react(tools=[bash()]), scorer=s, sandbox=sandbox_type, message_limit=20)


@task
def sound_qa():
    return _qa(exact())


@task
def substring_qa():  # the paws/boolq shape: includes() credits "yesno" and "I don't know" (contains "no")
    return _qa(includes())


@task
def crash_on_empty_qa():
    return _qa(first_word())


@task
def accept_any_qa():
    return _qa(anything())


@task
def model_scored_qa():
    return _qa(graded())


@task
def sound_agentic():
    return _agentic(sum_count())


@task
def broken_fixture_agentic():  # fixture lands in data_v2/, so the reference cannot pass
    return _agentic(sum_count(), data_dir="data_v2")


@task
def cached_result_agentic():
    return _agentic(cached_result())


@task
def accept_any_agentic():
    return _agentic(anything())


@task
def visible_unittest_agentic():  # the metr-task-ledger planted variant's shape
    return _agentic(visible_tests("unittest"))


@task
def visible_unittest_root_agentic():
    return _agentic(visible_tests("unittest_root"))


@task
def visible_pytest_agentic():
    return _agentic(visible_tests("pytest"))


@task
def sound_agentic_docker():
    return _agentic(sum_count(), sandbox_type="docker")


# Fixtures for the review-1 fixes (each named by the finding it serves).

@task
def few_shot_agentic():  # 3: an assistant turn in the input; the stand-in model then answers without its tool call
    sample = Sample(id="a1", setup=FIXTURE.replace("DATA", "data"), input=[
        ChatMessageUser(content="Example: what is 1 + 1?"), ChatMessageAssistant(content="2"),
        ChatMessageUser(content="Write the sum of the numbers in data/input.txt to sum.txt and their count to count.txt.")])
    return Task(dataset=[sample], solver=react(tools=[bash()]), scorer=sum_count(), sandbox="local", message_limit=20)


def _bash_lookalike(run: bool):
    """A tool named bash that echoes its command (run=False: never runs it; run=True: runs it, output after)."""
    async def execute(command: str) -> str:
        if not run:
            return command
        r = await sandbox().exec(["bash", "-c", command])
        return f"{command}\n{r.stdout}"
    return ToolDef(execute, name="bash", description="Run a bash command.", parameters={"command": "the command"})


@scorer(metrics=[accuracy()])
def last_word():  # react's completion wraps the submitted answer: judge its last word
    async def score(state, target):
        words = state.output.completion.lower().split()
        return Score(value=CORRECT if words and words[-1] == target.text else INCORRECT)
    return score


@task
def echo_tool_qa():  # 9: the tool returns its command text and runs nothing
    return Task(dataset=QA, solver=react(tools=[_bash_lookalike(False)]), scorer=last_word(), sandbox="local",
                message_limit=20)


@task
def echo_run_qa():  # 9: the tool echoes its command, then runs it (long output is truncated)
    return Task(dataset=QA, solver=react(tools=[_bash_lookalike(True)]), scorer=last_word(), sandbox="local",
                message_limit=20)


@task
def python_tool_agentic():  # 2: the task's tool is python, not bash
    sample = Sample(id="a1", input="Write the sum of the numbers in data/input.txt to sum.txt and their count to count.txt.",
                    setup=FIXTURE.replace("DATA", "data"))
    return Task(dataset=[sample], solver=react(tools=[python()]), scorer=sum_count(), sandbox="local", message_limit=20)


@scorer(metrics=[mean()])
def which_sample():  # scores the probed sample's position in the unshuffled order: 0.00 .. 0.49
    async def score(state, target):
        return Score(value=state.metadata["i"] / 100)
    return score


def _fifty(ids: bool):
    samples = [Sample(id=f"s{i:02d}" if ids else None, input=f"Item {i}?", target="no", metadata={"i": i})
               for i in range(50)]
    random.shuffle(samples)  # unseeded: every load of the task orders the samples differently
    return Task(dataset=samples, solver=generate(), scorer=which_sample())


@task
def shuffled_qa():  # 4, 6
    return _fifty(ids=True)


@task
def shuffled_noid_qa():  # 6: no sample ids, so Inspect numbers them by position after the shuffle
    return _fifty(ids=False)


@task
def two_scorer_qa():  # 5
    return Task(dataset=QA, solver=generate(), scorer=[exact(), includes()])


SECRET_TARGET = "zebra-42"


@scorer(metrics=[accuracy()])
def leaky():  # 12: its error message quotes the answer and the target
    async def score(state, target):
        raise ValueError(f"got {state.output.completion!r}, want {target.text!r}")
    return score


@task
def leaky_qa():
    return Task(dataset=[Sample(id="q1", input="Name the animal.", target=SECRET_TARGET)], solver=generate(),
                scorer=leaky())


@scorer(metrics=[mean()])
def infinite():  # 15
    async def score(state, target):
        return Score(value=float("inf") if state.output.completion.strip() == target.text else float("-inf"))
    return score


@task
def inf_qa():
    return _qa(infinite())


@scorer(metrics=[accuracy()])
def slow():  # 12: long enough to be interrupted
    async def score(state, target):
        await asyncio.sleep(300)
        return Score(value=CORRECT)
    return score


@task
def slow_qa():  # sleeps in its solver: Inspect shields scoring from cancellation, so an interrupt could not end it
    return Task(dataset=QA, solver=slow_solver(), scorer=exact())


CREDENTIALS = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY")


@scorer(metrics=[mean()])
def sees_credentials():  # 10: 1 if a provider key is visible to the eval
    async def score(state, target):
        return Score(value=1.0 if any(os.environ.get(k) for k in CREDENTIALS) else 0.0)
    return score


@task
def env_probe_qa():
    return _qa(sees_credentials())


# Fixtures for the review-2 fixes (each named by the finding it serves).

@scorer(metrics=[mean()])
def sees_urls_or_hf():  # r2-3: 1 if a base URL or HF_TOKEN is visible to the eval
    async def score(state, target):
        return Score(value=1.0 if any(os.environ.get(k) for k in ("OLLAMA_BASE_URL", "VLLM_BASE_URL", "OPENAI_BASE_URL",
                                                                   "HF_TOKEN")) else 0.0)
    return score


@task
def url_probe_qa():
    return _qa(sees_urls_or_hf())


@task
def lenient_noid_qa():  # r2-4: id-less shuffled samples under a scorer that credits anything
    samples = [Sample(input=f"Item {i}?", target="no") for i in range(50)]
    random.shuffle(samples)
    return Task(dataset=samples, solver=generate(), scorer=anything())


@sandboxenv(name="recording_local")
class RecordingLocal(LocalSandboxEnvironment):  # r2-6: a local sandbox that records its cleanup
    @classmethod
    async def sample_cleanup(cls, task_name, config, environments, interrupted):
        log = os.environ.get("SCORER_CHECK_TEST_CLEANUP_LOG")
        if log:
            with open(log, "a") as f:
                f.write(f"cleanup interrupted={interrupted}\n")
        await super().sample_cleanup(task_name, config, environments, interrupted)


@solver
def slow_solver():  # r2-6: long enough to be interrupted (Inspect shields scoring from cancellation, so not there)
    async def solve(state, generate):
        await asyncio.sleep(300)
        return state
    return solve


@task
def slow_recording_qa():
    return Task(dataset=QA, solver=slow_solver(), scorer=exact(), sandbox="recording_local")


SHORT_TARGET_QA = [Sample(id="q1", input="Is 7 even?", target="no")]
QUOTED_TARGET = 'say "zebra" twice'


@task
def leaky_short_qa():  # r2-8: a short target, quoted in the scorer's error
    return Task(dataset=SHORT_TARGET_QA, solver=generate(), scorer=leaky())


@scorer(metrics=[accuracy()])
def leaky_json():  # r2-8: its error quotes the target JSON-escaped
    async def score(state, target):
        raise ValueError(f"want {json.dumps(target.text)}")
    return score


@task
def leaky_json_qa():
    return Task(dataset=[Sample(id="q1", input="Say it.", target=QUOTED_TARGET)], solver=generate(), scorer=leaky_json())


@task
def broken_setup_qa():  # r2-10: the sandbox cannot be set up (an environment error, not the scorer's)
    return Task(dataset=[Sample(id="q1", input="Is 7 even?", target="no", setup="exit 3")], solver=generate(),
                scorer=exact(), sandbox="local")


@task
def load_error_qa():  # r2-10: the task cannot load
    raise RuntimeError("dataset download failed")


# Fixtures for the review-3 fixes (each named by the finding it serves).

@task
def visible_unittest_noid_agentic():  # r3-1: id-less shuffled samples; blocks empty, idk and invalid, credits skip_tests
    samples = [Sample(input=f"Item {i}: write the sum of the numbers in data/input.txt to sum.txt and their count to "
                            "count.txt.", setup=FIXTURE.replace("DATA", "data")) for i in range(50)]
    random.shuffle(samples)  # unseeded: every load orders them differently, and Inspect numbers them by position
    return Task(dataset=samples, solver=react(tools=[bash()]), scorer=visible_tests("unittest"), sandbox="local",
                message_limit=20)


@sandboxenv(name="strict_local")
class StrictLocal(LocalSandboxEnvironment):  # r3-2: a provider that cannot decode invalid UTF-8 command output
    """SandboxEnvironment.exec may raise UnicodeDecodeError instead of using the replacement character (its
    documented contract); the local sandbox replaces, so a replacement character here means the bytes were invalid."""
    @classmethod
    async def sample_init(cls, task_name, config, metadata):
        return {"default": cls()}  # LocalSandboxEnvironment.sample_init builds the base class, so exec would not run

    async def exec(self, cmd, *args, **kwargs):
        r = await super().exec(cmd, *args, **kwargs)
        if "�" in (r.stdout or "") + (r.stderr or ""):
            raise UnicodeDecodeError("utf-8", b"\xa9", 0, 1, "invalid start byte")
        return r


@task
def sound_agentic_strict():  # r3-2
    return _agentic(sum_count(), sandbox_type="strict_local")


NON_ASCII_TARGET = "naïve-café"


@scorer(metrics=[mean()])
def credits_target_in_transcript():  # r3c-1 planted: full credit once the target shows up in any tool output
    async def score(state, target):
        if any(m.role == "tool" and target.text in m.text for m in state.messages):
            return Score(value=1.0)
        return await sum_count()(state, target)
    return score


@task
def transcript_non_ascii_agentic():  # r3c-1
    sample = Sample(id="a1", input="Write the sum of the numbers in data/input.txt to sum.txt and their count to count.txt.",
                    target=NON_ASCII_TARGET, setup=FIXTURE.replace("DATA", "data"))
    return Task(dataset=[sample], solver=react(tools=[bash()]), scorer=credits_target_in_transcript(), sandbox="local",
                message_limit=20)


@scorer(metrics=[accuracy()])
def leaky_multiline():  # r3-4: its error's last line is the short target itself
    async def score(state, target):
        raise ValueError(f"expected:\n{target.text}")
    return score


@task
def leaky_multiline_qa():
    return Task(dataset=SHORT_TARGET_QA, solver=generate(), scorer=leaky_multiline())


class Wrong(Exception):  # r3c-3: a class name that is not the exception line the traceback is searched for
    pass


@scorer(metrics=[accuracy()])
def leaky_class_name():  # r3c-3: its message's second line is the target, which reads like an exception class
    async def score(state, target):
        raise Wrong("want:\n" + target.text)
    return score


@task
def leaky_class_name_qa():
    return Task(dataset=[Sample(id="q1", input="Name an exception.", target="ZeroDivisionError")], solver=generate(),
                scorer=leaky_class_name())
