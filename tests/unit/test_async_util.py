import asyncio

from uveriq.async_util import run_coroutine


async def _value(value):
    return value


def test_run_coroutine_without_a_running_loop() -> None:
    assert run_coroutine(_value(42)) == 42


def test_run_coroutine_inside_a_running_loop() -> None:
    async def main():
        return run_coroutine(_value("ok"))

    assert asyncio.run(main()) == "ok"
