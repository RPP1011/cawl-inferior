"""Container entry point. Never import or run this worker on the host."""
import inspect
import json
import os
import resource
import signal
import sys
from types import GeneratorType
from itertools import islice


def snapshot(value):
    return json.dumps(value, allow_nan=False, separators=(",", ":"))


def run(job):
    env = {"__name__": "subject"}
    exec(compile(job["text"], "<subject>", "exec"), env)
    fn = env[job["focus"]]
    args, kwargs = job["args"], job["kwargs"]
    bound = inspect.signature(fn).bind(*args, **kwargs)
    bound.apply_defaults()
    inputs = bound.arguments
    before = snapshot(inputs)
    if len(before) > 16384:
        return {"error": "InputLimit"}
    events, lines, objects = [], set(), []
    watched, previous = {}, None

    def token(obj):
        for index, known in enumerate(objects):
            if obj is known:
                return index+1
        objects.append(obj)
        return len(objects)

    def record(op, line, name, obj, value):
        if len(events) < 36:
            events.append([op, line, name, token(obj), value[:180]])

    first = fn.__code__.co_firstlineno
    for name, obj in inputs.items():
        record("bind", first, name, obj, snapshot(obj))
        if type(obj) in (list, dict):
            watched[name] = snapshot(obj)

    def trace(frame, event, arg):
        nonlocal previous
        if frame.f_code.co_filename != "<subject>":
            return None
        line = frame.f_lineno
        if event == "line":
            lines.add(line)
        if frame.f_code is fn.__code__ and event in ("line", "return"):
            for key, old in watched.items():
                obj = inputs[key]
                new = snapshot(obj)
                if old != new:
                    record("mutate", previous or line, key, obj, new)
                    watched[key] = new
            previous = line
        return trace

    try:
        sys.settrace(trace)
        answer = fn(*args, **kwargs)
        if isinstance(answer, GeneratorType) or hasattr(answer, "__next__"):
            answer = list(islice(answer, 4097))
            if len(answer) > 4096:
                return {"error":"OutputLimit"}
    except BaseException as exc:
        return dict(error=type(exc).__name__, lines=sorted(lines), events=events)
    finally:
        sys.settrace(None)
    record("return", previous or first, "", answer, snapshot(answer))
    return dict(value=answer, before=json.loads(before), after=inputs, lines=sorted(lines),
                aliases=[key for key, obj in inputs.items() if obj is answer], events=events)


def isolated(job):
    # Only the supervisor owns the transport. Each call has fresh module state.
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        for fd in (0, 1, 2):
            os.close(fd)
        resource.setrlimit(resource.RLIMIT_AS, (128 << 20, 128 << 20))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        signal.setitimer(signal.ITIMER_REAL, 0.25)
        try:
            data = snapshot(run(job)).encode()
            if len(data) > 65536:
                data = b'{"error":"OutputLimit"}'
        except BaseException as exc:
            data = snapshot({"error":type(exc).__name__}).encode()
        with os.fdopen(w, "wb") as pipe:
            pipe.write(data)
        os._exit(0)
    os.close(w)
    with os.fdopen(r, "rb") as pipe:
        data = pipe.read(65537)
    _, status = os.waitpid(pid, 0)
    if os.WIFSIGNALED(status) and os.WTERMSIG(status) == signal.SIGALRM:
        return '{"error":"Timeout"}'
    if status or len(data) > 65536 or b"\n" in data:
        return '{"error":"WorkerFailure"}'
    return data.decode("ascii")


if __name__ == "__main__":
    for line in sys.stdin:
        print(isolated(json.loads(line)), flush=True)

