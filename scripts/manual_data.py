"""Figures entered by hand (scripts/import_data.py), shared by the website build and the warehouse.

public/data/manual/
    series/<id>.json    series that no source publishes in a machine-readable form, in the Data Portal format
                        (theme, table, title, label, unit, frequency, source, place, data [{period, value}]);
                        code man-<id>, source "manual"
    corrections.json    changes to figures of source series (MMA, Yearbook, Data Portal), kept apart from the
                        synced files so the next sync doesn't overwrite them:
                        {"corrections": [{series, period, action, value, note, imported}]}
                        action  correct  replace the published figure
                                add      a figure the source hasn't published (yet); once the source publishes the
                                         period, the source's figure is used and the entry does nothing
                                delete   drop the published figure
"""
import json
import re
from pathlib import Path

ACTIONS = ("correct", "add", "delete")


def canon_period(raw):
    """a period as the sources write it -> the site's period code (2024Q1 -> 2024-Q1)."""
    raw = str(raw).strip()
    m = re.fullmatch(r"(\d{4})\s*-?\s*Q([1-4])", raw, re.I)
    return f"{m.group(1)}-Q{m.group(2)}" if m else raw


def period_end(code):
    from build_db import period_row
    row = period_row(code)
    return row[6] if row else None


class Overlay:
    """The corrections of public/data/manual/corrections.json, applied to source documents as they are read."""

    def __init__(self, data):
        f = Path(data) / "manual" / "corrections.json"
        entries = json.loads(f.read_text(encoding="utf-8"))["corrections"] if f.exists() else []
        self.by_code = {}
        for e in entries:
            self.by_code.setdefault(e["series"], {})[e["period"]] = e
        self.applied = {a: 0 for a in ACTIONS}

    def __len__(self):
        return sum(len(v) for v in self.by_code.values())

    @staticmethod
    def matches(point, period):
        """does a point of a source document stand for this period? MMA writes the last day of the period."""
        if "date" in point:
            return str(point["date"])[:10] == period_end(period) or str(point["date"]) == period
        return canon_period(point.get("period")) == period

    def patch(self, code, doc):
        """apply the corrections for one series to its document (doc["data"]) in place; returns doc."""
        fixes = self.by_code.get(code)
        if not fixes:
            return doc
        data = list(doc.get("data") or [])
        uses_date = bool(data) and "date" in data[0]
        for period, e in fixes.items():
            hit = [i for i, p in enumerate(data) if self.matches(p, period)]
            if e["action"] == "delete" and hit:
                data = [p for i, p in enumerate(data) if i not in hit]
            elif e["action"] == "correct" and hit:
                for i in hit:
                    data[i] = dict(data[i], value=e["value"], manual="correct")
            elif e["action"] == "add" and not any(data[i].get("value") not in (None, "") for i in hit):
                data = [p for i, p in enumerate(data) if i not in hit]
                data.append({"date": period_end(period), "value": e["value"], "manual": "add"} if uses_date
                            else {"period": period, "value": e["value"], "manual": "add"})
            else:
                continue
            self.applied[e["action"]] += 1
        doc["data"] = data
        return doc
