"""A local buyer walkthrough. Only a temporary journal is written."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing_quantities import Conflict, History, calculate, plan, replay_stock

HERE = Path(__file__).resolve().parent


def packet(case):
    path = next((HERE.parent / "examples").glob(f"{case:02}-*/input.json"))
    return json.loads(path.read_text("utf8"))


def purchasing(db, lines, events):
    with History(db) as log:
        saved = log.record("preview-1", lines, recorded_at="2026-06-01T08:00:00Z")
        # The fictional ERP has already issued the order with unchanged evidence.
        group = log.link_order("preview-1", lines[0]["id"], "po-1/1", lines)
        log.append("po-1/1", events[0])
    updated = deepcopy(lines)
    p = updated[0]["packet"]
    p["as_of"] = "2026-06-06"
    p["terms"].append(
        dict(
            p["terms"][0],
            effective=p["as_of"],
            version="A-10",
            per_pack="10",
            multiple=1,
        )
    )
    with History(db) as log:
        first = log.append("po-1/1", events[0])  # Lost reply, same event.
        diff = log.compare("preview-1", updated)
        try:
            log.check_current("preview-1", updated)
        except Conflict:
            stale = True
        else:
            raise AssertionError("the old preview cannot authorize a new handoff")
        log.record(
            "preview-2",
            updated,
            recorded_at="2026-06-06T09:00:00Z",
            supersedes="preview-1",
        )
        for event in events[1:]:
            log.append("po-1/1", event)
    with History(db) as log:
        replayed = log.replay("preview-1")
        if replayed != saved:
            raise AssertionError("old evidence changed")
        return dict(
            first=group["result"],
            excess=group["explanation"]["overage"],
            smaller=group["explanation"]["previous_legal"],
            first_usable=first["usable"],
            replayed=replayed["plan"]["groups"][0]["result"],
            revised=diff["after"]["groups"][0]["result"]["received"],
            stale=stale,
            changes=diff["changes"],
            net=log.balance("po-1/1")["net"],
            events=len(log.events("po-1/1")),
        )


def demonstration():
    data = json.loads((HERE / "receiving.json").read_text("utf8"))
    with TemporaryDirectory(prefix="buyer demo ") as folder:
        result = purchasing(
            Path(folder) / "history.sqlite", data["lines"], data["events"]
        )
    identity = {
        k: v
        for k, v in data["lines"][0].items()
        if k not in ("packet", "coverage", "id")
    }
    pair = [
        dict(identity, id=key, packet=dict(packet(1), quantity="12"))
        for key in ("L1", "L2")
    ]
    # Only a trusted caller supplies a separate grant. This one is fictional.
    approval = dict(reference="demo-grant-1", by="demo-buyer", scope=deepcopy(pair))
    batch = plan(pair, authorization=approval)
    group = plan([dict(identity, id="mass", packet=packet(26))])["groups"][0]
    a, b = data["events"][::2]
    actual = replay_stock(
        group,
        [
            dict(
                a,
                packs=1,
                held="0",
                measured=dict(
                    quantity="9400", unit="G", conversion=packet(26)["conversion"]
                ),
            ),
            dict(b, packs=1, held="0", measured=dict(quantity="10.1", unit="KG")),
        ],
    )
    result.update(
        independent=[g["result"]["received"] for g in plan(pair)["groups"]],
        authorized=[g["result"]["received"] for g in batch["groups"]],
        boundary=[
            calculate(p)["order_packs"]
            for p in (dict(packet(11), quantity="24"), packet(11))
        ],
        held_for_review=calculate(packet(6))["code"],
        adjustment=calculate(packet(13)),
        measured=actual["received"],
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    r = demonstration()
    if args.json:
        print(json.dumps(r))
        return
    d = r["first"]
    print("BUYER WALKTHROUGH   /   Fictional data   /   No orders posted")
    print(f"\n5 assemblies x 4 pieces / 80% yield = {d['required']} unsourced pieces.")
    print(f"Agreement {d['version']} sells boxes of 12 in pairs.")
    print(
        f"Buy {d['order_packs']} boxes ({d['received']} pieces). {d['whole_packs']} cover demand, but must be ordered in pairs."
    )
    print(
        f"Extra pieces = {r['excess']['whole']} from whole boxes + {r['excess']['multiple']} from pairing."
    )
    print(f"The previous legal purchase covers only {r['smaller']} pieces.")
    print(
        f"\nExactly 24 needs {r['boundary'][0]} boxes. 24.000000000000000001 needs {r['boundary'][1]}."
    )
    print(f"Two lines of 12 by default buy {' + '.join(r['independent'])} pieces.")
    print(f"Explicit consolidation for those lines buys {r['authorized'][0]} pieces.")
    print(f"A missing length mapping stops at {r['held_for_review']}.")
    print(
        f"\nReceive 24, hold 6. Usable now = {r['first_usable']}. A retry changes nothing."
    )
    print(
        f"The new agreement would plan {r['revised']}. The old preview is stale for a new purchase."
    )
    print(
        f"Clear 6, receive 24 more and return 12. Net = {r['net']} from {r['events']} events."
    )
    print(f"Replay still shows {r['replayed']['received']} originally planned.")
    print(f"\nMeasured mass = {r['measured']} kg against 20 kg nominal.")
    print(
        f"Adjustment = {r['adjustment']['exact']} m, displayed as {r['adjustment']['display']} m."
    )


if __name__ == "__main__":
    main()
