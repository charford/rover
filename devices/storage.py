"""Historical data storage for Rover dashboard.

Features:
- Per-device write throttling to control file growth
- Sanity-checking of BLE readings
- Automatic gzip of yesterday's files
- Cleanup of files older than retention period
- Legacy null-src sample filtering on load
"""

import gzip
import json
import logging
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

log = logging.getLogger(__name__)

# ── Physical limits for sanity-checking BLE readings ──────────────────────
MAX_BATTERY_V = float(os.environ.get("MAX_BATTERY_V", "35"))
MIN_BATTERY_V = float(os.environ.get("MIN_BATTERY_V", "20"))
MAX_BATTERY_A = float(os.environ.get("MAX_BATTERY_A", "500"))
MAX_SOLAR_W   = int(os.environ.get("SSC_MAX_WATTS", "1200"))
SOLAR_W_CEIL  = MAX_SOLAR_W + 800
MAX_YIELD_WH  = 50_000

# ── Write throttle intervals (seconds) ────────────────────────────────────
# How often to actually persist a sample per device type.
# BLE advertisements fire many times/sec; we don't need them all.
WRITE_INTERVALS = {
    "smartshunt": 15,    # voltage/soc changes slowly
    "smartsolar": 30,    # solar power stable between cloud events
    "litime":     10,    # already slow-polled, but cap just in case
    "_default":   15,
}

# ── Retention ─────────────────────────────────────────────────────────────
RETENTION_DAYS = int(os.environ.get("HISTORY_RETENTION_DAYS", "30"))


def _is_valid_battery(v, i, soc):
    if v is not None and not (MIN_BATTERY_V <= v <= MAX_BATTERY_V):
        return False
    if i is not None and abs(i) > MAX_BATTERY_A:
        return False
    if soc is not None and not (0 <= soc <= 100):
        return False
    return True


def _is_valid_solar(sw, yw):
    if sw is not None and not (0 <= sw <= SOLAR_W_CEIL):
        return False
    if yw is not None and not (0 <= yw <= MAX_YIELD_WH):
        return False
    return True


# ── File I/O helpers ──────────────────────────────────────────────────────

def _read_jsonl(path: Path):
    """Read a .json or .json.gz file, yielding parsed dicts."""
    if path.suffix == ".gz":
        opener = lambda: gzip.open(path, "rt", encoding="utf-8")
    else:
        opener = lambda: open(path, "r")

    with opener() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def _gzip_file(path: Path) -> Path:
    """Compress a JSONL file to .json.gz and remove the original."""
    gz_path = path.with_suffix(".json.gz")
    with open(path, "rb") as f_in, gzip.open(gz_path, "wb", compresslevel=6) as f_out:
        while True:
            chunk = f_in.read(1024 * 1024)
            if not chunk:
                break
            f_out.write(chunk)
    path.unlink()
    return gz_path


