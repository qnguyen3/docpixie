"""
Utilities for managing asynchronous and synchronous code compatibility.

This module provides helper functions and decorators to facilitate the use of
asynchronous functions in synchronous contexts, and vice versa.
"""

import asyncio
import threading
from typing import Any, Awaitable, TypeVar, Callable
from functools import wraps

T = TypeVar('T')


def sync_wrapper(coro: Awaitable[T]) -> T:
    """
    Runs an awaitable in a synchronous context.

    This function handles the complexity of running an async function from a
    sync function, including cases where an event loop is already running in
    the current thread.

    Args:
        coro: The awaitable to run.

    Returns:
        The result of the awaitable.
    """
    try:
        asyncio.get_running_loop()
        return _run_in_thread(coro)
    except RuntimeError:
        return asyncio.run(coro)


def _run_in_thread(coro: Awaitable[T]) -> T:
    """Runs a coroutine in a new thread with its own event loop."""
    result: Dict[str, Any] = {"value": None, "exception": None}

    def thread_target():
        try:
            new_loop = asyncio.new_event_loop()
            asyncio.set_event_loop(new_loop)
            result["value"] = new_loop.run_until_complete(coro)
        except Exception as e:
            result["exception"] = e
        finally:
            new_loop.close()

    thread = threading.Thread(target=thread_target)
    thread.start()
    thread.join()

    if result["exception"]:
        raise result["exception"]

    return result["value"]


def ensure_async(func: Callable) -> Callable[..., Awaitable[Any]]:
    """
    A decorator to ensure a function is awaitable.

    If the decorated function is synchronous, it is wrapped to run in an
    executor, making it awaitable. If it is already a coroutine function, it is
    returned unchanged.

    Args:
        func: The function to decorate.

    Returns:
        An awaitable version of the function.
    """
    if asyncio.iscoroutinefunction(func):
        return func

    @wraps(func)
    async def async_wrapper(*args, **kwargs):
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, lambda: func(*args, **kwargs))

    return async_wrapper


def make_sync_version(async_func: Callable[..., Awaitable[T]]) -> Callable[..., T]:
    """
    Creates a synchronous version of an asynchronous function.

    Args:
        async_func: The asynchronous function to wrap.

    Returns:
        A new function that is a synchronous version of the input function.
    """
    @wraps(async_func)
    def sync_version(*args, **kwargs) -> T:
        coro = async_func(*args, **kwargs)
        return sync_wrapper(coro)

    return sync_version