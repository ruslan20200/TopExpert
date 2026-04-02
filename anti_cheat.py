
import time
import asyncio

class TestTimer:
    def __init__(self, timeout_seconds, callback_func, *args, **kwargs):
        self.timeout_seconds = timeout_seconds
        self.callback_func = callback_func
        self.args = args
        self.kwargs = kwargs
        self.task = None

    async def start(self):
        await asyncio.sleep(self.timeout_seconds)
        if self.callback_func:
            await self.callback_func(*self.args, **self.kwargs)

    def cancel(self):
        if self.task:
            self.task.cancel()

def check_speed(answer_time_seconds):
    """If answer time < 4 seconds: flag as suspicious"""
    return answer_time_seconds < 4

def check_total_grammar_speed(total_time_seconds):
    """If all 10 answered in < 90 seconds total: flag session as suspicious_speed=1"""
    return total_time_seconds < 90