class HistoryStore:
    """Appends device samples to daily JSONL files and maintains in-memory summaries."""

    def __init__(self, base_dir: str = None):
        self.base_dir = Path(base_dir or (Path(__file__).parent.parent / "history"))
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._summaries: dict[str, dict] = {}
        # Per-source write throttle state: {src: last_write_ts}
        self._last_write: dict[str, float] = {}
        self._load_existing()
        self._cleanup_old_files()

    def _day_key(self, ts: float = None) -> str:
        dt = datetime.fromtimestamp(ts or time.time())
        return dt.strftime("%Y-%m-%d")

    def _day_path(self, day: str) -> Path:
        return self.base_dir / f"{day}.json"

    def _find_day_file(self, day: str) -> Path | None:
        """Find the data file for a given day (.json or .json.gz)."""
        p = self._day_path(day)
        if p.exists():
            return p
        gz = p.with_suffix(".json.gz")
        if gz.exists():
            return gz
        return None

    def _empty_summary(self, day: str) -> dict:
        return {
            "day": day,
            "samples": 0,
            "min_v": None, "max_v": None, "avg_v": None,
            "min_i": None, "max_i": None, "avg_i": None,
            "soc_start": None, "soc_end": None,
            "min_soc": None, "max_soc": None,
            "min_p": None, "max_p": None,
            "min_sw": None, "max_sw": None,
            "total_yw": None,
            "min_temp_f": None, "max_temp_f": None, "avg_temp_f": None,
            "min_humidity": None, "max_humidity": None, "avg_humidity": None,
            "min_cell_temp_c": None, "max_cell_temp_c": None,
            "min_mosfet_temp_c": None, "max_mosfet_temp_c": None,
        }

    # ── Startup routines ──────────────────────────────────────────────────

    def _load_existing(self):
        """Load summaries from all existing day files on startup.
        Also backfills: strips legacy null-src samples from today's file."""
        for path in sorted(self.base_dir.glob("*.json*")):
            day = path.stem.replace(".json", "")  # handles .json.gz
            if path.suffix == ".gz":
                day = path.stem  # "2026-03-17.json" → stem is already the day
                day = day.replace(".json", "")

            path_for_read = path
            today = self._day_key()

            # Backfill cleanup: strip null-src samples from today's uncompressed file
            if day == today and path.suffix == ".gz":
                pass  # already gzipped, skip
            elif day == today:
                cleaned = self._strip_null_src(path)
                if cleaned:
                    path_for_read = path  # re-read the cleaned file

            summary = self._empty_summary(day)
            v_sum = 0.0
            i_sum = 0.0
            for sample in _read_jsonl(path_for_read):
                self._update_summary(summary, sample, v_sum, i_sum)
                v_sum += sample.get("v", 0) or 0
                i_sum += sample.get("i", 0) or 0

            if summary["samples"] > 0:
                if summary["avg_v"] is not None:
                    summary["avg_v"] = round(v_sum / summary["samples"], 3)
                if summary["avg_i"] is not None:
                    summary["avg_i"] = round(i_sum / summary["samples"], 3)
            self._summaries[day] = summary

    def _strip_null_src(self, path: Path) -> bool:
        """Backfill legacy null-src samples in a JSONL file in-place.
        Returns True if any samples were updated."""
        kept = []
        updated = 0
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    sample = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if sample.get("src") is None:
                    sample["src"] = "unknown"
                    updated += 1
                kept.append(json.dumps(sample))

        if updated == 0:
            return False

        log.info("Backfill: assigned src to %d legacy samples in %s", updated, path.name)
        with open(path, "w") as f:
            f.write("\n".join(kept) + "\n")
        return True

    def _cleanup_old_files(self):
        """Remove history files older than RETENTION_DAYS."""
        cutoff = datetime.now() - timedelta(days=RETENTION_DAYS)
        removed = 0
        for path in self.base_dir.glob("*.json*"):
            day_str = path.stem.replace(".json", "")
            try:
                day = datetime.strptime(day_str, "%Y-%m-%d")
            except ValueError:
                continue
            if day < cutoff:
                path.unlink()
                removed += 1
                log.info("Retention: removed %s", path.name)
        if removed:
            log.info("Retention: cleaned up %d old file(s)", removed)

    # ── Summary helpers ───────────────────────────────────────────────────

    def _update_summary(self, summary: dict, sample: dict, v_sum: float, i_sum: float):
        v = sample.get("v")
        i = sample.get("i")
        soc = sample.get("soc")
        p = sample.get("p")
        sw = sample.get("sw")
        yw = sample.get("yw")
        temp_f = sample.get("temp_f")
        humidity = sample.get("humidity")
        cell_temp_c = sample.get("cell_temp_c")
        mosfet_temp_c = sample.get("mosfet_temp_c")

        if not _is_valid_battery(v, i, soc):
            v = i = soc = p = None
        if not _is_valid_solar(sw, yw):
            sw = yw = None

        summary["samples"] += 1
        n = summary["samples"]

        if v is not None:
            if summary["min_v"] is None or v < summary["min_v"]:
                summary["min_v"] = round(v, 3)
            if summary["max_v"] is None or v > summary["max_v"]:
                summary["max_v"] = round(v, 3)
            summary["avg_v"] = round((v_sum + v) / n, 3)

        if i is not None:
            if summary["min_i"] is None or i < summary["min_i"]:
                summary["min_i"] = round(i, 3)
            if summary["max_i"] is None or i > summary["max_i"]:
                summary["max_i"] = round(i, 3)
            summary["avg_i"] = round((i_sum + i) / n, 3)

        if soc is not None:
            if summary["soc_start"] is None:
                summary["soc_start"] = soc
            summary["soc_end"] = soc
            if summary["min_soc"] is None or soc < summary["min_soc"]:
                summary["min_soc"] = soc
            if summary["max_soc"] is None or soc > summary["max_soc"]:
                summary["max_soc"] = soc

        if p is not None:
            if summary["min_p"] is None or p < summary["min_p"]:
                summary["min_p"] = round(p, 1)
            if summary["max_p"] is None or p > summary["max_p"]:
                summary["max_p"] = round(p, 1)

        if sw is not None:
            if summary["min_sw"] is None or sw < summary["min_sw"]:
                summary["min_sw"] = round(sw, 0)
            if summary["max_sw"] is None or sw > summary["max_sw"]:
                summary["max_sw"] = round(sw, 0)

        if yw is not None:
            if summary["total_yw"] is None:
                summary["total_yw"] = round(yw, 0)

        # Temperature & humidity (Govee, etc.)
        if temp_f is not None:
            n_tf = summary.get("_n_temp_f", 0) + 1
            summary["_n_temp_f"] = n_tf
            summary["avg_temp_f"] = round(((summary.get("_tf_sum") or 0) + temp_f) / n_tf, 1)
            summary["_tf_sum"] = (summary.get("_tf_sum") or 0) + temp_f
            if summary["min_temp_f"] is None or temp_f < summary["min_temp_f"]:
                summary["min_temp_f"] = round(temp_f, 1)
            if summary["max_temp_f"] is None or temp_f > summary["max_temp_f"]:
                summary["max_temp_f"] = round(temp_f, 1)

        if humidity is not None:
            n_h = summary.get("_n_humidity", 0) + 1
            summary["_n_humidity"] = n_h
            summary["avg_humidity"] = round(((summary.get("_h_sum") or 0) + humidity) / n_h, 1)
            summary["_h_sum"] = (summary.get("_h_sum") or 0) + humidity
            if summary["min_humidity"] is None or humidity < summary["min_humidity"]:
                summary["min_humidity"] = round(humidity, 1)
            if summary["max_humidity"] is None or humidity > summary["max_humidity"]:
                summary["max_humidity"] = round(humidity, 1)

        if cell_temp_c is not None:
            if summary["min_cell_temp_c"] is None or cell_temp_c < summary["min_cell_temp_c"]:
                summary["min_cell_temp_c"] = cell_temp_c
            if summary["max_cell_temp_c"] is None or cell_temp_c > summary["max_cell_temp_c"]:
                summary["max_cell_temp_c"] = cell_temp_c

        if mosfet_temp_c is not None:
            if summary["min_mosfet_temp_c"] is None or mosfet_temp_c < summary["min_mosfet_temp_c"]:
                summary["min_mosfet_temp_c"] = mosfet_temp_c
            if summary["max_mosfet_temp_c"] is None or mosfet_temp_c > summary["max_mosfet_temp_c"]:
                summary["max_mosfet_temp_c"] = mosfet_temp_c

    # ── Write path ────────────────────────────────────────────────────────

    def _should_write(self, src: str, ts: float) -> bool:
        """Check if enough time has passed to write another sample for this source."""
        normalized_src = (src or "unknown").strip()
        if not normalized_src or normalized_src.lower() == "unknown":
            self._last_write[normalized_src] = ts
            return True

        device_type = "_default"
        for key in WRITE_INTERVALS:
            if key != "_default" and key in normalized_src.lower():
                device_type = key
                break

        interval = WRITE_INTERVALS.get(device_type, WRITE_INTERVALS["_default"])
        last = self._last_write.get(normalized_src, 0)
        if ts - last >= interval:
            self._last_write[normalized_src] = ts
            return True
        return False

    def add_sample(self, ts: float, data: dict):
        """Record a sample from a device adapter."""
        d = data.get("data", data)
        v = d.get("voltage")
        i = d.get("current")
        soc = d.get("soc")
        p = d.get("power")
        mins = d.get("remaining_mins")
        sw = d.get("solar_w")
        yw = d.get("yield_wh")
        temp_f = d.get("temp_f")
        humidity = d.get("humidity")
        cell_temp_c = d.get("cell_temp_c")
        mosfet_temp_c = d.get("mosfet_temp_c")
        src = data.get("name", d.get("device_type", "unknown"))

        has_battery = v is not None or soc is not None
        has_solar = sw is not None or yw is not None
        has_env = temp_f is not None or humidity is not None

        if not has_battery and not has_solar and not has_env:
            return

        if has_battery and not _is_valid_battery(v, i, soc):
            log.warning("Rejected bad battery sample from %s: v=%s i=%s soc=%s", src, v, i, soc)
            return
        if has_solar and not _is_valid_solar(sw, yw):
            log.warning("Rejected bad solar sample from %s: sw=%s yw=%s", src, sw, yw)
            return

        # Throttle: skip if we wrote for this source too recently
        if not self._should_write(src, ts):
            return

        sample = {"ts": round(ts, 2), "src": src}

        # Persist extra BMV fields if available
        sample["voltage"] = round(v, 3) if v is not None else None
        sample["current"] = round(i, 3) if i is not None else None
        sample["power"] = round(p, 1) if p is not None else None
        sample["remaining_mins"] = mins
        sample["consumed_ah"] = d.get("consumed_ah")
        sample["temperature_c"] = d.get("temperature_c")

        if has_battery:
            sample["v"] = round(v, 3) if v is not None else None
            sample["i"] = round(i, 3) if i is not None else None
            sample["soc"] = soc
            sample["p"] = round(p, 1) if p is not None else None
            sample["mins"] = mins

        if has_solar:
            sample["sw"] = round(sw, 0) if sw is not None else None
            sample["yw"] = round(yw, 0) if yw is not None else None

        if has_env:
            sample["temp_f"] = round(temp_f, 2) if temp_f is not None else None
            sample["humidity"] = round(humidity, 1) if humidity is not None else None

        if cell_temp_c is not None:
            sample["cell_temp_c"] = cell_temp_c
        if mosfet_temp_c is not None:
            sample["mosfet_temp_c"] = mosfet_temp_c

        day = self._day_key(ts)
        path = self._day_path(day)

        with open(path, "a") as f:
            f.write(json.dumps(sample) + "\n")

        if day not in self._summaries:
            self._summaries[day] = self._empty_summary(day)
        summary = self._summaries[day]
        v_sum = (summary["avg_v"] or 0) * (summary["samples"])
        i_sum = (summary["avg_i"] or 0) * (summary["samples"])
        self._update_summary(summary, sample, v_sum, i_sum)

    # ── Midnight rollover: gzip yesterday ─────────────────────────────────

    def rollover(self):
        """Call periodically (e.g. once per hour). Gzips yesterday's file if not already done."""
        yesterday = self._day_key(time.time() - 86400)
        path = self._day_path(yesterday)
        if path.exists():
            gz = _gzip_file(path)
            log.info("Rollover: compressed %s → %s", path.name, gz.name)

    # ── Read path ─────────────────────────────────────────────────────────

    def get_daily_summaries(self, days: int = 7) -> list[dict]:
        """Return aggregated summaries for the last N days, newest first."""
        result = []
        today = datetime.now()
        for offset in range(days):
            dt = today - timedelta(days=offset)
            day = dt.strftime("%Y-%m-%d")
            if day in self._summaries:
                summary = self._summaries[day]
                # Strip internal tracking fields
                summary = {k: v for k, v in summary.items() if not k.startswith("_")}
                result.append(summary)
            else:
                result.append(self._empty_summary(day))
        return result

    def get_today_samples(self) -> list[dict]:
        """Return raw samples for today."""
        day = self._day_key()
        path = self._find_day_file(day)
        if path is None:
            return []
        return list(_read_jsonl(path))
