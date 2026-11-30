from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from math import isclose
from pathlib import Path

from hidrostatik_test.domain.hydrotest_core import ValidationError
from hidrostatik_test.domain.time_series import (
    THERMAL_BALANCE_THRESHOLD_C,
    TimeSeriesRecord,
    TimeSeriesStore,
    evaluate_time_series,
)


class TimeSeriesRecordEdgeTests(unittest.TestCase):
    def test_from_dict_none_volume(self) -> None:
        data = {
            "timestamp": "2026-01-01T12:00:00",
            "pressure_bar": 10.0,
            "temperature_c": 20.0,
            "volume_m3": None,
            "notes": "",
        }
        record = TimeSeriesRecord.from_dict(data)
        self.assertIsNone(record.volume_m3)

    def test_from_dict_none_volume_str(self) -> None:
        data = {
            "timestamp": "2026-01-01T12:00:00",
            "pressure_bar": 10.0,
            "temperature_c": 20.0,
            "volume_m3": "None",
            "notes": "",
        }
        record = TimeSeriesRecord.from_dict(data)
        self.assertIsNone(record.volume_m3)

    def test_from_dict_empty_volume_str(self) -> None:
        data = {
            "timestamp": "2026-01-01T12:00:00",
            "pressure_bar": 10.0,
            "temperature_c": 20.0,
            "volume_m3": "",
            "notes": "",
        }
        record = TimeSeriesRecord.from_dict(data)
        self.assertIsNone(record.volume_m3)

    def test_from_dict_zero_volume(self) -> None:
        data = {
            "timestamp": "2026-01-01T12:00:00",
            "pressure_bar": 10.0,
            "temperature_c": 20.0,
            "volume_m3": 0.0,
            "notes": "",
        }
        record = TimeSeriesRecord.from_dict(data)
        self.assertEqual(record.volume_m3, 0.0)

    def test_from_dict_invalid_volume_str(self) -> None:
        data = {
            "timestamp": "2026-01-01T12:00:00",
            "pressure_bar": 10.0,
            "temperature_c": 20.0,
            "volume_m3": "abc",
            "notes": "",
        }
        record = TimeSeriesRecord.from_dict(data)
        self.assertIsNone(record.volume_m3)

    def test_from_dict_notes_none(self) -> None:
        data = {
            "timestamp": "2026-01-01T12:00:00",
            "pressure_bar": 10.0,
            "temperature_c": 20.0,
            "volume_m3": 5.0,
            "notes": None,
        }
        record = TimeSeriesRecord.from_dict(data)
        self.assertEqual(record.notes, "")

    def test_from_dict_non_string_timestamp(self) -> None:
        data = {
            "timestamp": 12345,
            "pressure_bar": 10.0,
            "temperature_c": 20.0,
            "volume_m3": None,
            "notes": "",
        }
        record = TimeSeriesRecord.from_dict(data)
        # Falls back to datetime.now()
        self.assertIsNotNone(record.timestamp)
        self.assertTrue(hasattr(record.timestamp, "isoformat"))


class TimeSeriesStoreEdgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = TimeSeriesStore()
        self.now = datetime.now()

    def test_duration_hours_no_records(self) -> None:
        self.assertEqual(self.store.get_duration_hours(), 0.0)

    def test_duration_hours_one_record(self) -> None:
        self.store.add_record(50.0, 15.0, timestamp=self.now)
        self.assertEqual(self.store.get_duration_hours(), 0.0)

    def test_duration_hours_two_records(self) -> None:
        self.store.add_record(50.0, 15.0, timestamp=self.now)
        self.store.add_record(51.0, 15.2, timestamp=self.now + timedelta(hours=2))
        self.assertAlmostEqual(self.store.get_duration_hours(), 2.0, places=4)

    def test_check_thermal_balance_no_records(self) -> None:
        is_balanced, diff = self.store.check_thermal_balance()
        self.assertFalse(is_balanced)
        self.assertEqual(diff, float("inf"))

    def test_check_thermal_balance_one_record(self) -> None:
        self.store.add_record(50.0, 15.0, timestamp=self.now)
        is_balanced, diff = self.store.check_thermal_balance()
        self.assertFalse(is_balanced)
        self.assertEqual(diff, float("inf"))

    def test_check_thermal_balance_under_24h(self) -> None:
        start = self.now - timedelta(hours=12)
        for i in range(13):
            self.store.add_record(50.0, 15.0, timestamp=start + timedelta(hours=i))
        is_balanced, diff = self.store.check_thermal_balance()
        self.assertFalse(is_balanced)
        self.assertEqual(diff, float("inf"))

    def test_check_thermal_balance_over_24h_unstable(self) -> None:
        start = self.now - timedelta(hours=48)
        # 49 hourly records: first 46 at 15.0C, last 3 at 25.0C
        for i in range(49):
            temp = 15.0 if i < 46 else 25.0
            self.store.add_record(50.0, temp, timestamp=start + timedelta(hours=i))
        is_balanced, diff = self.store.check_thermal_balance()
        self.assertFalse(is_balanced)
        self.assertGreater(diff, THERMAL_BALANCE_THRESHOLD_C)

    def _fill_hourly(
        self, end: datetime, hours: int, previous_temp: float, recent_temp: float
    ) -> None:
        start = end - timedelta(hours=hours)
        recent_start = end - timedelta(hours=4)
        for i in range(hours + 1):
            timestamp = start + timedelta(hours=i)
            temp = recent_temp if timestamp >= recent_start else previous_temp
            self.store.add_record(50.0, temp, timestamp=timestamp)

    def test_check_thermal_balance_within_half_degree_passes(self) -> None:
        end = datetime(2026, 1, 8, 12, 0, 0)
        self._fill_hourly(end, hours=24, previous_temp=15.0, recent_temp=15.4)

        is_balanced, diff = self.store.check_thermal_balance()

        self.assertTrue(is_balanced)
        self.assertTrue(isclose(diff, 0.4, abs_tol=1e-9))

    def test_check_thermal_balance_nine_tenths_degree_fails(self) -> None:
        end = datetime(2026, 1, 8, 12, 0, 0)
        self._fill_hourly(end, hours=24, previous_temp=15.0, recent_temp=15.9)

        is_balanced, diff = self.store.check_thermal_balance()

        self.assertFalse(is_balanced)
        self.assertTrue(isclose(diff, 0.9, abs_tol=1e-9))

    def test_check_thermal_balance_uses_last_record_as_reference_for_archive(self) -> None:
        end = datetime.now() - timedelta(days=7)
        self._fill_hourly(end, hours=48, previous_temp=18.0, recent_temp=18.0)

        is_balanced, diff = self.store.check_thermal_balance()

        self.assertTrue(is_balanced)
        self.assertLessEqual(diff, THERMAL_BALANCE_THRESHOLD_C)

    def test_average_temperature_accepts_archive_reference_time(self) -> None:
        end = datetime(2025, 6, 1, 8, 0, 0)
        self.store.add_record(50.0, 10.0, timestamp=end - timedelta(hours=5))
        self.store.add_record(50.0, 20.0, timestamp=end - timedelta(hours=1))
        self.store.add_record(50.0, 30.0, timestamp=end)

        avg = self.store.get_average_temperature(last_n_hours=2.0, reference_time=end)

        self.assertIsNotNone(avg)
        self.assertAlmostEqual(avg, 25.0, places=9)

    def test_average_temperature_empty(self) -> None:
        self.assertIsNone(self.store.get_average_temperature())

    def test_average_temperature_with_filter(self) -> None:
        start = self.now - timedelta(hours=6)
        for i in range(7):
            self.store.add_record(50.0, 20.0 + i, timestamp=start + timedelta(hours=i))
        avg = self.store.get_average_temperature(last_n_hours=2.0)
        self.assertIsNotNone(avg)
        # Should only include the last 2 hours' worth
        self.assertGreater(avg, 20.0)

    def test_from_dict_no_records_key(self) -> None:
        store = TimeSeriesStore.from_dict({})
        self.assertEqual(len(store.get_records()), 0)

    def test_from_dict_records_not_list(self) -> None:
        store = TimeSeriesStore.from_dict({"records": "not_a_list"})
        self.assertEqual(len(store.get_records()), 0)

    def test_from_dict_non_dict_items(self) -> None:
        store = TimeSeriesStore.from_dict({"records": [1, 2, 3]})
        self.assertEqual(len(store.get_records()), 0)

    def test_to_csv_empty_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            csv_file = Path(tmp_dir) / "empty.csv"
            self.store.to_csv(csv_file)
            self.assertFalse(csv_file.exists())

    def test_from_csv_nonexistent_path(self) -> None:
        store = TimeSeriesStore.from_csv(Path("/nonexistent/file.csv"))
        self.assertEqual(len(store.get_records()), 0)

    def test_from_json_nonexistent_path(self) -> None:
        store = TimeSeriesStore.from_json(Path("/nonexistent/file.json"))
        self.assertEqual(len(store.get_records()), 0)

    def test_clear_resets_store(self) -> None:
        self.store.add_record(50.0, 15.0, timestamp=self.now)
        self.assertEqual(len(self.store.get_records()), 1)
        self.store.clear()
        self.assertEqual(len(self.store.get_records()), 0)

    def test_to_json_contains_metadata(self) -> None:
        self.store.add_record(50.0, 15.0, timestamp=self.now)
        with tempfile.TemporaryDirectory() as tmp_dir:
            json_file = Path(tmp_dir) / "meta.json"
            self.store.to_json(json_file)
            import json as json_mod

            data = json_mod.loads(json_file.read_text(encoding="utf-8"))
            self.assertIn("metadata", data)
            self.assertEqual(data["metadata"]["record_count"], 1)
            self.assertEqual(data["metadata"]["duration_hours"], 0.0)
            self.assertIsInstance(data["metadata"]["thermal_balanced"], bool)


class TimeSeriesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = TimeSeriesStore()
        self.now = datetime.now()

    def test_record_to_dict_and_back(self) -> None:
        record = TimeSeriesRecord(
            timestamp=self.now,
            pressure_bar=50.0,
            temperature_c=15.5,
            volume_m3=100.0,
            notes="Initial reading",
        )
        d = record.to_dict()
        self.assertEqual(d["timestamp"], self.now.isoformat())
        self.assertEqual(d["pressure_bar"], 50.0)
        self.assertEqual(d["temperature_c"], 15.5)
        self.assertEqual(d["volume_m3"], 100.0)
        self.assertEqual(d["notes"], "Initial reading")

        reconstructed = TimeSeriesRecord.from_dict(d)
        self.assertEqual(reconstructed.timestamp, self.now)
        self.assertEqual(reconstructed.pressure_bar, 50.0)
        self.assertEqual(reconstructed.temperature_c, 15.5)
        self.assertEqual(reconstructed.volume_m3, 100.0)
        self.assertEqual(reconstructed.notes, "Initial reading")

    def test_store_operations(self) -> None:
        self.assertEqual(len(self.store.get_records()), 0)

        self.store.add_record(50.0, 15.0, timestamp=self.now)
        self.store.add_record(51.0, 15.2, timestamp=self.now + timedelta(hours=1))

        records = self.store.get_records()
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].pressure_bar, 50.0)
        self.assertEqual(records[1].pressure_bar, 51.0)

        duration = self.store.get_duration_hours()
        self.assertAlmostEqual(duration, 1.0, places=4)

        avg_temp = self.store.get_average_temperature()
        self.assertAlmostEqual(avg_temp, 15.1, places=4)

    def test_thermal_balance_logic(self) -> None:
        # Not enough records or duration
        is_balanced, diff = self.store.check_thermal_balance()
        self.assertFalse(is_balanced)
        self.assertEqual(diff, float("inf"))

        # Add records spanning 24 hours
        start_time = self.now - timedelta(hours=24)
        for i in range(25):
            t = start_time + timedelta(hours=i)
            # stable temperature around 15.0 C
            self.store.add_record(50.0, 15.0, timestamp=t)

        is_balanced, diff = self.store.check_thermal_balance()
        self.assertTrue(is_balanced)
        self.assertLessEqual(diff, THERMAL_BALANCE_THRESHOLD_C)

    def test_json_and_csv_serialization(self) -> None:
        self.store.add_record(50.0, 15.0, timestamp=self.now)
        self.store.add_record(51.0, 15.2, timestamp=self.now + timedelta(hours=1))

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            json_file = tmp_path / "test.json"
            csv_file = tmp_path / "test.csv"

            # Test JSON
            self.store.to_json(json_file)
            loaded_json_store = TimeSeriesStore.from_json(json_file)
            self.assertEqual(len(loaded_json_store.get_records()), 2)
            self.assertEqual(loaded_json_store.get_records()[1].temperature_c, 15.2)

            # Test CSV
            self.store.to_csv(csv_file)
            loaded_csv_store = TimeSeriesStore.from_csv(csv_file)
            self.assertEqual(len(loaded_csv_store.get_records()), 2)
            self.assertEqual(loaded_csv_store.get_records()[0].pressure_bar, 50.0)

    def test_mixed_naive_and_utc_timestamps_and_chronological_sort(self) -> None:
        from datetime import timezone

        t0 = datetime(2026, 11, 18, 0, 0, tzinfo=timezone.utc)
        self.store.add_record(60.0, 15.0, timestamp=t0 + timedelta(hours=25))
        self.store.add_record(60.0, 15.0, timestamp=t0.replace(tzinfo=None))
        self.store.add_record(60.0, 15.0, timestamp=t0 + timedelta(hours=18))
        self.store.add_record(60.0, 15.0, timestamp=t0 + timedelta(hours=22))

        self.assertAlmostEqual(self.store.get_duration_hours(), 25.0, places=2)
        balanced, diff = self.store.check_thermal_balance()
        self.assertTrue(balanced)
        self.assertAlmostEqual(diff, 0.0, places=4)


