"""在独立进程中运行 python memory_test.py，保留同一批 29 次推理的显存采样。"""

import demo, time, subprocess, statistics, json, csv
from datetime import datetime
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
import sys

out = Path(__file__).resolve().parent / "memory" / datetime.now().strftime("%Y%m%d-%H%M%S")
out.mkdir(parents=True)
intervals = []
original = demo.request


def measure(q):
    t = time.time()
    result = original(q)
    intervals.append((t, time.time()))
    return result


demo.request = measure
sys.argv = ["demo.py", "--bench"]
with (out / "gpu.csv").open("wb") as f:
    mon = subprocess.Popen(
        [
            "nvidia-smi",
            "-i",
            "0",
            "--query-gpu=timestamp,memory.used,memory.free",
            "--format=csv,noheader,nounits",
            "-lms",
            "100",
        ],
        stdout=f,
    )
    try:
        time.sleep(3)
        start = time.time()
        with redirect_stdout(StringIO()) as log:
            demo.main()
        path = Path(log.getvalue().strip().splitlines()[-1])
        time.sleep(2)
    finally:
        mon.terminate()
        mon.wait()
rows = []
with (out / "gpu.csv").open() as f:
    for row in csv.reader(f):
        if len(row) != 3:
            continue
        ts, used, free = row
        t = datetime.strptime(ts.strip(), "%Y/%m/%d %H:%M:%S.%f").timestamp()
        phase = (
            "before"
            if t < start
            else "request" if any(a <= t <= b for a, b in intervals) else "other"
        )
        rows.append((phase, int(used), int(free)))


def summary(phase):
    vals = [v for p, v, _ in rows if p == phase]
    return dict(
        n=len(vals),
        median=statistics.median(vals),
        maximum=max(vals),
        minimum=min(vals),
        min_free=min(f for p, _, f in rows if p == phase),
    )


data = dict(
    before=summary("before"),
    request=summary("request"),
    source=str(path),
    start=start,
    intervals=intervals,
)
(out / "memory.json").write_text(json.dumps(data, indent=2))
print(out, data["before"], data["request"], path)
