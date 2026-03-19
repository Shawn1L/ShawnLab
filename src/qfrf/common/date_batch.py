from __future__ import annotations

import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from typing import Callable, Sequence

from qfrf.common.checkpoint import CheckpointStore


RunOneFn = Callable[[str], tuple[str, str | None]]
RunChunkFn = Callable[[list[str]], list[tuple[str, str, str | None]]]
ProgressFn = Callable[[int, int, int, int, float, int, str], None]


def execute_date_batch(
    *,
    date_list: Sequence[str],
    done_set: set[str],
    checkpoint: CheckpointStore,
    run_one: RunOneFn,
    workers: int,
    stop_on_error: bool,
    progress_fn: ProgressFn,
    progress_prefix: str,
    resume_prefix: str,
    run_chunk: RunChunkFn | None = None,
    chunk_size: int = 1,
) -> dict[str, object]:
    total = len(date_list)
    done = 0
    built = 0
    skipped = 0
    resumed = 0
    runtime_done = 0
    failed = 0
    failed_dates: list[str] = []
    pending_dates: list[str] = []
    t0 = time.perf_counter()

    for date_str in date_list:
        if date_str in done_set:
            resumed += 1
            done += 1
        else:
            pending_dates.append(date_str)

    if resumed > 0:
        progress_fn(done, total, done - failed, failed, time.perf_counter() - t0, runtime_done, resume_prefix)

    def _handle_result(status: str, date_str: str, err: str | None) -> RuntimeError | None:
        nonlocal done, built, skipped, runtime_done, failed
        if status == "built":
            built += 1
            checkpoint.mark_done("daily", date_str)
        elif status == "skipped":
            skipped += 1
            checkpoint.mark_done("daily", date_str)
        else:
            failed += 1
            failed_dates.append(date_str)
            checkpoint.mark_failed("daily", date_str, str(err))

        done += 1
        runtime_done += 1
        progress_fn(done, total, done - failed, failed, time.perf_counter() - t0, runtime_done, progress_prefix)

        if status == "failed" and stop_on_error:
            return RuntimeError(f"Failed at {date_str}: {err}")
        return None

    if run_chunk is not None and int(chunk_size) > 1:
        abort_error: RuntimeError | None = None
        step = max(1, int(chunk_size))
        chunks: list[list[str]] = [pending_dates[i : i + step] for i in range(0, len(pending_dates), step)]
        max_workers = max(1, min(int(workers), len(chunks)))
        if max_workers <= 1:
            for chunk in chunks:
                chunk_results = run_chunk(chunk)
                for status, date_str, err in chunk_results:
                    abort_error = _handle_result(status, date_str, err) or abort_error
                if abort_error is not None:
                    checkpoint.flush(force=True)
                    raise abort_error
        else:
            in_flight = {}
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                chunk_iter = iter(chunks)
                for _ in range(max_workers):
                    try:
                        c = next(chunk_iter)
                    except StopIteration:
                        break
                    fut = pool.submit(run_chunk, c)
                    in_flight[fut] = c

                while in_flight:
                    done_futs, _ = wait(in_flight.keys(), return_when=FIRST_COMPLETED)
                    for fut in done_futs:
                        _ = in_flight.pop(fut)
                        chunk_results = fut.result()
                        for status, date_str, err in chunk_results:
                            abort_error = _handle_result(status, date_str, err) or abort_error
                        if abort_error is not None:
                            for f in list(in_flight.keys()):
                                f.cancel()
                            in_flight.clear()
                            break

                        try:
                            nc = next(chunk_iter)
                            nf = pool.submit(run_chunk, nc)
                            in_flight[nf] = nc
                        except StopIteration:
                            pass

                    if abort_error is not None:
                        checkpoint.flush(force=True)
                        raise abort_error
    else:
        max_workers = max(1, int(workers))
        in_flight = {}
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            pending_iter = iter(pending_dates)
            for _ in range(min(max_workers, len(pending_dates))):
                try:
                    d = next(pending_iter)
                except StopIteration:
                    break
                fut = pool.submit(run_one, d)
                in_flight[fut] = d

            abort_error: RuntimeError | None = None
            while in_flight:
                done_futs, _ = wait(in_flight.keys(), return_when=FIRST_COMPLETED)
                for fut in done_futs:
                    date_str = in_flight.pop(fut)
                    status, err = fut.result()
                    abort_error = _handle_result(status, date_str, err) or abort_error
                    if abort_error is not None:
                        for f in list(in_flight.keys()):
                            f.cancel()
                        in_flight.clear()
                        break

                    try:
                        nd = next(pending_iter)
                        nf = pool.submit(run_one, nd)
                        in_flight[nf] = nd
                    except StopIteration:
                        pass

                if abort_error is not None:
                    checkpoint.flush(force=True)
                    raise abort_error

    checkpoint.flush(force=True)
    return {
        "total": total,
        "done": done,
        "built": built,
        "skipped": skipped,
        "resumed": resumed,
        "failed": failed,
        "failed_dates": failed_dates,
    }