class TimeSeriesEvaluationTests(unittest.TestCase):
    def test_24h_hourly_evaluation_metrics_and_pass(self) -> None:
        start = datetime(2026, 11, 14, 8, 0, tzinfo=timezone.utc)
        records = [
            TimeSeriesRecord(
                timestamp=start + timedelta(hours=h),
                pressure_bar=85.0 - h * 0.01,
                temperature_c=14.0 + (0.2 if h >= 20 else 0.0),
                volume_m3=100.0 + h * 0.1,
            )
            for h in range(25)
        ]
        ev = evaluate_time_series(records)
        self.assertEqual(ev.record_count, 25)
        self.assertAlmostEqual(ev.duration_hours, 24.0, places=6)
        self.assertTrue(ev.thermal_duration_ok)
        self.assertTrue(ev.thermal_balanced)
        self.assertAlmostEqual(ev.recent_4h_avg_c or 0.0, 14.2, places=6)
        self.assertAlmostEqual(ev.previous_4h_avg_c or 0.0, 14.0, places=6)
        self.assertAlmostEqual(ev.thermal_temp_diff_c or 0.0, 0.2, places=6)
        self.assertTrue(ev.recording_duration_ok)
        self.assertTrue(ev.recording_interval_ok)
        self.assertTrue(ev.recording_passed)
        self.assertAlmostEqual(ev.max_gap_hours or 0.0, 1.0, places=6)
        self.assertAlmostEqual(ev.pressure_change_pa_bar or 0.0, 0.24, places=6)
        self.assertAlmostEqual(ev.temperature_change_dt_c or 0.0, -0.2, places=6)
        self.assertAlmostEqual(ev.volume_delta_m3 or 0.0, 2.4, places=6)

    def test_short_duration_and_interval_gap_fail_recording(self) -> None:
        start = datetime(2026, 11, 14, 8, 0, tzinfo=timezone.utc)
        short = [
            TimeSeriesRecord(timestamp=start, pressure_bar=80.0, temperature_c=15.0),
            TimeSeriesRecord(
                timestamp=start + timedelta(hours=20), pressure_bar=80.0, temperature_c=15.0
            ),
        ]
        short_ev = evaluate_time_series(short)
        self.assertFalse(short_ev.thermal_duration_ok)
        self.assertIsNone(short_ev.thermal_temp_diff_c)
        self.assertFalse(short_ev.recording_duration_ok)
        self.assertFalse(short_ev.recording_interval_ok)
        self.assertFalse(short_ev.recording_passed)

        gapped = [
            TimeSeriesRecord(timestamp=start, pressure_bar=80.0, temperature_c=15.0),
            TimeSeriesRecord(
                timestamp=start + timedelta(hours=3.5), pressure_bar=80.0, temperature_c=15.0
            ),
            TimeSeriesRecord(
                timestamp=start + timedelta(hours=20.0), pressure_bar=80.0, temperature_c=15.0
            ),
            TimeSeriesRecord(
                timestamp=start + timedelta(hours=24.0), pressure_bar=80.0, temperature_c=15.0
            ),
        ]
        gapped_ev = evaluate_time_series(gapped)
        self.assertTrue(gapped_ev.recording_duration_ok)
        self.assertFalse(gapped_ev.recording_interval_ok)
        self.assertFalse(gapped_ev.recording_passed)
        self.assertGreater(gapped_ev.max_gap_hours or 0.0, 3.0)

    def test_unsorted_mixed_naive_utc_zero_and_negative_deltas(self) -> None:
        t0 = datetime(2026, 11, 14, 0, 0, tzinfo=timezone.utc)
        store = TimeSeriesStore()
        store.add_record(81.5, -1.5, timestamp=t0 + timedelta(hours=24))
        store.add_record(80.0, 0.0, timestamp=t0.replace(tzinfo=None))
        store.add_record(80.5, 0.0, timestamp=t0 + timedelta(hours=18))
        store.add_record(81.0, -1.2, timestamp=t0 + timedelta(hours=21))

        ev = store.evaluate()
        self.assertAlmostEqual(ev.initial_pressure_bar or 0.0, 80.0, places=6)
        self.assertAlmostEqual(ev.final_pressure_bar or 0.0, 81.5, places=6)
        self.assertAlmostEqual(ev.pressure_change_pa_bar or 0.0, -1.5, places=6)
        self.assertIsNotNone(ev.initial_temperature_c)
        assert ev.initial_temperature_c is not None
        self.assertAlmostEqual(ev.initial_temperature_c, 0.0, places=6)
        self.assertAlmostEqual(ev.final_temperature_c or 0.0, -1.5, places=6)
        self.assertAlmostEqual(ev.temperature_change_dt_c or 0.0, 1.5, places=6)

    def test_non_finite_and_bool_rejected(self) -> None:
        now = datetime(2026, 11, 14, 0, 0, tzinfo=timezone.utc)
        with self.assertRaises(ValidationError):
            TimeSeriesRecord(timestamp=now, pressure_bar=float("nan"), temperature_c=15.0)
        with self.assertRaises(ValidationError):
            TimeSeriesRecord(timestamp=now, pressure_bar=80.0, temperature_c=float("inf"))
        with self.assertRaises(ValidationError):
            TimeSeriesRecord(
                timestamp=now,
                pressure_bar=True,  # type: ignore[arg-type]
                temperature_c=15.0,
            )
        with self.assertRaises(ValidationError):
            TimeSeriesRecord.from_dict(
                {
                    "timestamp": "2026-11-14T00:00:00Z",
                    "pressure_bar": 80.0,
                    "temperature_c": 15.0,
                    "volume_m3": float("nan"),
                }
            )
        with self.assertRaises(ValidationError):
            TimeSeriesStore().evaluate(min_hours=0.0)

    def test_empty_previous_4h_window_and_exact_2h_gap_boundary(self) -> None:
        t0 = datetime(2026, 11, 14, 0, 0, tzinfo=timezone.utc)
        # Duration >24h, only [0h] and [22h, 24h] -> [16h, 20h) previous window empty
        ev_missing_prev = evaluate_time_series(
            [
                TimeSeriesRecord(timestamp=t0, pressure_bar=80.0, temperature_c=15.0),
                TimeSeriesRecord(
                    timestamp=t0 + timedelta(hours=22), pressure_bar=80.0, temperature_c=15.0
                ),
                TimeSeriesRecord(
                    timestamp=t0 + timedelta(hours=24), pressure_bar=80.0, temperature_c=15.0
                ),
            ]
        )
        self.assertTrue(ev_missing_prev.thermal_duration_ok)
        self.assertIsNone(ev_missing_prev.previous_4h_avg_c)
        self.assertIsNone(ev_missing_prev.thermal_temp_diff_c)
        self.assertFalse(ev_missing_prev.thermal_balanced)

        # Exact 2.0h step passes Section 15.1 interval check; 2.05h step fails
        exact_2h = [
            TimeSeriesRecord(
                timestamp=t0 + timedelta(hours=h), pressure_bar=80.0, temperature_c=15.0
            )
            for h in range(0, 25, 2)
        ]
        ev_2h = evaluate_time_series(exact_2h)
        self.assertTrue(ev_2h.recording_interval_ok)
        self.assertTrue(ev_2h.recording_passed)

        over_2h = exact_2h[:-1] + [
            TimeSeriesRecord(
                timestamp=t0 + timedelta(hours=24, minutes=3),
                pressure_bar=80.0,
                temperature_c=15.0,
            )
        ]
        ev_over = evaluate_time_series(over_2h)
        self.assertFalse(ev_over.recording_interval_ok)
        self.assertFalse(ev_over.recording_passed)

    def test_four_hourly_cadence_compares_last_two_readings(self) -> None:
        t0 = datetime(2026, 7, 16, 17, 30, tzinfo=timezone.utc)
        # 4-hourly temperature measurements (0h..24h): T(16h)=20.0, T(20h)=25.0, T(24h)=25.4
        temps_pass = [23.0, 27.0, 26.0, 21.0, 20.0, 25.0, 25.4]
        records_pass = [
            TimeSeriesRecord(
                timestamp=t0 + timedelta(hours=idx * 4),
                pressure_bar=77.0,
                temperature_c=temp,
            )
            for idx, temp in enumerate(temps_pass)
        ]
        ev_pass = evaluate_time_series(records_pass)
        self.assertTrue(ev_pass.thermal_duration_ok)
        self.assertAlmostEqual(ev_pass.thermal_temp_diff_c or 0.0, 0.4, places=6)
        self.assertTrue(ev_pass.thermal_balanced)

        records_fail = records_pass[:-1] + [
            TimeSeriesRecord(
                timestamp=t0 + timedelta(hours=24),
                pressure_bar=77.0,
                temperature_c=25.7,
            )
        ]
        ev_fail = evaluate_time_series(records_fail)
        self.assertAlmostEqual(ev_fail.thermal_temp_diff_c or 0.0, 0.7, places=6)
        self.assertFalse(ev_fail.thermal_balanced)


if __name__ == "__main__":
    unittest.main()
