"""Disposable, single-writer replay of checked observations. No product store or public schema."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace

from prototype import CLOCK, TARGET, binding, check, fixture, images, projection
from verify_entries import BASE, PLUGIN, session


class Journal:
    """Keep only the current trial's private, immutable event bytes, never images or paths."""

    def __init__(self, evidence):
        self.scope = evidence.scope
        self._empty = type(evidence)
        self._events = ()

    def _fold(self, events):
        book = self._empty(self.scope)
        for raw in events:
            kind, data = json.loads(raw)
            if kind == "track":
                book.track(self.scope, "subtitle", data)
            elif kind == "verified":
                proof, markers = data
                book.receive(self.scope, self.scope.roi, proof, markers)
            else:
                raise ValueError("unsupported observation")
        return book

    def _append(self, scope, kind, data):
        check(scope == self.scope, "scope mismatch")
        trial = self._events + (json.dumps([kind, data], allow_nan=False).encode(),)
        self._fold(trial)  # Validate the entire prefix before publishing it locally.
        self._events = trial

    def record_caption(self, scope, data):
        self._append(scope, "track", data)

    def receive(self, scope, roi, proof, markers):
        check(roi == self.scope.roi, "ROI mismatch")
        self._append(scope, "verified", [proof, markers])

    def read(self, scope, revision):
        check(scope == self.scope and 0 <= revision <= len(self._events), "invalid snapshot")
        return self._fold(self._events[:revision])

    @property
    def visual(self):
        return self._fold(self._events).visual


def example(c, clip, factory, obscured):
    journal = Journal(factory(clip))
    scope = journal.scope
    c.call("video_open", path=str(clip.path))
    c.call("observation_goal", goal="Locate the green marker and recheck its earlier history")
    cue = c.value("video_text_search", channel="subtitle", query="saved", start=5, end=6.75)
    journal.record_caption(scope, cue)
    initial = projection(journal.read(scope, 1))
    check(initial["exists"] == "unknown" and initial["gaps"] == [(5000, 6750)], "text vs image")
    images(c, clip, journal, [TARGET])
    point = journal.read(scope, 2)
    before = projection(point)
    check(point.answer("compare", TARGET).status == "agreement" and before["exists"] == "present"
          and before["first"] == "unknown", "partial observation")
    images(c, clip, journal, [t for t in CLOCK if t != TARGET])
    after = projection(journal.read(scope, 3))
    check(after["first"] == ("unknown" if obscured else "first")
          and after["earliest_seen"] == (5750 if obscured else 5250)
          and after["unreadable"] == ((5250,) if obscured else ())
          and not after["gaps"] and after["persistence"] == "unknown", "claim boundary")
    check(projection(journal.read(scope, 2)) == before, "prior view changed")
    # Pure local state check. No request to another session or external system.
    try:
        journal.read(replace(scope, generation=scope.generation+1), 3)
    except ValueError:
        pass
    else:
        raise AssertionError("wrong generation")
    return dict(caption_only=initial, witness=before, complete=after, old_view_preserved=True,
                generation_change_rejected=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    factory = binding(parser.parse_args().state.resolve())
    result = {}
    with tempfile.TemporaryDirectory() as temp:
        for name in ("earlier", "obscured"):
            root = Path(temp) / name
            root.mkdir()
            clip = fixture(root / "media", name == "obscured")
            with session(BASE / PLUGIN, root / "host", clip.path.parent,
                         SimpleNamespace(rc5=None), compactEvidence=False) as client:
                result[name] = dict(sha256=clip.source,
                                    **example(client, clip, factory, name == "obscured"))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
